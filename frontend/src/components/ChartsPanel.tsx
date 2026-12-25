import React from "react";
import type { RegionStat, ThresholdItem } from "../types";

interface ChartsPanelProps {
  thresholds: ThresholdItem[];
  regions: RegionStat[];
  selectedRegion: string;
  onSelectRegion: (region: RegionStat) => void;
}

export const ChartsPanel: React.FC<ChartsPanelProps> = ({
  thresholds,
  regions,
  selectedRegion,
  onSelectRegion,
}) => {
  const maxKm = Math.max(...regions.map((r) => r.mean_distance_km), 1);

  return (
    <div className="charts-stack">
      <div className="panel-card">
        <h4>거리 기준별 접근성 취약 인구 비율</h4>
        <div className="bar-list">
          {thresholds.map((t) => (
            <div key={t.threshold_m} className="bar-row">
              <div className="bar-label-row">
                <span>{t.threshold_m.toLocaleString()}m 밖</span>
                <strong>
                  {t.outside_pct.toFixed(1)}% ({Math.round(t.outside_population).toLocaleString()}명)
                </strong>
              </div>
              <div className="bar-track">
                <div
                  className="bar-fill amber"
                  style={{ width: `${Math.min(100, Math.max(1, t.outside_pct))}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="panel-card">
        <h4>행정동별 인구 가중 평균거리 순위 (클릭 시 지도 이동)</h4>
        <div className="region-rank-list">
          {regions.map((reg, idx) => {
            const pct = Math.min(100, (reg.mean_distance_km / maxKm) * 100);
            const active = selectedRegion === reg.admdong_code;
            return (
              <button
                key={reg.admdong_code}
                className={`rank-item ${active ? "active" : ""}`}
                onClick={() => onSelectRegion(reg)}
              >
                <div className="rank-head">
                  <span className="rank-title">
                    <span className="rank-num">{idx + 1}</span>
                    {reg.region_full_name}
                    {reg.is_island && <span className="tag-island">섬</span>}
                  </span>
                  <span className="rank-val">
                    {reg.mean_distance_km >= 1
                      ? `${reg.mean_distance_km.toFixed(2)} km`
                      : `${Math.round(reg.mean_distance_m)} m`}
                  </span>
                </div>
                <div className="bar-track compact">
                  <div
                    className={`bar-fill ${reg.mean_distance_m > 1000 ? "red" : reg.mean_distance_m > 300 ? "orange" : "green"}`}
                    style={{ width: `${Math.max(2, pct)}%` }}
                  />
                </div>
                <div className="rank-sub">
                  <span>인구 {Math.round(reg.population).toLocaleString()}명</span>
                  <span>
                    {reg.threshold_m}m 밖 {reg.outside_threshold_pct.toFixed(1)}%
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
};
