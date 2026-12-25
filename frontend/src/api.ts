import type {
  CandidatesResponse,
  RegionsResponse,
  SimulationResult,
  SummaryResponse,
} from "./types";

const API_BASE = import.meta.env.VITE_API_BASE || "";

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, init);
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`API ${res.status}: ${detail}`);
  }
  return (await res.json()) as T;
}

export function fetchSummary(admdongCode: string, thresholdM: number): Promise<SummaryResponse> {
  const qs = new URLSearchParams({ threshold_m: String(thresholdM) });
  if (admdongCode && admdongCode !== "ALL") {
    qs.set("admdong_code", admdongCode);
  }
  return fetchJson<SummaryResponse>(`/api/summary?${qs.toString()}`);
}

export function fetchRegions(thresholdM: number): Promise<RegionsResponse> {
  return fetchJson<RegionsResponse>(`/api/regions?threshold_m=${thresholdM}`);
}

export function fetchGridsGeoJson(
  admdongCode: string,
  thresholdM: number,
  onlyPopulated = false
): Promise<GeoJSON.FeatureCollection> {
  const qs = new URLSearchParams({
    threshold_m: String(thresholdM),
    only_populated: String(onlyPopulated),
  });
  if (admdongCode && admdongCode !== "ALL") {
    qs.set("admdong_code", admdongCode);
  }
  return fetchJson<GeoJSON.FeatureCollection>(`/api/grids?${qs.toString()}`);
}

export function fetchStoresGeoJson(admdongCode: string): Promise<GeoJSON.FeatureCollection> {
  const qs = new URLSearchParams({ include_highway: "false" });
  if (admdongCode && admdongCode !== "ALL") {
    qs.set("admdong_code", admdongCode);
  }
  return fetchJson<GeoJSON.FeatureCollection>(`/api/stores?${qs.toString()}`);
}

export function fetchCandidates(
  admdongCode: string,
  radiusM: number,
  topK = 8
): Promise<CandidatesResponse> {
  const qs = new URLSearchParams({
    radius_m: String(radiusM),
    top_k: String(topK),
  });
  if (admdongCode && admdongCode !== "ALL") {
    qs.set("admdong_code", admdongCode);
  }
  return fetchJson<CandidatesResponse>(`/api/candidates?${qs.toString()}`);
}

export function simulateCandidateSite(payload: {
  lon: number;
  lat: number;
  radius_m: number;
  admdong_code?: string;
}): Promise<SimulationResult> {
  return fetchJson<SimulationResult>("/api/optimize/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}
