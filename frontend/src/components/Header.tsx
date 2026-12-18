import React, { useState } from 'react';
import { GWUser } from '../api';
import { Navigation } from './Navigation';

interface HeaderProps {
  status: 'connected' | 'offline' | 'checking';
  currentTab: string;
  onTabChange: (tab: string) => void;
  missingKeysCount?: number;
  currentUser?: GWUser | null;
  onOpenAuth?: () => void;
  onSearchStation?: (query: string) => void;
  onPrimaryAction?: () => void;
  language?: 'EN' | 'HI' | 'MR';
  onLanguageChange?: (lang: 'EN' | 'HI' | 'MR') => void;
}

const HERO_COPY: Record<
  'EN' | 'HI' | 'MR',
  {
    headlineLead: string;
    headlineAccent: string;
    subtitle: string;
    placeholder: string;
    primaryCta: string;
    secondaryCta: string;
  }
> = {
  EN: {
    headlineLead: 'Groundwater Intelligence for',
    headlineAccent: 'Nagpur District',
    subtitle:
      'Isolate DWLR sensor spikes and stuck faults via Hampel/MAD quality control while tracking genuine aquifer depletion across verified stations.',
    placeholder: 'Search station or taluka (Katol, Saoner, Umred...)',
    primaryCta: 'Launch Sim Lab',
    secondaryCta: 'GIS Aquifer Map',
  },
  HI: {
    headlineLead: 'भूजल बुद्धिमत्ता प्रणाली —',
    headlineAccent: 'नागपुर जिला',
    subtitle:
      'सेंसर दोषों को हैंपेल/MAD QC से अलग करें, वास्तविक भूजल गिरावट पहचानें और प्रमाण-आधारित सलाह भेजें।',
    placeholder: 'स्टेशन या तालुका खोजें (काटोल, सावनेर, उमरेड...)',
    primaryCta: 'सिम लैब खोलें',
    secondaryCta: 'जीआईएस मानचित्र',
  },
  MR: {
    headlineLead: 'भूजल बुद्धिमत्ता प्रणाली —',
    headlineAccent: 'नागपूर जिल्हा',
    subtitle:
      'सेन्सर बिघाड वेगळे करा, खऱ्या भूजल घटीचे मूल्यांकन करा आणि अचूक क्षेत्रीय सूचना प्रसारित करा.',
    placeholder: 'स्टेशन किंवा तालुका शोधा (काटोल, सावनेर, उमरेड...)',
    primaryCta: 'सिम लॅब सुरू करा',
    secondaryCta: 'जीआयएस नकाशा',
  },
};

