"""Phase 4: Candidate convenience store generation and accessibility improvement simulation.

IMPORTANT:
Only spatial accessibility impacts (newly covered population within radius,
population-weighted distance reduction, affected grid cells) are calculated.
Commercial revenue, rent, or profitability are NOT fabricated without sales data.
"""

from __future__ import annotations

import math
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd

from geoaccess.config import DEFAULT_OPTIMIZATION_RADIUS_M
from geoaccess.phase2_geospatial.projection import lonlat_to_5179, xy5179_to_lonlat

NO_REVENUE_DISCLAIMER = (
    "본 분석은 직선거리 기반 공간 접근성 개선 효과(반경 내 신규 편입 인구 및 거리 단축)만 산출합니다. "
    "실제 예상 매출·임대료·수익성은 별도의 상권·매출 데이터 없이 추정하거나 사실로 제시하지 않습니다."
)


def evaluate_candidate_site(
    grid_gdf: gpd.GeoDataFrame,
    candidate_lon: float,
    candidate_lat: float,
    radius_m: float = DEFAULT_OPTIMIZATION_RADIUS_M,
    admdong_code: str | None = None,
    stores_df: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Simulate opening a new convenience store at (candidate_lon, candidate_lat)."""
    if radius_m <= 0:
        raise ValueError(f"radius_m must be positive, got {radius_m}")

    scope = grid_gdf
    if admdong_code:
        scope = grid_gdf[grid_gdf["admdong_code"].astype(str) == str(admdong_code)]

    if len(scope) == 0:
        return {
            "candidate_lon": round(candidate_lon, 6),
            "candidate_lat": round(candidate_lat, 6),
            "radius_m": float(radius_m),
            "scope_admdong_code": admdong_code,
            "newly_covered_population": 0.0,
            "total_within_radius_population": 0.0,
            "distance_improved_population": 0.0,
            "newly_covered_grid_count": 0,
            "before_mean_distance_m": 0.0,
            "after_mean_distance_m": 0.0,
            "mean_distance_reduction_m": 0.0,
            "person_km_saved": 0.0,
            "nearest_existing_store_m": None,
            "disclaimer": NO_REVENUE_DISCLAIMER,
        }

    cx, cy = lonlat_to_5179(candidate_lon, candidate_lat)
    gx = scope["centroid_x"].to_numpy(dtype=float)
    gy = scope["centroid_y"].to_numpy(dtype=float)
    pop = scope["population"].to_numpy(dtype=float)
    cur_dist = scope["nearest_distance_m"].to_numpy(dtype=float)

    cand_dist = np.hypot(gx - cx, gy - cy)
    new_dist = np.minimum(cur_dist, cand_dist)

    within_radius = cand_dist <= float(radius_m)
    previously_outside = cur_dist > float(radius_m)
    newly_covered_mask = within_radius & previously_outside
    improved_mask = cand_dist < cur_dist

    newly_covered_pop = float(pop[newly_covered_mask].sum())
    total_within_pop = float(pop[within_radius].sum())
    improved_pop = float(pop[improved_mask].sum())

    total_pop = float(pop.sum())
    if total_pop > 0:
        before_mean = float(np.sum(pop * cur_dist) / total_pop)
        after_mean = float(np.sum(pop * new_dist) / total_pop)
    else:
        before_mean = after_mean = 0.0

    person_km_saved = float(np.sum(pop * (cur_dist - new_dist)) / 1000.0)

    nearest_existing_m = None
    if stores_df is not None and len(stores_df) > 0:
        active = stores_df
        if "is_highway_rest_area" in active.columns:
            active = active[~active["is_highway_rest_area"].astype(bool)]
        if len(active) > 0 and "x_5179" in active.columns and "y_5179" in active.columns:
            dists_s = np.hypot(
                active["x_5179"].to_numpy(dtype=float) - cx,
                active["y_5179"].to_numpy(dtype=float) - cy,
            )
            nearest_existing_m = round(float(dists_s.min()), 2)

    # Identify which dong the candidate is closest to
    nearest_cell_idx = int(np.argmin(cand_dist))
    nearest_row = scope.iloc[nearest_cell_idx]

    return {
        "candidate_lon": round(float(candidate_lon), 6),
        "candidate_lat": round(float(candidate_lat), 6),
        "radius_m": float(radius_m),
        "scope_admdong_code": admdong_code or "ALL",
        "nearest_admdong_code": str(nearest_row["admdong_code"]),
        "nearest_admdong_name": str(nearest_row.get("region_full_name", nearest_row["admdong_code"])),
        "newly_covered_population": round(newly_covered_pop, 1),
        "total_within_radius_population": round(total_within_pop, 1),
        "distance_improved_population": round(improved_pop, 1),
        "newly_covered_grid_count": int(newly_covered_mask.sum()),
        "newly_covered_grid_ids": scope["grid_id"].iloc[np.where(newly_covered_mask)[0]].astype(str).tolist(),
        "before_mean_distance_m": round(before_mean, 2),
        "after_mean_distance_m": round(after_mean, 2),
        "mean_distance_reduction_m": round(before_mean - after_mean, 2),
        "person_km_saved": round(person_km_saved, 2),
        "nearest_existing_store_m": nearest_existing_m,
        "disclaimer": NO_REVENUE_DISCLAIMER,
    }


def generate_and_rank_candidates(
    grid_gdf: gpd.GeoDataFrame,
    radius_m: float = DEFAULT_OPTIMIZATION_RADIUS_M,
    top_k: int = 10,
    admdong_code: str | None = None,
    min_spacing_m: float = 300.0,
    stores_df: pd.DataFrame | None = None,
) -> list[dict[str, Any]]:
    """Generate underserved candidate sites and rank by newly covered population within radius."""
    scope = grid_gdf
    if admdong_code:
        scope = grid_gdf[grid_gdf["admdong_code"].astype(str) == str(admdong_code)]

    # Candidate pool: populated grids currently outside `radius_m`
    pool = scope[(scope["population"] > 0) & (scope["nearest_distance_m"] > float(radius_m))].copy()
    if len(pool) == 0:
        return []

    gx = scope["centroid_x"].to_numpy(dtype=float)
    gy = scope["centroid_y"].to_numpy(dtype=float)
    pop = scope["population"].to_numpy(dtype=float)
    cur_dist = scope["nearest_distance_m"].to_numpy(dtype=float)
    previously_outside = cur_dist > float(radius_m)

    # Pre-score every underserved populated cell centroid vectorized
    scored = []
    for _, row in pool.iterrows():
        cx, cy = float(row["centroid_x"]), float(row["centroid_y"])
        cand_dist = np.hypot(gx - cx, gy - cy)
        newly_covered_mask = (cand_dist <= float(radius_m)) & previously_outside
        newly_pop = float(pop[newly_covered_mask].sum())
        person_km_saved = float(np.sum(pop * np.maximum(0.0, cur_dist - cand_dist)) / 1000.0)
        scored.append(
            {
                "grid_id": str(row["grid_id"]),
                "admdong_code": str(row["admdong_code"]),
                "region_full_name": str(row.get("region_full_name", row["admdong_code"])),
                "cx": cx,
                "cy": cy,
                "newly_covered_population": newly_pop,
                "person_km_saved": person_km_saved,
                "current_distance_m": float(row["nearest_distance_m"]),
            }
        )

    scored.sort(
        key=lambda item: (item["newly_covered_population"], item["person_km_saved"]),
        reverse=True,
    )

    # Greedily select spatially separated top_k candidates
    selected: list[dict[str, Any]] = []
    selected_xy: list[tuple[float, float]] = []

    for item in scored:
        if len(selected) >= top_k:
            break
        too_close = any(
            math.hypot(item["cx"] - sx, item["cy"] - sy) < min_spacing_m
            for sx, sy in selected_xy
        )
        if too_close:
            continue
        lon, lat = xy5179_to_lonlat(item["cx"], item["cy"])
        eval_res = evaluate_candidate_site(
            grid_gdf=grid_gdf,
            candidate_lon=lon,
            candidate_lat=lat,
            radius_m=radius_m,
            admdong_code=admdong_code,
            stores_df=stores_df,
        )
        eval_res["rank"] = len(selected) + 1
        eval_res["candidate_id"] = f"CAND_{len(selected) + 1:02d}"
        eval_res["grid_id"] = item["grid_id"]
        eval_res["current_distance_m"] = round(item["current_distance_m"], 2)
        selected.append(eval_res)
        selected_xy.append((item["cx"], item["cy"]))

    return selected
