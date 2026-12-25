"""Dasymetric population allocation onto 250m grids with strict conservation check.

Methodology:
1. Exclude or down-weight non-residential zones (ports, factories, military bases, rail, airports).
2. Assign residential buildings & household counts to intersecting 250m grid cells.
3. Distribute each administrative dong's resident population strictly in proportion to
   grid residential household weight (falling back to usable land area only if a dong
   has zero residential building records).
4. Assert population conservation: sum(allocated_grid_pop) == original_dong_pop within 1e-6.
"""

from __future__ import annotations

from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.ops import unary_union

from geoaccess.config import CRS_KOREA_METERS
from geoaccess.phase2_geospatial.projection import ensure_projected_meters


def allocate_population_to_grid(
    grid_gdf: gpd.GeoDataFrame,
    population_df: pd.DataFrame,
    buildings_gdf: gpd.GeoDataFrame | None = None,
    non_residential_gdf: gpd.GeoDataFrame | None = None,
    non_residential_weight: float = 0.0,
) -> gpd.GeoDataFrame:
    """Allocate administrative dong population onto 250m grid cells."""
    if not (0.0 <= non_residential_weight <= 1.0):
        raise ValueError("non_residential_weight must be in [0.0, 1.0].")

    grid = ensure_projected_meters(grid_gdf, CRS_KOREA_METERS).copy()
    grid["non_res_ratio"] = 0.0
    grid["usable_land_weight"] = 1.0
    grid["households"] = 0.0
    grid["building_count"] = 0
    grid["apartment_households"] = 0.0

    # 1. Compute non-residential overlap ratio per cell
    if non_residential_gdf is not None and len(non_residential_gdf) > 0:
        nr_proj = ensure_projected_meters(non_residential_gdf, CRS_KOREA_METERS)
        nr_union = unary_union(nr_proj.geometry)
        clipped_geoms = (
            grid["clipped_geometry"] if "clipped_geometry" in grid.columns else grid.geometry
        )
        non_res_ratios = []
        for g, area_m2 in zip(clipped_geoms, grid["cell_area_m2"]):
            if area_m2 <= 0 or not g.intersects(nr_union):
                non_res_ratios.append(0.0)
            else:
                ov = float(g.intersection(nr_union).area)
                non_res_ratios.append(min(1.0, ov / area_m2))
        grid["non_res_ratio"] = np.round(non_res_ratios, 4)
        grid["usable_land_weight"] = np.clip(
            1.0 - grid["non_res_ratio"] * (1.0 - non_residential_weight),
            0.0,
            1.0,
        )

    # 2. Spatial join residential buildings & households onto grid cells
    if buildings_gdf is not None and len(buildings_gdf) > 0:
        bld_proj = ensure_projected_meters(buildings_gdf, CRS_KOREA_METERS).copy()
        if "households" not in bld_proj.columns:
            bld_proj["households"] = 1.0
        bld_proj["households"] = pd.to_numeric(bld_proj["households"], errors="coerce").fillna(1.0).clip(lower=0.0)
        if "building_type" not in bld_proj.columns:
            bld_proj["building_type"] = "주거"

        # Use clipped_geometry when available so a building maps to its exact dong cell
        join_grid = grid[["grid_id", "admdong_code"]].copy()
        join_grid = gpd.GeoDataFrame(
            join_grid,
            geometry=grid["clipped_geometry"] if "clipped_geometry" in grid.columns else grid.geometry,
            crs=CRS_KOREA_METERS,
        )
        # Filter out buildings inside fully excluded non-residential zones if weight == 0
        joined = gpd.sjoin(bld_proj, join_grid, how="inner", predicate="within")
        # If admdong_code exists on buildings, enforce matching dong to avoid border bleed
        if "admdong_code_left" in joined.columns and "admdong_code_right" in joined.columns:
            joined = joined[joined["admdong_code_left"].astype(str) == joined["admdong_code_right"].astype(str)]

        if len(joined) > 0:
            joined["is_apt"] = joined["building_type"].astype(str).str.contains("아파트", na=False)
            joined["apt_hh"] = np.where(joined["is_apt"], joined["households"], 0.0)
            agg = joined.groupby("grid_id", as_index=False).agg(
                households=("households", "sum"),
                building_count=("households", "count"),
                apartment_households=("apt_hh", "sum"),
            )
            agg_map = agg.set_index("grid_id")
            grid["households"] = grid["grid_id"].map(agg_map["households"]).fillna(0.0)
            grid["building_count"] = grid["grid_id"].map(agg_map["building_count"]).fillna(0).astype(int)
            grid["apartment_households"] = grid["grid_id"].map(agg_map["apartment_households"]).fillna(0.0)

    # 3. Allocate population per dong with exact conservation
    pop_map = (
        population_df.assign(admdong_code=population_df["admdong_code"].astype(str))
        .set_index("admdong_code")["population"]
        .to_dict()
    )

    grid["population"] = 0.0
    grid["allocation_method"] = "none"

    for dong_code, idxs in grid.groupby("admdong_code").groups.items():
        dong_pop = float(pop_map.get(str(dong_code), 0.0))
        if dong_pop <= 0.0:
            continue

        sub = grid.loc[idxs]
        # Primary weight: residential households * usable_land_weight (excluding pure non-res cells)
        hh_weights = sub["households"].to_numpy(dtype=float) * sub["usable_land_weight"].to_numpy(dtype=float)
        if hh_weights.sum() > 0:
            # Blend tiny usable area floor only? No — keep apartments/houses exact so empty farm/forest cells stay 0!
            weights = hh_weights
            method = "household_weighted"
        else:
            # Fallback 1: usable non-excluded residential area
            area_weights = sub["cell_area_m2"].to_numpy(dtype=float) * sub["usable_land_weight"].to_numpy(dtype=float)
            if area_weights.sum() > 0:
                weights = area_weights
                method = "usable_area_fallback"
            else:
                # Fallback 2: raw cell area (only if 100% of dong marked non-residential)
                weights = sub["cell_area_m2"].to_numpy(dtype=float)
                method = "raw_area_fallback"

        allocated = dong_pop * (weights / weights.sum())
        grid.loc[idxs, "population"] = allocated
        grid.loc[idxs, "allocation_method"] = method

    if "clipped_geometry" in grid.columns:
        grid = grid.drop(columns=["clipped_geometry"])

    return grid


