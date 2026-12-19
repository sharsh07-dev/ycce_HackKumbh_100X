import React, { useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import {
  Activity,
  AlertTriangle,
  BarChart3,
  BookOpen,
  ClipboardCheck,
  Cpu,
  Database,
  Droplets,
  FileSpreadsheet,
  Flame,
  FlaskConical,
  Globe2,
  KeyRound,
  Layers,
  LogIn,
  LogOut,
  MapPin,
  Menu,
  MessageSquareWarning,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  Sparkles,
  Sprout,
  Truck,
  Users,
  Wrench,
  X,
} from 'lucide-react';
import { useAppStore } from '../stores/useAppStore';
import { useFirebaseSignalStore } from '../stores/useFirebaseSignalStore';
import { prefersReducedMotion, useGsapPageChoreography } from '../hooks/useGsapAnimations';
import { logoutSession } from '../services/api';
import type { NavPageId } from '../types';
import { GUEST_ALLOWED_PAGES, ROLE_ALLOWED_PAGES, ROLE_DEFAULT_PAGES } from '../utils/roles';
import { useTranslation } from 'react-i18next';
import { getNavLabel, tr } from '../utils/i18n';
import { AuthModal } from './AuthModal';
import { LanguageTranslatorMenu } from './LanguageTranslatorMenu';

const NAV_TABS: Array<{ id: NavPageId; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'jalrakshak-overview', label: 'Vidarbha Overview', icon: Sparkles },
  { id: 'jalrakshak-forecast', label: '30/60/90d Forecast', icon: Flame },
  { id: 'jalrakshak-groundwater', label: 'GW Intelligence', icon: Droplets },
  { id: 'jalrakshak-agri', label: 'Agri Stress', icon: Sprout },
  { id: 'jalrakshak-models', label: 'Sources & Models', icon: Database },
  { id: 'jalrakshak-planning', label: 'Warnings & Plan', icon: AlertTriangle },
  { id: 'jalsankat-overview', label: 'Overview', icon: Sparkles },
  { id: 'jalsankat-map', label: 'Live Crisis Map', icon: MapPin },
  { id: 'jalsankat-reports', label: 'Citizen Reports', icon: MessageSquareWarning },
  { id: 'jalsankat-sources', label: 'Water Sources', icon: Droplets },
  { id: 'jalsankat-demand', label: 'Village Demand', icon: BarChart3 },
  { id: 'jalsankat-allocation', label: 'Smart Allocation', icon: Cpu },
  { id: 'jalsankat-tankers', label: 'Tanker Operations', icon: Truck },
  { id: 'jalsankat-field', label: 'Field Officers', icon: ClipboardCheck },
  { id: 'jalsankat-restoration', label: 'Restoration Projects', icon: Wrench },
  { id: 'jalsankat-alerts', label: 'Alerts', icon: AlertTriangle },
  { id: 'jalsankat-impact', label: 'Impact Reports', icon: FileSpreadsheet },
  { id: 'jalsankat-admin', label: 'Administration', icon: Users },
  { id: 'overview', label: 'Station Overview', icon: BarChart3 },
  { id: 'drought-detection', label: 'Drought Detection', icon: Flame },
  { id: 'crisis-command', label: 'Crisis Alerts', icon: AlertTriangle },
  { id: 'forecast-studio', label: 'Forecasts', icon: Droplets },
  { id: 'field-operations', label: 'Field Ops', icon: ClipboardCheck },
  { id: 'gis', label: 'GIS Map', icon: MapPin },
  { id: 'monitoring', label: 'Sensor Data', icon: Activity },
  { id: 'sensor-qc', label: 'Sensor QC', icon: ShieldAlert },
  { id: 'fault-depletion', label: 'Fault vs Drop', icon: ShieldCheck },
  { id: 'recharge-extraction', label: 'Recharge & Stage', icon: Database },
  { id: 'digital-twin', label: 'Digital Twin', icon: Layers },
  { id: 'policy-rag', label: 'Policy Lookup', icon: BookOpen },
  { id: 'intervention-simulator', label: 'Simulator', icon: Sliders },
  { id: 'multilingual-alerts', label: 'Multilingual & Bot', icon: Globe2 },
  { id: 'reports', label: 'Reports', icon: FileSpreadsheet },
  { id: 'evaluation-lab', label: '60s Lab', icon: FlaskConical },
];

