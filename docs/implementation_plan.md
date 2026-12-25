# GeoAccess AI — Implementation Plan & Architecture

## 1. Repository Survey
- Workspace: `c:\Users\taege\OneDrive\Desktop\실습자료`
- Existing sibling portfolio projects (`urbanlens/`, `h2-site-decision-system/`) follow a modular Python + FastAPI + Web Frontend + `pytest` + `docs/` layout.
- Runtime verified:
  - Python 3.12.7 (`C:\Users\taege\anaconda3\python.exe`) with `geopandas 1.2.1`, `shapely 2.2.0`, `pyproj 3.8.0`, `scipy 1.11.4`, `pandas 2.2.2`, `numpy 1.26.4`, `fastapi 0.168.4`, `uvicorn 0.58.0`, `httpx 0.27.0`, `pytest 7.4.4`.
  - Node.js v26.13.0 (`npm.cmd`) for React + Vite + MapLibre GL JS frontend.
  - GitHub CLI (`gh`) authenticated as `ruke1018`.
- Credentials check: No `SEMAS_API_KEY`, `DATA_GO_KR_API_KEY`, `MOIS_API_KEY`, or `KAKAO_REST_API_KEY` environment variables are currently set.
  - Therefore, all real-data connectors (SEMAS API, MOIS CSV/API, Kakao Local Geocoder, VWorld/GeoJSON boundary loader) are implemented with environment-variable configuration and graceful failure handling.
  - For deterministic offline execution, testing, and demonstration without API keys, a clearly labeled **`demo_synthetic`** dataset is generated and strictly separated from **`real`** data at the schema, file path, API metadata, and UI banner levels.

## 2. System Architecture

```text
geoaccess-ai/
├── .github/workflows/ci.yml       # Automated pytest + frontend build CI
├── .env.example                   # Environment variable template (never commit secrets)
├── .gitignore
├── pyproject.toml
├── requirements.txt
├── README.md
├── docs/
│   ├── implementation_plan.md     # This architecture & phase plan
│   ├── phase1_data_audit.md       # Data source, reference date, missing/dup rates, FP/FN audit
│   └── verification_report.md     # Phase 2–6 quantitative verification & comparison vs video
├── data/
│   ├── raw/                       # Real API / official CSV downloads (gitignored)
│   ├── demo/                      # Clearly labeled synthetic demo inputs
│   └── processed/                 # Pipeline outputs (grids, stores, accessibility metrics, reports)
├── src/geoaccess/
│   ├── config.py                  # Env-var config & CRS constants (EPSG:4326 <-> EPSG:5179)
│   ├── models.py                  # Shared schemas & DataMode ('real' | 'demo_synthetic')
│   ├── phase1_data/
│   │   ├── brand_classifier.py    # 4-brand (CU/GS25/세븐일레븐/이마트24) regex + FP/FN audit
│   │   ├── semas_client.py        # 소상공인 상가정보 API + CSV loader + Kakao geocode fallback
│   │   ├── mois_population.py     # 행정안전부 주민등록 인구 API/CSV loader
│   │   ├── spatial_sources.py     # 행정경계 & 주거용 건물 가용성 점검 및 로더
│   │   ├── validation.py          # 좌표 유효성, 중복 제거, 결측/중복률 리포트
│   │   └── demo_generator.py      # Deterministic clearly-labeled synthetic Korean demo data
│   ├── phase2_geospatial/
│   │   ├── projection.py          # EPSG:4326 <-> EPSG:5179 (Korea 2000 / Unified CS, meters)
│   │   ├── grid.py                # 250m x 250m square grid generator
│   │   └── population_allocator.py# Non-residential exclusion/downweight + household dasymetric allocation + conservation check
│   ├── phase3_accessibility/
│   │   ├── kdtree_model.py        # scipy.spatial.cKDTree nearest store (straight-line meters)
│   │   ├── metrics.py             # 100m/200m/300m exceeded population & dong pop-weighted mean
│   │   └── verification.py        # Brute-force independent verification + video benchmark diff
│   ├── phase4_optimization/
│   │   └── optimizer.py           # Candidate generation, 300m newly-covered pop & delta calculation
│   └── pipeline.py                # End-to-end CLI orchestrator recording inputs/steps/outputs/checks
├── api/
│   └── main.py                    # FastAPI REST backend + static frontend serving
├── frontend/                      # React + Vite + TypeScript + MapLibre GL JS dashboard
└── tests/
    ├── test_phase1_data.py
    ├── test_phase2_geospatial.py
    ├── test_phase3_accessibility.py
    ├── test_phase4_optimization.py
    └── test_api_integration.py
```

## 3. Core Engineering Guarantees
1. **Strict CRS Discipline**: All distance and 250m grid operations execute exclusively in **EPSG:5179** (Korea 2000 / Unified CS, meter units); GeoJSON output converts back to **EPSG:4326**.
2. **Population Conservation**: For every administrative dong, `abs(sum(grid_pop) - original_dong_pop) < 1e-6` is asserted at runtime and in `pytest`.
3. **Zero Fabricated Metrics**:
   - Synthetic demo data is tagged `data_mode="demo_synthetic"` in every JSON payload and rendered with an explicit warning badge in the UI.
   - Location optimization computes strictly spatial accessibility gains (newly covered population within threshold, mean distance reduction) and explicitly disclaims that revenue/profitability cannot be estimated without commercial sales data.
4. **Independent Verification**: Sample grids are cross-checked with brute-force Euclidean distance in EPSG:5179 and spherical Haversine distance to verify KDTree accuracy within tolerance.