def verify_population_conservation(
    allocated_grid: gpd.GeoDataFrame,
    population_df: pd.DataFrame,
    tolerance: float = 1e-6,
) -> dict[str, Any]:
    """Verify sum of allocated grid populations matches original dong populations exactly."""
    grid_sums = (
        allocated_grid.groupby("admdong_code", as_index=False)["population"]
        .sum()
        .rename(columns={"population": "allocated_population"})
    )
    pop_ref = population_df[["admdong_code", "admdong_name", "population"]].copy()
    pop_ref["admdong_code"] = pop_ref["admdong_code"].astype(str)
    grid_sums["admdong_code"] = grid_sums["admdong_code"].astype(str)

    merged = pop_ref.merge(grid_sums, on="admdong_code", how="left")
    merged["allocated_population"] = merged["allocated_population"].fillna(0.0)
    merged["abs_error"] = (merged["population"] - merged["allocated_population"]).abs()

    max_abs_error = float(merged["abs_error"].max()) if len(merged) else 0.0
    total_original = float(merged["population"].sum())
    total_allocated = float(merged["allocated_population"].sum())
    passed = max_abs_error <= tolerance

    return {
        "passed": passed,
        "tolerance": tolerance,
        "max_abs_error": max_abs_error,
        "total_original_population": round(total_original, 6),
        "total_allocated_population": round(total_allocated, 6),
        "per_dong": [
            {
                "admdong_code": row["admdong_code"],
                "admdong_name": row["admdong_name"],
                "original_population": float(row["population"]),
                "allocated_population": round(float(row["allocated_population"]), 6),
                "abs_error": float(row["abs_error"]),
            }
            for _, row in merged.iterrows()
        ],
    }
