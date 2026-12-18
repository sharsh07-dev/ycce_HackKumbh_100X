export interface RiskBadgeStyle {
  bg: string;
  text: string;
  border: string;
  hex: string;
}

export const JALRAKSHAK_RISK_STYLE: Record<string, RiskBadgeStyle> = {
  'Very Low Risk': {
    bg: 'bg-[#ECFDF5]',
    text: 'text-[#047857]',
    border: 'border-[#A7F3D0]',
    hex: '#10B981',
  },
  'Low Risk': {
    bg: 'bg-[#F0FDF4]',
    text: 'text-[#15803D]',
    border: 'border-[#BBF7D0]',
    hex: '#22C55E',
  },
  'Moderate Risk': {
    bg: 'bg-[#FFF7ED]',
    text: 'text-[#C2410C]',
    border: 'border-[#FED7AA]',
    hex: '#F59E0B',
  },
  'High Risk': {
    bg: 'bg-[#FDF2F8]',
    text: 'text-[#BE185D]',
    border: 'border-[#FBCFE8]',
    hex: '#EC4899',
  },
  'Severe Risk': {
    bg: 'bg-[#FFF1F2]',
    text: 'text-[#BE123C]',
    border: 'border-[#FECDD3]',
    hex: '#EF4444',
  },
  'Insufficient Data': {
    bg: 'bg-[#F4F4F5]',
    text: 'text-[#52525B]',
    border: 'border-[#E4E4E7]',
    hex: '#71717A',
  },
};

export function riskStyleFor(category?: string | null): RiskBadgeStyle {
  if (!category) return JALRAKSHAK_RISK_STYLE['Insufficient Data'];
  return JALRAKSHAK_RISK_STYLE[category] || JALRAKSHAK_RISK_STYLE['Moderate Risk'];
}

export const VIDARBHA_HORIZONS = [30, 60, 90, 120, 180] as const;
