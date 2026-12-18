import React from 'react';

interface NavigationProps {
  currentTab: string;
  onTabChange: (tab: string) => void;
  missingKeysCount?: number;
}

const NavIcon: React.FC<{ id: string; active: boolean }> = ({ id, active }) => {
  const stroke = active ? '#0066ff' : '#4e5d78';
  const common = {
    width: 14,
    height: 14,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke,
    strokeWidth: 2,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
  };

  switch (id) {
    case 'overview':
      return (
        <svg {...common}>
          <rect x="3" y="3" width="7" height="7" rx="1.5" />
          <rect x="14" y="3" width="7" height="7" rx="1.5" />
          <rect x="3" y="14" width="7" height="7" rx="1.5" />
          <rect x="14" y="14" width="7" height="7" rx="1.5" />
        </svg>
      );
    case 'map':
      return (
        <svg {...common}>
          <circle cx="12" cy="12" r="9" />
          <polygon points="15.5 8.5 13.5 13.5 8.5 15.5 10.5 10.5 15.5 8.5" />
        </svg>
      );
    case 'qc':
      return (
        <svg {...common}>
          <path d="M22 12h-4l-3 9L9 3l-3 9H2" />
        </svg>
      );
    case 'depletion':
      return (
        <svg {...common}>
          <path d="M3 3v18h18" />
          <path d="M7 10l4 4 4-2 5 6" />
        </svg>
      );
    case 'forecast':
      return (
        <svg {...common}>
          <circle cx="12" cy="12" r="9" />
          <path d="M12 7v5l3 3" />
        </svg>
      );
    case 'alerts':
      return (
        <svg {...common}>
          <path d="M12 3l7 4v5c0 5-3.5 8.5-7 10-3.5-1.5-7-5-7-10V7l7-4z" />
          <circle cx="12" cy="12" r="1.5" />
        </svg>
      );
    case 'data':
      return (
        <svg {...common}>
          <ellipse cx="12" cy="5" rx="8" ry="3" />
          <path d="M4 5v14c0 1.66 3.58 3 8 3s8-1.34 8-3V5" />
          <path d="M4 12c0 1.66 3.58 3 8 3s8-1.34 8-3" />
        </svg>
      );
    default:
      return (
        <svg {...common}>
          <circle cx="12" cy="12" r="3" />
          <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.77 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
        </svg>
      );
  }
};

export const Navigation: React.FC<NavigationProps> = ({
  currentTab,
  onTabChange,
  missingKeysCount = 0,
}) => {
  const tabs = [
    { id: 'overview', label: 'Overview' },
    { id: 'map', label: 'GIS Map' },
    { id: 'qc', label: 'Sensor QC' },
    { id: 'depletion', label: 'Depletion' },
    { id: 'forecast', label: 'Forecasting' },
    { id: 'alerts', label: 'Alerts & Decisions' },
    { id: 'data', label: 'Live Sim Lab' },
    {
      id: 'settings',
      label: 'Settings',
      badge: missingKeysCount > 0 ? missingKeysCount : undefined,
    },
  ];

  return (
    <nav style={styles.nav} aria-label="Primary Navigation">
      <div style={styles.tabsList}>
        {tabs.map((tab) => {
          const isActive = currentTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onTabChange(tab.id)}
              style={{
                ...styles.tabButton,
                backgroundColor: isActive ? '#eff6ff' : 'transparent',
                color: isActive ? '#0066ff' : '#334155',
                fontWeight: isActive ? 700 : 600,
                borderBottom: isActive ? '2px solid #0066ff' : '2px solid transparent',
              }}
            >
              <NavIcon id={tab.id} active={isActive} />
              <span>{tab.label}</span>
              {tab.badge !== undefined && (
                <span
                  style={{
                    ...styles.badge,
                    backgroundColor: isActive ? '#0066ff' : '#070d2d',
                    color: '#ffffff',
                  }}
                >
                  {tab.badge}
                </span>
              )}
            </button>
          );
        })}
      </div>
    </nav>
  );
};

const styles: Record<string, React.CSSProperties> = {
  nav: { display: 'flex', alignItems: 'center', justifyContent: 'center', minWidth: 0 },
  tabsList: { display: 'flex', gap: '0.25rem', overflowX: 'auto', alignItems: 'center' },
  tabButton: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '0.38rem',
    border: 'none',
    borderRadius: '8px 8px 0 0',
    padding: '0.52rem 0.78rem',
    cursor: 'pointer',
    fontSize: '0.8rem',
    outline: 'none',
    whiteSpace: 'nowrap',
    transition: 'all 0.15s ease',
  },
  badge: {
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    minWidth: '17px',
    height: '17px',
    padding: '0 5px',
    borderRadius: '9999px',
    fontSize: '0.66rem',
    fontWeight: 800,
    lineHeight: 1,
  },
};
