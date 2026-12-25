# GeoAccess AI

**전국 생활 인프라 접근성 분석 및 최적 입지 추천 플랫폼**

전국 4대 편의점(CU·GS25·세븐일레븐·이마트24) 위치와 인구 공간 데이터를 250m 정사각형 격자(`EPSG:5179`)로 결합해 최근접 편의점 직선거리, 접근성 취약 인구(100m/200m/300m+ 초과), 지역별 접근성 격차를 산출하고, MapLibre GL JS 인터랙티브 지도 위에서 신규 편의점 후보지 개설 시 접근성 개선 효과를 시뮬레이션하는 End-to-End 공간 데이터 플랫폼입니다.

> **데이터 모드 구분 원칙 (Rule 3 & 4)**
> - `real` 모드: 공공데이터포털(소상공인 상가정보, 행정안전부 주민등록 인구), 카카오맵 로컬 API, 행정동 경계 및 주거 건물 GeoJSON을 연결해 분석합니다.
> - `demo_synthetic` 모드: API 키 없이도 전체 파이프라인·지도·입지 시뮬레이션·자동화 테스트를 100% 로컬 재현할 수 있도록 생성한 **명시적 합성 데모 데이터**입니다. 모든 API 응답(`data_mode: "demo_synthetic"`), 감사 리포트, 대시보드 상단 배너에 데모 데이터임이 명시되며 실제 전국 공식 통계로 표기하지 않습니다.

---

## 1. 아키텍처 및 Phase 구성

```text
geoaccess-ai/
├── src/geoaccess/
│   ├── config.py                    # 환경변수 관리 (.env, API 키 비노출), EPSG:5179 설정
│   ├── models.py                    # DataMode ('real' | 'demo_synthetic') 및 감사 스키마
│   ├── phase1_data/                 # Phase 1: SEMAS/MOIS/Kakao 커넥터, 4대 브랜드 분류 & FP/FN 감사, 검증
│   ├── phase2_geospatial/           # Phase 2: EPSG:5179 투영, 250m 격자, 비주거 제외, 세대수 비례 인구 배분 & 보존 검증
│   ├── phase3_accessibility/        # Phase 3: cKDTree 최근접 거리, 100/200/300m 집계, Brute-Force/Haversine 독립 검증
│   ├── phase4_optimization/         # Phase 4: 신규 후보지 생성 및 반경 내 신규 편입 인구·거리 단축 시뮬레이션
│   └── pipeline.py                  # Phase 1~4 통합 실행 및 감사/검증 리포트 자동 생성
├── api/main.py                      # FastAPI REST 백엔드 + 빌드된 프론트엔드 서빙
├── frontend/                        # Phase 5: React + TypeScript + Vite + MapLibre GL JS 대시보드
├── tests/                           # Phase 6: pytest 단위 테스트 + FastAPI 통합 테스트 (14 tests)
├── docs/                            # 구현 계획, Phase 1 데이터 감사 리포트, 검증 및 영상 비교 리포트
└── .github/workflows/ci.yml         # GitHub Actions 자동 테스트 & 프론트엔드 빌드 CI
```

---

## 2. 로컬 설치 및 실행 방법

### 사전 요구사항
- Python 3.10+ (검증 환경: Python 3.12)
- Node.js 20+ (`npm`)

### 1) Python 의존성 설치 및 파이프라인 실행
```bash
pip install -r requirements.txt

# 데모 데이터(명시적 demo_synthetic 모드)로 Phase 1~4 파이프라인 실행
# PowerShell: $env:PYTHONPATH="src"; python -m geoaccess.pipeline --mode demo_synthetic
PYTHONPATH=src python -m geoaccess.pipeline --mode demo_synthetic
```

실제 공공데이터 API/파일로 실행하려면 `.env.example`을 `.env`로 복사한 뒤 키 또는 로컬 파일 경로를 입력하고 `--mode real`로 실행합니다.
```bash
cp .env.example .env
# .env에 SEMAS_API_KEY, MOIS_API_KEY, KAKAO_REST_API_KEY 또는 로컬 CSV/GeoJSON 경로 설정
PYTHONPATH=src python -m geoaccess.pipeline --mode real
```

