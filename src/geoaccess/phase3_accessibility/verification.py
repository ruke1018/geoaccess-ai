"""Independent brute-force verification and transparent comparison with reference video."""

from __future__ import annotations

import math
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd

from geoaccess.config import VIDEO_REFERENCE_BENCHMARKS
from geoaccess.models import DataMode
from geoaccess.phase2_geospatial.projection import xy5179_to_lonlat


def haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Great-circle distance in meters on WGS84 sphere."""
    r = 6371008.8
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def verify_kdtree_independently(
    grid_gdf: gpd.GeoDataFrame,
    stores_df: pd.DataFrame,
    sample_size: int = 25,
    exclude_highway_rest_areas: bool = True,
    seed: int = 42,
) -> dict[str, Any]:
    """Independently cross-check KDTree nearest-store distances against brute-force & Haversine."""
    active_stores = stores_df.copy()
    if exclude_highway_rest_areas and "is_highway_rest_area" in active_stores.columns:
        active_stores = active_stores[~active_stores["is_highway_rest_area"].astype(bool)].copy()
    active_stores = active_stores.reset_index(drop=True)

    populated = grid_gdf[grid_gdf["population"] > 0]
    source_df = populated if len(populated) > 0 else grid_gdf
    n = min(sample_size, len(source_df))
    if n == 0 or len(active_stores) == 0:
        return {"passed": False, "reason": "Empty grid or stores", "samples_checked": 0}

    rng = np.random.default_rng(seed)
    chosen_idx = rng.choice(source_df.index.to_numpy(), size=n, replace=False)

    sx = active_stores["x_5179"].to_numpy(dtype=float)
    sy = active_stores["y_5179"].to_numpy(dtype=float)
    slon = active_stores["lon"].to_numpy(dtype=float)
    slat = active_stores["lat"].to_numpy(dtype=float)

    max_euclid_diff = 0.0
    max_haversine_rel_diff_pct = 0.0
    sample_records = []

    for idx in chosen_idx:
        row = grid_gdf.loc[idx]
        cx, cy = float(row["centroid_x"]), float(row["centroid_y"])
        clon, clat = xy5179_to_lonlat(cx, cy)

        # Brute-force Euclidean in EPSG:5179
        dists_5179 = np.hypot(sx - cx, sy - cy)
        bf_idx = int(np.argmin(dists_5179))
        bf_dist = float(dists_5179[bf_idx])

        # Independent Haversine distance to brute-force nearest store
        hav_dist = haversine_m(clon, clat, float(slon[bf_idx]), float(slat[bf_idx]))

        kd_dist = float(row["nearest_distance_m"])
        euclid_diff = abs(kd_dist - round(bf_dist, 2))
        rel_diff_pct = (abs(bf_dist - hav_dist) / max(hav_dist, 1.0)) * 100.0

        max_euclid_diff = max(max_euclid_diff, euclid_diff)
        max_haversine_rel_diff_pct = max(max_haversine_rel_diff_pct, rel_diff_pct)

        sample_records.append(
            {
                "grid_id": str(row["grid_id"]),
                "admdong_name": str(row.get("admdong_name", "")),
                "kdtree_m": kd_dist,
                "bruteforce_5179_m": round(bf_dist, 2),
                "haversine_m": round(hav_dist, 2),
                "euclid_abs_diff_m": round(euclid_diff, 4),
                "haversine_rel_diff_pct": round(rel_diff_pct, 4),
                "store_match": str(row["nearest_store_id"]) == str(active_stores.at[bf_idx, "store_id"]),
            }
        )

    all_stores_match = all(r["store_match"] for r in sample_records)
    passed = all_stores_match and max_euclid_diff <= 0.02 and max_haversine_rel_diff_pct <= 1.0

    return {
        "passed": passed,
        "samples_checked": n,
        "all_nearest_store_ids_match": all_stores_match,
        "max_euclidean_abs_diff_m": round(max_euclid_diff, 4),
        "max_haversine_rel_diff_pct": round(max_haversine_rel_diff_pct, 4),
        "sample_preview": sample_records[:5],
    }


def compare_with_video_benchmarks(
    threshold_summary: dict[str, Any],
    farthest_ranking_df: pd.DataFrame,
    clean_store_count: int,
    data_mode: DataMode,
) -> dict[str, Any]:
    """Compare computed metrics honestly against the YouTube Shorts video figures."""
    computed_by_t = {
        int(item["threshold_m"]): item for item in threshold_summary.get("thresholds", [])
    }

    threshold_comparison = []
    for t, vid_key in (
        (100, "pct_outside_100m"),
        (200, "pct_outside_200m"),
        (300, "pct_outside_300m"),
    ):
        comp_pct = computed_by_t.get(t, {}).get("outside_pct")
        vid_pct = VIDEO_REFERENCE_BENCHMARKS[vid_key]
        diff = round(comp_pct - vid_pct, 2) if comp_pct is not None else None
        threshold_comparison.append(
            {
                "metric": f"{t}m 밖 인구 비율(%)",
                "computed_value": comp_pct,
                "video_reference_value": vid_pct,
                "difference_pp": diff,
            }
        )

    computed_rank_map = {
        str(row["admdong_name"]): round(float(row["mean_distance_km"]), 2)
        for _, row in farthest_ranking_df.iterrows()
    }
    region_comparison = []
    for ref in VIDEO_REFERENCE_BENCHMARKS["farthest_eup_myeon_top5_km"]:
        short_name = ref["name"].split()[-1]
        comp_km = computed_rank_map.get(short_name)
        region_comparison.append(
            {
                "video_rank": ref["rank"],
                "region_name": ref["name"],
                "video_mean_km": ref["mean_distance_km"],
                "computed_mean_km": comp_km,
                "diff_km": round(comp_km - ref["mean_distance_km"], 2)
                if comp_km is not None
                else None,
            }
        )

    discrepancy_reasons = [
        f"현재 실행 모드는 `{data_mode.value}`이며, 분석 점포 수({clean_store_count}개)가 영상의 전국 4대 브랜드 전수({VIDEO_REFERENCE_BENCHMARKS['total_stores_4brands']:,}개)와 다릅니다.",
        "영상은 전국 행정동 전체(약 5,100만 명)와 아파트 동별 실제 좌표·1.6만 개 비주거 시설 제외 데이터를 사용했습니다.",
        "실제 SEMAS·MOIS·행정경계·건축물대장 원천 데이터를 연결하더라도 기준 시점, 폐업/신규 점포 반영 시차, 카카오맵 보완 여부, 직선거리 격자 중심 정의에 따라 수치 차이가 발생할 수 있습니다.",
        "따라서 본 비교표는 알고리즘 정합성 확인용이며, 데모 합성 수치를 실제 전국 통계로 해석해서는 안 됩니다.",
    ]

    return {
        "data_mode": data_mode.value,
        "video_source_url": VIDEO_REFERENCE_BENCHMARKS["source_url"],
        "video_reference_date": VIDEO_REFERENCE_BENCHMARKS["reference_date"],
        "store_count_computed": clean_store_count,
        "store_count_video_reference": VIDEO_REFERENCE_BENCHMARKS["total_stores_4brands"],
        "threshold_comparison": threshold_comparison,
        "farthest_region_comparison": region_comparison,
        "discrepancy_explanation": discrepancy_reasons,
    }
