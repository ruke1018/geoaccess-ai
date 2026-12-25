"""Phase 4 automated tests: candidate site simulation and ranking."""

from __future__ import annotations

import geopandas as gpd
from shapely.geometry import box

from geoaccess.config import CRS_KOREA_METERS
from geoaccess.phase2_geospatial.projection import xy5179_to_lonlat
from geoaccess.phase4_optimization.optimizer import (
    NO_REVENUE_DISCLAIMER,
    evaluate_candidate_site,
    generate_and_rank_candidates,
)


def _sample_scored_grid() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        [
            # Already covered (< 300m)
            {"grid_id": "G1", "admdong_code": "D1", "region_full_name": "테스트 동1", "centroid_x": 950000.0, "centroid_y": 1950000.0, "population": 500.0, "nearest_distance_m": 120.0},
            # Underserved cluster A (> 300m, pop=1200 + 800 = 2000 within 250m of each other)
            {"grid_id": "G2", "admdong_code": "D1", "region_full_name": "테스트 동1", "centroid_x": 951000.0, "centroid_y": 1950000.0, "population": 1200.0, "nearest_distance_m": 1000.0},
            {"grid_id": "G3", "admdong_code": "D1", "region_full_name": "테스트 동1", "centroid_x": 951250.0, "centroid_y": 1950000.0, "population": 800.0, "nearest_distance_m": 1250.0},
            # Smaller underserved cluster B (> 300m, pop=400)
            {"grid_id": "G4", "admdong_code": "D1", "region_full_name": "테스트 동1", "centroid_x": 953000.0, "centroid_y": 1950000.0, "population": 400.0, "nearest_distance_m": 3000.0},
        ],
        geometry=[
            box(949875, 1949875, 950125, 1950125),
            box(950875, 1949875, 951125, 1950125),
            box(951125, 1949875, 951375, 1950125),
            box(952875, 1949875, 953125, 1950125),
        ],
        crs=CRS_KOREA_METERS,
    )


def test_evaluate_candidate_site_computes_exact_newly_covered_population() -> None:
    grid = _sample_scored_grid()
    cand_lon, cand_lat = xy5179_to_lonlat(951000.0, 1950000.0)
    res = evaluate_candidate_site(grid, cand_lon, cand_lat, radius_m=300.0)

    # Covers G2 (0m, 1200) and G3 (250m, 800), both previously > 300m -> 2000 newly covered
    assert res["newly_covered_population"] == 2000.0
    assert res["newly_covered_grid_count"] == 2
    assert res["after_mean_distance_m"] < res["before_mean_distance_m"]
    assert res["mean_distance_reduction_m"] > 0
    assert res["disclaimer"] == NO_REVENUE_DISCLAIMER
    # Must NOT fabricate revenue/profit fields
    assert "estimated_revenue" not in res
    assert "profit" not in res


def test_generate_and_rank_candidates_picks_highest_impact_cluster_first() -> None:
    grid = _sample_scored_grid()
    ranked = generate_and_rank_candidates(grid, radius_m=300.0, top_k=3, min_spacing_m=350.0)
    assert len(ranked) == 2  # G2/G3 spaced within 350m, plus G4
    assert ranked[0]["newly_covered_population"] == 2000.0
    assert ranked[1]["newly_covered_population"] == 400.0
