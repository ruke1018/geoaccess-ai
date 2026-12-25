"""End-to-end GeoAccess AI Pipeline Orchestrator (Phases 1–4).

Records inputs, processing steps, output files, and automated verification results
for every phase, and writes reproducible artifacts and Markdown audit reports.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd

from geoaccess.config import (
    DEFAULT_GRID_SIZE_M,
    DEFAULT_OPTIMIZATION_RADIUS_M,
    DEFAULT_THRESHOLDS_M,
    DEMO_DATA_DIR,
    DOCS_DIR,
    PROCESSED_DATA_DIR,
    Settings,
)
from geoaccess.models import DataMode
from geoaccess.phase1_data.brand_classifier import audit_brand_classifier
from geoaccess.phase1_data.demo_generator import (
    DEMO_REFERENCE_DATE,
    DEMO_SOURCE_LABEL,
    generate_demo_dataset,
)
from geoaccess.phase1_data.mois_population import (
    MOISPopulationClient,
    clean_and_audit_population,
    load_mois_population_csv,
)
from geoaccess.phase1_data.semas_client import (
    KakaoGeocoder,
    SEMASStoreClient,
    load_semas_csv,
    normalize_semas_dataframe,
)
from geoaccess.phase1_data.spatial_sources import (
    check_spatial_source_availability,
    load_geojson_wgs84,
)
from geoaccess.phase1_data.validation import clean_and_validate_stores
from geoaccess.phase2_geospatial.grid import generate_square_grid
from geoaccess.phase2_geospatial.population_allocator import (
    allocate_population_to_grid,
    verify_population_conservation,
)
from geoaccess.phase2_geospatial.projection import ensure_wgs84
from geoaccess.phase3_accessibility.kdtree_model import compute_nearest_store_distances
from geoaccess.phase3_accessibility.metrics import (
    compute_dong_accessibility_stats,
    compute_threshold_summary,
    rank_farthest_regions,
)
from geoaccess.phase3_accessibility.verification import (
    compare_with_video_benchmarks,
    verify_kdtree_independently,
)
from geoaccess.phase4_optimization.optimizer import (
    NO_REVENUE_DISCLAIMER,
    generate_and_rank_candidates,
)


def _write_markdown_reports(report: dict[str, Any], docs_dir: Path) -> None:
    """Write human-readable Phase 1 Data Audit and Phase 2–4 Verification Reports."""
    docs_dir.mkdir(parents=True, exist_ok=True)
    p1 = report["phases"]["phase1_data"]
    p2 = report["phases"]["phase2_geospatial"]
    p3 = report["phases"]["phase3_accessibility"]
    p4 = report["phases"]["phase4_optimization"]

    store_q = p1["store_quality_report"]
    pop_q = p1["population_quality_report"]
    brand_a = p1["brand_audit"]

    # 1. Phase 1 Data Audit Report
    avail_rows = "\n".join(
        f"| {s['source_name']} | {'가능' if s['available_real'] else '미연결'} | {s['access_method']} | `{s['fallback_mode']}` | {s['reason']} |"
        for s in p1["spatial_source_availability"]
    )
    brand_rows = "\n".join(f"- **{k}**: {v:,}개" for k, v in store_q["brand_counts"].items())

    phase1_md = f"""# Phase 1 — Data Engineering Audit Report

- **실행 시각 (UTC)**: `{report['executed_at_utc']}`
- **데이터 모드**: **`{report['data_mode']}`**
- **경고**: {report['data_mode_banner']}

## 1. 데이터 소스 가용성 점검
| 데이터 소스 | 실제 연동 여부 | 접근 방식 | 적용 모드 | 비고 |
|---|---|---|---|---|
{avail_rows}

## 2. 편의점 데이터 품질 감사
- **출처**: {store_q['source']}
- **기준일**: {store_q['reference_date']}
- **원본 행 수**: {store_q['raw_count']:,}
- **4대 브랜드 추출 원시 건수**: {store_q['major_four_raw_count']:,}
- **좌표 결측 건수 / 결측률**: {store_q['missing_coord_count']:,} ({store_q['missing_coord_rate']*100:.2f}%)
- **카카오맵 보완 복구 건수**: {store_q['geocoded_recovered_count']:,}
- **위경도 뒤바뀜 자동 교정**: {store_q['swapped_coord_fixed_count']:,}
- **영역 외 오류 좌표 제거**: {store_q['invalid_coord_count']:,}
- **중복 제거 건수 / 중복률**: {store_q['duplicate_removed_count']:,} ({store_q['duplicate_rate']*100:.2f}%)
- **고속도로 휴게소 편의점 플래그 건수**: {store_q['highway_rest_area_count']:,}
- **최종 정제 점포 수**: **{store_q['clean_count']:,}**

