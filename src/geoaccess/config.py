"""Configuration and domain constants for GeoAccess AI.

API keys are loaded strictly from environment variables (or an untracked local .env file)
and are never hardcoded or serialized into repository artifacts.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
DEMO_DATA_DIR = DATA_DIR / "demo"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
DOCS_DIR = PROJECT_ROOT / "docs"

# Coordinate Reference Systems
CRS_WGS84 = "EPSG:4326"
# Korea 2000 / Unified CS (meters) — standard nationwide Korean projected CRS
CRS_KOREA_METERS = "EPSG:5179"

# Valid South Korea WGS84 bounding box (inclusive of islands)
KOREA_LON_MIN = 124.5
KOREA_LON_MAX = 132.0
KOREA_LAT_MIN = 33.0
KOREA_LAT_MAX = 38.9

# Analysis defaults
DEFAULT_GRID_SIZE_M = 250.0
DEFAULT_THRESHOLDS_M = (100, 200, 300)
DEFAULT_OPTIMIZATION_RADIUS_M = 300.0
MIN_RURAL_POPULATION_FOR_RANKING = 1500

# Reference benchmarks reported in the inspiration YouTube Shorts video (zYTt257ELc0).
# Kept strictly separate from computed results for transparent comparison only.
VIDEO_REFERENCE_BENCHMARKS = {
    "source_url": "https://www.youtube.com/shorts/zYTt257ELc0",
    "reference_date": "2026-10",
    "total_stores_4brands": 53433,
    "cu_missing_geocoded": 98,
    "cu_missing_unfound": 6,
    "excluded_non_residential_sites": 16000,
    "pct_outside_100m": 64.9,
    "pct_outside_200m": 28.0,
    "pct_outside_300m": 15.1,
    "pop_outside_300m": 7730000,
    "farthest_eup_myeon_top5_km": [
        {"rank": 1, "name": "전남 보성군 복내면", "mean_distance_km": 13.3},
        {"rank": 2, "name": "경북 영양군 수비면", "mean_distance_km": 12.4},
        {"rank": 3, "name": "경북 포항시 북구 죽장면", "mean_distance_km": 11.5},
        {"rank": 4, "name": "전남 화순군 이양면", "mean_distance_km": 10.2},
        {"rank": 5, "name": "전북 순창군 동계면", "mean_distance_km": 9.7},
    ],
}


def load_dotenv_if_present(env_path: Path | None = None) -> None:
    """Load key=value pairs from a local .env file without overriding existing env vars."""
    target = env_path or (PROJECT_ROOT / ".env")
    if not target.exists():
        return
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class Settings:
    data_mode: str
    semas_api_key: str | None
    mois_api_key: str | None
    kakao_rest_api_key: str | None
    vworld_api_key: str | None
    building_api_key: str | None
    semas_stores_csv: Path | None
    mois_population_csv: Path | None
    admin_boundary_geojson: Path | None
    residential_buildings_geojson: Path | None

    @classmethod
    def from_env(cls, env_path: Path | None = None) -> "Settings":
        load_dotenv_if_present(env_path)

        def _opt_str(name: str) -> str | None:
            val = os.environ.get(name, "").strip()
            return val or None

        def _opt_path(name: str) -> Path | None:
            val = _opt_str(name)
            return Path(val) if val else None

        mode = (_opt_str("GEOACCESS_DATA_MODE") or "demo_synthetic").lower()
        if mode not in {"demo_synthetic", "real"}:
            raise ValueError(f"Unsupported GEOACCESS_DATA_MODE: {mode}")

        return cls(
            data_mode=mode,
            semas_api_key=_opt_str("SEMAS_API_KEY") or _opt_str("DATA_GO_KR_API_KEY"),
            mois_api_key=_opt_str("MOIS_API_KEY") or _opt_str("DATA_GO_KR_API_KEY"),
            kakao_rest_api_key=_opt_str("KAKAO_REST_API_KEY"),
            vworld_api_key=_opt_str("VWORLD_API_KEY"),
            building_api_key=_opt_str("BUILDING_API_KEY"),
            semas_stores_csv=_opt_path("SEMAS_STORES_CSV"),
            mois_population_csv=_opt_path("MOIS_POPULATION_CSV"),
            admin_boundary_geojson=_opt_path("ADMIN_BOUNDARY_GEOJSON"),
            residential_buildings_geojson=_opt_path("RESIDENTIAL_BUILDINGS_GEOJSON"),
        )
