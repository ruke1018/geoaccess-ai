"""250m x 250m square spatial grid generator in EPSG:5179 meter space."""

from __future__ import annotations

import math

import geopandas as gpd
from shapely.geometry import box

from geoaccess.config import CRS_KOREA_METERS, DEFAULT_GRID_SIZE_M
from geoaccess.phase2_geospatial.projection import ensure_projected_meters


def generate_square_grid(
    boundaries_gdf: gpd.GeoDataFrame,
    grid_size_m: float = DEFAULT_GRID_SIZE_M,
) -> gpd.GeoDataFrame:
    """Generate aligned `grid_size_m` x `grid_size_m` square cells covering each dong polygon.

    Each row represents a `(grid_id, admdong_code)` unit so population belonging to a
    given administrative dong is strictly bounded within that dong's exact polygon
    (preventing cross-boundary double counting).
    """
    if grid_size_m <= 0:
        raise ValueError(f"grid_size_m must be positive, got {grid_size_m}")

    b_proj = ensure_projected_meters(boundaries_gdf, CRS_KOREA_METERS)
    rows = []

    for _, dong in b_proj.iterrows():
        geom = dong.geometry
        if geom is None or geom.is_empty:
            continue
        minx, miny, maxx, maxy = geom.bounds
        x_start = math.floor(minx / grid_size_m) * grid_size_m
        y_start = math.floor(miny / grid_size_m) * grid_size_m
        nx = int(math.ceil((maxx - x_start) / grid_size_m))
        ny = int(math.ceil((maxy - y_start) / grid_size_m))

        admdong_code = str(dong["admdong_code"])
        admdong_name = str(dong.get("admdong_name", admdong_code))
        region_full_name = str(dong.get("region_full_name", admdong_name))
        is_island = bool(dong.get("is_island", False))
        region_type = str(dong.get("region_type", "unknown"))

        for ix in range(nx):
            x0 = x_start + ix * grid_size_m
            x1 = x0 + grid_size_m
            grid_ix = int(round(x0 / grid_size_m))
            for iy in range(ny):
                y0 = y_start + iy * grid_size_m
                y1 = y0 + grid_size_m
                cell_poly = box(x0, y0, x1, y1)
                if not geom.intersects(cell_poly):
                    continue
                inter = geom.intersection(cell_poly)
                inter_area = float(inter.area)
                if inter_area <= 1.0:  # Ignore floating-point boundary slivers (< 1 m²)
                    continue
                grid_iy = int(round(y0 / grid_size_m))
                centroid = inter.centroid
                rows.append(
                    {
                        "grid_id": f"G{int(grid_size_m)}_{grid_ix}_{grid_iy}_{admdong_code}",
                        "base_grid_id": f"G{int(grid_size_m)}_{grid_ix}_{grid_iy}",
                        "admdong_code": admdong_code,
                        "admdong_name": admdong_name,
                        "region_full_name": region_full_name,
                        "region_type": region_type,
                        "is_island": is_island,
                        "cell_area_m2": round(inter_area, 2),
                        "full_cell_area_m2": grid_size_m * grid_size_m,
                        "centroid_x": float(centroid.x),
                        "centroid_y": float(centroid.y),
                        "geometry": cell_poly,
                        "clipped_geometry": inter,
                    }
                )

    if not rows:
        return gpd.GeoDataFrame(
            columns=[
                "grid_id",
                "base_grid_id",
                "admdong_code",
                "admdong_name",
                "region_full_name",
                "region_type",
                "is_island",
                "cell_area_m2",
                "full_cell_area_m2",
                "centroid_x",
                "centroid_y",
                "geometry",
            ],
            crs=CRS_KOREA_METERS,
        )

    grid_gdf = gpd.GeoDataFrame(rows, geometry="geometry", crs=CRS_KOREA_METERS)
    return grid_gdf