export const Header: React.FC<HeaderProps> = ({
  status,
  currentTab,
  onTabChange,
  missingKeysCount = 0,
  currentUser,
  onOpenAuth,
  onSearchStation,
  onPrimaryAction,
  language = 'EN',
  onLanguageChange,
}) => {
  const [searchQuery, setSearchQuery] = useState<string>('');
  const copy = HERO_COPY[language];
  const showHero = currentTab === 'overview';

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (searchQuery.trim() && onSearchStation) {
      onSearchStation(searchQuery.trim());
    } else if (onPrimaryAction) {
      onPrimaryAction();
    }
  };

  return (
    <header style={styles.headerRoot}>
      {/* Top Midnight Navy Utility Bar */}
      <div style={styles.topUtilityBar}>
        <div style={styles.topUtilityInner}>
          <div style={styles.utilityLeft}>
            <span style={styles.utilItem}>
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#93c5fd" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
                <circle cx="12" cy="10" r="3" />
              </svg>
              <span>Nagpur District, Maharashtra</span>
            </span>
            <span style={styles.utilDivider}>/</span>
            <span style={styles.utilItem}>
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#93c5fd" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <circle cx="12" cy="12" r="9" />
                <polyline points="12 7 12 12 15 15" />
              </svg>
              <span>6h DWLR Cadence</span>
            </span>
            <span style={styles.utilDivider}>/</span>
            <button
              type="button"
              onClick={() => onTabChange('settings')}
              style={styles.statusInlineBtn}
              title="Backend & Integration Settings"
            >
              <span
                style={{
                  ...styles.liveDot,
                  backgroundColor:
                    status === 'connected'
                      ? '#22c55e'
                      : status === 'checking'
                      ? '#f59e0b'
                      : '#ef4444',
                }}
              />
              <span>
                {status === 'connected'
                  ? 'API Connected'
                  : status === 'checking'
                  ? 'Syncing...'
                  : 'Offline'}
              </span>
            </button>
          </div>

          <div style={styles.utilityRight}>
            <div style={styles.langSwitch} role="group" aria-label="Language toggle">
              {(['EN', 'HI', 'MR'] as const).map((lang) => {
                const label = lang === 'EN' ? 'English' : lang === 'HI' ? 'हिन्दी' : 'मराठी';
                const active = language === lang;
                return (
                  <button
                    key={lang}
                    type="button"
                    onClick={() => onLanguageChange?.(lang)}
                    style={{
                      ...styles.langChip,
                      backgroundColor: active ? '#0066ff' : 'transparent',
                      color: active ? '#ffffff' : '#cbd5e1',
                    }}
                  >
                    {label}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={onOpenAuth}
              style={styles.roleUtilityBtn}
              title="Sign in or switch Officer / Analyst / Admin role"
            >
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                {currentUser ? (
                  <>
                    <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
                    <circle cx="12" cy="7" r="4" />
                  </>
                ) : (
                  <>
                    <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
                    <path d="M7 11V7a5 5 0 0 1 10 0v4" />
                  </>
                )}
              </svg>
              <span>{currentUser ? currentUser.role.toUpperCase() : 'Sign In'}</span>
            </button>
          </div>
        </div>
      </div>

      {/* Main White Navigation Bar with Left Angled Cobalt Brand Wing */}
      <div style={styles.navBar}>
        <div style={styles.brandWing}>
          <button
            type="button"
            onClick={() => onTabChange('overview')}
            style={styles.brandBtn}
            title="JalNetra Groundwater OS Home"
          >
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path
                d="M12 2.5C12 2.5 5 10.2 5 15C5 18.87 8.13 22 12 22C15.87 22 19 18.87 19 15C19 10.2 12 2.5 12 2.5Z"
                stroke="#ffffff"
                strokeWidth="2"
                fill="rgba(255,255,255,0.16)"
              />
              <path
                d="M8.5 15.2C9.8 14 11 14 12 15.2C13 16.4 14.2 16.4 15.5 15.2"
                stroke="#ffffff"
                strokeWidth="1.8"
                strokeLinecap="round"
              />
            </svg>
            <span style={styles.brandTextWrap}>
              <span style={styles.brandName}>JalNetra</span>
              <span style={styles.brandTag}>GROUNDWATER OS</span>
            </span>
          </button>
        </div>

        <div style={styles.navMainInner}>
          <div style={styles.navLinksWrap}>
            <Navigation
              currentTab={currentTab}
              onTabChange={onTabChange}
              missingKeysCount={missingKeysCount}
            />
          </div>

          <button
            type="button"
            className="jn-btn"
            onClick={() => onTabChange('data')}
            style={styles.navCtaBtn}
          >
            <span>Live Demo</span>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <line x1="5" y1="12" x2="19" y2="12" />
              <polyline points="12 5 19 12 12 19" />
            </svg>
          </button>
        </div>
      </div>

      {/* Clean Engineering Overview Header */}
      {showHero && (
        <div style={styles.heroBand}>
          <div style={styles.heroInner}>
            <div style={styles.heroLeft}>
              <h1 style={styles.heroTitle}>
                {copy.headlineLead} <span style={styles.heroAccent}>{copy.headlineAccent}</span>
              </h1>
              <p style={styles.heroSubtitle}>{copy.subtitle}</p>

              <form onSubmit={handleSearchSubmit} style={styles.searchRow}>
                <div style={styles.searchInputWrap}>
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#64748b" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <circle cx="11" cy="11" r="8" />
                    <path d="M21 21l-4.35-4.35" />
                  </svg>
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder={copy.placeholder}
                    style={styles.searchInput}
                  />
                </div>
                <button type="submit" className="jn-btn" style={styles.heroPrimaryBtn}>
                  {copy.primaryCta}
                </button>
                <button
                  type="button"
                  className="jn-btn"
                  onClick={() => onTabChange('map')}
                  style={styles.heroSecondaryBtn}
                >
                  {copy.secondaryCta}
                </button>
              </form>
            </div>

            {/* Clean Engineering Pipeline Spec Card (No decorative mascots or fake values) */}
            <div style={styles.heroRight}>
              <div style={styles.pipelineCard}>
                <div style={styles.pipelineHeader}>
                  <span style={styles.pipelineKicker}>DECISION PIPELINE ARCHITECTURE</span>
                  <span style={styles.pipelineBadge}>SDG-04 · 2024 ISOLATED</span>
                </div>
                <div style={styles.pipelineList}>
                  <div style={styles.pipelineRow}>
                    <span style={styles.stepNum}>01</span>
                    <div>
                      <div style={styles.stepTitle}>Sensor Quality Gate (Hampel / MAD + Stuck)</div>
                      <div style={styles.stepSub}>Preserves raw_value; excludes suspect faults from trend scoring</div>
                    </div>
                  </div>
                  <div style={styles.pipelineRow}>
                    <span style={styles.stepNum}>02</span>
                    <div>
                      <div style={styles.stepTitle}>Depletion Scoring (35 / 25 / 20 / 20 Weights)</div>
                      <div style={styles.stepSub}>Depth decline, seasonal deviation, nearby agreement &amp; rain deficit</div>
                    </div>
                  </div>
                  <div style={styles.pipelineRow}>
                    <span style={styles.stepNum}>03</span>
                    <div>
                      <div style={styles.stepTitle}>Forecasting &amp; Multilingual Advisories</div>
                      <div style={styles.stepSub}>Chronological holdout CV + Bhashini-ready EN / MR / HI alerts</div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </header>
  );
};

const styles: Record<string, React.CSSProperties> = {
  headerRoot: {
    width: '100%',
    backgroundColor: '#ffffff',
    borderBottom: '1px solid #dce6f5',
  },
  topUtilityBar: {
    backgroundColor: '#070d2d',
    color: '#cbd5e1',
    fontSize: '0.73rem',
    padding: '0.4rem 1.75rem',
  },
  topUtilityInner: {
    maxWidth: '1360px',
    margin: '0 auto',
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: '0.6rem',
  },
  utilityLeft: { display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' },
  utilItem: { display: 'inline-flex', alignItems: 'center', gap: '0.32rem', fontWeight: 500 },
  utilDivider: { color: '#475569' },
  statusInlineBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '0.35rem',
    background: 'none',
    border: 'none',
    color: '#ffffff',
    fontSize: '0.73rem',
    fontWeight: 600,
    cursor: 'pointer',
    padding: 0,
  },
  liveDot: { width: '7px', height: '7px', borderRadius: '50%', display: 'inline-block' },
  utilityRight: { display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' },
  langSwitch: { display: 'inline-flex', alignItems: 'center', gap: '0.2rem' },
  langChip: {
    border: 'none',
    borderRadius: '5px',
    padding: '0.18rem 0.48rem',
    fontSize: '0.7rem',
    fontWeight: 600,
    cursor: 'pointer',
  },
  roleUtilityBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '0.32rem',
    backgroundColor: 'rgba(255,255,255,0.08)',
    border: '1px solid rgba(255,255,255,0.18)',
    color: '#ffffff',
    borderRadius: '5px',
    padding: '0.2rem 0.6rem',
    fontSize: '0.7rem',
    fontWeight: 700,
    cursor: 'pointer',
  },
  navBar: {
    position: 'relative',
    display: 'flex',
    alignItems: 'center',
    backgroundColor: '#ffffff',
    minHeight: '60px',
    borderBottom: '1px solid #dce6f5',
    overflow: 'hidden',
  },
  brandWing: {
    backgroundColor: '#0066ff',
    padding: '0.7rem 2.75rem 0.7rem 1.75rem',
    clipPath: 'polygon(0 0, 100% 0, 88% 100%, 0 100%)',
    display: 'flex',
    alignItems: 'center',
    flexShrink: 0,
    minHeight: '60px',
  },
  brandBtn: {
    display: 'flex',
    alignItems: 'center',
    gap: '0.55rem',
    background: 'none',
    border: 'none',
    cursor: 'pointer',
    color: '#ffffff',
    textAlign: 'left',
  },
  brandTextWrap: { display: 'flex', flexDirection: 'column', lineHeight: 1.1 },
  brandName: { fontSize: '1.14rem', fontWeight: 800, letterSpacing: '-0.02em', color: '#ffffff' },
  brandTag: { fontSize: '0.58rem', fontWeight: 700, letterSpacing: '0.08em', color: '#dbeafe' },
  navMainInner: {
    flex: 1,
    maxWidth: '1180px',
    margin: '0 auto',
    padding: '0.4rem 1.5rem 0.4rem 0.5rem',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: '0.85rem',
    minWidth: 0,
  },
  navLinksWrap: { flex: '1 1 auto', minWidth: 0, overflowX: 'auto' },
  navCtaBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '0.4rem',
    padding: '0.5rem 1rem',
    borderRadius: '7px',
    border: 'none',
    backgroundColor: '#0066ff',
    color: '#ffffff',
    fontSize: '0.8rem',
    fontWeight: 700,
    cursor: 'pointer',
    flexShrink: 0,
  },
  heroBand: {
    backgroundColor: '#f1f6fc',
    padding: '1.65rem 1.75rem 1.45rem',
  },
  heroInner: {
    maxWidth: '1360px',
    margin: '0 auto',
    display: 'grid',
    gridTemplateColumns: 'minmax(0, 1.15fr) minmax(320px, 0.95fr)',
    alignItems: 'center',
    gap: '1.75rem',
  },
  heroLeft: { display: 'flex', flexDirection: 'column', gap: '0.7rem' },
  heroTitle: {
    fontSize: 'clamp(1.65rem, 2.7vw, 2.2rem)',
    fontWeight: 800,
    letterSpacing: '-0.03em',
    color: '#0b1636',
    lineHeight: 1.18,
    margin: 0,
  },
  heroAccent: { color: '#0066ff' },
  heroSubtitle: {
    fontSize: '0.9rem',
    color: '#4e5d78',
    maxWidth: '580px',
    lineHeight: 1.55,
    margin: 0,
  },
  searchRow: { display: 'flex', alignItems: 'center', gap: '0.55rem', flexWrap: 'wrap', marginTop: '0.25rem' },
  searchInputWrap: {
    display: 'flex',
    alignItems: 'center',
    gap: '0.5rem',
    backgroundColor: '#ffffff',
    border: '1px solid #cbd9ee',
    borderRadius: '7px',
    padding: '0 0.8rem',
    height: '40px',
    minWidth: '230px',
    flex: '1 1 240px',
    maxWidth: '330px',
  },
  searchInput: { border: 'none', outline: 'none', backgroundColor: 'transparent', fontSize: '0.8rem', color: '#0b1636', width: '100%' },
  heroPrimaryBtn: {
    height: '40px',
    padding: '0 1.1rem',
    borderRadius: '7px',
    border: 'none',
    backgroundColor: '#0066ff',
    color: '#ffffff',
    fontSize: '0.82rem',
    fontWeight: 700,
    cursor: 'pointer',
  },
  heroSecondaryBtn: {
    height: '40px',
    padding: '0 1.05rem',
    borderRadius: '7px',
    border: '1px solid #cbd9ee',
    backgroundColor: '#ffffff',
    color: '#0b1636',
    fontSize: '0.82rem',
    fontWeight: 700,
    cursor: 'pointer',
  },
  heroRight: { display: 'flex', justifyContent: 'stretch' },
  pipelineCard: {
    width: '100%',
    backgroundColor: '#ffffff',
    border: '1px solid #dce6f5',
    borderRadius: '12px',
    padding: '1rem 1.15rem',
    boxShadow: '0 2px 10px rgba(7, 13, 45, 0.04)',
    display: 'flex',
    flexDirection: 'column',
    gap: '0.7rem',
  },
  pipelineHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: '0.5rem',
    paddingBottom: '0.5rem',
    borderBottom: '1px solid #eef3fb',
  },
  pipelineKicker: { fontSize: '0.67rem', fontWeight: 800, letterSpacing: '0.06em', color: '#0066ff' },
  pipelineBadge: {
    fontSize: '0.64rem',
    fontWeight: 700,
    fontFamily: 'var(--font-mono)',
    color: '#070d2d',
    backgroundColor: '#eff6ff',
    padding: '0.16rem 0.5rem',
    borderRadius: '5px',
  },
  pipelineList: { display: 'flex', flexDirection: 'column', gap: '0.55rem' },
  pipelineRow: { display: 'flex', alignItems: 'flex-start', gap: '0.65rem' },
  stepNum: {
    fontFamily: 'var(--font-mono)',
    fontSize: '0.68rem',
    fontWeight: 800,
    color: '#0066ff',
    backgroundColor: '#eff6ff',
    border: '1px solid #dbeafe',
    borderRadius: '5px',
    padding: '0.14rem 0.4rem',
    flexShrink: 0,
    marginTop: '0.08rem',
  },
  stepTitle: { fontSize: '0.78rem', fontWeight: 700, color: '#0b1636', lineHeight: 1.25 },
  stepSub: { fontSize: '0.71rem', color: '#64748b', lineHeight: 1.35 },
};
