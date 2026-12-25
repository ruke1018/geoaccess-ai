"""Phase 2 automated tests: CRS projection, 250m grid, non-res exclusion, pop conservation."""

from __future__ import annotations

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point, Polygon

from geoaccess.config import CRS_KOREA_METERS, CRS_WGS84
from geoaccess.phase2_geospatial.grid import generate_square_grid
from geoaccess.phase2_geospatial.population_allocator import (
    allocate_population_to_grid,
    verify_population_conservation,
)
from geoaccess.phase2_geospatial.projection import (
    CRSValidationError,
    ensure_projected_meters,
    lonlat_to_5179,
    xy5179_to_lonlat,
)


def test_crs_validation_rejects_missing_crs_and_roundtrips_5179() -> None:
    gdf_no_crs = gpd.GeoDataFrame({"id": [1]}, geometry=[Point(127.0, 37.5)])
    with pytest.raises(CRSValidationError):
        ensure_projected_meters(gdf_no_crs)

    x, y = lonlat_to_5179(127.0365, 37.5005)
    lon, lat = xy5179_to_lonlat(x, y)
    assert abs(lon - 127.0365) < 1e-6
    assert abs(lat - 37.5005) < 1e-6


def test_250m_grid_and_exact_population_conservation() -> None:
    # Build a 1km x 1km test dong in EPSG:5179 then convert to WGS84
    poly_5179 = Polygon([(950000, 1950000), (951000, 1950000), (951000, 1951000), (950000, 1951000)])
    boundaries = gpd.GeoDataFrame(
        [{"admdong_code": "9999900000", "admdong_name": "테스트동", "region_full_name": "테스트시 테스트동"}],
        geometry=[poly_5179],
        crs=CRS_KOREA_METERS,
    ).to_crs(CRS_WGS84)

    grid = generate_square_grid(boundaries, grid_size_m=250.0)
    # Exact 1000m x 1000m aligned to 250m -> 4x4 = 16 cells
    assert len(grid) == 16
    assert all(abs(a - 62500.0) < 2.0 for a in grid["cell_area_m2"])

    # Non-residential zone covering top-right quadrant (500m x 500m)
    nr_poly = Polygon([(950500, 1950500), (951000, 1950500), (951000, 1951000), (950500, 1951000)])
    non_res = gpd.GeoDataFrame([{"zone_id": "NR1"}], geometry=[nr_poly], crs=CRS_KOREA_METERS)

    # Buildings: 300 households in bottom-left cell, 100 households in adjacent cell,
    # and 500 households wrongly inside excluded non-res quadrant (should get weight 0)
    buildings = gpd.GeoDataFrame(
        [
            {"admdong_code": "9999900000", "building_type": "아파트", "households": 300},
            {"admdong_code": "9999900000", "building_type": "주택", "households": 100},
            {"admdong_code": "9999900000", "building_type": "공장기숙사제외", "households": 500},
        ],
        geometry=[
            Point(950125, 1950125),
            Point(950375, 1950125),
            Point(950750, 1950750),
        ],
        crs=CRS_KOREA_METERS,
    )
    pop_df = pd.DataFrame([{"admdong_code": "9999900000", "admdong_name": "테스트동", "population": 4000}])

    allocated = allocate_population_to_grid(
        grid_gdf=grid,
        population_df=pop_df,
        buildings_gdf=buildings,
        non_residential_gdf=non_res,
        non_residential_weight=0.0,
    )
    check = verify_population_conservation(allocated, pop_df, tolerance=1e-6)
    assert check["passed"] is True
    assert check["max_abs_error"] < 1e-6

    # Verify proportional split: 300/(300+100)=75% -> 3000, 100/400=25% -> 1000, non-res cell -> 0
    pops_sorted = sorted(allocated["population"].tolist(), reverse=True)
    assert pytest.approx(pops_sorted[0], abs=1e-4) == 3000.0
    assert pytest.approx(pops_sorted[1], abs=1e-4) == 1000.0
    assert pytest.approx(pops_sorted[2], abs=1e-4) == 0.0
