"""Coordinate validation, CRS sanity checks, deduplication, and quality auditing."""

from __future__ import annotations

import math
import re

import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.spatial import cKDTree

from geoaccess.config import (
    CRS_KOREA_METERS,
    CRS_WGS84,
    KOREA_LAT_MAX,
    KOREA_LAT_MIN,
    KOREA_LON_MAX,
    KOREA_LON_MIN,
)
from geoaccess.models import Brand, DataMode, StoreQualityReport
from geoaccess.phase1_data.brand_classifier import classify_brand, is_highway_rest_area
from geoaccess.phase1_data.semas_client import KakaoGeocoder

_WGS84_TO_5179 = Transformer.from_crs(CRS_WGS84, CRS_KOREA_METERS, always_xy=True)


def _is_valid_korea_lon_lat(lon: float, lat: float) -> bool:
    if not (math.isfinite(lon) and math.isfinite(lat)):
        return False
    return (
        KOREA_LON_MIN <= lon <= KOREA_LON_MAX
        and KOREA_LAT_MIN <= lat <= KOREA_LAT_MAX
    )


def _looks_swapped_lat_lon(lon: float, lat: float) -> bool:
    """Detect when latitude (~33..39) and longitude (~124..132) were accidentally swapped."""
    if not (math.isfinite(lon) and math.isfinite(lat)):
        return False
    return (
        KOREA_LAT_MIN <= lon <= KOREA_LAT_MAX
        and KOREA_LON_MIN <= lat <= KOREA_LON_MAX
    )


def _normalize_dedup_key(name: str) -> str:
    return re.sub(r"[^가-힣a-z0-9]", "", str(name).lower())


