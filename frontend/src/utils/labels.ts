const FAULT_LABELS: Record<string, string> = {
  none: 'Clean',
  isolated_spike: 'Sudden Spike',
  isolated_drop: 'Sudden Drop',
  flatline_stuck_sensor: 'Stuck Sensor',
  sensor_drift: 'Sensor Drift',
  intermittent_instability: 'Unstable Signal',
  missing_timestamps: 'Missing Gap',
  duplicate_record: 'Duplicate',
  delayed_telemetry: 'Delayed',
  impossible_physical_reading: 'Invalid Value',
  unit_mismatch: 'Unit Error',
};

const SENSOR_HEALTH_LABELS: Record<string, string> = {
  HEALTHY: 'Healthy',
  MINOR_FAULTS_FILTERED: 'Faults Filtered',
  DEGRADED: 'Needs Check',
  OFFLINE: 'Offline',
};

const TREND_LABELS: Record<string, string> = {
  STABLE: 'Stable',
  DECLINING: 'Declining',
  RAPID_DEPLETION: 'Rapid Drop',
  RECOVERING: 'Recovering',
};

const CRISIS_LABELS: Record<string, string> = {
  'Normal groundwater behaviour': 'Normal Levels',
  'Possible sensor fault': 'Faulty Sensor Isolated',
  'Confirmed data-quality failure': 'Sensor Data Invalid',
  'Probable genuine depletion': 'Likely Water Drop',
  'Confirmed threshold breach based on configured policy': 'Verified Water Crisis',
};

export function formatFaultType(code?: string | null): string {
  if (!code) return 'Clean';
  return FAULT_LABELS[code] || code.replace(/_/g, ' ');
}

export function formatSensorHealth(code?: string | null): string {
  if (!code) return 'Unknown';
  return SENSOR_HEALTH_LABELS[code] || code.replace(/_/g, ' ');
}

export function formatTrend(code?: string | null): string {
  if (!code) return '—';
  return TREND_LABELS[code] || code.replace(/_/g, ' ');
}

export function formatCrisisStatus(text?: string | null): string {
  if (!text) return '—';
  return CRISIS_LABELS[text] || text;
}
