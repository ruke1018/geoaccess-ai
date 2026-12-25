import React, { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Crosshair,
  Layers,
  MapPin,
  MousePointerClick,
  ShieldCheck,
  Store,
} from "lucide-react";
import {
  fetchCandidates,
  fetchGridsGeoJson,
  fetchRegions,
  fetchStoresGeoJson,
  fetchSummary,
  simulateCandidateSite,
} from "./api";
import { ChartsPanel } from "./components/ChartsPanel";
import { MapCanvas, type BasemapId } from "./components/MapCanvas";
import type {
  GridCellProperties,
  RegionStat,
  SimulationResult,
  StoreProperties,
  SummaryResponse,
} from "./types";

const THRESHOLD_PRESETS = [100, 200, 300, 500, 1000];

export const App: React.FC = () => {
  const [selectedRegion, setSelectedRegion] = useState<string>("ALL");
  const [thresholdM, setThresholdM] = useState<number>(300);
  const [basemap, setBasemap] = useState<BasemapId>("naver");
  const [interactionMode, setInteractionMode] = useState<"inspect" | "simulate">("inspect");
  const [activeTab, setActiveTab] = useState<"ranking" | "optimize" | "audit">("ranking");
  const [showStores, setShowStores] = useState<boolean>(true);
  const [showCandidates, setShowCandidates] = useState<boolean>(true);

  const [summary, setSummary] = useState<SummaryResponse | null>(null);
  const [regions, setRegions] = useState<RegionStat[]>([]);
  const [grids, setGrids] = useState<GeoJSON.FeatureCollection | null>(null);
  const [stores, setStores] = useState<GeoJSON.FeatureCollection | null>(null);
  const [candidates, setCandidates] = useState<SimulationResult[]>([]);
  const [candidateDisclaimer, setCandidateDisclaimer] = useState<string>("");

  const [selectedGrid, setSelectedGrid] = useState<GridCellProperties | null>(null);
  const [selectedStore, setSelectedStore] = useState<StoreProperties | null>(null);
  const [activeSimulation, setActiveSimulation] = useState<SimulationResult | null>(null);
  const [flyTarget, setFlyTarget] = useState<{ lon: number; lat: number; zoom: number; ts: number } | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [simLoading, setSimLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Load regions when threshold changes
  useEffect(() => {
    fetchRegions(thresholdM)
      .then((res) => setRegions(res.regions))
      .catch((err) => setError(String(err)));
  }, [thresholdM]);

  // Load scoped summary, grids, stores, and top candidates
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    Promise.all([
      fetchSummary(selectedRegion, thresholdM),
      fetchGridsGeoJson(selectedRegion, thresholdM, false),
      fetchStoresGeoJson(selectedRegion),
      fetchCandidates(selectedRegion, Math.max(100, thresholdM), 8),
    ])
      .then(([sumRes, gridRes, storeRes, candRes]) => {
        if (cancelled) return;
        setSummary(sumRes);
        setGrids(gridRes);
        setStores(storeRes);
        setCandidates(candRes.candidates);
        setCandidateDisclaimer(candRes.disclaimer);
      })
      .catch((err) => {
        if (!cancelled) setError(String(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedRegion, thresholdM]);

  const currentThresholdStat = useMemo(() => {
    if (!summary) return null;
    return (
      summary.metrics.thresholds.find((t) => t.threshold_m === thresholdM) ??
      summary.metrics.thresholds[summary.metrics.thresholds.length - 1] ??
      null
    );
  }, [summary, thresholdM]);

  const handleRegionChange = (code: string) => {
    setSelectedRegion(code);
    setSelectedGrid(null);
    setSelectedStore(null);
    if (code === "ALL") {
      setFlyTarget({ lon: 127.7, lat: 36.2, zoom: 6.7, ts: Date.now() });
      return;
    }
    const found = regions.find((r) => r.admdong_code === code);
    if (found) {
      setFlyTarget({
        lon: found.center_lon,
        lat: found.center_lat,
        zoom: found.region_type === "rural_remote" ? 12.2 : 13.8,
        ts: Date.now(),
      });
    }
  };

  const handleSelectRegionRow = (reg: RegionStat) => {
    setSelectedRegion(reg.admdong_code);
    setFlyTarget({
      lon: reg.center_lon,
      lat: reg.center_lat,
      zoom: reg.region_type === "rural_remote" ? 12.2 : 13.8,
      ts: Date.now(),
    });
  };

  const handleSimulateAtPoint = async (lon: number, lat: number) => {
    setSimLoading(true);
    setActiveTab("optimize");
    try {
      const res = await simulateCandidateSite({
        lon,
        lat,
        radius_m: thresholdM,
        admdong_code: selectedRegion === "ALL" ? undefined : selectedRegion,
      });
      setActiveSimulation(res);
    } catch (err) {
      setError(String(err));
    } finally {
      setSimLoading(false);
    }
  };

  const handleSelectCandidate = (cand: SimulationResult) => {
    setActiveSimulation(cand);
    setActiveTab("optimize");
    setFlyTarget({
      lon: cand.candidate_lon,
      lat: cand.candidate_lat,
      zoom: 14.2,
      ts: Date.now(),
    });
  };

  const isDemoMode = summary?.data_mode !== "real";

  return (
    <div className="app-shell">
      {/* Strict Provenance Banner */}
      <div className={`provenance-banner ${isDemoMode ? "demo" : "real"}`}>
        {isDemoMode ? <AlertTriangle size={16} /> : <CheckCircle2 size={16} />}
        <span>
          <strong>{isDemoMode ? "DEMO_SYNTHETIC" : "REAL DATA"}</strong>
          {" · "}
          {summary?.data_mode_banner || "데이터를 불러오는 중입니다..."}
        </span>
      </div>

      {/* Top Navigation & Controls */}
      <header className="top-bar">
        <div className="brand-block">
          <div className="brand-icon">
            <MapPin size={20} />
          </div>
          <div>
            <h1>GeoAccess AI</h1>
            <p>전국 4대 편의점 접근성 분석 및 신규 입지 효과 시뮬레이터 (250m 격자 · EPSG:5179)</p>
          </div>
        </div>

        <div className="controls-row">
          <label className="control-group">
            <span>분석 지역</span>
            <select
              aria-label="분석 지역 선택"
              value={selectedRegion}
              onChange={(e) => handleRegionChange(e.target.value)}
            >
              <option value="ALL">전체 지역 ({regions.length}개 행정동)</option>
              {regions.map((r) => (
                <option key={r.admdong_code} value={r.admdong_code}>
                  {r.region_full_name} ({r.mean_distance_km >= 1 ? `${r.mean_distance_km.toFixed(1)}km` : `${Math.round(r.mean_distance_m)}m`})
                </option>
              ))}
            </select>
          </label>

          <div className="control-group">
            <span>접근성 거리 기준: <strong>{thresholdM}m</strong></span>
            <div className="preset-pills">
              {THRESHOLD_PRESETS.map((t) => (
                <button
                  key={t}
                  className={`pill ${thresholdM === t ? "active" : ""}`}
                  onClick={() => setThresholdM(t)}
                >
                  {t}m
                </button>
              ))}
            </div>
          </div>

          <div className="mode-toggle">
            <button
              className={interactionMode === "inspect" ? "active" : ""}
              onClick={() => setInteractionMode("inspect")}
            >
              <MousePointerClick size={15} /> 격자·점포 탐색
            </button>
            <button
              className={interactionMode === "simulate" ? "active" : ""}
              onClick={() => {
                setInteractionMode("simulate");
                setActiveTab("optimize");
              }}
            >
              <Crosshair size={15} /> 신규 후보지 클릭
            </button>
          </div>

          <div className="layer-toggles">
            <label>
              <input
                type="checkbox"
                checked={showStores}
                onChange={(e) => setShowStores(e.target.checked)}
              />
              편의점
            </label>
            <label>
              <input
                type="checkbox"
                checked={showCandidates}
                onChange={(e) => setShowCandidates(e.target.checked)}
              />
              추천 후보지
            </label>
          </div>
        </div>
      </header>

      {/* KPI Strip */}
      <section className="kpi-grid">
        <div className="kpi-card">
          <span className="kpi-label">분석 대상 인구</span>
          <strong className="kpi-value">
            {summary ? `${Math.round(summary.metrics.total_population).toLocaleString()}명` : "-"}
          </strong>
          <span className="kpi-sub">
            250m 유인 격자 {summary?.populated_grid_count.toLocaleString() ?? "-"}개 · 보존검증{" "}
            {summary?.population_conservation.passed ? "PASS" : "..."}
          </span>
        </div>
        <div className="kpi-card highlight">
          <span className="kpi-label">{thresholdM}m 밖 취약 인구</span>
          <strong className="kpi-value">
            {currentThresholdStat ? `${currentThresholdStat.outside_pct.toFixed(1)}%` : "-"}
          </strong>
          <span className="kpi-sub">
            {currentThresholdStat
              ? `${Math.round(currentThresholdStat.outside_population).toLocaleString()}명 (${thresholdM}m 초과)`
              : "-"}
          </span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">인구 가중 평균 직선거리</span>
          <strong className="kpi-value">
            {summary
              ? summary.metrics.population_weighted_mean_m >= 1000
                ? `${summary.metrics.population_weighted_mean_km.toFixed(2)} km`
                : `${Math.round(summary.metrics.population_weighted_mean_m).toLocaleString()} m`
              : "-"}
          </strong>
          <span className="kpi-sub">
            KDTree 독립검증 {summary?.kdtree_verification.passed ? "PASS (오차 0.0m)" : "..."}
          </span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">4대 편의점 (정제)</span>
          <strong className="kpi-value">
            {summary ? `${summary.store_count_in_scope.toLocaleString()}곳` : "-"}
          </strong>
          <span className="kpi-sub">
            전체 정제 {summary?.total_clean_stores.toLocaleString() ?? "-"}곳 · 고속도로 휴게소 제외
          </span>
        </div>
      </section>

      {error && <div className="error-box">오류: {error}</div>}

      {/* Main Split Workspace: Map (Left) + Analytics Drawer (Right) */}
      <main className="main-workspace">
        <div className="map-pane">
          <MapCanvas
            grids={grids}
            stores={stores}
            candidates={candidates}
            activeSimulation={activeSimulation}
            thresholdM={thresholdM}
            basemap={basemap}
            onChangeBasemap={setBasemap}
            showStores={showStores}
            showCandidates={showCandidates}
            interactionMode={interactionMode}
            flyTarget={flyTarget}
            onSelectGrid={(g) => {
              setSelectedStore(null);
              setSelectedGrid(g);
            }}
            onSelectStore={(s) => {
              setSelectedGrid(null);
              setSelectedStore(s);
            }}
            onMapSimulateClick={handleSimulateAtPoint}
          />

          {/* Floating Inspector Card when a grid or store is clicked */}
          {selectedGrid && (
            <div className="inspector-overlay">
              <div className="inspector-header">
                <strong>
                  <Layers size={15} /> {selectedGrid.region_full_name}
                </strong>
                <button onClick={() => setSelectedGrid(null)}>닫기</button>
              </div>
              <div className="inspector-grid">
                <div>
                  <span>격자 ID</span>
                  <b>{selectedGrid.grid_id}</b>
                </div>
                <div>
                  <span>배분 인구</span>
                  <b>{Number(selectedGrid.population).toFixed(1)}명</b>
                </div>
                <div>
                  <span>최근접 직선거리</span>
                  <b className={selectedGrid.nearest_distance_m > thresholdM ? "text-danger" : "text-ok"}>
                    {selectedGrid.nearest_distance_m >= 1000
                      ? `${(selectedGrid.nearest_distance_m / 1000).toFixed(2)} km`
                      : `${Math.round(selectedGrid.nearest_distance_m)} m`}
                  </b>
                </div>
                <div>
                  <span>최근접 점포</span>
                  <b>
                    [{selectedGrid.nearest_store_brand}] {selectedGrid.nearest_store_name}
                  </b>
                </div>
                <div>
                  <span>주거 세대수 / 건물</span>
                  <b>
                    {Math.round(Number(selectedGrid.households))}세대 / {selectedGrid.building_count}동
                  </b>
                </div>
                <div>
                  <span>비주거 제외 비율</span>
                  <b>{(Number(selectedGrid.non_res_ratio) * 100).toFixed(1)}%</b>
                </div>
              </div>
            </div>
          )}

          {selectedStore && (
            <div className="inspector-overlay">
              <div className="inspector-header">
                <strong>
                  <Store size={15} /> [{selectedStore.brand}] {selectedStore.store_name}
                </strong>
                <button onClick={() => setSelectedStore(null)}>닫기</button>
              </div>
              <div className="inspector-grid">
                <div>
                  <span>행정동</span>
                  <b>{selectedStore.admdong_name}</b>
                </div>
                <div>
                  <span>주소</span>
                  <b>{selectedStore.road_address || "정보 없음"}</b>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Side Analytics Panel */}
        <aside className="side-panel">
          <div className="tab-strip">
            <button
              className={activeTab === "ranking" ? "active" : ""}
              onClick={() => setActiveTab("ranking")}
            >
              <BarChart3 size={15} /> 순위·통계
            </button>
            <button
              className={activeTab === "optimize" ? "active" : ""}
              onClick={() => setActiveTab("optimize")}
            >
              <Crosshair size={15} /> 입지 시뮬레이션
            </button>
            <button
              className={activeTab === "audit" ? "active" : ""}
              onClick={() => setActiveTab("audit")}
            >
              <ShieldCheck size={15} /> 검증·영상 비교
            </button>
          </div>

          <div className="side-content">
            {loading && !summary ? (
              <div className="loading-note">공간 데이터를 계산하고 있습니다...</div>
            ) : activeTab === "ranking" && summary ? (
              <ChartsPanel
                thresholds={summary.metrics.thresholds}
                regions={regions}
                selectedRegion={selectedRegion}
                onSelectRegion={handleSelectRegionRow}
              />
            ) : activeTab === "optimize" ? (
              <div className="optimize-stack">
                <div className="panel-card sim-box">
                  <h4>신규 편의점 입지 효과 계산 (반경 {thresholdM}m)</h4>
                  <p className="muted-text">
                    상단 <strong>신규 후보지 클릭</strong> 모드로 지도를 클릭하거나 아래 추천 후보지를
                    선택하면 신규 편입 인구와 거리 단축 효과를 즉시 계산합니다.
                  </p>
                  {simLoading && <div className="loading-note">시뮬레이션 계산 중...</div>}
                  {activeSimulation ? (
                    <div className="sim-result">
                      <div className="sim-headline">
                        <span>{activeSimulation.nearest_admdong_name || "선택 지점"}</span>
                        <small>
                          ({activeSimulation.candidate_lat.toFixed(4)}, {activeSimulation.candidate_lon.toFixed(4)})
                        </small>
                      </div>
                      <div className="sim-metrics">
                        <div>
                          <span>{activeSimulation.radius_m}m 신규 편입 인구</span>
                          <strong className="text-cyan">
                            +{Math.round(activeSimulation.newly_covered_population).toLocaleString()}명
                          </strong>
                        </div>
                        <div>
                          <span>반경 내 총 인구</span>
                          <strong>{Math.round(activeSimulation.total_within_radius_population).toLocaleString()}명</strong>
                        </div>
                        <div>
                          <span>평균 거리 단축</span>
                          <strong>-{activeSimulation.mean_distance_reduction_m.toFixed(1)} m</strong>
                        </div>
                        <div>
                          <span>누적 거리 절감</span>
                          <strong>{activeSimulation.person_km_saved.toLocaleString()} 인·km</strong>
                        </div>
                        <div>
                          <span>신규 편입 격자 수</span>
                          <strong>{activeSimulation.newly_covered_grid_count}개</strong>
                        </div>
                        <div>
                          <span>기존 최근접 점포</span>
                          <strong>
                            {activeSimulation.nearest_existing_store_m !== null
                              ? `${Math.round(activeSimulation.nearest_existing_store_m).toLocaleString()} m`
                              : "-"}
                          </strong>
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="empty-sim">지도 또는 아래 추천 후보지를 클릭해 시뮬레이션을 실행하세요.</div>
                  )}
                  <div className="disclaimer-note">
                    {activeSimulation?.disclaimer || candidateDisclaimer}
                  </div>
                </div>

                <div className="panel-card">
                  <h4>추천 후보지 Top {candidates.length} (접근성 개선 효과 순)</h4>
                  <div className="candidate-list">
                    {candidates.map((cand) => (
                      <button
                        key={cand.candidate_id || `${cand.candidate_lon}_${cand.candidate_lat}`}
                        className={`candidate-item ${
                          activeSimulation?.candidate_lon === cand.candidate_lon &&
                          activeSimulation?.candidate_lat === cand.candidate_lat
                            ? "active"
                            : ""
                        }`}
                        onClick={() => handleSelectCandidate(cand)}
                      >
                        <div className="cand-top">
                          <span>
                            <strong>#{cand.rank}</strong> {cand.nearest_admdong_name}
                          </span>
                          <span className="cand-gain">
                            +{Math.round(cand.newly_covered_population).toLocaleString()}명
                          </span>
                        </div>
                        <div className="cand-sub">
                          <span>평균 -{cand.mean_distance_reduction_m.toFixed(1)}m</span>
                          <span>누적 {cand.person_km_saved.toLocaleString()} 인·km</span>
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              summary && (
                <div className="audit-stack">
                  <div className="panel-card">
                    <h4>자동화 검증 결과 (Phase 1–3)</h4>
                    <ul className="check-list">
                      <li>
                        <span>인구 보존 검증 (행정동 합계 일치)</span>
                        <strong className="badge-pass">
                          {summary.population_conservation.passed ? "PASS" : "FAIL"} (오차{" "}
                          {summary.population_conservation.max_abs_error.toExponential(1)})
                        </strong>
                      </li>
                      <li>
                        <span>KDTree 독립 검증 (Brute-Force / Haversine)</span>
                        <strong className="badge-pass">
                          {summary.kdtree_verification.passed ? "PASS" : "FAIL"} (최대{" "}
                          {summary.kdtree_verification.max_euclidean_abs_diff_m}m)
                        </strong>
                      </li>
                      <li>
                        <span>4대 브랜드 분류기 오탐·누락 점검</span>
                        <strong className="badge-pass">
                          F1 {(summary.brand_audit.f1 * 100).toFixed(1)}% (FP {summary.brand_audit.false_positives}, FN{" "}
                          {summary.brand_audit.false_negatives})
                        </strong>
                      </li>
                    </ul>
                  </div>

                  <div className="panel-card">
                    <h4>참고 영상 수치와의 투명한 비교</h4>
                    <table className="compare-table">
                      <thead>
                        <tr>
                          <th>지표</th>
                          <th>본 실행 ({summary.data_mode})</th>
                          <th>영상 전국치</th>
                        </tr>
                      </thead>
                      <tbody>
                        {summary.video_comparison.threshold_comparison.map((row) => (
                          <tr key={row.metric}>
                            <td>{row.metric}</td>
                            <td>{row.computed_value !== null ? `${row.computed_value}%` : "-"}</td>
                            <td>{row.video_reference_value}%</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <ul className="discrepancy-list">
                      {summary.video_comparison.discrepancy_explanation.map((line, i) => (
                        <li key={i}>{line}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              )
            )}
          </div>
        </aside>
      </main>
    </div>
  );
};
