"""Check availability and load administrative boundaries and residential buildings."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd

from geoaccess.config import CRS_WGS84, Settings
from geoaccess.models import DataMode, SpatialSourceStatus


def check_spatial_source_availability(settings: Settings) -> list[SpatialSourceStatus]:
    """Audit real-data availability for administrative boundaries & residential buildings.

    Never assumes real files exist when they are absent; explicitly records fallback status.
    """
    statuses: list[SpatialSourceStatus] = []

    # 1. SEMAS Store API / CSV
    if settings.semas_stores_csv and settings.semas_stores_csv.exists():
        statuses.append(
            SpatialSourceStatus(
                source_name="소상공인 상가(상권)정보 (편의점)",
                available_real=True,
                access_method=f"Local CSV ({settings.semas_stores_csv.name})",
                reason="공식 CSV 파일 확인됨",
                fallback_mode=DataMode.REAL,
            )
        )
    elif settings.semas_api_key:
        statuses.append(
            SpatialSourceStatus(
                source_name="소상공인 상가(상권)정보 (편의점)",
                available_real=True,
                access_method="SEMAS OpenAPI (data.go.kr)",
                reason="SEMAS_API_KEY 환경변수 설정됨",
                fallback_mode=DataMode.REAL,
            )
        )
    else:
        statuses.append(
            SpatialSourceStatus(
                source_name="소상공인 상가(상권)정보 (편의점)",
                available_real=False,
                access_method="SEMAS OpenAPI / CSV",
                reason="SEMAS_API_KEY 및 SEMAS_STORES_CSV 미설정 — 명확히 표시된 demo_synthetic 모드로 대체",
                fallback_mode=DataMode.DEMO_SYNTHETIC,
            )
        )

    # 2. MOIS Resident Population
    if settings.mois_population_csv and settings.mois_population_csv.exists():
        statuses.append(
            SpatialSourceStatus(
                source_name="행정안전부 주민등록 인구 현황",
                available_real=True,
                access_method=f"Local CSV ({settings.mois_population_csv.name})",
                reason="공식 주민등록 인구 CSV 확인됨",
                fallback_mode=DataMode.REAL,
            )
        )
    elif settings.mois_api_key:
        statuses.append(
            SpatialSourceStatus(
                source_name="행정안전부 주민등록 인구 현황",
                available_real=True,
                access_method="MOIS OpenAPI (data.go.kr)",
                reason="MOIS_API_KEY 환경변수 설정됨",
                fallback_mode=DataMode.REAL,
            )
        )
    else:
        statuses.append(
            SpatialSourceStatus(
                source_name="행정안전부 주민등록 인구 현황",
                available_real=False,
                access_method="MOIS OpenAPI / CSV",
                reason="MOIS_API_KEY 및 MOIS_POPULATION_CSV 미설정 — demo_synthetic 모드로 대체",
                fallback_mode=DataMode.DEMO_SYNTHETIC,
            )
        )

    # 3. Administrative Boundaries (행정동 경계)
    if settings.admin_boundary_geojson and settings.admin_boundary_geojson.exists():
        statuses.append(
            SpatialSourceStatus(
                source_name="행정동 경계 (Hangjeongdong Polygon)",
                available_real=True,
                access_method=f"Local GeoJSON ({settings.admin_boundary_geojson.name})",
                reason="행정동 경계 파일 확인됨",
                fallback_mode=DataMode.REAL,
            )
        )
    elif settings.vworld_api_key:
        statuses.append(
            SpatialSourceStatus(
                source_name="행정동 경계 (Hangjeongdong Polygon)",
                available_real=True,
                access_method="VWorld WFS API",
                reason="VWORLD_API_KEY 설정됨",
                fallback_mode=DataMode.REAL,
            )
        )
    else:
        statuses.append(
            SpatialSourceStatus(
                source_name="행정동 경계 (Hangjeongdong Polygon)",
                available_real=False,
                access_method="ADMIN_BOUNDARY_GEOJSON / VWorld WFS",
                reason="로컬 행정경계 GeoJSON 및 VWORLD_API_KEY 미설정 — demo_synthetic 경계 사용",
                fallback_mode=DataMode.DEMO_SYNTHETIC,
            )
        )

    # 4. Residential Buildings & Households (주거용 건물 / 건축물대장)
    if settings.residential_buildings_geojson and settings.residential_buildings_geojson.exists():
        statuses.append(
            SpatialSourceStatus(
                source_name="주거용 건물 및 세대수 (건축물대장/GIS건물통합정보)",
                available_real=True,
                access_method=f"Local GeoJSON ({settings.residential_buildings_geojson.name})",
                reason="주거 건물 공간 파일 확인됨",
                fallback_mode=DataMode.REAL,
            )
        )
    elif settings.building_api_key:
        statuses.append(
            SpatialSourceStatus(
                source_name="주거용 건물 및 세대수 (건축물대장/GIS건물통합정보)",
                available_real=True,
                access_method="국토교통부 건축물대장 API",
                reason="BUILDING_API_KEY 설정됨",
                fallback_mode=DataMode.REAL,
            )
        )
    else:
        statuses.append(
            SpatialSourceStatus(
                source_name="주거용 건물 및 세대수 (건축물대장/GIS건물통합정보)",
                available_real=False,
                access_method="RESIDENTIAL_BUILDINGS_GEOJSON / 건축물대장 API",
                reason="주거 건물 파일 및 BUILDING_API_KEY 미설정 — demo_synthetic 건물·세대 분포 사용",
                fallback_mode=DataMode.DEMO_SYNTHETIC,
            )
        )

    return statuses


def load_geojson_wgs84(path: Path) -> gpd.GeoDataFrame:
    """Load a vector file and guarantee CRS is EPSG:4326."""
    if not path.exists():
        raise FileNotFoundError(f"Spatial file not found: {path}")
    gdf = gpd.read_file(path)
    if gdf.crs is None:
        gdf = gdf.set_crs(CRS_WGS84)
    elif gdf.crs.to_string().upper() != CRS_WGS84:
        gdf = gdf.to_crs(CRS_WGS84)
    return gdf