### 브랜드별 정제 건수
{brand_rows}

## 3. 브랜드 분류기 오탐(FP)·누락(FN) 점검
- **검증 샘플 수**: {brand_a['total_samples']}
- **Precision**: {brand_a['precision']:.4f} | **Recall**: {brand_a['recall']:.4f} | **F1**: {brand_a['f1']:.4f}
- **False Positives (오탐)**: {brand_a['false_positives']}건
- **False Negatives (누락)**: {brand_a['false_negatives']}건

## 4. 인구 데이터 품질 감사
- **출처**: {pop_q['source']}
- **기준일**: {pop_q['reference_date']}
- **원본 행정동 수**: {pop_q['raw_dong_count']:,}
- **결측치 / 결측률**: {pop_q['missing_population_count']:,} ({pop_q['missing_rate']*100:.2f}%)
- **중복 행정동 / 중복률**: {pop_q['duplicate_dong_count']:,} ({pop_q['duplicate_rate']*100:.2f}%)
- **합계 인구**: **{pop_q['total_population']:,}명**
"""
    (docs_dir / "phase1_data_audit.md").write_text(phase1_md, encoding="utf-8")

    # 2. Verification & Video Comparison Report
    cons = p2["population_conservation"]
    kdv = p3["kdtree_independent_verification"]
    comp = p3["video_benchmark_comparison"]

    thresh_rows = "\n".join(
        f"| {r['metric']} | {r['computed_value']}% | {r['video_reference_value']}% | {r['difference_pp']:+.2f}%p |"
        for r in comp["threshold_comparison"]
        if r["computed_value"] is not None
    )
    region_rows = "\n".join(
        "| {rank}위 | {name} | {vid} km | {comp_val} | {diff_val} |".format(
            rank=r["video_rank"],
            name=r["region_name"],
            vid=r["video_mean_km"],
            comp_val=f"{r['computed_mean_km']} km" if r["computed_mean_km"] is not None else "범위 외",
            diff_val=f"{r['diff_km']:+.2f} km" if r["diff_km"] is not None else "-",
        )
        for r in comp["farthest_region_comparison"]
    )
    cand_rows = "\n".join(
        f"| {c['rank']}위 | {c['nearest_admdong_name']} | ({c['candidate_lat']:.4f}, {c['candidate_lon']:.4f}) | "
        f"{c['newly_covered_population']:,.1f}명 | {c['mean_distance_reduction_m']:.1f}m | {c['person_km_saved']:,.1f} |"
        for c in p4["top_candidates"][:5]
    )
    discrepancy_bullets = "\n".join(f"- {d}" for d in comp["discrepancy_explanation"])

    ver_md = f"""# GeoAccess AI — Verification & Benchmark Comparison Report

- **데이터 모드**: **`{report['data_mode']}`**
- **실행 시각 (UTC)**: `{report['executed_at_utc']}`

## Phase 2 — 인구 보존 검증 (Population Conservation)
- **검증 통과 여부**: `{'PASS' if cons['passed'] else 'FAIL'}`
- **원본 총인구**: {cons['total_original_population']:,.1f}명
- **250m 격자 배분 총인구**: {cons['total_allocated_population']:,.1f}명
- **행정동별 최대 절대 오차**: `{cons['max_abs_error']:.2e}` (허용 오차 `{cons['tolerance']:.0e}`)
- **생성된 250m 격자 수**: {p2['grid_count']:,}개 (유인 격자 {p2['populated_grid_count']:,}개)

## Phase 3 — KDTree 최근접 거리 독립 검증
- **검증 통과 여부**: `{'PASS' if kdv['passed'] else 'FAIL'}`
- **표본 검증 격자 수**: {kdv['samples_checked']}개
- **최근접 점포 ID 일치율**: `{'100%' if kdv['all_nearest_store_ids_match'] else 'MISMATCH'}`
- **Brute-Force(EPSG:5179) 최대 절대 오차**: `{kdv['max_euclidean_abs_diff_m']} m`
- **Haversine(WGS84 구면거리) 대비 최대 상대 오차**: `{kdv['max_haversine_rel_diff_pct']}%`