def clean_and_validate_stores(
    raw_df: pd.DataFrame,
    source: str,
    data_mode: DataMode,
    reference_date: str,
    geocoder: KakaoGeocoder | None = None,
    dedup_radius_m: float = 25.0,
) -> tuple[pd.DataFrame, StoreQualityReport]:
    """Run full Phase 1 cleaning: brand filter, coordinate recovery/validation, deduplication.

    Handles:
    - Brand classification into 4 major chains (CU, GS25, 세븐일레븐, 이마트24)
    - Missing coordinates (optional Kakao keyword geocoder recovery)
    - Swapped (lat, lon) coordinate detection & repair
    - Out-of-Korea / corrupt coordinate rejection
    - Duplicate store removal (exact rounded coordinates or same brand within `dedup_radius_m`)
    - Highway rest area flagging (`is_highway_rest_area`)
    """
    raw_count = len(raw_df)
    df = raw_df.copy()

    if "full_name" not in df.columns:
        df["full_name"] = df.get("store_name", "").astype(str)
    if "industry_name" not in df.columns:
        df["industry_name"] = ""
    if "road_address" not in df.columns:
        df["road_address"] = ""

    # 1. Classify into 4 major brands
    df["brand"] = [
        classify_brand(name, ind).value
        for name, ind in zip(df["full_name"], df["industry_name"])
    ]
    major_df = df[df["brand"] != Brand.OTHER.value].copy()
    major_four_raw_count = len(major_df)

    # 2. Missing coordinate detection + optional Kakao geocoder recovery
    major_df["lon"] = pd.to_numeric(major_df["lon"], errors="coerce")
    major_df["lat"] = pd.to_numeric(major_df["lat"], errors="coerce")

    missing_mask = major_df["lon"].isna() | major_df["lat"].isna()
    missing_coord_count = int(missing_mask.sum())
    geocoded_recovered = 0

    if geocoder is not None and missing_coord_count > 0:
        for idx in major_df[missing_mask].index:
            hint = str(major_df.at[idx, "road_address"] or major_df.at[idx, "admdong_name"] if "admdong_name" in major_df.columns else "")
            recovered = geocoder.geocode_store(str(major_df.at[idx, "full_name"]), hint)
            if recovered is not None:
                major_df.at[idx, "lon"] = recovered[0]
                major_df.at[idx, "lat"] = recovered[1]
                geocoded_recovered += 1

    # Drop still-missing coordinates
    valid_df = major_df.dropna(subset=["lon", "lat"]).copy()

    # 3. Detect & fix swapped lat/lon; reject out-of-Korea coordinates
    swapped_fixed = 0
    keep_indices = []
    invalid_coord_count = 0

    for idx, row in valid_df.iterrows():
        lon, lat = float(row["lon"]), float(row["lat"])
        if _is_valid_korea_lon_lat(lon, lat):
            keep_indices.append(idx)
        elif _looks_swapped_lat_lon(lon, lat):
            valid_df.at[idx, "lon"] = lat
            valid_df.at[idx, "lat"] = lon
            swapped_fixed += 1
            keep_indices.append(idx)
        else:
            invalid_coord_count += 1

    valid_df = valid_df.loc[keep_indices].copy().reset_index(drop=True)

    # 4. Flag highway rest areas
    valid_df["is_highway_rest_area"] = [
        is_highway_rest_area(name, addr)
        for name, addr in zip(valid_df["full_name"], valid_df["road_address"])
    ]

    # 5. Deduplicate stores in EPSG:5179 meter space (same brand within dedup_radius_m)
    before_dedup = len(valid_df)
    if before_dedup > 0:
        xs, ys = _WGS84_TO_5179.transform(valid_df["lon"].to_numpy(), valid_df["lat"].to_numpy())
        valid_df["x_5179"] = xs
        valid_df["y_5179"] = ys
        valid_df["_dedup_key"] = valid_df["full_name"].apply(_normalize_dedup_key)

        keep_mask = np.ones(before_dedup, dtype=bool)
        for brand_name, grp in valid_df.groupby("brand", sort=False):
            idxs = grp.index.to_numpy()
            if len(idxs) <= 1:
                continue
            coords = np.column_stack([grp["x_5179"].to_numpy(), grp["y_5179"].to_numpy()])
            tree = cKDTree(coords)
            pairs = tree.query_pairs(r=dedup_radius_m)
            for i_local, j_local in sorted(pairs):
                gi, gj = int(idxs[i_local]), int(idxs[j_local])
                if not keep_mask[gi] or not keep_mask[gj]:
                    continue
                # Same brand within 25m -> duplicate store entry (keep first)
                dist = math.hypot(
                    valid_df.at[gi, "x_5179"] - valid_df.at[gj, "x_5179"],
                    valid_df.at[gi, "y_5179"] - valid_df.at[gj, "y_5179"],
                )
                same_name = valid_df.at[gi, "_dedup_key"] == valid_df.at[gj, "_dedup_key"]
                if same_name or dist <= 15.0:
                    keep_mask[gj] = False

        clean_df = valid_df[keep_mask].drop(columns=["_dedup_key"]).reset_index(drop=True)
    else:
        clean_df = valid_df.copy()
        clean_df["x_5179"] = pd.Series(dtype=float)
        clean_df["y_5179"] = pd.Series(dtype=float)

    duplicate_removed = before_dedup - len(clean_df)
    highway_count = int(clean_df["is_highway_rest_area"].sum()) if len(clean_df) else 0
    brand_counts = {
        k: int(v) for k, v in clean_df["brand"].value_counts().to_dict().items()
    }

    report = StoreQualityReport(
        source=source,
        data_mode=data_mode,
        reference_date=reference_date,
        raw_count=raw_count,
        major_four_raw_count=major_four_raw_count,
        missing_coord_count=missing_coord_count,
        missing_coord_rate=round(missing_coord_count / major_four_raw_count, 4)
        if major_four_raw_count
        else 0.0,
        geocoded_recovered_count=geocoded_recovered,
        invalid_coord_count=invalid_coord_count,
        swapped_coord_fixed_count=swapped_fixed,
        duplicate_removed_count=duplicate_removed,
        duplicate_rate=round(duplicate_removed / before_dedup, 4) if before_dedup else 0.0,
        highway_rest_area_count=highway_count,
        clean_count=len(clean_df),
        brand_counts=brand_counts,
        notes=[
            "4대 브랜드(CU·GS25·세븐일레븐·이마트24) 외 개인 편의점·슈퍼·비편의점 상호 제외",
            "위경도 뒤바뀜 자동 교정 및 한반도 영역 외 좌표 제거",
            f"동일 브랜드 {dedup_radius_m:.0f}m 이내 중복 점포 제거",
        ],
    )
    return clean_df, report
