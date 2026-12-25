import React, { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import type { GridCellProperties, SimulationResult, StoreProperties } from "../types";

export type BasemapId = "naver" | "google" | "kakao" | "google_sat" | "osm";

export const BASEMAP_OPTIONS: Array<{ id: BasemapId; label: string }> = [
  { id: "naver", label: "네이버지도" },
  { id: "google", label: "구글지도" },
  { id: "kakao", label: "다음지도" },
  { id: "google_sat", label: "구글위성" },
  { id: "osm", label: "OSM" },
];

export interface MapCanvasProps {
  grids: GeoJSON.FeatureCollection | null;
  stores: GeoJSON.FeatureCollection | null;
  candidates: SimulationResult[];
  activeSimulation: SimulationResult | null;
  thresholdM: number;
  basemap: BasemapId;
  onChangeBasemap: (bm: BasemapId) => void;
  showStores: boolean;
  showCandidates: boolean;
  interactionMode: "inspect" | "simulate";
  flyTarget: { lon: number; lat: number; zoom: number; ts: number } | null;
  onSelectGrid: (props: GridCellProperties) => void;
  onSelectStore: (props: StoreProperties) => void;
  onMapSimulateClick: (lon: number, lat: number) => void;
}

const API_BASE = import.meta.env.VITE_API_BASE || "";

const BASEMAP_LAYER_IDS: Record<BasemapId, string> = {
  naver: "basemap-layer-naver",
  google: "basemap-layer-google",
  kakao: "basemap-layer-kakao",
  google_sat: "basemap-layer-google-sat",
  osm: "basemap-layer-osm",
};

function buildMultiBasemapStyle(initialBasemap: BasemapId): maplibregl.StyleSpecification {
  const vis = (id: BasemapId): "visible" | "none" =>
    id === initialBasemap ? "visible" : "none";

  return {
    version: 8,
    sources: {
      "basemap-naver": {
        type: "raster",
        tiles: [`${API_BASE}/api/tiles/naver/{z}/{x}/{y}.jpg`],
        tileSize: 256,
        attribution: "&copy; NAVER Corp.",
      },
      "basemap-google": {
        type: "raster",
        tiles: [
          "https://mt0.google.com/vt/lyrs=m&hl=ko&x={x}&y={y}&z={z}",
          "https://mt1.google.com/vt/lyrs=m&hl=ko&x={x}&y={y}&z={z}",
          "https://mt2.google.com/vt/lyrs=m&hl=ko&x={x}&y={y}&z={z}",
          "https://mt3.google.com/vt/lyrs=m&hl=ko&x={x}&y={y}&z={z}",
        ],
        tileSize: 256,
        attribution: "&copy; Google Maps",
      },
      "basemap-kakao": {
        type: "raster",
        tiles: [`${API_BASE}/api/tiles/kakao/{z}/{x}/{y}.png`],
        tileSize: 256,
        attribution: "&copy; Kakao / Daum Map",
      },
      "basemap-google-sat": {
        type: "raster",
        tiles: [
          "https://mt0.google.com/vt/lyrs=y&hl=ko&x={x}&y={y}&z={z}",
          "https://mt1.google.com/vt/lyrs=y&hl=ko&x={x}&y={y}&z={z}",
          "https://mt2.google.com/vt/lyrs=y&hl=ko&x={x}&y={y}&z={z}",
          "https://mt3.google.com/vt/lyrs=y&hl=ko&x={x}&y={y}&z={z}",
        ],
        tileSize: 256,
        attribution: "&copy; Google Satellite",
      },
      "basemap-osm": {
        type: "raster",
        tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
        tileSize: 256,
        attribution: "&copy; OpenStreetMap contributors",
      },
    },
    layers: [
      {
        id: "background-base",
        type: "background",
        paint: {
          "background-color": "#0f172a",
        },
      },
      {
        id: BASEMAP_LAYER_IDS.naver,
        type: "raster",
        source: "basemap-naver",
        layout: { visibility: vis("naver") },
        minzoom: 0,
        maxzoom: 20,
      },
      {
        id: BASEMAP_LAYER_IDS.google,
        type: "raster",
        source: "basemap-google",
        layout: { visibility: vis("google") },
        minzoom: 0,
        maxzoom: 20,
      },
      {
        id: BASEMAP_LAYER_IDS.kakao,
        type: "raster",
        source: "basemap-kakao",
        layout: { visibility: vis("kakao") },
        minzoom: 0,
        maxzoom: 19,
      },
      {
        id: BASEMAP_LAYER_IDS.google_sat,
        type: "raster",
        source: "basemap-google-sat",
        layout: { visibility: vis("google_sat") },
        minzoom: 0,
        maxzoom: 20,
      },
      {
        id: BASEMAP_LAYER_IDS.osm,
        type: "raster",
        source: "basemap-osm",
        layout: { visibility: vis("osm") },
        minzoom: 0,
        maxzoom: 19,
      },
    ],
  };
}

function createCirclePolygon(lon: number, lat: number, radiusM: number, steps = 64): GeoJSON.Feature {
  const coords: [number, number][] = [];
  const earthRadius = 6371008.8;
  const latRad = (lat * Math.PI) / 180;
  for (let i = 0; i <= steps; i++) {
    const angle = (i / steps) * 2 * Math.PI;
    const dx = radiusM * Math.cos(angle);
    const dy = radiusM * Math.sin(angle);
    const dLat = (dy / earthRadius) * (180 / Math.PI);
    const dLon = (dx / (earthRadius * Math.cos(latRad))) * (180 / Math.PI);
    coords.push([lon + dLon, lat + dLat]);
  }
  return {
    type: "Feature",
    properties: { radius_m: radiusM },
    geometry: {
      type: "Polygon",
      coordinates: [coords],
    },
  };
}

export const MapCanvas: React.FC<MapCanvasProps> = ({
  grids,
  stores,
  candidates,
  activeSimulation,
  thresholdM,
  basemap,
  onChangeBasemap,
  showStores,
  showCandidates,
  interactionMode,
  flyTarget,
  onSelectGrid,
  onSelectStore,
  onMapSimulateClick,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const loadedRef = useRef(false);

  const modeRef = useRef(interactionMode);
  modeRef.current = interactionMode;
  const onSelectGridRef = useRef(onSelectGrid);
  onSelectGridRef.current = onSelectGrid;
  const onSelectStoreRef = useRef(onSelectStore);
  onSelectStoreRef.current = onSelectStore;
  const onSimulateRef = useRef(onMapSimulateClick);
  onSimulateRef.current = onMapSimulateClick;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: buildMultiBasemapStyle(basemap),
      center: [127.0365, 37.5005],
      zoom: 13.5,
      attributionControl: { compact: true },
    });
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    map.addControl(new maplibregl.ScaleControl({ maxWidth: 120, unit: "metric" }), "bottom-left");

    map.on("load", () => {
      loadedRef.current = true;

      map.addSource("grids", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addSource("stores", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addSource("candidates", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addSource("sim-radius", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addSource("sim-point", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      // 250m grid fill layer colored by straight-line nearest convenience store distance
      map.addLayer({
        id: "grids-fill",
        type: "fill",
        source: "grids",
        paint: {
          "fill-color": [
            "interpolate",
            ["linear"],
            ["get", "nearest_distance_m"],
            0,
            "#10b981",
            100,
            "#22c55e",
            200,
            "#eab308",
            300,
            "#f97316",
            1000,
            "#ef4444",
            5000,
            "#991b1b",
          ],
          "fill-opacity": [
            "case",
            [">", ["get", "population"], 0],
            0.52,
            0.14,
          ],
        },
      });

      // Highlight outline for populated cells exceeding selected threshold
      map.addLayer({
        id: "grids-outline",
        type: "line",
        source: "grids",
        paint: {
          "line-color": [
            "case",
            ["all", [">", ["get", "population"], 0], [">", ["get", "nearest_distance_m"], thresholdM]],
            "#dc2626",
            "#334155",
          ],
          "line-width": [
            "case",
            ["all", [">", ["get", "population"], 0], [">", ["get", "nearest_distance_m"], thresholdM]],
            1.4,
            0.45,
          ],
          "line-opacity": 0.75,
        },
      });

      // Newly covered grids highlight from active candidate simulation
      map.addLayer({
        id: "grids-newly-covered",
        type: "line",
        source: "grids",
        filter: ["in", ["get", "grid_id"], ["literal", []]],
        paint: {
          "line-color": "#0284c7",
          "line-width": 2.6,
        },
      });

      // Simulation radius circle
      map.addLayer({
        id: "sim-radius-fill",
        type: "fill",
        source: "sim-radius",
        paint: {
          "fill-color": "#0284c7",
          "fill-opacity": 0.18,
        },
      });
      map.addLayer({
        id: "sim-radius-line",
        type: "line",
        source: "sim-radius",
        paint: {
          "line-color": "#0284c7",
          "line-width": 2.4,
          "line-dasharray": [3, 2],
        },
      });

      // Store markers by 4 major brands
      map.addLayer({
        id: "stores-circle",
        type: "circle",
        source: "stores",
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 8, 4, 13, 6.8, 16, 9],
          "circle-color": [
            "match",
            ["get", "brand"],
            "CU",
            "#8b5cf6",
            "GS25",
            "#2563eb",
            "세븐일레븐",
            "#059669",
            "이마트24",
            "#d97706",
            "#64748b",
          ],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 1.8,
        },
      });

      // Recommended top candidates layer
      map.addLayer({
        id: "candidates-circle",
        type: "circle",
        source: "candidates",
        paint: {
          "circle-radius": 8,
          "circle-color": "#06b6d4",
          "circle-stroke-color": "#0f172a",
          "circle-stroke-width": 2,
          "circle-opacity": 0.95,
        },
      });

      // Active simulated candidate point
      map.addLayer({
        id: "sim-point-circle",
        type: "circle",
        source: "sim-point",
        paint: {
          "circle-radius": 10,
          "circle-color": "#0284c7",
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 2.8,
        },
      });

      map.on("click", (e) => {
        if (modeRef.current === "simulate") {
          onSimulateRef.current(e.lngLat.lng, e.lngLat.lat);
          return;
        }
        const candHits = map.queryRenderedFeatures(e.point, { layers: ["candidates-circle"] });
        if (candHits.length > 0 && candHits[0].geometry.type === "Point") {
          const [lon, lat] = candHits[0].geometry.coordinates;
          onSimulateRef.current(lon, lat);
          return;
        }
        const storeHits = map.queryRenderedFeatures(e.point, { layers: ["stores-circle"] });
        if (storeHits.length > 0 && storeHits[0].properties) {
          onSelectStoreRef.current(storeHits[0].properties as unknown as StoreProperties);
          return;
        }
        const gridHits = map.queryRenderedFeatures(e.point, { layers: ["grids-fill"] });
        if (gridHits.length > 0 && gridHits[0].properties) {
          onSelectGridRef.current(gridHits[0].properties as unknown as GridCellProperties);
        }
      });

      map.on("mousemove", (e) => {
        if (modeRef.current === "simulate") {
          map.getCanvas().style.cursor = "crosshair";
          return;
        }
        const hits = map.queryRenderedFeatures(e.point, {
          layers: ["stores-circle", "candidates-circle", "grids-fill"],
        });
        map.getCanvas().style.cursor = hits.length > 0 ? "pointer" : "";
      });
    });

    mapRef.current = map;
    return () => {
      loadedRef.current = false;
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Instant basemap switching without destroying map state or overlays
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const apply = () => {
      (Object.keys(BASEMAP_LAYER_IDS) as BasemapId[]).forEach((id) => {
        const layerId = BASEMAP_LAYER_IDS[id];
        if (map.getLayer(layerId)) {
          map.setLayoutProperty(layerId, "visibility", id === basemap ? "visible" : "none");
        }
      });
    };
    if (loadedRef.current) apply();
    else map.once("load", apply);
  }, [basemap]);

  // Sync grid GeoJSON
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !grids) return;
    const apply = () => {
      const src = map.getSource("grids") as maplibregl.GeoJSONSource | undefined;
      if (src) src.setData(grids);
    };
    if (loadedRef.current) apply();
    else map.once("load", apply);
  }, [grids]);

  // Sync threshold outline styling
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    if (map.getLayer("grids-outline")) {
      map.setPaintProperty("grids-outline", "line-color", [
        "case",
        ["all", [">", ["get", "population"], 0], [">", ["get", "nearest_distance_m"], thresholdM]],
        "#dc2626",
        "#334155",
      ]);
      map.setPaintProperty("grids-outline", "line-width", [
        "case",
        ["all", [">", ["get", "population"], 0], [">", ["get", "nearest_distance_m"], thresholdM]],
        1.4,
        0.45,
      ]);
    }
  }, [thresholdM]);

  // Sync stores GeoJSON & visibility
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const apply = () => {
      const src = map.getSource("stores") as maplibregl.GeoJSONSource | undefined;
      if (src && stores) src.setData(stores);
      if (map.getLayer("stores-circle")) {
        map.setLayoutProperty("stores-circle", "visibility", showStores ? "visible" : "none");
      }
    };
    if (loadedRef.current) apply();
    else map.once("load", apply);
  }, [stores, showStores]);

  // Sync recommended candidates
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const apply = () => {
      const src = map.getSource("candidates") as maplibregl.GeoJSONSource | undefined;
      if (src) {
        src.setData({
          type: "FeatureCollection",
          features: candidates.map((c) => ({
            type: "Feature",
            geometry: { type: "Point", coordinates: [c.candidate_lon, c.candidate_lat] },
            properties: {
              rank: c.rank ?? 0,
              newly_covered_population: c.newly_covered_population,
              admdong_name: c.nearest_admdong_name ?? "",
            },
          })),
        });
      }
      if (map.getLayer("candidates-circle")) {
        map.setLayoutProperty(
          "candidates-circle",
          "visibility",
          showCandidates ? "visible" : "none"
        );
      }
    };
    if (loadedRef.current) apply();
    else map.once("load", apply);
  }, [candidates, showCandidates]);

  // Sync active simulation circle + newly covered grid highlight
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const radSrc = map.getSource("sim-radius") as maplibregl.GeoJSONSource | undefined;
    const ptSrc = map.getSource("sim-point") as maplibregl.GeoJSONSource | undefined;
    if (!activeSimulation) {
      radSrc?.setData({ type: "FeatureCollection", features: [] });
      ptSrc?.setData({ type: "FeatureCollection", features: [] });
      if (map.getLayer("grids-newly-covered")) {
        map.setFilter("grids-newly-covered", ["in", ["get", "grid_id"], ["literal", []]]);
      }
      return;
    }

    radSrc?.setData({
      type: "FeatureCollection",
      features: [
        createCirclePolygon(
          activeSimulation.candidate_lon,
          activeSimulation.candidate_lat,
          activeSimulation.radius_m
        ),
      ],
    });
    ptSrc?.setData({
      type: "FeatureCollection",
      features: [
        {
          type: "Feature",
          geometry: {
            type: "Point",
            coordinates: [activeSimulation.candidate_lon, activeSimulation.candidate_lat],
          },
          properties: {},
        },
      ],
    });
    if (map.getLayer("grids-newly-covered")) {
      const ids = activeSimulation.newly_covered_grid_ids ?? [];
      map.setFilter("grids-newly-covered", ["in", ["get", "grid_id"], ["literal", ids]]);
    }
  }, [activeSimulation]);

  // Fly to selected region or candidate
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !flyTarget) return;
    map.flyTo({
      center: [flyTarget.lon, flyTarget.lat],
      zoom: flyTarget.zoom,
      duration: 900,
    });
  }, [flyTarget]);

  return (
    <div className="map-wrapper">
      <div ref={containerRef} className="map-container" data-testid="geoaccess-map" />

      {/* Basemap Provider Switcher */}
      <div className="basemap-switcher" role="group" aria-label="배경지도 선택">
        {BASEMAP_OPTIONS.map((opt) => (
          <button
            key={opt.id}
            type="button"
            className={`basemap-btn ${basemap === opt.id ? "active" : ""}`}
            onClick={() => onChangeBasemap(opt.id)}
          >
            {opt.label}
          </button>
        ))}
      </div>

      <div className="map-mode-pill">
        {interactionMode === "simulate"
          ? "신규 입지 시뮬레이션 모드: 지도를 클릭하면 반경 내 신규 편입 인구를 계산합니다"
          : "탐색 모드: 250m 격자·편의점 마커·추천 후보지를 클릭해 상세 정보를 확인하세요"}
      </div>

      <div className="map-legend">
        <div className="legend-title">최근접 4대 편의점 직선거리</div>
        <div className="legend-scale">
          <span><i style={{ background: "#10b981" }} /> ≤100m</span>
          <span><i style={{ background: "#22c55e" }} /> 100~200m</span>
          <span><i style={{ background: "#eab308" }} /> 200~300m</span>
          <span><i style={{ background: "#f97316" }} /> 300m~1km</span>
          <span><i style={{ background: "#ef4444" }} /> 1km+</span>
        </div>
        <div className="legend-brands">
          <span><b style={{ background: "#8b5cf6" }} /> CU</span>
          <span><b style={{ background: "#2563eb" }} /> GS25</span>
          <span><b style={{ background: "#059669" }} /> 세븐일레븐</span>
          <span><b style={{ background: "#d97706" }} /> 이마트24</span>
          <span><b style={{ background: "#06b6d4" }} /> 추천 후보지</span>
        </div>
      </div>
    </div>
  );
};
