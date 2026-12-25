"""Phase 3 automated tests: KDTree distances, thresholds, weighted means, independent verifier."""

from __future__ import annotations

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from geoaccess.config import CRS_KOREA_METERS
from geoaccess.phase2_geospatial.projection import xy5179_to_lonlat
from geoaccess.phase3_accessibility.kdtree_model import compute_nearest_store_distances
from geoaccess.phase3_accessibility.metrics import (
    compute_dong_accessibility_stats,
    compute_threshold_summary,
    rank_farthest_regions,
)
from geoaccess.phase3_accessibility.verification import verify_kdtree_independently


def test_kdtree_exact_distances_and_highway_exclusion() -> None:
    # 3 grid centroids at x = 950000, 950150, 950400 along y = 1950000
    grid = gpd.GeoDataFrame(
        [
            {"grid_id": "G1", "admdong_code": "D1", "admdong_name": "동1", "region_full_name": "테스트 동1", "is_island": False, "centroid_x": 950000.0, "centroid_y": 1950000.0, "population": 1000.0},
            {"grid_id": "G2", "admdong_code": "D1", "admdong_name": "동1", "region_full_name": "테스트 동1", "is_island": False, "centroid_x": 950150.0, "centroid_y": 1950000.0, "population": 2000.0},
            {"grid_id": "G3", "admdong_code": "D2", "admdong_name": "섬동", "region_full_name": "제주 섬동", "is_island": True, "centroid_x": 950400.0, "centroid_y": 1950000.0, "population": 3000.0},
        ],
        geometry=[
            box(949875, 1949875, 950125, 1950125),
            box(950025, 1949875, 950275, 1950125),
            box(950275, 1949875, 950525, 1950125),
        ],
        crs=CRS_KOREA_METERS,
    )
    lon1, lat1 = xy5179_to_lonlat(950000.0, 1950000.0)
    lon_hwy, lat_hwy = xy5179_to_lonlat(950400.0, 1950000.0)

    stores = pd.DataFrame(
        [
            {"store_id": "S_REAL", "full_name": "CU 중앙점", "brand": "CU", "lon": lon1, "lat": lat1, "x_5179": 950000.0, "y_5179": 1950000.0, "is_highway_rest_area": False},
            {"store_id": "S_HWY", "full_name": "GS25 고속도로휴게소점", "brand": "GS25", "lon": lon_hwy, "lat": lat_hwy, "x_5179": 950400.0, "y_5179": 1950000.0, "is_highway_rest_area": True},
        ]
    )

    scored = compute_nearest_store_distances(grid, stores, exclude_highway_rest_areas=True)
    assert scored["nearest_distance_m"].tolist() == [0.0, 150.0, 400.0]
    assert all(scored["nearest_store_id"] == "S_REAL")

    # Thresholds: total=6000; >100m = 5000; >200m = 3000; >300m = 3000
    summary = compute_threshold_summary(scored, (100, 200, 300))
    by_t = {item["threshold_m"]: item for item in summary["thresholds"]}
    assert by_t[100]["outside_population"] == 5000.0
    assert by_t[200]["outside_population"] == 3000.0
    assert by_t[300]["outside_population"] == 3000.0

    # Population-weighted mean for D1: (1000*0 + 2000*150) / 3000 = 100.0m
    dong_stats = compute_dong_accessibility_stats(scored, threshold_m=300)
    d1 = dong_stats[dong_stats["admdong_code"] == "D1"].iloc[0]
    assert pytest.approx(d1["mean_distance_m"], abs=1e-4) == 100.0

    # Mainland ranking excludes island D2
    ranked = rank_farthest_regions(dong_stats, min_population=1500, exclude_islands=True)
    assert ranked["admdong_code"].tolist() == ["D1"]

    # Independent verification must pass
    ver = verify_kdtree_independently(scored, stores, sample_size=3, exclude_highway_rest_areas=True)
    assert ver["passed"] is True
    assert ver["max_euclidean_abs_diff_m"] == 0.0
