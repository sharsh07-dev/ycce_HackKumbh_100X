import React, { useEffect } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Layout } from './components/Layout';
import { LoginLandingPage } from './components/LoginLandingPage';
import { FirebaseLiveMonitor } from './components/FirebaseLiveMonitor';
import { GoogleTranslateBridge } from './components/GoogleTranslateBridge';
import { useAppStore } from './stores/useAppStore';
import { fetchAuthConfig, fetchCurrentUser, refreshAccessToken } from './services/api';
import { OverviewPage } from './features/dashboard/OverviewPage';
import { NagpurGisMap } from './features/gis/NagpurGisMap';
import { AquiferDigitalTwinPage, DwlrMonitoringPage } from './features/stations/MonitoringAndTwinPages';
import { FaultVsDepletionPage, SensorQcCentrePage } from './features/sensor-qc/QcAndDepletionPages';
import { ForecastStudioPage, RechargeAndExtractionPage } from './features/forecasting/ForecastAndRechargePages';
import {
  CrisisCommandCentrePage,
  InterventionSimulatorPage,
  PolicyIntelligencePage,
} from './features/crisis/CrisisPolicySimulatorPages';
import {
  FieldOperationsPage,
  MultilingualAlertsPage,
  ReportsPage,
} from './features/field-operations/FieldMultilingualReportsPages';
import { EvaluationLabPage } from './features/evaluation/EvaluationAndAdminPages';
import { AdminDashboardPage } from './features/admin/AdminDashboardPage';
import { DroughtDetectionPage } from './features/drought/DroughtDetectionPage';
import {
  VidarbhaForecastPage,
  VidarbhaOverviewPage,
} from './features/jalrakshak/VidarbhaOverviewAndForecast';
import {
  VidarbhaAgriPage,
  VidarbhaGroundwaterPage,
} from './features/jalrakshak/VidarbhaGwAndAgri';
import {
  VidarbhaDataModelsPage,
  VidarbhaPlanningPage,
} from './features/jalrakshak/VidarbhaDataModelsAndPlanning';
import { JalSankatWorkspace } from './features/jalsankat/JalSankatWorkspace';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15000,
      retry: 1,
    },
  },
});

const AuthLifecycleSync: React.FC = () => {
  const { setAuthConfig, setAuth, clearAuth, syncFromStorage } = useAppStore();

  useEffect(() => {
    // 1. Load server auth environment config (APP_ENV, demo toggle, self-registration flag)
    fetchAuthConfig()
      .then((cfg) => setAuthConfig(cfg))
      .catch(() => {
        // fallback gracefully if backend still starting
      });

    // 2. Verify existing token in real time on mount against /auth/me
    const { token } = useAppStore.getState();
    if (token) {
      fetchCurrentUser()
        .then((freshUser) => {
          const curTok = useAppStore.getState().token;
          if (curTok) setAuth(curTok, freshUser);
        })
        .catch(() => {
          // 401 handler inside apiFetch already attempts refresh or clears revoked session
        });
    }

    // 3. Real-time cross-tab synchronization via storage events
    const onStorage = (e: StorageEvent) => {
      if (e.key && e.key.startsWith('aqua_')) {
        syncFromStorage();
      }
    };
    window.addEventListener('storage', onStorage);

    // 4. Proactive token refresh + live revocation heartbeat every 60s
    const timer = window.setInterval(async () => {
      const state = useAppStore.getState();
      if (!state.token) return;
      if (state.expiresAt && state.expiresAt - Date.now() < 120_000 && state.refreshToken) {
        await refreshAccessToken();
        return;
      }
      try {
        const freshUser = await fetchCurrentUser();
        const curTok = useAppStore.getState().token;
        if (curTok && freshUser.is_active === false) {
          clearAuth('Account deactivated by administrator.');
        } else if (curTok) {
          setAuth(curTok, freshUser);
        }
      } catch {
        // handled inside apiFetch
      }
    }, 60_000);

    return () => {
      window.removeEventListener('storage', onStorage);
      window.clearInterval(timer);
    };
  }, [setAuthConfig, setAuth, clearAuth, syncFromStorage]);

  return null;
};

const ActiveView: React.FC = () => {
  const { activePage, setActivePage } = useAppStore();
  if (activePage.startsWith('jalsankat-')) {
    return <JalSankatWorkspace activePage={activePage} onNavigate={setActivePage} />;
  }
  switch (activePage) {
    case 'jalrakshak-overview':
      return <VidarbhaOverviewPage />;
    case 'jalrakshak-forecast':
      return <VidarbhaForecastPage />;
    case 'jalrakshak-groundwater':
      return <VidarbhaGroundwaterPage />;
    case 'jalrakshak-agri':
      return <VidarbhaAgriPage />;
    case 'jalrakshak-models':
      return <VidarbhaDataModelsPage />;
    case 'jalrakshak-planning':
      return <VidarbhaPlanningPage />;
    case 'overview':
      return <OverviewPage />;
    case 'drought-detection':
      return <DroughtDetectionPage />;
    case 'gis':
      return <NagpurGisMap />;
    case 'monitoring':
      return <DwlrMonitoringPage />;
    case 'sensor-qc':
      return <SensorQcCentrePage />;
    case 'fault-depletion':
      return <FaultVsDepletionPage />;
    case 'forecast-studio':
      return <ForecastStudioPage />;
    case 'recharge-extraction':
      return <RechargeAndExtractionPage />;
    case 'digital-twin':
      return <AquiferDigitalTwinPage />;
    case 'crisis-command':
      return <CrisisCommandCentrePage />;
    case 'policy-rag':
      return <PolicyIntelligencePage />;
    case 'intervention-simulator':
      return <InterventionSimulatorPage />;
    case 'field-operations':
      return <FieldOperationsPage />;
    case 'multilingual-alerts':
      return <MultilingualAlertsPage />;
    case 'reports':
      return <ReportsPage />;
    case 'evaluation-lab':
      return <EvaluationLabPage />;
    default:
      return <OverviewPage />;
  }
};

const AppContent: React.FC = () => {
  const user = useAppStore((s) => s.user);
  const activePage = useAppStore((s) => s.activePage);
  if (!user) {
    return <LoginLandingPage />;
  }
  if (activePage === 'administration') {
    return (
      <>
        <FirebaseLiveMonitor />
        <AdminDashboardPage />
      </>
    );
  }
  return (
    <>
      <FirebaseLiveMonitor />
      <Layout>
        <ActiveView />
      </Layout>
    </>
  );
};

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <GoogleTranslateBridge />
      <AuthLifecycleSync />
      <AppContent />
    </QueryClientProvider>
  );
}

export default App;
