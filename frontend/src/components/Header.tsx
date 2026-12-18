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
  { title: string; subtitle: string; placeholder: string; cta: string }
> = {
  EN: {
    title: 'JalNetra Groundwater OS',
    subtitle: 'Nagpur District sensor fault discrimination, depletion detection, and evaluated groundwater forecasting.',
    placeholder: 'Search Nagpur station or basin (Katol, Saoner, Hingna...)',
    cta: 'Open Sim Lab',
  },
  HI: {
    title: 'जलनेत्र भूजल बुद्धिमत्ता ओएस',
    subtitle: 'नागपुर जिले में सेंसर दोष पहचान, भूजल स्तर गिरावट विश्लेषण और मूल्यांकित पूर्वानुमान।',
    placeholder: 'नागपुर स्टेशन खोजें (काटोल, सावनेर, हिंगना...)',
    cta: 'सिमुलेशन लैब',
  },
  MR: {
    title: 'जलनेत्र भूजल बुद्धिमत्ता ओएस',
    subtitle: 'नागपूर जिल्ह्यातील सेन्सर दोष ओळख, भूजल घट विश्लेषण आणि मूल्यांकित अंदाज प्रणाली.',
    placeholder: 'नागपूर स्टेशन शोधा (काटोल, सावनेर, हिंगणा...)',
    cta: 'सिम्युलेशन लॅब',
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
  const showHero = currentTab !== 'map';

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (searchQuery.trim() && onSearchStation) {
      onSearchStation(searchQuery.trim());
    } else if (onPrimaryAction) {
      onPrimaryAction();
    }
  };

  return (
    <header style={styles.heroBand}>
      <div style={styles.topRow}>
        <button
          type="button"
          onClick={() => onTabChange('overview')}
          style={styles.logoCard}
          title="JalNetra Groundwater OS Home"
        >
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path
              d="M12 2.5C12 2.5 5.5 9.8 5.5 14.5C5.5 18.09 8.41 21 12 21C15.59 21 18.5 18.09 18.5 14.5C18.5 9.8 12 2.5 12 2.5Z"
              fill="#7c3aed"
            />
            <path
              d="M8.5 14.2C9.7 13 11 13 12 14.2C13 15.4 14.3 15.4 15.5 14.2"
              stroke="#ffffff"
              strokeWidth="1.6"
              strokeLinecap="round"
            />
          </svg>
        </button>

        <div style={styles.navCenter}>
          <Navigation
            currentTab={currentTab}
            onTabChange={onTabChange}
            missingKeysCount={missingKeysCount}
          />
        </div>

        <div style={styles.rightCluster}>
          <div style={styles.langPill} role="group" aria-label="Language toggle">
            <span style={styles.globeIcon} aria-hidden="true">🌐</span>
            {(['EN', 'HI', 'MR'] as const).map((lang) => {
              const label = lang === 'EN' ? 'EN' : lang === 'HI' ? 'हि' : 'म';
              const active = language === lang;
              return (
                <button
                  key={lang}
                  type="button"
                  onClick={() => onLanguageChange?.(lang)}
                  style={{
                    ...styles.langChip,
                    backgroundColor: active ? '#14181f' : 'transparent',
                    color: active ? '#ffffff' : '#374151',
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
            style={styles.rolePill}
            title="Sign in or switch officer/analyst/admin role"
          >
            <span>{currentUser ? `👤 ${currentUser.role.toUpperCase()}` : '🔒 Sign In'}</span>
          </button>

          <button
            type="button"
            onClick={() => onTabChange('settings')}
            style={styles.liveFeedPill}
            title="Backend connectivity & API settings"
          >
            <span
              style={{
                ...styles.liveDot,
                backgroundColor:
                  status === 'connected'
                    ? '#4d7c0f'
                    : status === 'checking'
                    ? '#d97706'
                    : '#dc2626',
                animation: status === 'connected' ? 'jn-pulse 2s infinite' : undefined,
              }}
            />
            <span>{status === 'connected' ? 'Live Feed' : status === 'checking' ? 'Syncing' : 'Offline'}</span>
          </button>
        </div>
      </div>

      {showHero && (
        <div style={styles.heroContent}>
          <div style={styles.heroLeft}>
            <h1 style={styles.heroTitle}>{copy.title}</h1>
            <p style={styles.heroSubtitle}>{copy.subtitle}</p>

            <form onSubmit={handleSearchSubmit} style={styles.searchRow}>
              <div style={styles.searchInputWrap}>
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#6b7280" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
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

              <button type="submit" className="jn-btn" style={styles.ctaBtn}>
                <span>{copy.cta}</span>
                <span aria-hidden="true">→</span>
              </button>
            </form>
          </div>

          <div style={styles.heroRight}>
            <span style={styles.sparklePlus} aria-hidden="true">+</span>
            <div style={styles.mascotCard} title="JalNetra Hydro Mascot">
              <svg width="78" height="78" viewBox="0 0 96 96" fill="none" aria-hidden="true">
                <path
                  d="M48 10C48 10 22 39 22 58C22 72.36 33.64 84 48 84C62.36 84 74 72.36 74 58C74 39 48 10 48 10Z"
                  fill="#84cc16"
                  stroke="#365314"
                  strokeWidth="2.8"
                />
                <path d="M32 52C32 45 36 38 40 33" stroke="#d9f99d" strokeWidth="3" strokeLinecap="round" />
                <circle cx="39" cy="54" r="7.5" fill="#ecfccb" stroke="#14181f" strokeWidth="2.4" />
                <circle cx="57" cy="54" r="7.5" fill="#ecfccb" stroke="#14181f" strokeWidth="2.4" />
                <line x1="46.5" y1="54" x2="49.5" y2="54" stroke="#14181f" strokeWidth="2.4" />
                <circle cx="39.5" cy="54" r="2.6" fill="#14181f" />
                <circle cx="56.5" cy="54" r="2.6" fill="#14181f" />
                <path d="M44 65C46 67.5 50 67.5 52 65" stroke="#14181f" strokeWidth="2.4" strokeLinecap="round" />
                <circle cx="48" cy="74" r="3" fill="#0284c7" opacity="0.8" />
              </svg>
            </div>
          </div>
        </div>
      )}
    </header>
  );
};

const styles: Record<string, React.CSSProperties> = {
  heroBand: { backgroundColor: '#b8e92b', padding: '0.85rem 1.75rem 1.45rem', color: '#111827', borderBottom: '1px solid rgba(20, 24, 31, 0.08)' },
  topRow: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '0.75rem', maxWidth: '1360px', margin: '0 auto', flexWrap: 'wrap' },
  logoCard: { width: '38px', height: '38px', borderRadius: '11px', backgroundColor: '#ffffff', border: 'none', boxShadow: '0 2px 6px rgba(17, 24, 39, 0.08)', display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: 'pointer', flexShrink: 0 },
  navCenter: { flex: '1 1 auto', display: 'flex', justifyContent: 'center', minWidth: 0 },
  rightCluster: { display: 'flex', alignItems: 'center', gap: '0.45rem', flexShrink: 0 },
  langPill: { display: 'inline-flex', alignItems: 'center', gap: '0.2rem', backgroundColor: '#ffffff', borderRadius: '9999px', padding: '0.22rem 0.35rem', boxShadow: '0 1px 3px rgba(17, 24, 39, 0.06)' },
  globeIcon: { fontSize: '0.78rem', paddingLeft: '0.2rem' },
  langChip: { border: 'none', borderRadius: '9999px', padding: '0.18rem 0.5rem', fontSize: '0.7rem', fontWeight: 700, cursor: 'pointer' },
  rolePill: { display: 'inline-flex', alignItems: 'center', backgroundColor: '#14181f', border: 'none', borderRadius: '9999px', padding: '0.35rem 0.78rem', fontSize: '0.72rem', fontWeight: 700, color: '#ffffff', cursor: 'pointer' },
  liveFeedPill: { display: 'inline-flex', alignItems: 'center', gap: '0.4rem', backgroundColor: '#ffffff', border: 'none', borderRadius: '9999px', padding: '0.35rem 0.78rem', fontSize: '0.74rem', fontWeight: 700, color: '#14181f', cursor: 'pointer', boxShadow: '0 1px 3px rgba(17, 24, 39, 0.06)' },
  liveDot: { width: '7px', height: '7px', borderRadius: '50%', display: 'inline-block' },
  heroContent: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '1.5rem', maxWidth: '1360px', margin: '1.35rem auto 0.25rem', flexWrap: 'wrap' },
  heroLeft: { flex: '1 1 520px' },
  heroTitle: { fontSize: 'clamp(1.65rem, 2.8vw, 2.15rem)', fontWeight: 800, letterSpacing: '-0.03em', color: '#111827', margin: '0 0 0.3rem', lineHeight: 1.15 },
  heroSubtitle: { fontSize: '0.92rem', color: '#273114', fontWeight: 500, margin: '0 0 1.1rem' },
  searchRow: { display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' },
  searchInputWrap: { display: 'flex', alignItems: 'center', gap: '0.55rem', backgroundColor: '#ffffff', borderRadius: '9999px', padding: '0 1rem', height: '42px', minWidth: '280px', flex: '0 1 350px', boxShadow: '0 2px 6px rgba(17, 24, 39, 0.06)' },
  searchInput: { border: 'none', outline: 'none', backgroundColor: 'transparent', fontSize: '0.84rem', color: '#111827', width: '100%' },
  ctaBtn: { display: 'inline-flex', alignItems: 'center', gap: '0.45rem', height: '42px', padding: '0 1.25rem', borderRadius: '9999px', border: 'none', backgroundColor: '#14181f', color: '#ffffff', fontSize: '0.84rem', fontWeight: 700, cursor: 'pointer', boxShadow: '0 2px 8px rgba(20, 24, 31, 0.2)' },
  heroRight: { position: 'relative', display: 'flex', alignItems: 'center', justifyContent: 'center', paddingRight: '0.25rem' },
  sparklePlus: { position: 'absolute', top: '-10px', left: '-14px', fontSize: '1.15rem', fontWeight: 600, color: '#3f6212', userSelect: 'none' },
  mascotCard: { width: '108px', height: '108px', borderRadius: '22px', backgroundColor: '#ffffff', boxShadow: '0 10px 24px rgba(17, 24, 39, 0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center', border: '4px solid rgba(255, 255, 255, 0.75)' },
};
