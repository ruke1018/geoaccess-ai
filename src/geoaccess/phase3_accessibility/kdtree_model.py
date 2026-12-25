"""KDTree-based nearest convenience store distance calculator in EPSG:5179 meters."""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from geoaccess.config import CRS_KOREA_METERS
from geoaccess.phase2_geospatial.projection import ensure_projected_meters, lonlat_to_5179


def _ensure_store_xy(stores_df: pd.DataFrame) -> pd.DataFrame:
    df = stores_df.copy()
    if "x_5179" not in df.columns or "y_5179" not in df.columns or df["x_5179"].isna().any():
        xs, ys = [], []
        for lon, lat in zip(df["lon"], df["lat"]):
            x, y = lonlat_to_5179(float(lon), float(lat))
            xs.append(x)
            ys.append(y)
        df["x_5179"] = xs
        df["y_5179"] = ys
    return df


def compute_nearest_store_distances(
    grid_gdf: gpd.GeoDataFrame,
    stores_df: pd.DataFrame,
    exclude_highway_rest_areas: bool = True,
) -> gpd.GeoDataFrame:
    """Compute straight-line Euclidean distance (meters) from each grid centroid to nearest store.

    Uses `scipy.spatial.cKDTree` over EPSG:5179 meter coordinates.
    """
    grid = ensure_projected_meters(grid_gdf, CRS_KOREA_METERS).copy()
    active_stores = _ensure_store_xy(stores_df)
    if exclude_highway_rest_areas and "is_highway_rest_area" in active_stores.columns:
        active_stores = active_stores[~active_stores["is_highway_rest_area"].astype(bool)].copy()

    active_stores = active_stores.reset_index(drop=True)
    if len(active_stores) == 0:
        raise ValueError("No eligible convenience stores available for KDTree distance computation.")
    if len(grid) == 0:
        grid["nearest_distance_m"] = pd.Series(dtype=float)
        grid["nearest_store_id"] = pd.Series(dtype=str)
        grid["nearest_store_name"] = pd.Series(dtype=str)
        grid["nearest_store_brand"] = pd.Series(dtype=str)
        grid["nearest_store_lon"] = pd.Series(dtype=float)
        grid["nearest_store_lat"] = pd.Series(dtype=float)
        return grid

    store_coords = np.column_stack(
        [active_stores["x_5179"].to_numpy(dtype=float), active_stores["y_5179"].to_numpy(dtype=float)]
    )
    grid_coords = np.column_stack(
        [grid["centroid_x"].to_numpy(dtype=float), grid["centroid_y"].to_numpy(dtype=float)]
    )

    tree = cKDTree(store_coords)
    distances, indices = tree.query(grid_coords, k=1)

    name_col = "full_name" if "full_name" in active_stores.columns else "store_name"
    grid["nearest_distance_m"] = np.round(distances.astype(float), 2)
    grid["nearest_store_id"] = active_stores["store_id"].iloc[indices].to_numpy()
    grid["nearest_store_name"] = active_stores[name_col].iloc[indices].to_numpy()
    grid["nearest_store_brand"] = active_stores["brand"].iloc[indices].to_numpy()
    grid["nearest_store_lon"] = active_stores["lon"].iloc[indices].to_numpy(dtype=float)
    grid["nearest_store_lat"] = active_stores["lat"].iloc[indices].to_numpy(dtype=float)

    return grid