### 2) 프론트엔드 빌드 및 서버 실행
```bash
cd frontend
npm install
npm run build
cd ..

# FastAPI + 빌드된 MapLibre 대시보드 통합 실행 (http://127.0.0.1:8000)
uvicorn api.main:app --host 127.0.0.1 --port 8000
```
개발 모드(HMR)로 프론트엔드를 별도 실행하려면 백엔드를 `8000` 포트에 띄운 뒤 `frontend/`에서 `npm run dev`를 실행합니다(`http://localhost:5173`).

### 3) 자동화 테스트 실행
```bash
# PowerShell: $env:PYTHONPATH="src"; pytest -v
PYTHONPATH=src pytest -v
```

---

## 3. 데이터 출처 및 방법론

| 항목 | 실제 연동 대상 출처 | 처리 방식 |
|---|---|---|
| 편의점 위치 | 소상공인시장진흥공단 상가(상권)정보 API (`indsSclsCd=G20405`) / CSV | 4대 브랜드(CU·GS25·세븐일레븐·이마트24) 정규식 분류, 오탐·누락 벤치마크 감사(F1=1.0), 좌표 누락 시 카카오맵 키워드 검색 보완, 위경도 뒤바뀜 교정, 동일 브랜드 25m 이내 중복 제거, 고속도로 휴게소 플래그 처리 |
| 인구 데이터 | 행정안전부 주민등록 인구 및 세대현황 API / CSV | 행정동 10자리 코드 정규화, 결측·중복 감사 |
| 공간 기준 및 격자 | 행정동 경계 GeoJSON + 주거 건물/세대수 + 비주거 시설 구역 | 모든 거리·면적 연산을 **EPSG:5179 (Korea 2000 / Unified CS, 미터 단위)** 로 통일, 250m 정사각형 격자 생성, 비주거 구역 제외/가중치 축소 후 세대수 비례 인구 배분, **행정동별 배분 합계 == 원본 인구 (`max_abs_error < 1e-6`) 검증** |
| 최근접 거리 모델 | `scipy.spatial.cKDTree` | 격자 중심점에서 가장 가까운 4대 편의점(휴게소 제외)까지 직선거리(m) 산출 + 표본 Brute-Force(EPSG:5179) 및 WGS84 Haversine 독립 교차 검증 |
| 신규 입지 시뮬레이션 | 후보 좌표 (`lon`, `lat`, `radius_m`) | 신규 점포 개설 시 반경(기본 300m) 내 신규 편입 인구, 평균 거리 단축(m), 누적 거리 절감(인·km) 계산 |

상세 감사 및 검증 수치는 자동 생성되는 [docs/phase1_data_audit.md](docs/phase1_data_audit.md)와 [docs/verification_report.md](docs/verification_report.md)를 참고하세요.

---

## 4. 주요 한계 및 주의사항

1. **직선거리 기준**: 보행 도로망·지형 경사·하천/철도 단절이 반영되지 않은 유클리드 직선거리 기준입니다.
2. **주민등록 인구 기준**: 주간 유동인구, 직장인 체류인구, 관광객 수요가 반영되지 않았습니다.
3. **영업시간 미반영**: 24시간 운영 여부 및 심야 휴점 시간은 반영되지 않았습니다.
4. **4대 브랜드 한정**: 농협 하나로마트, 동네 슈퍼, 개인 편의점은 집계에서 제외했습니다.
5. **매출·수익성 비추정**: 입지 최적화 모듈은 공간 접근성 개선 효과(신규 편입 인구 및 거리 단축)만 계산하며, 별도의 카드 매출·임대료 데이터 없이 예상 매출이나 수익성을 추정·제시하지 않습니다.
6. **데모 모드와 참고 영상 수치 차이**: API 키 미설정 환경의 `demo_synthetic` 모드는 10개 대표 행정동(130개 정제 점포) 합성 데이터이므로, 참고 영상(`zYTt257ELc0`)의 전국 전수 53,433개 매장 수치와 직접 비교할 수 없으며 대시보드와 리포트에 그 차이를 투명하게 명시합니다.
