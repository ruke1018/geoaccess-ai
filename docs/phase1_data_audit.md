# Phase 1 — Data Engineering Audit Report

- **실행 시각 (UTC)**: `2026-12-25T05:28:24.599583+00:00`
- **데이터 모드**: **`demo_synthetic`**
- **경고**: DEMO_SYNTHETIC 모드 — API 키 미설정 환경에서 로컬 검증 및 시연을 위해 생성된 합성 데이터입니다. 실제 전국 상권·인구 공식 분석 결과로 해석하지 마세요.

## 1. 데이터 소스 가용성 점검
| 데이터 소스 | 실제 연동 여부 | 접근 방식 | 적용 모드 | 비고 |
|---|---|---|---|---|
| 소상공인 상가(상권)정보 (편의점) | 미연결 | SEMAS OpenAPI / CSV | `demo_synthetic` | SEMAS_API_KEY 및 SEMAS_STORES_CSV 미설정 — 명확히 표시된 demo_synthetic 모드로 대체 |
| 행정안전부 주민등록 인구 현황 | 미연결 | MOIS OpenAPI / CSV | `demo_synthetic` | MOIS_API_KEY 및 MOIS_POPULATION_CSV 미설정 — demo_synthetic 모드로 대체 |
| 행정동 경계 (Hangjeongdong Polygon) | 미연결 | ADMIN_BOUNDARY_GEOJSON / VWorld WFS | `demo_synthetic` | 로컬 행정경계 GeoJSON 및 VWORLD_API_KEY 미설정 — demo_synthetic 경계 사용 |
| 주거용 건물 및 세대수 (건축물대장/GIS건물통합정보) | 미연결 | RESIDENTIAL_BUILDINGS_GEOJSON / 건축물대장 API | `demo_synthetic` | 주거 건물 파일 및 BUILDING_API_KEY 미설정 — demo_synthetic 건물·세대 분포 사용 |

## 2. 편의점 데이터 품질 감사
- **출처**: DEMO_SYNTHETIC (테스트·데모용 합성 데이터 — 실제 전국 통계 아님)
- **기준일**: 2026-10 (SYNTHETIC_DEMO)
- **원본 행 수**: 140
- **4대 브랜드 추출 원시 건수**: 134
- **좌표 결측 건수 / 결측률**: 2 (1.49%)
- **카카오맵 보완 복구 건수**: 0
- **위경도 뒤바뀜 자동 교정**: 1
- **영역 외 오류 좌표 제거**: 1
- **중복 제거 건수 / 중복률**: 1 (0.76%)
- **고속도로 휴게소 편의점 플래그 건수**: 1
- **최종 정제 점포 수**: **130**

### 브랜드별 정제 건수
- **GS25**: 51개
- **CU**: 41개
- **세븐일레븐**: 23개
- **이마트24**: 15개

## 3. 브랜드 분류기 오탐(FP)·누락(FN) 점검
- **검증 샘플 수**: 25
- **Precision**: 1.0000 | **Recall**: 1.0000 | **F1**: 1.0000
- **False Positives (오탐)**: 0건
- **False Negatives (누락)**: 0건

## 4. 인구 데이터 품질 감사
- **출처**: DEMO_SYNTHETIC (테스트·데모용 합성 데이터 — 실제 전국 통계 아님)
- **기준일**: 2026-10 (SYNTHETIC_DEMO)
- **원본 행정동 수**: 10
- **결측치 / 결측률**: 0 (0.00%)
- **중복 행정동 / 중복률**: 0 (0.00%)
- **합계 인구**: **131,530명**
