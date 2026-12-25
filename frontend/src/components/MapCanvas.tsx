import React, { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import type { GridCellProperties, SimulationResult, StoreProperties } from "../types";

export interface MapCanvasProps {
  grids: GeoJSON.FeatureCollection | null;
  stores: GeoJSON.FeatureCollection | null;
  candidates: SimulationResult[];
  activeSimulation: SimulationResult | null;
  thresholdM: number;
  showStores: boolean;
  showCandidates: boolean;
  interactionMode: "inspect" | "simulate";
  flyTarget: { lon: number; lat: number; zoom: number; ts: number } | null;
  onSelectGrid: (props: GridCellProperties) => void;
  onSelectStore: (props: StoreProperties) => void;
  onMapSimulateClick: (lon: number, lat: number) => void;
}

const DARK_RASTER_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    "osm-tiles": {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      attribution: "&copy; OpenStreetMap contributors",
    },
  },
  layers: [
    {
      id: "background-dark",
      type: "background",
      paint: {
        "background-color": "#0b1120",
      },
    },
    {
      id: "osm-basemap-layer",
      type: "raster",
      source: "osm-tiles",
      minzoom: 0,
      maxzoom: 19,
      paint: {
        "raster-brightness-max": 0.48,
        "raster-saturation": -0.7,
        "raster-contrast": 0.15,
      },
    },
  ],
};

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

  // Keep latest callbacks in refs so MapLibre event listeners never go stale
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
      style: DARK_RASTER_STYLE,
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
            0.66,
            0.16,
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
            "#fca5a5",
            "#1e293b",
          ],
          "line-width": [
            "case",
            ["all", [">", ["get", "population"], 0], [">", ["get", "nearest_distance_m"], thresholdM]],
            1.1,
            0.35,
          ],
          "line-opacity": 0.7,
        },
      });

      // Newly covered grids highlight from active candidate simulation
      map.addLayer({
        id: "grids-newly-covered",
        type: "line",
        source: "grids",
        filter: ["in", ["get", "grid_id"], ["literal", []]],
        paint: {
          "line-color": "#38bdf8",
          "line-width": 2.4,
        },
      });

      // Simulation radius circle
      map.addLayer({
        id: "sim-radius-fill",
        type: "fill",
        source: "sim-radius",
        paint: {
          "fill-color": "#38bdf8",
          "fill-opacity": 0.16,
        },
      });
      map.addLayer({
        id: "sim-radius-line",
        type: "line",
        source: "sim-radius",
        paint: {
          "line-color": "#38bdf8",
          "line-width": 2.2,
          "line-dasharray": [3, 2],
        },
      });

      // Store markers by 4 major brands
      map.addLayer({
        id: "stores-circle",
        type: "circle",
        source: "stores",
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 8, 3.5, 13, 6.5, 16, 9],
          "circle-color": [
            "match",
            ["get", "brand"],
            "CU",
            "#8b5cf6",
            "GS25",
            "#3b82f6",
            "세븐일레븐",
            "#10b981",
            "이마트24",
            "#f59e0b",
            "#94a3b8",
          ],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 1.5,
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
          "circle-stroke-color": "#ecfeff",
          "circle-stroke-width": 2,
          "circle-opacity": 0.9,
        },
      });

      // Active simulated candidate point
      map.addLayer({
        id: "sim-point-circle",
        type: "circle",
        source: "sim-point",
        paint: {
          "circle-radius": 10,
          "circle-color": "#38bdf8",
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 2.8,
        },
      });

      // Click handler
      map.on("click", (e) => {
        if (modeRef.current === "simulate") {
          onSimulateRef.current(e.lngLat.lng, e.lngLat.lat);
          return;
        }
        // Inspect mode: prioritize candidate -> store -> grid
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
        "#fca5a5",
        "#1e293b",
      ]);
      map.setPaintProperty("grids-outline", "line-width", [
        "case",
        ["all", [">", ["get", "population"], 0], [">", ["get", "nearest_distance_m"], thresholdM]],
        1.1,
        0.35,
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
          <span><b style={{ background: "#3b82f6" }} /> GS25</span>
          <span><b style={{ background: "#10b981" }} /> 세븐일레븐</span>
          <span><b style={{ background: "#f59e0b" }} /> 이마트24</span>
          <span><b style={{ background: "#06b6d4" }} /> 추천 후보지</span>
        </div>
      </div>
    </div>
  );
};
