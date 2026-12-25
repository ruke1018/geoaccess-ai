export interface ThresholdItem {
  threshold_m: number;
  outside_population: number;
  outside_pct: number;
  inside_population: number;
  inside_pct: number;
}

export interface SummaryResponse {
  data_mode: "real" | "demo_synthetic";
  data_mode_banner: string;
  scope_admdong_code: string;
  selected_threshold_m: number;
  store_count_in_scope: number;
  total_clean_stores: number;
  grid_count: number;
  populated_grid_count: number;
  metrics: {
    total_population: number;
    population_weighted_mean_m: number;
    population_weighted_mean_km: number;
    thresholds: ThresholdItem[];
  };
  population_conservation: {
    passed: boolean;
    tolerance: number;
    max_abs_error: number;
    total_original_population: number;
    total_allocated_population: number;
  };
  kdtree_verification: {
    passed: boolean;
    samples_checked: number;
    all_nearest_store_ids_match: boolean;
    max_euclidean_abs_diff_m: number;
    max_haversine_rel_diff_pct: number;
  };
  brand_audit: {
    total_samples: number;
    precision: number;
    recall: number;
    f1: number;
    false_positives: number;
    false_negatives: number;
  };
  video_comparison: {
    data_mode: string;
    video_source_url: string;
    video_reference_date: string;
    store_count_computed: number;
    store_count_video_reference: number;
    threshold_comparison: Array<{
      metric: string;
      computed_value: number | null;
      video_reference_value: number;
      difference_pp: number | null;
    }>;
    farthest_region_comparison: Array<{
      video_rank: number;
      region_name: string;
      video_mean_km: number;
      computed_mean_km: number | null;
      diff_km: number | null;
    }>;
    discrepancy_explanation: string[];
  };
}

export interface RegionStat {
  admdong_code: string;
  admdong_name: string;
  region_full_name: string;
  region_type: string;
  is_island: boolean;
  population: number;
  grid_count: number;
  populated_grid_count: number;
  mean_distance_m: number;
  mean_distance_km: number;
  min_distance_m: number;
  max_distance_m: number;
  outside_100m_pop: number;
  outside_100m_pct: number;
  outside_200m_pop: number;
  outside_200m_pct: number;
  outside_300m_pop: number;
  outside_300m_pct: number;
  outside_threshold_pop: number;
  outside_threshold_pct: number;
  threshold_m: number;
  center_lon: number;
  center_lat: number;
}

export interface RegionsResponse {
  data_mode: "real" | "demo_synthetic";
  threshold_m: number;
  regions: RegionStat[];
  farthest_mainland_1500plus: Array<RegionStat & { rank: number }>;
}

export interface GridCellProperties {
  grid_id: string;
  admdong_code: string;
  admdong_name: string;
  region_full_name: string;
  population: number;
  population_rounded: number;
  households: number;
  building_count: number;
  non_res_ratio: number;
  nearest_distance_m: number;
  nearest_store_id: string;
  nearest_store_name: string;
  nearest_store_brand: string;
  nearest_store_lon: number;
  nearest_store_lat: number;
  exceeds_threshold: boolean;
  threshold_m: number;
  data_mode: string;
}

export interface StoreProperties {
  store_id: string;
  store_name: string;
  brand: string;
  admdong_code: string;
  admdong_name: string;
  road_address: string;
  is_highway_rest_area: boolean;
  data_mode: string;
}

export interface SimulationResult {
  candidate_id?: string;
  rank?: number;
  candidate_lon: number;
  candidate_lat: number;
  radius_m: number;
  scope_admdong_code: string;
  nearest_admdong_code?: string;
  nearest_admdong_name?: string;
  newly_covered_population: number;
  total_within_radius_population: number;
  distance_improved_population: number;
  newly_covered_grid_count: number;
  newly_covered_grid_ids?: string[];
  before_mean_distance_m: number;
  after_mean_distance_m: number;
  mean_distance_reduction_m: number;
  person_km_saved: number;
  nearest_existing_store_m: number | null;
  disclaimer: string;
  data_mode?: string;
}

export interface CandidatesResponse {
  data_mode: "real" | "demo_synthetic";
  radius_m: number;
  scope_admdong_code: string;
  disclaimer: string;
  candidates: SimulationResult[];
}
