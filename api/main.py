"""FastAPI backend for GeoAccess AI interactive geospatial dashboard."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# Ensure src/ is importable when invoked via `uvicorn api.main:app`
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from api.tiles import fetch_naver_tile, render_kakao_tile_3857  # noqa: E402

from geoaccess.config import CRS_WGS84, PROCESSED_DATA_DIR  # noqa: E402
from geoaccess.phase3_accessibility.metrics import (  # noqa: E402
    compute_dong_accessibility_stats,
    compute_threshold_summary,
    rank_farthest_regions,
)
from geoaccess.phase4_optimization.optimizer import (  # noqa: E402
    NO_REVENUE_DISCLAIMER,
    evaluate_candidate_site,
    generate_and_rank_candidates,
)
from geoaccess.pipeline import run_pipeline  # noqa: E402


class SimulationRequest(BaseModel):
    lon: float = Field(..., ge=124.5, le=132.0, description="WGS84 longitude inside South Korea")
    lat: float = Field(..., ge=33.0, le=38.9, description="WGS84 latitude inside South Korea")
    radius_m: float = Field(300.0, gt=0.0, le=5000.0, description="Coverage radius in meters")
    admdong_code: str | None = Field(None, description="Optional administrative dong filter")


class DataStore:
    """In-memory cache of processed geospatial artifacts with auto-bootstrap."""

    def __init__(self, processed_dir: Path = PROCESSED_DATA_DIR) -> None:
        self.processed_dir = processed_dir
        self.grid_gdf: gpd.GeoDataFrame | None = None
        self.stores_df: pd.DataFrame | None = None
        self.report: dict[str, Any] | None = None
        self.region_centers: dict[str, tuple[float, float]] = {}

    def ensure_loaded(self) -> None:
        if self.grid_gdf is not None and self.stores_df is not None and self.report is not None:
            return
        grid_path = self.processed_dir / "grid_accessibility.geojson"
        stores_path = self.processed_dir / "stores_clean.csv"
        report_path = self.processed_dir / "pipeline_report.json"

        if not (grid_path.exists() and stores_path.exists() and report_path.exists()):
            run_pipeline(output_dir=self.processed_dir)

        self.grid_gdf = gpd.read_file(grid_path)
        if self.grid_gdf.crs is None:
            self.grid_gdf = self.grid_gdf.set_crs(CRS_WGS84)
        self.grid_gdf["admdong_code"] = self.grid_gdf["admdong_code"].astype(str)

        self.stores_df = pd.read_csv(stores_path, encoding="utf-8-sig")
        if "admdong_code" in self.stores_df.columns:
            self.stores_df["admdong_code"] = self.stores_df["admdong_code"].astype(str)

        self.report = json.loads(report_path.read_text(encoding="utf-8"))

        # Precompute region centers from grid geometries
        for dong_code, grp in self.grid_gdf.groupby("admdong_code"):
            bounds = grp.total_bounds  # minx, miny, maxx, maxy
            self.region_centers[str(dong_code)] = (
                round(float((bounds[0] + bounds[2]) / 2.0), 6),
                round(float((bounds[1] + bounds[3]) / 2.0), 6),
            )


def create_app(processed_dir: Path = PROCESSED_DATA_DIR) -> FastAPI:
    store = DataStore(processed_dir=processed_dir)
    app = FastAPI(
        title="GeoAccess AI API",
        description="전국 생활 인프라 접근성 분석 및 최적 입지 추천 플랫폼 API",
        version="0.1.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        store.ensure_loaded()
        assert store.grid_gdf is not None and store.stores_df is not None and store.report is not None
        return {
            "status": "ok",
            "data_mode": store.report["data_mode"],
            "data_mode_banner": store.report["data_mode_banner"],
            "grid_count": int(len(store.grid_gdf)),
            "store_count": int(len(store.stores_df)),
            "region_count": int(store.grid_gdf["admdong_code"].nunique()),
        }

    @app.get("/api/summary")
    def get_summary(
        admdong_code: str | None = Query(None, description="Optional region filter"),
        threshold_m: int = Query(300, ge=50, le=5000, description="Custom distance threshold in meters"),
    ) -> dict[str, Any]:
        store.ensure_loaded()
        assert store.grid_gdf is not None and store.stores_df is not None and store.report is not None

        df = store.grid_gdf
        if admdong_code and admdong_code != "ALL":
            df = df[df["admdong_code"] == admdong_code]
            if len(df) == 0:
                raise HTTPException(status_code=404, detail=f"Unknown admdong_code: {admdong_code}")

        thresholds = sorted(set([100, 200, 300, int(threshold_m)]))
        summary = compute_threshold_summary(df, thresholds_m=thresholds)
        active_stores = store.stores_df
        if "is_highway_rest_area" in active_stores.columns:
            active_stores = active_stores[~active_stores["is_highway_rest_area"].astype(bool)]
        if admdong_code and admdong_code != "ALL":
            region_stores = active_stores[active_stores["admdong_code"] == admdong_code]
        else:
            region_stores = active_stores

        return {
            "data_mode": store.report["data_mode"],
            "data_mode_banner": store.report["data_mode_banner"],
            "scope_admdong_code": admdong_code or "ALL",
            "selected_threshold_m": int(threshold_m),
            "store_count_in_scope": int(len(region_stores)),
            "total_clean_stores": int(len(active_stores)),
            "grid_count": int(len(df)),
            "populated_grid_count": int((df["population"] > 0).sum()),
            "metrics": summary,
            "population_conservation": store.report["phases"]["phase2_geospatial"]["population_conservation"],
            "kdtree_verification": store.report["phases"]["phase3_accessibility"]["kdtree_independent_verification"],
            "video_comparison": store.report["phases"]["phase3_accessibility"]["video_benchmark_comparison"],
            "brand_audit": store.report["phases"]["phase1_data"]["brand_audit"],
        }

    @app.get("/api/regions")
    def get_regions(
        threshold_m: int = Query(300, ge=50, le=5000),
        exclude_islands: bool = Query(False),
        min_population: int = Query(0, ge=0),
    ) -> dict[str, Any]:
        store.ensure_loaded()
        assert store.grid_gdf is not None and store.report is not None

        stats = compute_dong_accessibility_stats(store.grid_gdf, threshold_m=threshold_m)
        if exclude_islands:
            stats = stats[~stats["is_island"].astype(bool)]
        if min_population > 0:
            stats = stats[stats["population"] >= float(min_population)]

        records = stats.to_dict(orient="records")
        for rec in records:
            lon, lat = store.region_centers.get(rec["admdong_code"], (127.0365, 37.5005))
            rec["center_lon"] = lon
            rec["center_lat"] = lat

        farthest = rank_farthest_regions(
            compute_dong_accessibility_stats(store.grid_gdf, threshold_m=threshold_m),
            min_population=1500,
            exclude_islands=True,
            top_n=10,
        ).to_dict(orient="records")

        return {
            "data_mode": store.report["data_mode"],
            "threshold_m": int(threshold_m),
            "regions": records,
            "farthest_mainland_1500plus": farthest,
        }

    @app.get("/api/grids")
    def get_grids(
        admdong_code: str | None = Query(None),
        threshold_m: int = Query(300, ge=50, le=5000),
        only_populated: bool = Query(False),
    ) -> dict[str, Any]:
        store.ensure_loaded()
        assert store.grid_gdf is not None and store.report is not None

        df = store.grid_gdf
        if admdong_code and admdong_code != "ALL":
            df = df[df["admdong_code"] == admdong_code]
        if only_populated:
            df = df[df["population"] > 0]

        out = df.copy()
        out["exceeds_threshold"] = out["nearest_distance_m"] > float(threshold_m)
        out["population_rounded"] = out["population"].round(1)
        out["threshold_m"] = int(threshold_m)

        geojson = json.loads(out.to_json())
        geojson["metadata"] = {
            "data_mode": store.report["data_mode"],
            "feature_count": len(geojson.get("features", [])),
            "threshold_m": int(threshold_m),
        }
        return geojson

    @app.get("/api/stores")
    def get_stores(
        admdong_code: str | None = Query(None),
        include_highway: bool = Query(False),
    ) -> dict[str, Any]:
        store.ensure_loaded()
        assert store.stores_df is not None and store.report is not None

        df = store.stores_df.copy()
        if not include_highway and "is_highway_rest_area" in df.columns:
            df = df[~df["is_highway_rest_area"].astype(bool)]
        if admdong_code and admdong_code != "ALL":
            # Include stores inside region OR referenced as nearest store by any grid in region
            assert store.grid_gdf is not None
            reg_grids = store.grid_gdf[store.grid_gdf["admdong_code"] == admdong_code]
            nearest_ids = set(reg_grids["nearest_store_id"].astype(str).unique())
            df = df[(df["admdong_code"] == admdong_code) | (df["store_id"].astype(str).isin(nearest_ids))]

        features = []
        for _, row in df.iterrows():
            features.append(
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Point",
                        "coordinates": [float(row["lon"]), float(row["lat"])],
                    },
                    "properties": {
                        "store_id": str(row["store_id"]),
                        "store_name": str(row.get("full_name") or row.get("store_name") or ""),
                        "brand": str(row["brand"]),
                        "admdong_code": str(row.get("admdong_code", "")),
                        "admdong_name": str(row.get("admdong_name", "")),
                        "road_address": str(row.get("road_address", "")),
                        "is_highway_rest_area": bool(row.get("is_highway_rest_area", False)),
                        "data_mode": store.report["data_mode"],
                    },
                }
            )
        return {
            "type": "FeatureCollection",
            "metadata": {
                "data_mode": store.report["data_mode"],
                "feature_count": len(features),
            },
            "features": features,
        }

    @app.get("/api/candidates")
    def get_candidates(
        admdong_code: str | None = Query(None),
        radius_m: float = Query(300.0, gt=0.0, le=5000.0),
        top_k: int = Query(8, ge=1, le=25),
    ) -> dict[str, Any]:
        store.ensure_loaded()
        assert store.grid_gdf is not None and store.stores_df is not None and store.report is not None
        scope_code = None if (not admdong_code or admdong_code == "ALL") else admdong_code
        candidates = generate_and_rank_candidates(
            grid_gdf=store.grid_gdf,
            radius_m=radius_m,
            top_k=top_k,
            admdong_code=scope_code,
            min_spacing_m=max(250.0, radius_m),
            stores_df=store.stores_df,
        )
        return {
            "data_mode": store.report["data_mode"],
            "radius_m": float(radius_m),
            "scope_admdong_code": scope_code or "ALL",
            "disclaimer": NO_REVENUE_DISCLAIMER,
            "candidates": candidates,
        }

    @app.post("/api/optimize/simulate")
    def simulate_candidate(req: SimulationRequest) -> dict[str, Any]:
        store.ensure_loaded()
        assert store.grid_gdf is not None and store.stores_df is not None and store.report is not None
        scope_code = None if (not req.admdong_code or req.admdong_code == "ALL") else req.admdong_code
        result = evaluate_candidate_site(
            grid_gdf=store.grid_gdf,
            candidate_lon=req.lon,
            candidate_lat=req.lat,
            radius_m=req.radius_m,
            admdong_code=scope_code,
            stores_df=store.stores_df,
        )
        result["data_mode"] = store.report["data_mode"]
        return result

    @app.get("/api/audit")
    def get_audit() -> dict[str, Any]:
        store.ensure_loaded()
        assert store.report is not None
        return store.report

    @app.get("/api/tiles/naver/{z}/{x}/{y}.jpg")
    def get_naver_tile(z: int, x: int, y: int) -> Response:
        tile = fetch_naver_tile(z, x, y)
        if tile is None:
            raise HTTPException(status_code=404, detail="Naver map tile unavailable")
        content, media_type = tile
        return Response(
            content=content,
            media_type=media_type,
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @app.get("/api/tiles/kakao/{z}/{x}/{y}.png")
    def get_kakao_tile(z: int, x: int, y: int) -> Response:
        png_bytes = render_kakao_tile_3857(z, x, y)
        return Response(
            content=png_bytes,
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    # Mount built React frontend if present
    frontend_dist = PROJECT_ROOT / "frontend" / "dist"
    if frontend_dist.exists():
        assets_dir = frontend_dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/")
        def serve_index() -> FileResponse:
            return FileResponse(
                str(frontend_dist / "index.html"),
                headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
            )

    return app


app = create_app()
