"""Accessibility summary metrics: threshold exceedance & dong-level weighted distances."""

from __future__ import annotations

from typing import Any, Sequence

import geopandas as gpd
import numpy as np
import pandas as pd

from geoaccess.config import DEFAULT_THRESHOLDS_M, MIN_RURAL_POPULATION_FOR_RANKING


def compute_threshold_summary(
    grid_gdf: gpd.GeoDataFrame,
    thresholds_m: Sequence[int] = DEFAULT_THRESHOLDS_M,
) -> dict[str, Any]:
    """Aggregate total population and population outside each straight-line distance threshold."""
    pop = grid_gdf["population"].to_numpy(dtype=float)
    dist = grid_gdf["nearest_distance_m"].to_numpy(dtype=float)
    total_pop = float(pop.sum())

    if total_pop <= 0:
        return {
            "total_population": 0.0,
            "population_weighted_mean_m": 0.0,
            "thresholds": [],
        }

    weighted_mean_m = float(np.sum(pop * dist) / total_pop)
    threshold_rows = []
    for t in thresholds_m:
        outside_mask = dist > float(t)
        outside_pop = float(pop[outside_mask].sum())
        inside_pop = total_pop - outside_pop
        threshold_rows.append(
            {
                "threshold_m": int(t),
                "outside_population": round(outside_pop, 1),
                "outside_pct": round((outside_pop / total_pop) * 100.0, 2),
                "inside_population": round(inside_pop, 1),
                "inside_pct": round((inside_pop / total_pop) * 100.0, 2),
            }
        )

    return {
        "total_population": round(total_pop, 1),
        "population_weighted_mean_m": round(weighted_mean_m, 2),
        "population_weighted_mean_km": round(weighted_mean_m / 1000.0, 3),
        "thresholds": threshold_rows,
    }


def compute_dong_accessibility_stats(
    grid_gdf: gpd.GeoDataFrame,
    threshold_m: int = 300,
) -> pd.DataFrame:
    """Compute population-weighted mean distance and vulnerable population per administrative dong."""
    rows = []
    for dong_code, grp in grid_gdf.groupby("admdong_code", sort=False):
        pop = grp["population"].to_numpy(dtype=float)
        dist = grp["nearest_distance_m"].to_numpy(dtype=float)
        total_pop = float(pop.sum())
        if total_pop > 0:
            w_mean = float(np.sum(pop * dist) / total_pop)
            outside_100 = float(pop[dist > 100.0].sum())
            outside_200 = float(pop[dist > 200.0].sum())
            outside_300 = float(pop[dist > 300.0].sum())
            outside_custom = float(pop[dist > float(threshold_m)].sum())
            populated_dists = dist[pop > 0]
            min_d = float(populated_dists.min()) if len(populated_dists) else float(dist.min())
            max_d = float(populated_dists.max()) if len(populated_dists) else float(dist.max())
        else:
            w_mean = outside_100 = outside_200 = outside_300 = outside_custom = 0.0
            min_d = max_d = 0.0

        first = grp.iloc[0]
        rows.append(
            {
                "admdong_code": str(dong_code),
                "admdong_name": str(first.get("admdong_name", dong_code)),
                "region_full_name": str(first.get("region_full_name", first.get("admdong_name", dong_code))),
                "region_type": str(first.get("region_type", "unknown")),
                "is_island": bool(first.get("is_island", False)),
                "population": round(total_pop, 1),
                "grid_count": int(len(grp)),
                "populated_grid_count": int((pop > 0).sum()),
                "mean_distance_m": round(w_mean, 2),
                "mean_distance_km": round(w_mean / 1000.0, 3),
                "min_distance_m": round(min_d, 2),
                "max_distance_m": round(max_d, 2),
                "outside_100m_pop": round(outside_100, 1),
                "outside_100m_pct": round((outside_100 / total_pop) * 100.0, 2) if total_pop else 0.0,
                "outside_200m_pop": round(outside_200, 1),
                "outside_200m_pct": round((outside_200 / total_pop) * 100.0, 2) if total_pop else 0.0,
                "outside_300m_pop": round(outside_300, 1),
                "outside_300m_pct": round((outside_300 / total_pop) * 100.0, 2) if total_pop else 0.0,
                "outside_threshold_pop": round(outside_custom, 1),
                "outside_threshold_pct": round((outside_custom / total_pop) * 100.0, 2) if total_pop else 0.0,
                "threshold_m": int(threshold_m),
            }
        )

    result = pd.DataFrame(rows)
    if len(result) > 0:
        result = result.sort_values("mean_distance_m", ascending=False).reset_index(drop=True)
    return result


def rank_farthest_regions(
    dong_stats_df: pd.DataFrame,
    min_population: int = MIN_RURAL_POPULATION_FOR_RANKING,
    exclude_islands: bool = True,
    top_n: int = 10,
) -> pd.DataFrame:
    """Rank regions farthest from 4-major convenience stores (matching video criteria)."""
    df = dong_stats_df.copy()
    df = df[df["population"] >= float(min_population)]
    if exclude_islands and "is_island" in df.columns:
        df = df[~df["is_island"].astype(bool)]
    df = df.sort_values("mean_distance_m", ascending=False).head(top_n).reset_index(drop=True)
    df.insert(0, "rank", range(1, len(df) + 1))
    return df
