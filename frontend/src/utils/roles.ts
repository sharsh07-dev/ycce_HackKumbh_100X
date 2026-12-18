import type { NavPageId, RoleName } from '../types';

export const ROLE_DEFAULT_PAGES: Record<RoleName, NavPageId> = {
  policymaker: 'overview',
  researcher: 'forecast-studio',
  water_manager: 'crisis-command',
  field_officer: 'field-operations',
};

export const ROLE_ALLOWED_PAGES: Record<RoleName, NavPageId[]> = {
  policymaker: ['overview', 'gis', 'recharge-extraction', 'policy-rag', 'intervention-simulator', 'reports'],
  researcher: ['forecast-studio', 'monitoring', 'sensor-qc', 'fault-depletion', 'recharge-extraction', 'reports', 'evaluation-lab'],
  water_manager: ['crisis-command', 'gis', 'forecast-studio', 'multilingual-alerts', 'reports', 'evaluation-lab'],
  field_officer: ['field-operations', 'gis', 'multilingual-alerts'],
};

export const GUEST_ALLOWED_PAGES: NavPageId[] = [
  'overview',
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
];