## Phase 3 — 영상 제시 수치와의 투명한 비교
> 영상 출처: {comp['video_source_url']} (기준일: {comp['video_reference_date']}, 전국 4대 브랜드 {comp['store_count_video_reference']:,}곳)

### 거리 기준 초과 인구 비율 비교
| 지표 | 본 실행 산출치 (`{report['data_mode']}`) | 영상 제시 전국 수치 | 차이 |
|---|---:|---:|---:|
{thresh_rows}

### 가장 먼 읍·면 Top 5 평균 거리 비교
| 영상 순위 | 지역 | 영상 평균 거리 | 본 실행 산출치 | 차이 |
|---|---|---:|---:|---:|
{region_rows}

### 수치 불일치 원인 (숨김 없이 명시)
{discrepancy_bullets}

## Phase 4 — 신규 후보지 상위 5곳 (반경 300m 기준)
| 순위 | 인접 행정동 | 후보 좌표 (lat, lon) | 300m 신규 편입 인구 | 평균 거리 단축 | 누적 단축 (인·km) |
|---|---|---|---:|---:|---:|
{cand_rows}

> **면책 고지**: {NO_REVENUE_DISCLAIMER}
"""
    (docs_dir / "verification_report.md").write_text(ver_md, encoding="utf-8")


def run_pipeline(
    mode: str | None = None,
    output_dir: Path | None = None,
    docs_dir: Path | None = None,
    settings: Settings | None = None,
    grid_size_m: float = DEFAULT_GRID_SIZE_M,
) -> dict[str, Any]:
    """Execute Phases 1 through 4 and persist all processed artifacts and audit reports."""
    cfg = settings or Settings.from_env()
    requested_mode = (mode or cfg.data_mode).lower()
    out_dir = output_dir or PROCESSED_DATA_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    source_statuses = check_spatial_source_availability(cfg)
    brand_audit = audit_brand_classifier()

    # Determine actual execution mode safely
    if requested_mode == DataMode.REAL.value:
        all_real_ready = all(s.available_real for s in source_statuses)
        if not all_real_ready:
            missing = [s.source_name for s in source_statuses if not s.available_real]
            raise RuntimeError(
                "Real mode requested, but required real data sources/API keys are missing: "
                + ", ".join(missing)
            )
        active_mode = DataMode.REAL
        # Load real data from configured CSVs or APIs
        if cfg.semas_stores_csv and cfg.semas_stores_csv.exists():
            raw_stores = load_semas_csv(cfg.semas_stores_csv)
            store_source = f"SEMAS Local CSV ({cfg.semas_stores_csv.name})"
        else:
            raw_stores = SEMASStoreClient(cfg.semas_api_key).fetch_convenience_stores()
            store_source = "소상공인시장진흥공단 상가(상권)정보 API"

        if cfg.mois_population_csv and cfg.mois_population_csv.exists():
            raw_pop = load_mois_population_csv(cfg.mois_population_csv)
            pop_source = f"MOIS Local CSV ({cfg.mois_population_csv.name})"
        else:
            raw_pop = MOISPopulationClient(cfg.mois_api_key).fetch_population()
            pop_source = "행정안전부 주민등록 인구 API"

        boundaries_gdf = load_geojson_wgs84(cfg.admin_boundary_geojson)  # type: ignore[arg-type]
        buildings_gdf = load_geojson_wgs84(cfg.residential_buildings_geojson)  # type: ignore[arg-type]
        non_res_gdf = None
        ref_date = datetime.now(timezone.utc).strftime("%Y-%m")
        geocoder = KakaoGeocoder(cfg.kakao_rest_api_key) if cfg.kakao_rest_api_key else None
        input_files = {
            "stores": str(cfg.semas_stores_csv or "SEMAS_API"),
            "population": str(cfg.mois_population_csv or "MOIS_API"),
            "boundaries": str(cfg.admin_boundary_geojson),
            "buildings": str(cfg.residential_buildings_geojson),
        }
    else:
        active_mode = DataMode.DEMO_SYNTHETIC
        demo_paths = generate_demo_dataset(DEMO_DATA_DIR)
        raw_stores = normalize_semas_dataframe(pd.read_csv(demo_paths["stores"], encoding="utf-8-sig"))
        raw_pop = pd.read_csv(demo_paths["population"], encoding="utf-8-sig")
        boundaries_gdf = load_geojson_wgs84(demo_paths["boundaries"])
        buildings_gdf = load_geojson_wgs84(demo_paths["buildings"])
        non_res_gdf = load_geojson_wgs84(demo_paths["non_residential"])
        store_source = DEMO_SOURCE_LABEL
        pop_source = DEMO_SOURCE_LABEL
        ref_date = DEMO_REFERENCE_DATE
        geocoder = None
        input_files = {k: str(v) for k, v in demo_paths.items()}

    # ---------------- Phase 1: Clean & Audit ----------------
    clean_stores, store_quality = clean_and_validate_stores(
        raw_df=raw_stores,
        source=store_source,
        data_mode=active_mode,
        reference_date=ref_date,
        geocoder=geocoder,
    )
    clean_pop, pop_quality = clean_and_audit_population(
        df=raw_pop,
        source=pop_source,
        data_mode=active_mode,
        reference_date=ref_date,
    )

    stores_out = out_dir / "stores_clean.csv"
    clean_stores.to_csv(stores_out, index=False, encoding="utf-8-sig")

    # ---------------- Phase 2: 250m Grid & Population Allocation ----------------
    raw_grid = generate_square_grid(boundaries_gdf, grid_size_m=grid_size_m)
    allocated_grid = allocate_population_to_grid(
        grid_gdf=raw_grid,
        population_df=clean_pop,
        buildings_gdf=buildings_gdf,
        non_residential_gdf=non_res_gdf,
        non_residential_weight=0.0,
    )
    conservation_check = verify_population_conservation(allocated_grid, clean_pop, tolerance=1e-6)
    if not conservation_check["passed"]:
        raise AssertionError(
            f"Population conservation failed! max_abs_error={conservation_check['max_abs_error']}"
        )

    # ---------------- Phase 3: KDTree Accessibility Modeling ----------------
    scored_grid_5179 = compute_nearest_store_distances(
        grid_gdf=allocated_grid,
        stores_df=clean_stores,
        exclude_highway_rest_areas=True,
    )
    threshold_summary = compute_threshold_summary(scored_grid_5179, DEFAULT_THRESHOLDS_M)
    dong_stats = compute_dong_accessibility_stats(scored_grid_5179, threshold_m=300)
    farthest_ranking = rank_farthest_regions(dong_stats, min_population=1500, exclude_islands=True, top_n=10)
    kdtree_check = verify_kdtree_independently(
        grid_gdf=scored_grid_5179,
        stores_df=clean_stores,
        sample_size=25,
        exclude_highway_rest_areas=True,
    )
    if not kdtree_check["passed"]:
        raise AssertionError(f"KDTree independent verification failed: {kdtree_check}")

    video_comparison = compare_with_video_benchmarks(
        threshold_summary=threshold_summary,
        farthest_ranking_df=farthest_ranking,
        clean_store_count=store_quality.clean_count,
        data_mode=active_mode,
    )

    # Export WGS84 GeoJSON for web map + retain centroid_x/y in EPSG:5179 for instant API simulation
    scored_grid_wgs84 = ensure_wgs84(scored_grid_5179)
    scored_grid_wgs84["data_mode"] = active_mode.value
    grid_out = out_dir / "grid_accessibility.geojson"
    scored_grid_wgs84.to_file(grid_out, driver="GeoJSON")

    # Save region rankings with WGS84 centers (computed in EPSG:5179 to avoid geographic centroid warning)
    from geoaccess.phase2_geospatial.projection import ensure_projected_meters

    bounds_5179 = ensure_projected_meters(boundaries_gdf).copy()
    centroids_wgs84 = gpd.GeoSeries(bounds_5179.geometry.centroid, crs="EPSG:5179").to_crs("EPSG:4326")
    centers = pd.DataFrame(
        {
            "admdong_code": bounds_5179["admdong_code"].astype(str).to_numpy(),
            "center_lon": centroids_wgs84.x.round(6).to_numpy(),
            "center_lat": centroids_wgs84.y.round(6).to_numpy(),
        }
    )

    dong_stats_enriched = dong_stats.merge(centers, on="admdong_code", how="left")
    rankings_out = out_dir / "dong_rankings.json"
    rankings_out.write_text(
        json.dumps(
            {
                "data_mode": active_mode.value,
                "all_regions": dong_stats_enriched.to_dict(orient="records"),
                "farthest_mainland_1500plus": farthest_ranking.to_dict(orient="records"),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    # ---------------- Phase 4: Location Optimization ----------------
    top_candidates = generate_and_rank_candidates(
        grid_gdf=scored_grid_5179,
        radius_m=DEFAULT_OPTIMIZATION_RADIUS_M,
        top_k=10,
        min_spacing_m=350.0,
        stores_df=clean_stores,
    )
    candidates_out = out_dir / "candidates.json"
    candidates_out.write_text(
        json.dumps(
            {
                "data_mode": active_mode.value,
                "radius_m": DEFAULT_OPTIMIZATION_RADIUS_M,
                "disclaimer": NO_REVENUE_DISCLAIMER,
                "candidates": top_candidates,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    banner = (
        "DEMO_SYNTHETIC 모드 — API 키 미설정 환경에서 로컬 검증 및 시연을 위해 생성된 합성 데이터입니다. "
        "실제 전국 상권·인구 공식 분석 결과로 해석하지 마세요."
        if active_mode == DataMode.DEMO_SYNTHETIC
        else "REAL 데이터 모드 — 공식 소상공인 상가정보·행정안전부 인구·행정경계 기반 분석 결과입니다."
    )

    report: dict[str, Any] = {
        "project": "GeoAccess AI",
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "data_mode": active_mode.value,
        "data_mode_banner": banner,
        "inputs": input_files,
        "outputs": {
            "stores_clean": str(stores_out),
            "grid_accessibility": str(grid_out),
            "dong_rankings": str(rankings_out),
            "candidates": str(candidates_out),
        },
        "phases": {
            "phase1_data": {
                "status": "completed",
                "spatial_source_availability": [s.model_dump(mode="json") for s in source_statuses],
                "store_quality_report": store_quality.model_dump(mode="json"),
                "population_quality_report": pop_quality.model_dump(mode="json"),
                "brand_audit": brand_audit.model_dump(mode="json"),
            },
            "phase2_geospatial": {
                "status": "completed",
                "crs": "EPSG:5179",
                "grid_size_m": grid_size_m,
                "grid_count": int(len(scored_grid_5179)),
                "populated_grid_count": int((scored_grid_5179["population"] > 0).sum()),
                "non_residential_affected_grids": int((scored_grid_5179["non_res_ratio"] > 0).sum()),
                "population_conservation": conservation_check,
            },
            "phase3_accessibility": {
                "status": "completed",
                "threshold_summary": threshold_summary,
                "kdtree_independent_verification": kdtree_check,
                "video_benchmark_comparison": video_comparison,
            },
            "phase4_optimization": {
                "status": "completed",
                "radius_m": DEFAULT_OPTIMIZATION_RADIUS_M,
                "candidate_count": len(top_candidates),
                "top_candidates": top_candidates,
                "disclaimer": NO_REVENUE_DISCLAIMER,
            },
        },
    }

    report_out = out_dir / "pipeline_report.json"
    report_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if docs_dir is not None:
        _write_markdown_reports(report, docs_dir)
    else:
        _write_markdown_reports(report, DOCS_DIR)

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run GeoAccess AI Phases 1-4 pipeline")
    parser.add_argument(
        "--mode",
        choices=["demo_synthetic", "real"],
        default=None,
        help="Execution mode (defaults to GEOACCESS_DATA_MODE env or demo_synthetic)",
    )
    parser.add_argument(
        "--grid-size",
        type=float,
        default=DEFAULT_GRID_SIZE_M,
        help="Grid square size in meters (default: 250)",
    )
    args = parser.parse_args()
    result = run_pipeline(mode=args.mode, grid_size_m=args.grid_size)
    print(
        f"[GeoAccess AI] Pipeline complete | mode={result['data_mode']} | "
        f"grids={result['phases']['phase2_geospatial']['grid_count']} | "
        f"stores={result['phases']['phase1_data']['store_quality_report']['clean_count']} | "
        f"conservation={result['phases']['phase2_geospatial']['population_conservation']['passed']} | "
        f"kdtree_verified={result['phases']['phase3_accessibility']['kdtree_independent_verification']['passed']}"
    )


if __name__ == "__main__":
    main()
