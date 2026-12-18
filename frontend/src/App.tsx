import React, { useEffect, useState, useCallback } from 'react';
import { Header } from './components/Header';
import { OverviewPage } from './pages/OverviewPage';
import { GroundwaterMapPage } from './pages/GroundwaterMapPage';
import { SensorQCPage } from './pages/SensorQCPage';
import { DepletionPage } from './pages/DepletionPage';
import { ForecastingPage } from './pages/ForecastingPage';
import { AlertsDecisionsPage } from './pages/AlertsDecisionsPage';
import { DataSimulationPage } from './pages/DataSimulationPage';
import { Dashboard } from './pages/Dashboard';
import { DiscoveryPage } from './pages/DiscoveryPage';
import { SatellitePage } from './pages/SatellitePage';
import { AnalysisPage } from './pages/AnalysisPage';
import { IntegrationsPanel } from './components/IntegrationsPanel';
import { AuthModal } from './components/AuthModal';
import {
  GWUser,
  HealthStatus,
  IntegrationsStatusResponse,
  checkHealth,
  fetchCurrentUser,
  getIntegrationsStatus,
  listGWStations,
} from './api';

const VALID_TABS = [
  'overview',
  'map',
  'qc',
  'depletion',
  'forecast',
  'alerts',
  'data',
  'settings',
  // Legacy surface-water tabs preserved
  'analysis',
  'discovery',
  'satellite',
  'sources',
];

