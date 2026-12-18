import type { RoleName } from '../../types';

export interface JsDemand {
  lpcd_norm: number;
  livestock_lpcd: number;
  drinking_demand_l_day: number;
  livestock_demand_l_day: number;
  agricultural_demand_l_day: number;
  total_essential_demand_l_day: number;
  verified_available_supply_l: number;
  existing_storage_l: number;
  delivered_today_l: number;
  water_deficit_l: number;
  coverage_pct: number;
  shortage_duration_days: number;
  vulnerability_score: number;
  priority_level: 'CRITICAL' | 'HIGH' | 'MODERATE' | 'LOW';
  priority_reasons: string[];
  assumptions_json: Record<string, any>;
  last_verified_at?: string | null;
}

export interface JsVillage {
  id: string;
  village_code: string;
  name: string;
  taluka_name: string;
  district_name: string;
  latitude: number;
  longitude: number;
  population: number;
  households: number;
  vulnerable_households: number;
  livestock_count: number;
  agricultural_area_ha: number;
  tanker_accessible: boolean;
  alternative_sources_count: number;
  data_provenance: string;
  ai_recommendation?: string;
  ai_recommendation_original_en?: string;
  ai_recommendation_provider?: string;
  demand: JsDemand;
}

export interface JsWaterSource {
  id: string;
  source_code: string;
  name: string;
  source_type: string;
  village_id?: string | null;
  district_name: string;
  taluka_name: string;
  latitude: number;
  longitude: number;
  owner_department: string;
  total_capacity_l?: number | null;
  available_volume_l?: number | null;
  sustainable_limit_l_day?: number | null;
  extracted_today_l: number;
  water_quality_status: string;
  operational_status: string;
  accessibility: string;
  verification_status: string;
  last_inspection_at?: string | null;
  stale_flag: boolean;
  photo_url: string;
  data_provenance: string;
  eligible_for_drinking_allocation: boolean;
}

export interface JsCitizenReport {
  id: string;
  complaint_code: string;
  reporter_user_id?: string | null;
  reporter_name_masked: string;
  reporter_phone_masked: string;
  village_id?: string | null;
  village_name: string;
  district_name: string;
  latitude: number;
  longitude: number;
  category: string;
  affected_households: number;
  estimated_requirement_l: number;
  description: string;
  original_language?: string;
  translated_description?: string;
  translation_provider?: string;
  translation_status?: string;
  photo_url: string;
  status: string;
  rejection_reason: string;
  assigned_officer_id?: string | null;
  is_offline_sync: boolean;
  duplicate_of_id?: string | null;
  data_provenance: string;
  created_at: string;
  updated_at: string;
}

export interface JsAllocationItem {
  id: string;
  village_id: string;
  village_name: string;
  source_id: string;
  source_name: string;
  allocated_l: number;
  remaining_shortage_l: number;
  distance_km: number;
  tankers_required: number;
  priority_rank: number;
  explanation: string;
}

export interface JsAllocationPlan {
  id: string;
  allocation_code: string;
  district_name: string;
  status: string;
  solver_engine: string;
  total_essential_demand_l: number;
  total_allocated_l: number;
  unresolved_shortage_l: number;
  total_distance_km: number;
  notes: string;
  override_reason: string;
  approved_at?: string | null;
  created_at: string;
  items: JsAllocationItem[];
}

export interface JsTanker {
  id: string;
  registration_no: string;
  capacity_l: number;
  district_name: string;
  operator_user_id?: string | null;
  operator_name: string;
  operator_phone: string;
  current_lat: number;
  current_lon: number;
  is_available: boolean;
  operational_status: string;
  gps_mode: string;
  data_provenance: string;
}

export interface JsTankerTrip {
  id: string;
  trip_code: string;
  allocation_id?: string | null;
  tanker_id: string;
  tanker_reg: string;
  tanker_capacity_l: number;
  source_id: string;
  source_name: string;
  source_lat?: number | null;
  source_lon?: number | null;
  village_id: string;
  village_name: string;
  village_lat?: number | null;
  village_lon?: number | null;
  district_name: string;
  planned_quantity_l: number;
  loaded_quantity_l?: number | null;
  delivered_quantity_l?: number | null;
  quantity_mismatch_flag: boolean;
  distance_km: number;
  status: string;
  gps_lat?: number | null;
  gps_lon?: number | null;
  gps_mode: string;
  evidence_photo_url: string;
  delivered_at?: string | null;
  verified_at?: string | null;
  created_at: string;
}

