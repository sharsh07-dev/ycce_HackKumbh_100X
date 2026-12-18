import React, { useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import {
  Activity,
  AlertTriangle,
  BarChart3,
  BookOpen,
  ClipboardCheck,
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
  ShieldAlert,
  ShieldCheck,
  Sliders,
  Sparkles,
  Sprout,
  Users,
  X,
} from 'lucide-react';
import { useAppStore } from '../stores/useAppStore';
import { prefersReducedMotion, useGsapPageChoreography } from '../hooks/useGsapAnimations';
import { logoutSession } from '../services/api';
import type { NavPageId } from '../types';
import { GUEST_ALLOWED_PAGES, ROLE_ALLOWED_PAGES, ROLE_DEFAULT_PAGES } from '../utils/roles';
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
  { id: 'administration', label: 'Admin', icon: Users },
];

export const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, sessionNotice, setSessionNotice, activePage, setActivePage, setAuthModalOpen, uiLang } = useAppStore();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const navBarRef = useRef<HTMLDivElement>(null);
  const mainRef = useRef<HTMLElement>(null);

  const allowedPages = user ? ROLE_ALLOWED_PAGES[user.role] : GUEST_ALLOWED_PAGES;
  const visibleTabs = NAV_TABS.filter(
    (tab) => allowedPages.includes(tab.id) || (tab.id === 'digital-twin' && activePage === 'digital-twin')
  );

  useGsapPageChoreography(mainRef, `${activePage}:${user?.role ?? 'guest'}`);

  useEffect(() => {
    const isDrilldownAllowed = activePage === 'digital-twin' && user?.role !== 'field_officer';
    if (!allowedPages.includes(activePage) && !isDrilldownAllowed) {
      setActivePage(user ? ROLE_DEFAULT_PAGES[user.role] : 'overview');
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
        {/* Clean Livo Minimal Sticky Top Bar */}
        <header className="sticky top-0 z-30 rounded-t-[26px] bg-white/80 backdrop-blur-xl border-b border-[#ECE2E7]/80 px-4 sm:px-8 shrink-0">
          <div className="max-w-[1440px] mx-auto h-16 flex items-center justify-between gap-4">
            {/* Left Obsidian Logo Mark */}
            <div className="flex items-center gap-3 shrink-0">
              <button
                onClick={() => setMobileMenuOpen((v) => !v)}
                className="lg:hidden p-2 rounded-full border border-[#ECE2E7] bg-white text-[#111116]"
                aria-label="Toggle navigation"
              >
                {mobileMenuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
              </button>
              <div className="h-10 w-10 rounded-2xl bg-[#0E0E12] text-white flex items-center justify-center shadow-[0_6px_18px_-4px_rgba(14,14,18,0.45)]">
                <Droplets className="h-4 w-4 text-white" />
              </div>
              <div className="leading-tight hidden sm:block">
                <div className="text-sm font-bold tracking-tight text-[#111116]">AquaSentinel AI</div>
                <div className="text-[10px] font-medium text-[#6B6670]">{tr('regionTag', uiLang)}</div>
              </div>
            </div>

            {/* Centered Minimal Horizontal Navigation Links */}
            <nav
              ref={navBarRef}
              aria-label="Primary sections"
              className="hidden lg:flex items-center gap-1 max-w-[780px] overflow-x-auto no-scrollbar py-1"
            >
              {visibleTabs.map((item) => {
                const Icon = item.icon;
                const active = activePage === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => setActivePage(item.id)}
                    className={`gsap-htab relative inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-[13px] whitespace-nowrap transition-all shrink-0 ${
                      active
                        ? 'bg-[#0E0E12] text-white font-semibold shadow-sm'
                        : 'text-[#524E57] hover:text-[#111116] hover:bg-white/90 font-medium'
                    }`}
                  >
                    <Icon className={`h-3.5 w-3.5 shrink-0 ${active ? 'text-[#F472B6]' : 'text-[#8C858E]'}`} />
                    <span>{getNavLabel(item.id, uiLang)}</span>
                  </button>
                );
              })}
            </nav>

            {/* Right Minimal Circular Action Controls */}
            <div className="flex items-center gap-2 shrink-0">
              <LanguageTranslatorMenu />
              {user ? (
                <div className="flex items-center gap-2 pl-2 border-l border-[#ECE2E7]">
                  <div className="text-right leading-tight hidden xl:block">
                    <div className="text-xs font-semibold text-[#111116]">{user.full_name}</div>
                    <div className="text-[10px] uppercase tracking-wider font-bold livo-gradient-text">
                      {user.role.replace('_', ' ')}
                    </div>
                  </div>
                  <button
                    onClick={() => setAuthModalOpen(true)}
                    className="h-9 w-9 rounded-full border border-[#ECE2E7] bg-white hover:border-[#8B5CF6]/45 text-[#111116] flex items-center justify-center transition-colors shadow-2xs"
                    title="Session & Password"
                  >
                    <KeyRound className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={logoutSession}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full border border-[#FECDD3] bg-[#FFF1F2] text-xs font-semibold text-[#BE123C] hover:bg-[#FFE4E6] transition-colors"
                    title="Sign out"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    <span className="hidden md:inline">{tr('signOut', uiLang)}</span>
                  </button>
                </div>
              ) : (
                <button
                  onClick={() => setAuthModalOpen(true)}
                  className="livo-gradient-btn inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-semibold"
                >
                  <LogIn className="h-3.5 w-3.5" />
                  {tr('signIn', uiLang)}
                </button>
              )}
            </div>
          </div>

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
              <span>XGBoost 96%</span>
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
