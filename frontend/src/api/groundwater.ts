import { resolveApiUrl } from './client';

const TOKEN_LS_KEY = 'jalnetra_jwt_token';

export function getAuthToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_LS_KEY);
  } catch {
    return null;
  }
}

export function setAuthToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_LS_KEY, token);
    else localStorage.removeItem(TOKEN_LS_KEY);
  } catch {
    // ignore
  }
}

function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const token = getAuthToken();
  return token ? { ...extra, Authorization: `Bearer ${token}` } : extra;
}

async function gwFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const resp = await fetch(resolveApiUrl(`/api/v1${path}`), {
    ...init,
    headers: authHeaders((init.headers as Record<string, string>) || {}),
  });
  if (!resp.ok) {
    let msg = `Request failed (${resp.status})`;
    try {
      const errBody = await resp.json();
      msg = errBody?.error?.message || errBody?.detail?.message || errBody?.detail || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return resp.json();
}

export interface GWUser {
  id: string;
  email: string;
  full_name: string;
  role: 'officer' | 'analyst' | 'admin';
  district_scope?: string | null;
  is_active: boolean;
}

export interface GWStationSummary {
  id: string;
  station_code: string;
  name: string;
  state: string;
  district: string;
  taluka?: string | null;
  village?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  has_coordinates: boolean;
  aquifer_name?: string | null;
  aquifer_type?: string | null;
  well_type?: string | null;
  source: string;
  cadence_hours: number;
  latest_reading?: {
    timestamp: string;
    depth_m_bgl?: number | null;
    raw_value?: number | null;
    qc_status: string;
    fault_type?: string | null;
    data_origin: string;
    is_synthetic: boolean;
  } | null;
  depletion_status: string;
  risk_score?: number | null;
  trend: string;
  assessment_2024?: Record<string, any> | null;
}

export interface GWReadingItem {
  id: string;
  station_id?: string;
  timestamp: string;
  raw_value?: number | null;
  processed_value?: number | null;
  depth_m_bgl?: number | null;
  source_unit: string;
  source?: string;
  qc_status: string;
  fault_type?: string | null;
  detection_method?: string | null;
  reason?: string | null;
  data_origin: string;
  is_synthetic: boolean;
  simulation_id?: string | null;
  original_record_id?: string | null;
}

export interface GWDashboardSummary {
  scope: string;
  period: string;
  include_synthetic: boolean;
  last_updated?: string | null;
  kpis: {
    monitoring_stations: number;
    reporting_stations: number;
    data_coverage_percent: number;
    data_coverage_ratio: string;
    valid_readings_30d: number;
    suspect_readings_30d: number;
    active_depletion_alerts: number;
    active_sensor_alerts: number;
    critical_locations: number;
    average_depth_m_bgl?: number | null;
    average_depth_station_count: number;
  };
  risk_distribution: Record<string, number>;
}

export interface GWAlertItem {
  id: string;
  station_id: string;
  station_code: string;
  station_name: string;
  taluka?: string | null;
  alert_type: 'sensor_fault' | 'depletion';
  severity: string;
  status: string;
  risk_score?: number | null;
  trigger_reason: string;
  evidence: Record<string, any>;
  assigned_to?: string | null;
  is_synthetic: boolean;
  created_at: string;
  updated_at: string;
  recommendations: Array<{
    id: string;
    action_text: string;
    rationale: string;
    priority: string;
    status: string;
  }>;
  assessment_2024?: Record<string, any> | null;
}

export interface GWForecastResponse {
  station_id: string;
  station_code: string;
  station_name: string;
  status: 'ready' | 'insufficient_history';
  horizon_days: number;
  selected_model?: string | null;
  model_version: string;
  trained_from?: string;
  trained_through?: string;
  training_days?: number;
  metrics?: {
    mae: number;
    rmse: number;
    baseline_mae: number;
    baseline_rmse: number;
  } | null;
  model_comparison: Array<{
    model_name: string;
    mae: number;
    rmse: number;
    beats_baseline: boolean;
  }>;
  holdout_evaluation: Array<{
    date: string;
    actual_depth: number;
    predicted_depth: number;
  }>;
  predictions: Array<{
    target_date: string;
    predicted_depth_m_bgl: number;
    lower_bound: number;
    upper_bound: number;
    data_origin: string;
  }>;
  limitations: string;
}

export async function loginUser(email: string, password: string): Promise<{ access_token: string; user: GWUser }> {
  const res = await gwFetch<{ access_token: string; user: GWUser }>('/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
  setAuthToken(res.access_token);
  return res;
}

export async function fetchCurrentUser(): Promise<GWUser | null> {
  if (!getAuthToken()) return null;
  try {
    return await gwFetch<GWUser>('/auth/me');
  } catch {
    setAuthToken(null);
    return null;
  }
}

export async function listUsers(): Promise<GWUser[]> {
  return gwFetch<GWUser[]>('/auth/users');
}

export async function getGWDashboardSummary(includeSynthetic = false): Promise<GWDashboardSummary> {
  return gwFetch<GWDashboardSummary>(`/dashboard/summary?include_synthetic=${includeSynthetic}`);
}

export async function listGWStations(params?: {
  taluka?: string;
  qc_status?: string;
  risk?: string;
  include_synthetic?: boolean;
}): Promise<{ total: number; items: GWStationSummary[] }> {
  const qs = new URLSearchParams();
  if (params?.taluka) qs.set('taluka', params.taluka);
  if (params?.qc_status) qs.set('qc_status', params.qc_status);
  if (params?.risk) qs.set('risk', params.risk);
  if (params?.include_synthetic) qs.set('include_synthetic', 'true');
  return gwFetch(`/stations?${qs.toString()}`);
}

export async function getGWStationDetail(stationId: string): Promise<any> {
  return gwFetch(`/stations/${stationId}`);
}

export async function getGWStationReadings(
  stationId: string,
  includeSynthetic = false,
  limit = 400,
): Promise<{ station_id: string; station_code: string; station_name: string; source: string; unit: string; count: number; readings: GWReadingItem[] }> {
  return gwFetch(`/stations/${stationId}/readings?include_synthetic=${includeSynthetic}&limit=${limit}`);
}

export async function getGWRainfall(stationId?: string, limit = 120): Promise<{ count: number; items: Array<{ date: string; rainfall_mm: number; source: string }> }> {
  const qs = new URLSearchParams({ limit: String(limit) });
  if (stationId) qs.set('station_id', stationId);
  return gwFetch(`/rainfall?${qs.toString()}`);
}

export async function getQCResults(stationId?: string, statusFilter?: string): Promise<{ count: number; items: any[] }> {
  const qs = new URLSearchParams();
  if (stationId) qs.set('station_id', stationId);
  if (statusFilter) qs.set('status', statusFilter);
  return gwFetch(`/qc/results?${qs.toString()}`);
}

export async function runQCAnalysis(stationId?: string, includeSynthetic = false): Promise<any> {
  return gwFetch('/qc/analyze', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ station_id: stationId || null, include_synthetic: includeSynthetic }),
  });
}

