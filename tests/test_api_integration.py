"""FastAPI end-to-end integration tests for GeoAccess AI."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from geoaccess.pipeline import run_pipeline


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> TestClient:
    out_dir: Path = tmp_path_factory.mktemp("geoaccess_processed")
    docs_dir: Path = tmp_path_factory.mktemp("geoaccess_docs")
    run_pipeline(mode="demo_synthetic", output_dir=out_dir, docs_dir=docs_dir)
    app = create_app(processed_dir=out_dir)
    return TestClient(app)


def test_health_and_summary_expose_demo_mode_explicitly(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    h = health.json()
    assert h["status"] == "ok"
    assert h["data_mode"] == "demo_synthetic"
    assert h["grid_count"] > 0
    assert h["store_count"] > 0

    summary = client.get("/api/summary?threshold_m=250")
    assert summary.status_code == 200
    s = summary.json()
    assert s["data_mode"] == "demo_synthetic"
    assert s["population_conservation"]["passed"] is True
    assert s["kdtree_verification"]["passed"] is True
    threshold_values = [t["threshold_m"] for t in s["metrics"]["thresholds"]]
    assert {100, 200, 250, 300}.issubset(set(threshold_values))


def test_regions_grids_stores_and_candidates_endpoints(client: TestClient) -> None:
    reg_resp = client.get("/api/regions?threshold_m=300")
    assert reg_resp.status_code == 200
    regions = reg_resp.json()["regions"]
    assert len(regions) >= 9
    # Verify island 우도면 is excluded from farthest_mainland_1500plus
    farthest_names = [r["admdong_name"] for r in reg_resp.json()["farthest_mainland_1500plus"]]
    assert "우도면" not in farthest_names
    assert farthest_names[0] == "복내면"

    # Fetch grids for 보성 복내면
    boknae_code = next(r["admdong_code"] for r in regions if r["admdong_name"] == "복내면")
    grids = client.get(f"/api/grids?admdong_code={boknae_code}&threshold_m=300")
    assert grids.status_code == 200
    gj = grids.json()
    assert gj["type"] == "FeatureCollection"
    assert len(gj["features"]) > 0

    stores = client.get("/api/stores")
    assert stores.status_code == 200
    assert stores.json()["type"] == "FeatureCollection"
    assert len(stores.json()["features"]) > 100

    cands = client.get("/api/candidates?radius_m=300&top_k=5")
    assert cands.status_code == 200
    cj = cands.json()
    assert len(cj["candidates"]) == 5
    assert cj["candidates"][0]["newly_covered_population"] > 0


def test_simulate_candidate_site_endpoint(client: TestClient) -> None:
    # Simulate opening a new store at 보성 복내면 center
    resp = client.post(
        "/api/optimize/simulate",
        json={"lon": 127.1430, "lat": 34.8920, "radius_m": 300.0},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["data_mode"] == "demo_synthetic"
    assert data["newly_covered_population"] > 0
    assert data["mean_distance_reduction_m"] > 0
    assert "disclaimer" in data

    # Reject out-of-Korea coordinates cleanly with 422
    bad = client.post(
        "/api/optimize/simulate",
        json={"lon": 0.0, "lat": 0.0, "radius_m": 300.0},
    )
    assert bad.status_code == 422


def test_korean_tile_math_for_kakao_reprojection() -> None:
    from api.tiles import select_kakao_level_for_3857_zoom, xyz_to_3857_bounds

    minx, miny, maxx, maxy = xyz_to_3857_bounds(14, 13973, 6348)
    assert maxx > minx
    assert maxy > miny
    level = select_kakao_level_for_3857_zoom(14, 37.5)
    assert 1 <= level <= 14
