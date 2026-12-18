import type { NavPageId, RoleName } from '../types';

export const ROLE_DEFAULT_PAGES: Record<RoleName, NavPageId> = {
  policymaker: 'jalrakshak-overview',
  researcher: 'jalrakshak-forecast',
  water_manager: 'jalrakshak-planning',
  field_officer: 'field-operations',
  drought_detection: 'jalrakshak-overview',
};

export const ROLE_ALLOWED_PAGES: Record<RoleName, NavPageId[]> = {
  policymaker: [
    'jalrakshak-overview',
    'jalrakshak-forecast',
    'jalrakshak-groundwater',
    'jalrakshak-agri',
    'jalrakshak-models',
    'jalrakshak-planning',
    'overview',
    'drought-detection',
    'gis',
    'recharge-extraction',
    'policy-rag',
    'intervention-simulator',
    'reports',
  ],
  researcher: [
    'jalrakshak-overview',
    'jalrakshak-forecast',
    'jalrakshak-groundwater',
    'jalrakshak-agri',
    'jalrakshak-models',
    'forecast-studio',
    'drought-detection',
    'monitoring',
    'sensor-qc',
    'fault-depletion',
    'recharge-extraction',
    'reports',
    'evaluation-lab',
  ],
  water_manager: [
    'jalrakshak-overview',
    'jalrakshak-forecast',
    'jalrakshak-groundwater',
    'jalrakshak-agri',
    'jalrakshak-models',
    'jalrakshak-planning',
    'crisis-command',
    'drought-detection',
    'gis',
    'forecast-studio',
    'multilingual-alerts',
    'reports',
    'evaluation-lab',
  ],
  field_officer: ['field-operations', 'jalrakshak-planning', 'jalrakshak-groundwater', 'gis', 'multilingual-alerts'],
  drought_detection: [
    'jalrakshak-overview',
    'jalrakshak-forecast',
    'jalrakshak-groundwater',
    'jalrakshak-agri',
    'jalrakshak-models',
    'jalrakshak-planning',
    'drought-detection',
    'overview',
    'gis',
    'forecast-studio',
    'recharge-extraction',
    'reports',
  ],
};

export const GUEST_ALLOWED_PAGES: NavPageId[] = [
  'jalrakshak-overview',
  'jalrakshak-forecast',
  'jalrakshak-groundwater',
  'jalrakshak-agri',
  'jalrakshak-models',
  'jalrakshak-planning',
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
