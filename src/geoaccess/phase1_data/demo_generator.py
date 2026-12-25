"""Deterministic, clearly-labeled DEMO_SYNTHETIC dataset generator.

IMPORTANT:
Every file and record emitted by this module is explicitly tagged as
`data_mode = "demo_synthetic"` so it can NEVER be confused with real nationwide
SEMAS or MOIS census results.

The demo covers 9 representative Korean administrative regions spanning dense urban cores,
suburban new towns, an island township (excluded from mainland ranking), and the 5 rural
townships highlighted in the reference video (보성 복내면, 영양 수비면, 포항 죽장면,
화순 이양면, 순창 동계면) plus neighboring town-center convenience stores so straight-line
distances produce realistic urban vs rural contrasts.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point, Polygon

from geoaccess.config import CRS_WGS84, DEMO_DATA_DIR
from geoaccess.models import DataMode

DEMO_SOURCE_LABEL = "DEMO_SYNTHETIC (테스트·데모용 합성 데이터 — 실제 전국 통계 아님)"
DEMO_REFERENCE_DATE = "2026-10 (SYNTHETIC_DEMO)"


@dataclass(frozen=True)
class DemoRegionSpec:
    admdong_code: str
    sido: str
    sigungu: str
    admdong_name: str
    center_lon: float
    center_lat: float
    half_width_deg: float
    half_height_deg: float
    population: int
    region_type: str  # "urban_core" | "suburban" | "rural_remote" | "island"
    n_major_stores: int
    n_apartments: int
    nearest_external_store_offset_km: float | None = None  # For remote townships without internal 4-brand CVS
    is_island: bool = False


DEMO_REGIONS: tuple[DemoRegionSpec, ...] = (
    # Dense urban & suburban regions
    DemoRegionSpec(
        admdong_code="1168064000",
        sido="서울특별시",
        sigungu="강남구",
        admdong_name="역삼1동",
        center_lon=127.0365,
        center_lat=37.5005,
        half_width_deg=0.011,
        half_height_deg=0.009,
        population=36200,
        region_type="urban_core",
        n_major_stores=42,
        n_apartments=18,
    ),
    DemoRegionSpec(
        admdong_code="1144066000",
        sido="서울특별시",
        sigungu="마포구",
        admdong_name="서교동",
        center_lon=126.9235,
        center_lat=37.5555,
        half_width_deg=0.011,
        half_height_deg=0.009,
        population=26800,
        region_type="urban_core",
        n_major_stores=34,
        n_apartments=12,
    ),
    DemoRegionSpec(
        admdong_code="4113554000",
        sido="경기도",
        sigungu="성남시 분당구",
        admdong_name="정자1동",
        center_lon=127.1085,
        center_lat=37.3670,
        half_width_deg=0.012,
        half_height_deg=0.010,
        population=31400,
        region_type="suburban",
        n_major_stores=24,
        n_apartments=22,
    ),
    DemoRegionSpec(
        admdong_code="2635051000",
        sido="부산광역시",
        sigungu="해운대구",
        admdong_name="우1동",
        center_lon=129.1585,
        center_lat=35.1630,
        half_width_deg=0.013,
        half_height_deg=0.010,
        population=24900,
        region_type="suburban",
        n_major_stores=22,
        n_apartments=16,
    ),
    # 5 Remote rural townships (with external nearest store at neighboring eup/town center)
    DemoRegionSpec(
        admdong_code="4678038000",
        sido="전라남도",
        sigungu="보성군",
        admdong_name="복내면",
        center_lon=127.1430,
        center_lat=34.8920,
        half_width_deg=0.018,
        half_height_deg=0.015,
        population=2050,
        region_type="rural_remote",
        n_major_stores=0,
        n_apartments=0,
        nearest_external_store_offset_km=13.2,
    ),
    DemoRegionSpec(
        admdong_code="4776034000",
        sido="경상북도",
        sigungu="영양군",
        admdong_name="수비면",
        center_lon=129.2050,
        center_lat=36.7590,
        half_width_deg=0.018,
        half_height_deg=0.015,
        population=1890,
        region_type="rural_remote",
        n_major_stores=0,
        n_apartments=0,
        nearest_external_store_offset_km=12.3,
    ),
    DemoRegionSpec(
        admdong_code="4711333000",
        sido="경상북도",
        sigungu="포항시 북구",
        admdong_name="죽장면",
        center_lon=129.1240,
        center_lat=36.1830,
        half_width_deg=0.018,
        half_height_deg=0.015,
        population=2410,
        region_type="rural_remote",
        n_major_stores=0,
        n_apartments=0,
        nearest_external_store_offset_km=11.4,
    ),
    DemoRegionSpec(
        admdong_code="4679036000",
        sido="전라남도",
        sigungu="화순군",
        admdong_name="이양면",
        center_lon=127.0150,
        center_lat=34.8850,
        half_width_deg=0.017,
        half_height_deg=0.014,
        population=1980,
        region_type="rural_remote",
        n_major_stores=0,
        n_apartments=0,
        nearest_external_store_offset_km=10.1,
    ),
    DemoRegionSpec(
        admdong_code="5277035000",
        sido="전북특별자치도",
        sigungu="순창군",
        admdong_name="동계면",
        center_lon=127.2430,
        center_lat=35.4240,
        half_width_deg=0.017,
        half_height_deg=0.014,
        population=2180,
        region_type="rural_remote",
        n_major_stores=0,
        n_apartments=0,
        nearest_external_store_offset_km=9.6,
    ),
    # Island township (to test island exclusion in mainland remoteness ranking)
    DemoRegionSpec(
        admdong_code="5011033000",
        sido="제주특별자치도",
        sigungu="제주시",
        admdong_name="우도면",
        center_lon=126.9540,
        center_lat=33.5040,
        half_width_deg=0.012,
        half_height_deg=0.010,
        population=1720,
        region_type="island",
        n_major_stores=1,
        n_apartments=0,
        is_island=True,
    ),
)


def _rect_polygon(lon: float, lat: float, hw: float, hh: float) -> Polygon:
    return Polygon(
        [
            (lon - hw, lat - hh),
            (lon + hw, lat - hh),
            (lon + hw, lat + hh),
            (lon - hw, lat + hh),
            (lon - hw, lat - hh),
        ]
    )


def generate_demo_dataset(output_dir: Path | None = None, seed: int = 202610) -> dict[str, Path]:
    """Generate deterministic clearly-labeled synthetic Korean geospatial demo files.

    Intentionally includes realistic dirty rows in raw stores (missing coordinates,
    swapped lat/lon, out-of-bounds coord, duplicate entries, non-4-brand false positives,
    and highway rest area stores) so Phase 1 cleaning/auditing is exercised honestly.
    """
    out = output_dir or DEMO_DATA_DIR
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    boundary_rows = []
    pop_rows = []
    building_rows = []
    non_res_rows = []
    store_rows = []

    brands = ["CU", "GS25", "세븐일레븐", "이마트24"]
    brand_probs = [0.33, 0.32, 0.23, 0.12]
    store_counter = 1

    for reg in DEMO_REGIONS:
        poly = _rect_polygon(
            reg.center_lon, reg.center_lat, reg.half_width_deg, reg.half_height_deg
        )
        full_label = f"{reg.sido} {reg.sigungu} {reg.admdong_name}"
        boundary_rows.append(
            {
                "admdong_code": reg.admdong_code,
                "sido": reg.sido,
                "sigungu": reg.sigungu,
                "admdong_name": reg.admdong_name,
                "region_full_name": full_label,
                "region_type": reg.region_type,
                "is_island": reg.is_island,
                "data_mode": DataMode.DEMO_SYNTHETIC.value,
                "geometry": poly,
            }
        )
        pop_rows.append(
            {
                "admdong_code": reg.admdong_code,
                "sido": reg.sido,
                "sigungu": reg.sigungu,
                "admdong_name": reg.admdong_name,
                "region_full_name": full_label,
                "population": reg.population,
                "households": max(1, int(round(reg.population / 2.25))),
                "is_island": reg.is_island,
                "data_mode": DataMode.DEMO_SYNTHETIC.value,
            }
        )

        # Non-residential exclusion zone (port/factory/rail/military/airport) on one corner
        nr_lon = reg.center_lon + reg.half_width_deg * 0.62
        nr_lat = reg.center_lat + reg.half_height_deg * 0.62
        nr_type = {
            "urban_core": "철도·역사시설",
            "suburban": "공장·지식산업단지",
            "rural_remote": "군부대·저수지보호구역",
            "island": "항만·선착장",
        }[reg.region_type]
        non_res_rows.append(
            {
                "zone_id": f"NR_{reg.admdong_code}",
                "admdong_code": reg.admdong_code,
                "zone_type": nr_type,
                "weight_factor": 0.0,
                "data_mode": DataMode.DEMO_SYNTHETIC.value,
                "geometry": _rect_polygon(
                    nr_lon, nr_lat, reg.half_width_deg * 0.30, reg.half_height_deg * 0.28
                ),
            }
        )

        # Residential buildings: apartments (concentrated households) + multi/single-family houses
        for i in range(reg.n_apartments):
            b_lon = reg.center_lon + rng.uniform(-0.75, 0.45) * reg.half_width_deg
            b_lat = reg.center_lat + rng.uniform(-0.75, 0.45) * reg.half_height_deg
            building_rows.append(
                {
                    "building_id": f"APT_{reg.admdong_code}_{i+1:03d}",
                    "admdong_code": reg.admdong_code,
                    "building_type": "아파트",
                    "households": int(rng.integers(120, 480)),
                    "data_mode": DataMode.DEMO_SYNTHETIC.value,
                    "geometry": Point(b_lon, b_lat),
                }
            )

        n_houses = 35 if reg.region_type in {"urban_core", "suburban"} else 24
        for i in range(n_houses):
            # Cluster houses slightly toward town center in rural areas (면사무소 마을)
            spread = 0.72 if reg.region_type in {"urban_core", "suburban"} else 0.42
            b_lon = reg.center_lon + rng.normal(0.0, spread * 0.45) * reg.half_width_deg
            b_lat = reg.center_lat + rng.normal(0.0, spread * 0.45) * reg.half_height_deg
            b_lon = float(np.clip(b_lon, reg.center_lon - reg.half_width_deg * 0.85, reg.center_lon + reg.half_width_deg * 0.85))
            b_lat = float(np.clip(b_lat, reg.center_lat - reg.half_height_deg * 0.85, reg.center_lat + reg.half_height_deg * 0.85))
            building_rows.append(
                {
                    "building_id": f"HSE_{reg.admdong_code}_{i+1:03d}",
                    "admdong_code": reg.admdong_code,
                    "building_type": "다세대·단독주택",
                    "households": int(rng.integers(6, 28)) if reg.region_type != "rural_remote" else int(rng.integers(2, 10)),
                    "data_mode": DataMode.DEMO_SYNTHETIC.value,
                    "geometry": Point(b_lon, b_lat),
                }
            )

        # Convenience stores inside urban/suburban/island regions
        for i in range(reg.n_major_stores):
            brand = str(rng.choice(brands, p=brand_probs))
            # Concentrate most stores in commercial strip, leaving pockets > 300m for optimization demo
            if i < int(reg.n_major_stores * 0.78):
                s_lon = reg.center_lon + rng.uniform(-0.78, 0.35) * reg.half_width_deg
                s_lat = reg.center_lat + rng.uniform(-0.78, 0.45) * reg.half_height_deg
            else:
                s_lon = reg.center_lon + rng.uniform(-0.85, 0.65) * reg.half_width_deg
                s_lat = reg.center_lat + rng.uniform(-0.85, 0.65) * reg.half_height_deg

            name_variants = {
                "CU": [f"CU {reg.admdong_name}{i+1}호점", f"씨유 {reg.admdong_name}중앙{i+1}점"],
                "GS25": [f"GS25 {reg.admdong_name}{i+1}점", f"지에스25 {reg.admdong_name}역{i+1}점"],
                "세븐일레븐": [f"세븐일레븐 {reg.admdong_name}{i+1}점", f"7-ELEVEN {reg.admdong_name}{i+1}점"],
                "이마트24": [f"이마트24 {reg.admdong_name}{i+1}점", f"emart24 {reg.admdong_name}{i+1}점"],
            }
            sname = name_variants[brand][i % 2]
            store_rows.append(
                {
                    "store_id": f"DEMO_CVS_{store_counter:05d}",
                    "store_name": sname,
                    "branch_name": "",
                    "industry_name": "편의점",
                    "admdong_code": reg.admdong_code,
                    "admdong_name": reg.admdong_name,
                    "road_address": f"{reg.sido} {reg.sigungu} {reg.admdong_name} 데모로 {10 + i}",
                    "lon": round(float(s_lon), 6),
                    "lat": round(float(s_lat), 6),
                    "data_mode": DataMode.DEMO_SYNTHETIC.value,
                }
            )
            store_counter += 1

        # External nearest store in neighboring eup/town for rural remote regions
        if reg.nearest_external_store_offset_km is not None:
            km = reg.nearest_external_store_offset_km
            deg_lat = km / 111.0
            s_lon = reg.center_lon + (0.008 / math.cos(math.radians(reg.center_lat)))
            s_lat = reg.center_lat - deg_lat
            store_rows.append(
                {
                    "store_id": f"DEMO_EXT_{store_counter:05d}",
                    "store_name": f"CU {reg.sigungu}읍내점",
                    "branch_name": "",
                    "industry_name": "편의점",
                    "admdong_code": reg.admdong_code[:-2] + "99",
                    "admdong_name": f"{reg.sigungu} 인접읍",
                    "road_address": f"{reg.sido} {reg.sigungu} 인접읍 중앙로 1",
                    "lon": round(float(s_lon), 6),
                    "lat": round(float(s_lat), 6),
                    "data_mode": DataMode.DEMO_SYNTHETIC.value,
                }
            )
            store_counter += 1

    # Add realistic dirty data & edge cases to prove Phase 1 validation works properly:
    # (a) Highway rest area store near 보성 복내면 (must be flagged & excluded from remoteness ranking!)
    store_rows.append(
        {
            "store_id": "DEMO_HWY_001",
            "store_name": "GS25 보성녹차휴게소(상)점",
            "branch_name": "",
            "industry_name": "편의점",
            "admdong_code": "4678038000",
            "admdong_name": "복내면",
            "road_address": "전라남도 보성군 복내면 남해고속도로 휴게소",
            "lon": 127.1410,
            "lat": 34.8900,
            "data_mode": DataMode.DEMO_SYNTHETIC.value,
        }
    )
    # (b) Non-4-brand independent store & false-positive trap names
    for idx_fp, (fp_name, fp_ind, fp_lon, fp_lat) in enumerate(
        [
            ("이양 개인편의점", "편의점", 127.0155, 34.8855),
            ("복내 농협 하나로마트", "슈퍼마켓", 127.1432, 34.8922),
            ("GS칼텍스 역삼주유소", "주유소", 127.0370, 37.5010),
            ("이마트 노브랜드 역삼점", "슈퍼마켓", 127.0360, 37.5000),
            ("CU헤어살롱 서교점", "미용실", 126.9240, 37.5560),
            ("CUCINA 이탈리안", "양식", 126.9230, 37.5550),
        ],
        start=1,
    ):
        store_rows.append(
            {
                "store_id": f"DEMO_FP_{idx_fp:03d}",
                "store_name": fp_name,
                "branch_name": "",
                "industry_name": fp_ind,
                "admdong_code": "1168064000",
                "admdong_name": "역삼1동",
                "road_address": "데모 검증용 비대상 점포",
                "lon": fp_lon,
                "lat": fp_lat,
                "data_mode": DataMode.DEMO_SYNTHETIC.value,
            }
        )

    # (c) Missing coordinates (2 CU stores)
    store_rows.append(
        {
            "store_id": "DEMO_MISS_001",
            "store_name": "CU 역삼누락테스트점",
            "branch_name": "",
            "industry_name": "편의점",
            "admdong_code": "1168064000",
            "admdong_name": "역삼1동",
            "road_address": "서울특별시 강남구 역삼1동",
            "lon": None,
            "lat": None,
            "data_mode": DataMode.DEMO_SYNTHETIC.value,
        }
    )
    store_rows.append(
        {
            "store_id": "DEMO_MISS_002",
            "store_name": "CU 서교누락테스트점",
            "branch_name": "",
            "industry_name": "편의점",
            "admdong_code": "1144066000",
            "admdong_name": "서교동",
            "road_address": "서울특별시 마포구 서교동",
            "lon": None,
            "lat": None,
            "data_mode": DataMode.DEMO_SYNTHETIC.value,
        }
    )
    # (d) Swapped lat/lon store (should be auto-repaired)
    store_rows.append(
        {
            "store_id": "DEMO_SWAP_001",
            "store_name": "GS25 역삼좌표교정점",
            "branch_name": "",
            "industry_name": "편의점",
            "admdong_code": "1168064000",
            "admdong_name": "역삼1동",
            "road_address": "서울특별시 강남구 역삼1동",
            "lon": 37.5012,  # intentionally swapped
            "lat": 127.0358,
            "data_mode": DataMode.DEMO_SYNTHETIC.value,
        }
    )
    # (e) Out-of-Korea invalid coordinate (should be dropped)
    store_rows.append(
        {
            "store_id": "DEMO_BADCOORD_001",
            "store_name": "세븐일레븐 해외오류점",
            "branch_name": "",
            "industry_name": "편의점",
            "admdong_code": "1168064000",
            "admdong_name": "역삼1동",
            "road_address": "오류 좌표",
            "lon": 0.0,
            "lat": 0.0,
            "data_mode": DataMode.DEMO_SYNTHETIC.value,
        }
    )
    # (f) Exact duplicate of first store (should be deduplicated)
    dup_copy = dict(store_rows[0])
    dup_copy["store_id"] = "DEMO_DUP_001"
    dup_copy["lon"] = round(float(dup_copy["lon"]) + 0.00003, 6)
    store_rows.append(dup_copy)

    # Persist all demo datasets
    stores_path = out / "demo_stores_raw.csv"
    pop_path = out / "demo_population.csv"
    boundaries_path = out / "demo_admin_boundaries.geojson"
    buildings_path = out / "demo_residential_buildings.geojson"
    non_res_path = out / "demo_non_residential_zones.geojson"
    manifest_path = out / "demo_manifest.json"

    pd.DataFrame(store_rows).to_csv(stores_path, index=False, encoding="utf-8-sig")
    pd.DataFrame(pop_rows).to_csv(pop_path, index=False, encoding="utf-8-sig")
    gpd.GeoDataFrame(boundary_rows, crs=CRS_WGS84).to_file(boundaries_path, driver="GeoJSON")
    gpd.GeoDataFrame(building_rows, crs=CRS_WGS84).to_file(buildings_path, driver="GeoJSON")
    gpd.GeoDataFrame(non_res_rows, crs=CRS_WGS84).to_file(non_res_path, driver="GeoJSON")

    manifest = {
        "data_mode": DataMode.DEMO_SYNTHETIC.value,
        "warning": "이 데이터는 API 키 없이 로컬 재현 및 테스트를 위해 생성된 합성 데모 데이터입니다. 실제 전국 분석 결과가 아닙니다.",
        "source": DEMO_SOURCE_LABEL,
        "reference_date": DEMO_REFERENCE_DATE,
        "seed": seed,
        "region_count": len(DEMO_REGIONS),
        "raw_store_count": len(store_rows),
        "building_count": len(building_rows),
        "non_residential_zone_count": len(non_res_rows),
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "stores": stores_path,
        "population": pop_path,
        "boundaries": boundaries_path,
        "buildings": buildings_path,
        "non_residential": non_res_path,
        "manifest": manifest_path,
    }