export interface JsFieldTask {
  id: string;
  task_code: string;
  assigned_officer_id?: string | null;
  village_id?: string | null;
  report_id?: string | null;
  source_id?: string | null;
  district_name: string;
  latitude: number;
  longitude: number;
  task_category: string;
  priority: string;
  description: string;
  status: string;
  before_photo_url: string;
  after_photo_url: string;
  obstacles_notes: string;
  additional_resources_req: string;
  reports: Array<{
    id: string;
    observations: string;
    gps_lat: number;
    gps_lon: number;
    photo_url: string;
    is_emergency: boolean;
    submitted_at: string;
  }>;
  created_at: string;
}

export interface JsRestorationProject {
  id: string;
  project_code: string;
  source_id?: string | null;
  district_name: string;
  location_name: string;
  issue_type: string;
  condition_assessment: string;
  proposed_intervention: string;
  estimated_cost_inr: number;
  estimated_capacity_gain_l: number;
  verified_recovered_capacity_l?: number | null;
  priority_score: number;
  department: string;
  contractor_team: string;
  status: string;
  progress_pct: number;
  before_evidence_url: string;
  after_evidence_url: string;
  start_date?: string | null;
  expected_completion_date?: string | null;
  data_provenance: string;
}

export interface JsAlert {
  id: string;
  alert_code: string;
  severity: string;
  trigger_rule: string;
  location_label: string;
  district_name: string;
  reason: string;
  reason_en: string;
  reason_mr: string;
  reason_hi: string;
  triggering_measurement: string;
  recommended_action: string;
  assigned_authority: string;
  status: string;
  created_at: string;
  acknowledged_at?: string | null;
  resolved_at?: string | null;
}

export interface JsDashboardSummary {
  district_scope: string;
  demo_banner: string;
  total_villages_monitored: number;
  critical_shortage_villages: number;
  verified_water_sources: number;
  available_water_volume_l: number;
  total_estimated_demand_l: number;
  remaining_water_deficit_l: number;
  total_litres_dispatched: number;
  total_litres_delivered: number;
  households_served: number;
  active_tankers: number;
  pending_complaints: number;
  completed_field_tasks: number;
  sources_restored: number;
  unresolved_emergencies: number;
  village_balance: Array<{
    village_id: string;
    village_name: string;
    taluka_name: string;
    essential_demand_l: number;
    verified_supply_l: number;
    delivered_today_l: number;
    deficit_l: number;
    coverage_pct: number;
    vulnerability_score: number;
    priority_level: string;
  }>;
  source_availability: Array<{
    source_code: string;
    name: string;
    source_type: string;
    available_volume_l: number;
    total_capacity_l: number;
    status: string;
    verified: string;
  }>;
  tanker_utilization: Array<{
    registration_no: string;
    capacity_l: number;
    trip_count: number;
    delivered_l: number;
  }>;
}

export function isAdminRole(role?: RoleName | string) {
  return role === 'policymaker' || role === 'admin';
}

export function isWaterRole(role?: RoleName | string) {
  return role === 'water_manager' || isAdminRole(role);
}

export function isFieldRole(role?: RoleName | string) {
  return role === 'field_officer' || isWaterRole(role);
}

export function isTankerRole(role?: RoleName | string) {
  return isFieldRole(role);
}

export function provenanceBadge(p: string): { label: string; cls: string } {
  switch (p) {
    case 'VERIFIED_GOV':
    case 'VERIFIED_GOV_CSV':
      return { label: 'VERIFIED GOV', cls: 'bg-emerald-100 text-emerald-800 border-emerald-200' };
    case 'FIELD_VERIFIED':
      return { label: 'FIELD VERIFIED', cls: 'bg-blue-100 text-blue-800 border-blue-200' };
    case 'CITIZEN_REPORT':
      return { label: 'CITIZEN REPORT', cls: 'bg-amber-100 text-amber-800 border-amber-200' };
    case 'SIMULATED_DEMO':
      return { label: 'SIMULATED DEMO GPS', cls: 'bg-purple-100 text-purple-800 border-purple-200' };
    default:
      return { label: 'DEMO SAMPLE', cls: 'bg-rose-100 text-rose-800 border-rose-200' };
  }
}

export function priorityBadgeCls(level: string): string {
  if (level === 'CRITICAL') return 'bg-rose-100 text-rose-800 border-rose-300';
  if (level === 'HIGH') return 'bg-orange-100 text-orange-800 border-orange-300';
  if (level === 'MODERATE') return 'bg-amber-100 text-amber-800 border-amber-300';
  return 'bg-emerald-100 text-emerald-800 border-emerald-300';
}
