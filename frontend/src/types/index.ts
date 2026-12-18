export type RoleName =
  | 'policymaker'
  | 'researcher'
  | 'water_manager'
  | 'field_officer'
  | 'drought_detection';

export type NavPageId =
  | 'jalrakshak-overview'
  | 'jalrakshak-forecast'
  | 'jalrakshak-groundwater'
  | 'jalrakshak-agri'
  | 'jalrakshak-models'
  | 'jalrakshak-planning'
  | 'jalsankat-overview'
  | 'jalsankat-map'
  | 'jalsankat-reports'
  | 'jalsankat-sources'
  | 'jalsankat-demand'
  | 'jalsankat-allocation'
  | 'jalsankat-tankers'
  | 'jalsankat-field'
  | 'jalsankat-restoration'
  | 'jalsankat-alerts'
  | 'jalsankat-impact'
  | 'jalsankat-admin'
  | 'overview'
  | 'drought-detection'
  | 'gis'
  | 'monitoring'
  | 'sensor-qc'
  | 'fault-depletion'
  | 'forecast-studio'
  | 'recharge-extraction'
  | 'digital-twin'
  | 'crisis-command'
  | 'policy-rag'
  | 'intervention-simulator'
  | 'field-operations'
  | 'multilingual-alerts'
  | 'reports'
  | 'evaluation-lab'
  | 'administration';

export interface AuthUser {
  id: string;
  username: string;
  email: string;
  full_name: string;
  role: RoleName;
  permissions: string[];
  district?: string;
  preferred_language: string;
  is_active?: boolean;
}

export interface AuthConfig {
  environment: string;
  demo_quick_login_enabled: boolean;
  self_registration_enabled: boolean;
  access_token_expire_minutes: number;
  refresh_token_expire_days: number;
}

export interface StationSummary {
  id: string;
  station_code: string;
  name: string;
  state: string;
  district: string;
  taluka: string;
  latitude: number;
  longitude: number;
  elevation_m_asl?: number;
  well_depth_m: number;
  aquifer_type: string;
  specific_yield: number;
  soil_type: string;
  land_use: string;
  latest_valid_depth_m: number | null;
  latest_timestamp: string | null;
  risk_level: string;
  risk_score: number;
  crisis_status: string;
  sensor_health: string;
  health_score: number | null;
  data_completeness_pct: number;
  stage_of_extraction_pct: number | null;
  extraction_category: string;
  extraction_data_status: string;
  has_open_ticket: boolean;
  thresholds: {
    watch: number;
    warning: number;
    critical: number;
    emergency: number;
  };
}

export interface PolicyCitation {
  document_title: string;
  issuing_authority: string;
  document_date: string;
  page_number: number;
  section: string;
  supporting_excerpt: string;
  source_url: string;
  relevance_score: number;
  relevance_reason: string;
}

export interface AlertItem {
  id: string;
  station_code: string;
  station_name: string;
  alert_category: string;
  risk_level: string;
  status: string;
  title: string;
  summary_en: string;
  recommended_intervention: string;
  responsible_role: string;
  expected_timeline: string;
  uncertainty_note: string;
  triggered_at: string;
  evidence: PolicyCitation[];
}

export interface TicketItem {
  id: string;
  ticket_code: string;
  alert_id?: string;
  alert_title?: string | null;
  alert_category?: string | null;
  station_code?: string;
  aquifer_type?: string | null;
  latest_valid_depth_m?: number | null;
  risk_level: string;
  location_label: string;
  latitude: number;
  longitude: number;
  evidence_summary: string;
  recommended_intervention: string;
  assigned_officer?: { id: string; full_name: string } | null;
  sla_deadline: string;
  status: string;
  transition_history: Array<{
    status: string;
    timestamp: string;
    actor: string;
    notes: string;
  }>;
  field_reports: Array<{
    id: string;
    observed_water_depth_m?: number;
    pump_status: string;
    observations: string;
    action_taken: string;
    gps_latitude: number;
    gps_longitude: number;
    gps_accuracy_m?: number;
    photo_paths: string[];
    is_offline_draft: boolean;
    supervisor_status: string;
    supervisor_feedback: string;
    submitted_at: string;
  }>;
  outcome?: {
    outcome_status: string;
    water_level_change_m?: number;
    extraction_reduction_achieved_pct?: number;
    notes: string;
    closed_at: string;
  } | null;
  created_at: string;
}
