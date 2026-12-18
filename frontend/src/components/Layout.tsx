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
  { id: 'overview', label: 'Overview', icon: BarChart3 },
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
  const [sidebarOpen, setSidebarOpen] = useState(false);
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
        { x: -6, opacity: 0 },
        { x: 0, opacity: 1, duration: 0.28, stagger: 0.025, ease: 'power2.out', clearProps: 'transform,opacity' }
      );
    }, bar);
    return () => ctx.revert();
  }, [user?.role]);

  const SidebarBody = () => (
    <div className="flex flex-col h-full">
      {/* Sidebar Header (mirrors Streamlit st.sidebar brand) */}
      <div className="px-5 py-5 border-b border-white/[0.06] flex items-center justify-between gap-2">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-[#38BDF8] to-[#818CF8] flex items-center justify-center shadow-[0_4px_16px_rgba(56,189,248,0.35)]">
            <Droplets className="h-5 w-5 text-[#0F172A]" />
          </div>
          <div className="leading-tight">
            <div className="text-sm font-bold text-[#F8FAFC] tracking-tight">AquaSentinel AI</div>
            <div className="text-[11px] font-medium text-[#38BDF8]">{tr('regionTag', uiLang)}</div>
          </div>
        </div>
        <button
          onClick={() => setSidebarOpen(false)}
          className="lg:hidden p-1.5 rounded-lg text-[#94A3B8] hover:text-[#F8FAFC] hover:bg-white/10"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Vertical Frosted Navigation Menu */}
      <div ref={navBarRef} className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
        <div className="px-2.5 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-[#94A3B8]">
          Interactive Modules
        </div>
        {visibleTabs.map((item) => {
          const Icon = item.icon;
          const active = activePage === item.id;
          return (
            <button
              key={item.id}
              onClick={() => {
                setActivePage(item.id);
                setSidebarOpen(false);
              }}
              className={`gsap-htab w-full flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-[13px] transition-all text-left ${
                active
                  ? 'bg-gradient-to-r from-[#38BDF8]/20 to-[#818CF8]/15 text-[#38BDF8] font-semibold border border-[#38BDF8]/35 shadow-[0_4px_14px_rgba(56,189,248,0.12)]'
                  : 'text-[#CBD5E1] hover:text-[#F8FAFC] hover:bg-white/[0.06] font-medium border border-transparent'
              }`}
            >
              <Icon className={`h-4 w-4 shrink-0 ${active ? 'text-[#38BDF8]' : 'text-[#94A3B8]'}`} />
              <span className="truncate">{getNavLabel(item.id, uiLang)}</span>
            </button>
          );
        })}
      </div>

      {/* Sidebar Bottom Session & Architecture Footer */}
      <div className="p-4 border-t border-white/[0.06] space-y-3 bg-[#0F172A]/40">
        {user && (
          <div className="p-2.5 rounded-xl bg-[#1E293B]/55 border border-white/10">
            <div className="text-xs font-semibold text-[#F8FAFC] truncate">{user.full_name}</div>
            <div className="text-[10px] uppercase tracking-wider text-[#34D399] font-semibold mt-0.5">
              {user.role.replace('_', ' ')}
            </div>
          </div>
        )}
        <div className="text-center text-[11px] text-[#64748B]">
          XGBoost · Random Forest · LSTM · CGWB
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-transparent text-[#E2E8F0]">
      {/* Desktop Frosted Glass Sidebar (exact stSidebar style) */}
      <aside
        data-testid="stSidebar"
        className="hidden lg:flex lg:flex-col lg:w-64 lg:shrink-0 lg:sticky lg:top-0 lg:h-screen bg-[#0F172A]/65 backdrop-blur-md border-r border-white/[0.06]"
      >
        <SidebarBody />
      </aside>

      {/* Mobile Drawer Backdrop */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div className="fixed inset-0 bg-black/65 backdrop-blur-xs" onClick={() => setSidebarOpen(false)} />
          <aside className="relative z-50 w-64 max-w-[82vw] h-full bg-[#0F172A]/95 backdrop-blur-md border-r border-white/10 flex flex-col">
            <SidebarBody />
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* Top Glass Action Bar */}
        <header className="sticky top-0 z-20 bg-[#0F172A]/55 backdrop-blur-md border-b border-white/[0.06] px-4 sm:px-6 h-14 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <button
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-2 rounded-lg bg-[#1E293B]/60 border border-white/10 text-[#E2E8F0] hover:border-[#38BDF8]/40"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="hidden sm:flex items-center gap-2 text-xs text-[#94A3B8]">
              <span className="h-2 w-2 rounded-full bg-[#34D399] animate-pulse" />
              <span>Multi-Source Hydro-Climate &amp; Drought Intelligence OS</span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <LanguageTranslatorMenu />
            {user ? (
              <div className="flex items-center gap-2 pl-2 border-l border-white/10">
                <button
                  onClick={() => setAuthModalOpen(true)}
                  className="p-1.5 rounded-lg bg-[#1E293B]/70 border border-white/10 text-[#CBD5E1] hover:text-[#38BDF8] hover:border-[#38BDF8]/40 transition-colors"
                  title="Session & Password"
                >
                  <KeyRound className="h-3.5 w-3.5" />
                </button>
                <button
                  onClick={logoutSession}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#EF4444]/15 border border-[#EF4444]/35 text-xs font-medium text-[#FCA5A5] hover:bg-[#EF4444]/25 transition-colors"
                  title="Sign out"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  <span className="hidden md:inline">{tr('signOut', uiLang)}</span>
                </button>
              </div>
            ) : (
              <button
                onClick={() => setAuthModalOpen(true)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-gradient-to-r from-[#38BDF8] to-[#818CF8] text-[#0F172A] text-xs font-bold hover:opacity-95 transition-opacity"
              >
                <LogIn className="h-3.5 w-3.5" />
                {tr('signIn', uiLang)}
              </button>
            )}
          </div>
        </header>

        {sessionNotice && (
          <div className="max-w-[1440px] w-full mx-auto px-4 sm:px-6 pt-4">
            <div className="p-3 rounded-xl bg-[#FBBF24]/15 border border-[#FBBF24]/35 text-xs text-[#FDE68A] flex items-center justify-between">
              <span>{sessionNotice}</span>
              <button onClick={() => setSessionNotice(null)} className="text-[#FBBF24] font-semibold hover:underline">
                Dismiss
              </button>
            </div>
          </div>
        )}

        <main ref={mainRef} className="flex-1 w-full">
          <div key={activePage} className="max-w-[1440px] mx-auto px-4 sm:px-6 py-6 w-full">
            {children}
          </div>
        </main>
      </div>

      <AuthModal />
    </div>
  );
};
