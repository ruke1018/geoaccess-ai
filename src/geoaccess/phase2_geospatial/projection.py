"""Coordinate Reference System (CRS) validation and EPSG:5179 meter projection."""

from __future__ import annotations

import geopandas as gpd
from pyproj import CRS, Transformer

from geoaccess.config import CRS_KOREA_METERS, CRS_WGS84

_TO_5179 = Transformer.from_crs(CRS_WGS84, CRS_KOREA_METERS, always_xy=True)
_TO_WGS84 = Transformer.from_crs(CRS_KOREA_METERS, CRS_WGS84, always_xy=True)


class CRSValidationError(ValueError):
    """Raised when spatial input has missing or incompatible CRS."""


def ensure_projected_meters(
    gdf: gpd.GeoDataFrame, target_crs: str = CRS_KOREA_METERS
) -> gpd.GeoDataFrame:
    """Project a GeoDataFrame into a meter-based projected CRS (default EPSG:5179)."""
    if gdf.crs is None:
        raise CRSValidationError(
            "Input GeoDataFrame has no CRS defined. Refusing silent assumption; set CRS explicitly."
        )
    target = CRS.from_user_input(target_crs)
    if not target.is_projected:
        raise CRSValidationError(f"Target CRS {target_crs} is not a projected meter CRS.")
    axis_unit = (target.axis_info[0].unit_name or "").lower()
    if "metre" not in axis_unit and "meter" not in axis_unit:
        raise CRSValidationError(f"Target CRS {target_crs} unit is '{axis_unit}', not meters.")

    if gdf.crs.equals(target):
        return gdf.copy()
    return gdf.to_crs(target)


def ensure_wgs84(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Convert a GeoDataFrame back to EPSG:4326 (WGS84) for GeoJSON/MapLibre output."""
    if gdf.crs is None:
        raise CRSValidationError("Input GeoDataFrame has no CRS defined.")
    target = CRS.from_user_input(CRS_WGS84)
    if gdf.crs.equals(target):
        return gdf.copy()
    return gdf.to_crs(target)


def lonlat_to_5179(lon: float, lat: float) -> tuple[float, float]:
    """Convert a single WGS84 (lon, lat) point to EPSG:5179 (x, y) meters."""
    x, y = _TO_5179.transform(lon, lat)
    return float(x), float(y)


def xy5179_to_lonlat(x: float, y: float) -> tuple[float, float]:
    """Convert a single EPSG:5179 (x, y) meter point to WGS84 (lon, lat)."""
    lon, lat = _TO_WGS84.transform(x, y)
    return float(lon), float(lat)