export async function overrideQCStatus(readingId: string, qcStatus: 'valid' | 'suspect' | 'invalid', reason: string): Promise<any> {
  return gwFetch(`/qc/${readingId}/override`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ qc_status: qcStatus, reason }),
  });
}

export async function getDepletionResults(stationId?: string, windowDays = 30): Promise<{ window_days: number; count: number; items: any[] }> {
  const qs = new URLSearchParams({ window_days: String(windowDays) });
  if (stationId) qs.set('station_id', stationId);
  return gwFetch(`/depletion/results?${qs.toString()}`);
}

export async function runDepletionAnalysis(stationId?: string, windowDays = 30): Promise<any> {
  return gwFetch('/depletion/analyze', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ station_id: stationId || null, window_days: windowDays }),
  });
}

export async function getGWForecast(stationId: string, horizonDays = 30): Promise<GWForecastResponse> {
  return gwFetch(`/forecast/${stationId}?horizon_days=${horizonDays}`);
}

export async function listGWAlerts(params?: {
  alert_type?: string;
  severity?: string;
  status?: string;
  include_synthetic?: boolean;
}): Promise<{ total: number; items: GWAlertItem[] }> {
  const qs = new URLSearchParams();
  if (params?.alert_type) qs.set('alert_type', params.alert_type);
  if (params?.severity) qs.set('severity', params.severity);
  if (params?.status) qs.set('status', params.status);
  if (params?.include_synthetic) qs.set('include_synthetic', 'true');
  return gwFetch(`/alerts?${qs.toString()}`);
}

export async function updateGWAlertStatus(
  alertId: string,
  status: string,
  reason?: string,
  assignedTo?: string,
): Promise<any> {
  return gwFetch(`/alerts/${alertId}/status`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status, reason, assigned_to: assignedTo }),
  });
}

export async function listGWDatasets(): Promise<{ total: number; items: any[] }> {
  return gwFetch('/datasets');
}

export async function uploadGWDataset(formData: FormData): Promise<any> {
  return gwFetch('/datasets/upload', {
    method: 'POST',
    body: formData,
  });
}

export async function getNagpurBoundariesGeoJson(): Promise<any> {
  return gwFetch('/geojson/boundaries');
}

export async function getNagpurAquifersGeoJson(): Promise<any> {
  return gwFetch('/geojson/aquifers');
}

export async function getSimulationScenarios(): Promise<{ scenarios: Array<{ id: string; description: string }> }> {
  return gwFetch('/simulation/scenarios');
}

export async function startSimulation(payload: {
  station_id: string;
  scenario_type: string;
  seed?: number;
  intervals?: number;
  severity_multiplier?: number;
  custom_values?: number[];
  replace_previous?: boolean;
}): Promise<any> {
  return gwFetch('/simulation/start', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export async function getSimulationStatus(simulationId: string): Promise<any> {
  return gwFetch(`/simulation/${simulationId}/status`);
}

export async function getAlertRecommendations(alertId: string): Promise<any> {
  return gwFetch(`/recommendations/${alertId}`);
}

export async function ingestIoTGWReading(payload: {
  station_id?: string;
  station_code?: string;
  depth_m_bgl: number;
  device_id?: string;
  temperature_c?: number;
  tds_ppm?: number;
}): Promise<any> {
  return gwFetch('/iot/readings', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export async function listIoTGWReadings(stationId?: string, limit = 100): Promise<any> {
  const qs = new URLSearchParams({ limit: String(limit) });
  if (stationId) qs.set('station_id', stationId);
  return gwFetch(`/iot/readings?${qs.toString()}`);
}

export async function clearIoTGWReadings(stationId?: string): Promise<any> {
  const qs = new URLSearchParams();
  if (stationId) qs.set('station_id', stationId);
  return gwFetch(`/iot/readings?${qs.toString()}`, { method: 'DELETE' });
}

export async function resetSimulation(simulationId: string): Promise<any> {
  return gwFetch(`/simulation/${simulationId}/reset`, { method: 'POST' });
}

export async function getNagpur2024Assessment(): Promise<{
  assessment_year: number;
  badge?: string;
  assessed_units_count?: number;
  disclaimer: string;
  blocks: any[];
}> {
  return gwFetch('/assessment/nagpur-2024');
}

export async function getAuditLogs(limit = 40): Promise<{ count: number; items: any[] }> {
  return gwFetch(`/audit-logs?limit=${limit}`);
}
