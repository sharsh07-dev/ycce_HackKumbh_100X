import React, { useEffect, useRef } from 'react';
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
  FlaskConical,
  Globe2,
  KeyRound,
  Layers,
  LogIn,
  LogOut,
  MapPin,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  Users,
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
        { y: -6, opacity: 0 },
        { y: 0, opacity: 1, duration: 0.3, stagger: 0.03, ease: 'power2.out', clearProps: 'transform,opacity' }
      );
    }, bar);
    return () => ctx.revert();
  }, [user?.role]);

  return (
    <div className="min-h-screen flex flex-col bg-[#F8FAFC] text-slate-900">
      {/* Minimal Sticky Horizontal Header + Top Tab Bar */}
      <header className="sticky top-0 z-30 bg-white/95 backdrop-blur-md border-b border-slate-200/85 shrink-0">
        {/* Upper Brand & Session Strip */}
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 shrink-0">
            <div className="h-8 w-8 rounded-lg bg-[#0F2942] flex items-center justify-center shadow-2xs">
              <Droplets className="h-4 w-4 text-teal-300" />
            </div>
            <div className="leading-tight">
              <div className="text-sm font-bold tracking-tight text-[#0F2942]">AquaSentinel AI</div>
              <div className="text-[10px] font-medium text-slate-400">{tr('regionTag', uiLang)}</div>
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <LanguageTranslatorMenu />
            {user ? (
              <div className="flex items-center gap-2 pl-2 border-l border-slate-200">
                <div className="text-right leading-tight hidden sm:block">
                  <div className="text-xs font-semibold text-slate-800">{user.full_name}</div>
                  <div className="text-[10px] uppercase tracking-wider text-teal-700 font-semibold">
                    {user.role.replace('_', ' ')}
                  </div>
                </div>
                <button
                  onClick={() => setAuthModalOpen(true)}
                  className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-100 transition-colors"
                  title="Session & Password"
                >
                  <KeyRound className="h-3.5 w-3.5" />
                </button>
                <button
                  onClick={logoutSession}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs font-medium text-red-600 hover:bg-red-50 transition-colors"
                  title="Sign out"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  <span className="hidden md:inline">{tr('signOut', uiLang)}</span>
                </button>
              </div>
            ) : (
              <button
                onClick={() => setAuthModalOpen(true)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0F2942] text-white text-xs font-semibold hover:bg-[#163A5F] transition-colors"
              >
                <LogIn className="h-3.5 w-3.5" />
                {tr('signIn', uiLang)}
              </button>
            )}
          </div>
        </div>

        {/* Centered Prominent Horizontal Pill Navigation Bar */}
        <nav
          ref={navBarRef}
          aria-label="Primary sections"
          className="border-t border-slate-200/70 bg-slate-50/85 py-2 px-4 sm:px-6 flex justify-center"
        >
          <div className="inline-flex items-center gap-1 bg-white border border-slate-200/95 rounded-xl p-1 shadow-[0_3px_12px_-4px_rgba(15,41,66,0.1)] max-w-full overflow-x-auto no-scrollbar">
            {visibleTabs.map((item) => {
              const Icon = item.icon;
              const active = activePage === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActivePage(item.id)}
                  className={`gsap-htab inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-[13px] whitespace-nowrap transition-all shrink-0 ${
                    active
                      ? 'bg-[#0F2942] text-white font-semibold shadow-xs'
                      : 'text-slate-700 hover:text-[#0F2942] hover:bg-slate-100/80 font-medium'
                  }`}
                >
                  <Icon className={`h-4 w-4 shrink-0 ${active ? 'text-teal-300' : 'text-[#0F2942]/70'}`} />
                  <span>{getNavLabel(item.id, uiLang)}</span>
                </button>
              );
            })}
          </div>
        </nav>
      </header>

      {sessionNotice && (
        <div className="max-w-[1440px] w-full mx-auto px-4 sm:px-6 pt-4">
          <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900 flex items-center justify-between">
            <span>{sessionNotice}</span>
            <button onClick={() => setSessionNotice(null)} className="text-amber-800 font-semibold hover:underline">
              Dismiss
            </button>
          </div>
        </div>
      )}

      {/* Full-Width Minimal Analytical Workspace */}
      <main ref={mainRef} className="flex-1 w-full">
        <div key={activePage} className="max-w-[1440px] mx-auto px-4 sm:px-6 py-6 w-full">
          {children}
        </div>
      </main>

      <AuthModal />
    </div>
  );
};