class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  { hasError: boolean; error: Error | null }
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: unknown) {
    console.error('ErrorBoundary caught error:', error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div style={errorStyles.box}>
          <h3 style={errorStyles.title}>Workstation Rendering Error</h3>
          <p style={errorStyles.msg}>
            {this.state.error?.message || 'An unexpected error occurred while rendering this view.'}
          </p>
          <button
            type="button"
            className="jn-btn"
            onClick={() => this.setState({ hasError: false, error: null })}
            style={errorStyles.btn}
          >
            Retry View
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

const errorStyles: Record<string, React.CSSProperties> = {
  box: { padding: '2rem', textAlign: 'center', backgroundColor: '#fef2f2', border: '1px solid #fecaca', borderRadius: '16px', margin: '1.5rem' },
  title: { color: '#991b1b', marginBottom: '0.5rem', fontSize: '1rem', fontWeight: 700 },
  msg: { color: '#7f1d1d', fontFamily: 'var(--font-mono)', fontSize: '0.84rem' },
  btn: { marginTop: '1rem', padding: '0.52rem 1.2rem', borderRadius: '8px', cursor: 'pointer', backgroundColor: '#0066ff', color: '#fff', border: 'none', fontWeight: 700 },
};

export const App: React.FC = () => {
  const [currentTab, setCurrentTab] = useState<string>(() => {
    try {
      const p = new URLSearchParams(window.location.search).get('tab');
      if (p && VALID_TABS.includes(p)) return p;
    } catch {
      // ignore
    }
    return 'overview';
  });

  const [selectedStationId, setSelectedStationId] = useState<string | undefined>(undefined);
  const [selectedWbIdForAnalysis, setSelectedWbIdForAnalysis] = useState<string | null>(null);
  const [language, setLanguage] = useState<'EN' | 'HI' | 'MR'>('EN');
  const [backendStatus, setBackendStatus] = useState<'checking' | 'connected' | 'offline'>('checking');
  const [healthData, setHealthData] = useState<HealthStatus | null>(null);
  const [integrationsStatus, setIntegrationsStatus] = useState<IntegrationsStatusResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [currentUser, setCurrentUser] = useState<GWUser | null>(null);
  const [isAuthOpen, setIsAuthOpen] = useState<boolean>(false);
  const [refreshNonce, setRefreshNonce] = useState<number>(0);

  const handleTabChange = useCallback((tab: string) => {
    setCurrentTab(tab);
    try {
      const url = new URL(window.location.href);
      url.searchParams.set('tab', tab);
      window.history.replaceState({}, '', url.toString());
    } catch {
      // ignore
    }
  }, []);

  const handleSelectStationForScreen = useCallback(
    (stationId: string, tab: string) => {
      setSelectedStationId(stationId);
      handleTabChange(tab);
    },
    [handleTabChange],
  );

  const handleHeroSearchStation = useCallback(
    async (query: string) => {
      const q = query.trim().toLowerCase();
      try {
        const res = await listGWStations();
        const match = res.items.find(
          (s) =>
            s.name.toLowerCase().includes(q) ||
            s.station_code.toLowerCase().includes(q) ||
            (s.taluka || '').toLowerCase().includes(q),
        );
        if (match) {
          setSelectedStationId(match.id);
          handleTabChange('qc');
          return;
        }
      } catch {
        // ignore
      }
      handleTabChange('map');
    },
    [handleTabChange],
  );

  const handleNavigateToAnalysis = useCallback(
    (waterBodyId?: string) => {
      if (waterBodyId) setSelectedWbIdForAnalysis(waterBodyId);
      handleTabChange('analysis');
    },
    [handleTabChange],
  );

  const handleNavigateToMap = useCallback(
    (waterBodyId?: string) => {
      if (waterBodyId) {
        try {
          localStorage.setItem('jalnetra_selected_wb_id', waterBodyId);
        } catch {
          // ignore
        }
      }
      handleTabChange('map');
    },
    [handleTabChange],
  );

  const fetchStatus = useCallback(async () => {
    setBackendStatus('checking');
    try {
      const [data, intData, user] = await Promise.all([
        checkHealth(),
        getIntegrationsStatus().catch(() => null),
        fetchCurrentUser(),
      ]);
      setHealthData(data);
      if (intData) setIntegrationsStatus(intData);
      setCurrentUser(user);
      setBackendStatus('connected');
      setErrorMessage(null);
    } catch (err: unknown) {
      setHealthData(null);
      setBackendStatus('offline');
      setErrorMessage(err instanceof Error ? err.message : 'Failed to connect to backend server');
    }
  }, []);

  useEffect(() => {
    fetchStatus();
    const interval = setInterval(fetchStatus, 30000);
    return () => clearInterval(interval);
  }, [fetchStatus]);

  const missingKeysCount = integrationsStatus?.missing_required_keys.length ?? 0;

  return (
    <div style={styles.appContainer}>
      <Header
        status={backendStatus}
        currentTab={currentTab}
        onTabChange={handleTabChange}
        missingKeysCount={missingKeysCount}
        currentUser={currentUser}
        onOpenAuth={() => setIsAuthOpen(true)}
        onSearchStation={handleHeroSearchStation}
        onPrimaryAction={() => handleTabChange('data')}
        language={language}
        onLanguageChange={setLanguage}
      />

      <AuthModal
        open={isAuthOpen}
        currentUser={currentUser}
        onClose={() => setIsAuthOpen(false)}
        onAuthenticated={setCurrentUser}
      />

      {/* Floating Right-Edge Quick Auth & Settings Dock */}
      <button
        type="button"
        onClick={() => handleTabChange(currentTab === 'settings' ? 'overview' : 'settings')}
        title="Settings, Roles & API Keys"
        style={styles.floatingDockBtn}
        aria-label="Open Settings"
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#ffffff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <line x1="4" y1="21" x2="4" y2="14" />
          <line x1="4" y1="10" x2="4" y2="3" />
          <line x1="12" y1="21" x2="12" y2="12" />
          <line x1="12" y1="8" x2="12" y2="3" />
          <line x1="20" y1="21" x2="20" y2="16" />
          <line x1="20" y1="12" x2="20" y2="3" />
          <line x1="1" y1="14" x2="7" y2="14" />
          <line x1="9" y1="8" x2="15" y2="8" />
          <line x1="17" y1="16" x2="23" y2="16" />
        </svg>
      </button>

      {/* Scroll-to-Top Floating Electric Blue Button (Aquabrim UI) */}
      <button
        type="button"
        onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
        title="Back to top"
        style={styles.scrollTopBtn}
        aria-label="Scroll to top"
      >
        ↑
      </button>

      <main style={currentTab === 'map' ? styles.mapMainContent : styles.mainContent}>
        {currentTab === 'overview' && (
          <OverviewPage
            key={`ov-${refreshNonce}`}
            backendStatus={backendStatus}
            onRefreshAll={fetchStatus}
            onNavigateTab={handleTabChange}
            onSelectStationForScreen={handleSelectStationForScreen}
          />
        )}
        {currentTab === 'map' && (
          <ErrorBoundary>
            <GroundwaterMapPage
              onSelectStationForScreen={handleSelectStationForScreen}
              onNavigateToAnalysis={handleNavigateToAnalysis}
            />
          </ErrorBoundary>
        )}
        {currentTab === 'qc' && (
          <SensorQCPage
            initialStationId={selectedStationId}
            currentUser={currentUser}
            onRequireAuth={() => setIsAuthOpen(true)}
          />
        )}
        {currentTab === 'depletion' && (
          <DepletionPage initialStationId={selectedStationId} />
        )}
        {currentTab === 'forecast' && (
          <ForecastingPage initialStationId={selectedStationId} />
        )}
        {currentTab === 'alerts' && (
          <AlertsDecisionsPage
            currentUser={currentUser}
            onRequireAuth={() => setIsAuthOpen(true)}
            onOpenSettings={() => handleTabChange('settings')}
          />
        )}
        {currentTab === 'data' && (
          <DataSimulationPage
            currentUser={currentUser}
            onRequireAuth={() => setIsAuthOpen(true)}
            onDataChanged={() => setRefreshNonce((n) => n + 1)}
          />
        )}
        {currentTab === 'settings' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
            {/* Role & Legacy Modules Quick Access */}
            <section className="jn-card" style={{ padding: '1.25rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
                <div>
                  <div style={{ fontSize: '0.68rem', fontWeight: 800, color: '#0066ff', letterSpacing: '0.06em' }}>ACCESS CONTROL &amp; INTEGRATED MODULES</div>
                  <h2 style={{ fontSize: '1.05rem', fontWeight: 800, margin: '0.15rem 0' }}>
                    Role Session &amp; Surface-Water Modules
                  </h2>
                  <p style={{ fontSize: '0.8rem', color: '#4b5563' }}>
                    {currentUser
                      ? `Signed in as ${currentUser.full_name} (${currentUser.role}).`
                      : 'Sign in as District Groundwater Officer, Technical Analyst, or Administrator to run QC, overrides, uploads, and alert updates.'}
                  </p>
                </div>
                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                  <button type="button" className="jn-btn" style={styles.pillDark} onClick={() => setIsAuthOpen(true)}>
                    {currentUser ? 'Manage Account / Sign Out' : 'Sign In'}
                  </button>
                  <button type="button" className="jn-btn" style={styles.pillLight} onClick={() => handleTabChange('discovery')}>
                    Surface Discovery
                  </button>
                  <button type="button" className="jn-btn" style={styles.pillLight} onClick={() => handleTabChange('satellite')}>
                    Sentinel-2 Scenes
                  </button>
                  <button type="button" className="jn-btn" style={styles.pillLight} onClick={() => handleTabChange('analysis')}>
                    Surface Spectral
                  </button>
                  <button type="button" className="jn-btn" style={styles.pillLight} onClick={() => handleTabChange('sources')}>
                    Storage &amp; DB
                  </button>
                </div>
              </div>
            </section>
            <IntegrationsPanel onStatusUpdated={setIntegrationsStatus} />
          </div>
        )}
        {currentTab === 'analysis' && (
          <ErrorBoundary>
            <AnalysisPage
              initialWaterBodyId={selectedWbIdForAnalysis || undefined}
              onNavigateToMap={handleNavigateToMap}
            />
          </ErrorBoundary>
        )}
        {currentTab === 'discovery' && (
          <DiscoveryPage onNavigateToMap={handleNavigateToMap} />
        )}
        {currentTab === 'satellite' && (
          <SatellitePage onNavigateToAnalysis={handleNavigateToAnalysis} />
        )}
        {currentTab === 'sources' && (
          <Dashboard
            status={backendStatus}
            healthData={healthData}
            error={errorMessage}
            onRefresh={fetchStatus}
            onNavigateToMap={handleNavigateToMap}
            onNavigateToAnalysis={handleNavigateToAnalysis}
          />
        )}
      </main>

      <footer style={styles.footer}>
        <div style={styles.footerInner}>
          <span>JalNetra Groundwater OS · Nagpur District, Maharashtra (HackKumbh SDG-04)</span>
          <span style={styles.footerMono}>
            DWLR Hampel QC · Depletion Engine · Chronological ML Forecast · Sentinel-2 · Open-Meteo
          </span>
        </div>
      </footer>
    </div>
  );
};

const styles: Record<string, React.CSSProperties> = {
  appContainer: { display: 'flex', flexDirection: 'column', minHeight: '100vh', backgroundColor: 'var(--color-bg)', position: 'relative' },
  mainContent: { flex: 1, padding: '1.5rem 1.75rem 2.5rem', maxWidth: '1360px', width: '100%', margin: '0 auto' },
  mapMainContent: { flex: 1, width: '100%', height: 'calc(100vh - 104px)', minHeight: '600px', display: 'flex', flexDirection: 'column', position: 'relative', overflow: 'hidden', padding: 0, margin: 0 },
  floatingDockBtn: { position: 'fixed', right: '0', top: '245px', width: '38px', height: '42px', borderRadius: '10px 0 0 10px', backgroundColor: '#070d2d', border: 'none', boxShadow: '0 4px 14px rgba(7, 13, 45, 0.25)', display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: 'pointer', zIndex: 900 },
  scrollTopBtn: { position: 'fixed', right: '20px', bottom: '20px', width: '38px', height: '38px', borderRadius: '9999px', backgroundColor: '#0066ff', color: '#ffffff', border: 'none', boxShadow: '0 6px 16px rgba(0, 102, 255, 0.35)', display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: 'pointer', zIndex: 900, fontWeight: 800, fontSize: '0.95rem' },
  pillDark: { padding: '0.48rem 1rem', borderRadius: '8px', border: 'none', backgroundColor: '#0066ff', color: '#ffffff', fontSize: '0.78rem', fontWeight: 700, cursor: 'pointer' },
  pillLight: { padding: '0.48rem 1rem', borderRadius: '8px', border: '1px solid #c7d9f3', backgroundColor: '#ffffff', color: '#0b1636', fontSize: '0.78rem', fontWeight: 600, cursor: 'pointer' },
  footer: { backgroundColor: '#070d2d', color: '#cbd5e1', padding: '0.9rem 1.75rem', fontSize: '0.75rem' },
  footerInner: { maxWidth: '1360px', margin: '0 auto', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' },
  footerMono: { fontFamily: 'var(--font-mono)', fontWeight: 500, fontSize: '0.72rem', color: '#93c5fd' },
};

export default App;