export const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { t } = useTranslation();
  const { user, sessionNotice, setSessionNotice, activePage, setActivePage, setAuthModalOpen, uiLang } = useAppStore();
  const sseConnected = useFirebaseSignalStore((s) => s.sseConnected);
  const lastTransmission = useFirebaseSignalStore((s) => s.lastTransmission);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const navBarRef = useRef<HTMLDivElement>(null);
  const mainRef = useRef<HTMLElement>(null);

  const allowedPages = (user ? ROLE_ALLOWED_PAGES[user.role] : GUEST_ALLOWED_PAGES) ?? GUEST_ALLOWED_PAGES;
  const inJalSankatMode = activePage.startsWith('jalsankat-');
  const hasJalSankatAccess = allowedPages.some((p) => p.startsWith('jalsankat-'));
  const hasCoreAccess = allowedPages.some((p) => !p.startsWith('jalsankat-'));
  const visibleTabs = NAV_TABS.filter(
    (tab) =>
      (allowedPages.includes(tab.id) || (tab.id === 'digital-twin' && activePage === 'digital-twin')) &&
      (inJalSankatMode ? tab.id.startsWith('jalsankat-') : !tab.id.startsWith('jalsankat-'))
  );

  useGsapPageChoreography(mainRef, `${activePage}:${user?.role ?? 'guest'}`);

  useEffect(() => {
    const isDrilldownAllowed = activePage === 'digital-twin' && user?.role !== 'field_officer';
    if (!allowedPages.includes(activePage) && !isDrilldownAllowed) {
      setActivePage(user ? ROLE_DEFAULT_PAGES[user.role] ?? 'overview' : 'overview');
    }
  }, [user, activePage, allowedPages, setActivePage]);

  useEffect(() => {
    const bar = navBarRef.current;
    if (!bar || prefersReducedMotion()) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        '.gsap-htab',
        { y: -5, opacity: 0 },
        { y: 0, opacity: 1, duration: 0.28, stagger: 0.025, ease: 'power2.out', clearProps: 'transform,opacity' }
      );
    }, bar);
    return () => ctx.revert();
  }, [user?.role]);

  return (
    /* Outer Violet -> Magenta Rose -> Warm Orange aura border */
    <div className="min-h-screen p-2 sm:p-3.5 bg-gradient-to-br from-[#8B5CF6]/45 via-[#EC4899]/35 to-[#F97316]/45">
      {/* Main Rounded Luminous Rose-Blush Stage */}
      <div className="min-h-[calc(100vh-1.75rem)] flex flex-col rounded-[26px] bg-gradient-to-b from-[#FFFCFD] via-[#FDF2F5] to-[#FEF5F2] border border-white/80 shadow-[0_24px_80px_-20px_rgba(17,17,22,0.16)] overflow-x-clip">
        {/* Clean Livo Two-Row Enterprise Command Header (Zero Clipped Tabs) */}
        <header className="sticky top-0 z-30 rounded-t-[26px] bg-white/85 backdrop-blur-xl border-b border-[#ECE2E7]/80 px-4 sm:px-8 shrink-0">
          <div className="max-w-[1440px] mx-auto h-14 flex items-center justify-between gap-3">
            {/* Left Obsidian Logo Mark */}
            <div className="flex items-center gap-3 shrink-0">
              <button
                onClick={() => setMobileMenuOpen((v) => !v)}
                className="lg:hidden p-2 rounded-full border border-[#ECE2E7] bg-white text-[#111116]"
                aria-label="Toggle navigation"
              >
                {mobileMenuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
              </button>
              <div className="h-9 w-9 rounded-2xl bg-[#0E0E12] text-white flex items-center justify-center shadow-[0_6px_18px_-4px_rgba(14,14,18,0.45)]">
                <Droplets className="h-4 w-4 text-white" />
              </div>
              <div className="leading-tight hidden sm:block">
                <div className="text-sm font-bold tracking-tight text-[#111116]">
                  {inJalSankatMode ? 'AquaSafe · Relief OS' : 'AquaSafe'}
                </div>
                <div className="text-[10px] font-medium text-[#6B6670]">{tr('regionTag', uiLang)}</div>
              </div>
            </div>

            {/* Right Clean Utility Controls */}
            <div className="flex items-center gap-2 shrink-0">
              <div
                className={`hidden xl:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium border ${
                  sseConnected
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : 'bg-slate-50 border-slate-200 text-slate-600'
                }`}
                title="Real-time cross-dashboard SSE transmission status"
              >
                <span className={`h-2 w-2 rounded-full ${sseConnected ? 'bg-emerald-500 animate-pulse' : 'bg-slate-400'}`} />
                <span>
                  {lastTransmission
                    ? `Synced: ${lastTransmission.entity} ${lastTransmission.action}`
                    : sseConnected
                    ? 'Live Bus Connected'
                    : 'Connecting Bus...'}
                </span>
              </div>
              <LanguageTranslatorMenu />
              <button
                type="button"
                onClick={() => setActivePage('administration')}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold border transition ${
                  activePage === 'administration'
                    ? 'bg-[#0E0E12] text-white border-[#0E0E12]'
                    : 'border-[#ECE2E7] bg-white text-[#111116] hover:border-[#8B5CF6]/50'
                }`}
                title="Open System Admin Dashboard"
              >
                <Users className={`h-3.5 w-3.5 ${activePage === 'administration' ? 'text-[#F472B6]' : 'text-[#8B5CF6]'}`} />
                <span className="hidden sm:inline">{getNavLabel('administration', uiLang)}</span>
              </button>
              {hasJalSankatAccess && hasCoreAccess && (
                <button
                  onClick={() =>
                    setActivePage(
                      inJalSankatMode
                        ? allowedPages.find((p) => !p.startsWith('jalsankat-')) || 'jalrakshak-overview'
                        : allowedPages.find((p) => p.startsWith('jalsankat-')) || 'jalsankat-overview'
                    )
                  }
                  className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold border border-[#DDD6FE] bg-gradient-to-r from-[#F5F3FF] via-[#FDF2F8] to-[#FFF7ED] text-[#111116] hover:border-[#EC4899]/60 transition"
                  title="Switch between Prediction (Jalrakshak) and Relief Dispatch (JalSankat Response OS)"
                >
                  <Truck className="h-3.5 w-3.5 text-[#EC4899]" />
                  <span>{inJalSankatMode ? t('common.switchToForecast') : t('common.switchToRelief')}</span>
                </button>
              )}
              {user ? (
                <div className="flex items-center gap-2 ps-2 border-s border-[#ECE2E7]">
                  <div className="text-end leading-tight hidden md:block max-w-[180px]">
                    <div className="text-xs font-semibold text-[#111116] truncate">
                      {user.full_name.split('(')[0].trim()}
                    </div>
                    <div className="text-[10px] uppercase tracking-wider font-bold livo-gradient-text truncate">
                      {t(`authentication.roleLabels.${user.role}`, user.role.replace('_', ' '))}
                    </div>
                  </div>
                  <button
                    onClick={() => setAuthModalOpen(true)}
                    className="h-8 w-8 rounded-full border border-[#ECE2E7] bg-white hover:border-[#8B5CF6]/45 text-[#111116] flex items-center justify-center transition-colors shadow-2xs"
                    title="Session & Password"
                  >
                    <KeyRound className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={logoutSession}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border border-[#FECDD3] bg-[#FFF1F2] text-xs font-semibold text-[#BE123C] hover:bg-[#FFE4E6] transition-colors"
                    title={t('authentication.signOut')}
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    <span className="hidden sm:inline">{t('authentication.signOut')}</span>
                  </button>
                </div>
              ) : (
                <button
                  onClick={() => setAuthModalOpen(true)}
                  className="livo-gradient-btn inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full text-xs font-semibold"
                >
                  <LogIn className="h-3.5 w-3.5" />
                  {tr('signIn', uiLang)}
                </button>
              )}
            </div>
          </div>

          {/* Full-Width Responsive Second-Row Tab Strip (All Tabs Always Visible) */}
          <nav
            ref={navBarRef}
            aria-label="Primary sections"
            className="hidden lg:flex flex-wrap items-center gap-1 max-w-[1440px] mx-auto py-2 border-t border-[#F3EAEE]/90"
          >
            {visibleTabs.map((item) => {
              const Icon = item.icon;
              const active = activePage === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActivePage(item.id)}
                  className={`gsap-htab relative inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs whitespace-nowrap transition-all ${
                    active
                      ? 'bg-[#0E0E12] text-white font-semibold shadow-sm'
                      : 'text-[#524E57] hover:text-[#111116] hover:bg-[#FDF7F9] font-medium'
                  }`}
                >
                  <Icon className={`h-3.5 w-3.5 shrink-0 ${active ? 'text-[#F472B6]' : 'text-[#8C858E]'}`} />
                  <span>{getNavLabel(item.id, uiLang)}</span>
                </button>
              );
            })}
          </nav>

          {/* Mobile Drawer Dropdown */}
          {mobileMenuOpen && (
            <div className="lg:hidden pb-3 pt-1 flex flex-wrap gap-1.5 border-t border-[#ECE2E7]">
              {visibleTabs.map((item) => {
                const Icon = item.icon;
                const active = activePage === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => {
                      setActivePage(item.id);
                      setMobileMenuOpen(false);
                    }}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs ${
                      active ? 'bg-[#0E0E12] text-white font-semibold' : 'bg-white border border-[#ECE2E7] text-[#524E57]'
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    <span>{getNavLabel(item.id, uiLang)}</span>
                  </button>
                );
              })}
            </div>
          )}
        </header>

        {sessionNotice && (
          <div className="max-w-[1440px] w-full mx-auto px-4 sm:px-8 pt-4">
            <div className="p-3 rounded-2xl bg-[#FFF7ED] border border-[#FED7AA] text-xs text-[#9A3412] flex items-center justify-between">
              <span>{sessionNotice}</span>
              <button onClick={() => setSessionNotice(null)} className="font-semibold hover:underline">
                Dismiss
              </button>
            </div>
          </div>
        )}

        {/* Luminous Rose-Blush Content Workspace */}
        <main ref={mainRef} className="flex-1 w-full">
          <div key={activePage} className="max-w-[1440px] mx-auto px-4 sm:px-8 py-6 w-full">
            {children}
          </div>
        </main>

        {/* Bottom Clean White Partner / Telemetry Strip (matches Livo AI footer bar) */}
        <footer className="bg-white border-t border-[#ECE2E7] rounded-b-[26px] px-6 py-4">
          <div className="max-w-[1440px] mx-auto flex flex-wrap items-center justify-between gap-3 text-xs text-[#6B6670]">
            <div className="flex items-center gap-2 font-medium text-[#111116]">
              <Sparkles className="h-3.5 w-3.5 text-[#EC4899]" />
              <span>Real-time CGWB DWLR QC · 35-District Drought ML · Policy RAG</span>
            </div>
            <div className="flex flex-wrap items-center gap-4 text-[11px] font-semibold text-[#111116]/75 tracking-tight">
              <span>CGWB DWLR</span>
              <span>CHIRPS + MODIS</span>
              <span>Live XGBoost · RF · LSTM</span>
              <span>Atal Bhujal</span>
              <span>Maharashtra Act</span>
            </div>
          </div>
        </footer>
      </div>

      <AuthModal />
    </div>
  );
};
