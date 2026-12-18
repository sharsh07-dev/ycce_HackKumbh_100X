import type { NavPageId, RoleName } from '../types';

export const ROLE_DEFAULT_PAGES: Record<RoleName, NavPageId> = {
  policymaker: 'overview',
  researcher: 'forecast-studio',
  water_manager: 'crisis-command',
  field_officer: 'field-operations',
  drought_detection: 'drought-detection',
};

export const ROLE_ALLOWED_PAGES: Record<RoleName, NavPageId[]> = {
  policymaker: ['overview', 'drought-detection', 'gis', 'recharge-extraction', 'policy-rag', 'intervention-simulator', 'reports'],
  researcher: ['forecast-studio', 'drought-detection', 'monitoring', 'sensor-qc', 'fault-depletion', 'recharge-extraction', 'reports', 'evaluation-lab'],
  water_manager: ['crisis-command', 'drought-detection', 'gis', 'forecast-studio', 'multilingual-alerts', 'reports', 'evaluation-lab'],
  field_officer: ['field-operations', 'gis', 'multilingual-alerts'],
  drought_detection: ['drought-detection', 'overview', 'gis', 'forecast-studio', 'recharge-extraction', 'reports'],
};

export const GUEST_ALLOWED_PAGES: NavPageId[] = [
  'overview',
  'drought-detection',
  'gis',
  'sensor-qc',
  'fault-depletion',
  'forecast-studio',
  'recharge-extraction',
  'crisis-command',
  'policy-rag',
  'field-operations',
  'multilingual-alerts',
  'reports',
  'evaluation-lab',
];

export const QUICK_USERS: Array<{
  username: string;
  roleLabel: string;
  role: RoleName;
  summary: string;
}> = [
  { username: 'policymaker', roleLabel: 'Policymaker', role: 'policymaker', summary: 'District risk & approvals' },
  { username: 'researcher', roleLabel: 'Researcher', role: 'researcher', summary: 'QC lab & ML forecasts' },
  { username: 'manager', roleLabel: 'Water Manager', role: 'water_manager', summary: 'Alerts & officer dispatch' },
  { username: 'officer', roleLabel: 'Field Officer', role: 'field_officer', summary: 'GPS reports & offline sync' },
  { username: 'drought', roleLabel: 'Drought Detection', role: 'drought_detection', summary: '35-district SPEI & XGB/LSTM' },
];
