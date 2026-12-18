import React, { useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { useQuery } from '@tanstack/react-query';
import { ArrowRight, Droplets, Lock, ShieldCheck, UserPlus, Waves } from 'lucide-react';
import { prefersReducedMotion } from '../hooks/useGsapAnimations';
import { devQuickLogin } from '../services/api';
import { useAppStore } from '../stores/useAppStore';
import type { RoleName } from '../types';
import { QUICK_USERS, ROLE_DEFAULT_PAGES } from '../utils/roles';
import { tr } from '../utils/i18n';
import { RegisterForm, SignInForm } from './AuthForms';
import { LanguageTranslatorMenu } from './LanguageTranslatorMenu';

export const LoginLandingPage: React.FC = () => {
  const { authConfig, sessionNotice, setSessionNotice, setAuth, setActivePage, uiLang } = useAppStore();
  const [tab, setTab] = useState<'login' | 'register'>('login');
  const [quickLoading, setQuickLoading] = useState<string | null>(null);
  const [quickErr, setQuickErr] = useState<string | null>(null);

  const rootRef = useRef<HTMLDivElement>(null);

  const { data: health } = useQuery({
    queryKey: ['landing-health'],
    queryFn: async () => {
      const r = await fetch('/health');
      return r.json();
    },
    retry: false,
  });

  useLayoutEffect(() => {
    const root = rootRef.current;
    if (!root || prefersReducedMotion()) return;

    const ctx = gsap.context(() => {
      gsap.fromTo(
        '.gsap-landing-hero',
        { y: 18, opacity: 0 },
        { y: 0, opacity: 1, duration: 0.55, stagger: 0.08, ease: 'power3.out', clearProps: 'transform,opacity' }
      );
      gsap.fromTo(
        '.gsap-landing-card',
        { y: 20, scale: 0.98, opacity: 0 },
        { y: 0, scale: 1, opacity: 1, duration: 0.55, delay: 0.12, ease: 'back.out(1.25)', clearProps: 'transform,opacity' }
      );
      gsap.fromTo(
        '.gsap-landing-pill',
        { y: 12, opacity: 0 },
        { y: 0, opacity: 1, duration: 0.42, delay: 0.22, stagger: 0.07, ease: 'power2.out', clearProps: 'transform,opacity' }
      );
    }, root);

    return () => ctx.revert();
  }, []);

  async function handleQuickRole(username: string, role: RoleName) {
    setQuickLoading(username);
    setQuickErr(null);
    try {
      const res = await devQuickLogin(username);
      setAuth(res.access_token, res.user, res.refresh_token, res.expires_in);
      setActivePage(ROLE_DEFAULT_PAGES[role]);
    } catch (e: any) {
      setQuickErr(e.message || 'Quick login failed');
    } finally {
      setQuickLoading(null);
    }
  }

  return (
    <div
      ref={rootRef}
      className="min-h-screen bg-[#F8FAFC] text-slate-900 flex flex-col justify-between relative overflow-hidden"
    >
      {/* Subtle minimalist architectural grid & top radial accent */}
      <div
        className="pointer-events-none absolute inset-0 opacity-[0.45]"
        style={{
          backgroundImage:
            'radial-gradient(circle at 18% 12%, rgba(13, 148, 136, 0.09), transparent 42%), radial-gradient(circle at 82% 18%, rgba(15, 41, 66, 0.08), transparent 45%), linear-gradient(to right, rgba(15, 41, 66, 0.035) 1px, transparent 1px), linear-gradient(to bottom, rgba(15, 41, 66, 0.035) 1px, transparent 1px)',
          backgroundSize: '100% 100%, 100% 100%, 40px 40px, 40px 40px',
        }}
      />

      {/* Slim Top Brand Header */}
      <header className="relative z-10 w-full max-w-6xl mx-auto px-6 pt-6 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-xl bg-[#0F2942] text-white flex items-center justify-center shadow-sm">
            <Droplets className="h-5 w-5 text-teal-300" />
          </div>
          <div>
            <div className="text-base font-bold tracking-tight text-[#0F2942]">AquaSentinel AI</div>
            <div className="text-[11px] text-slate-500 font-medium">{tr('regionTag', uiLang)} · Groundwater OS</div>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <span
            className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-semibold border bg-white shadow-2xs ${
              health?.status === 'ok'
                ? 'border-teal-200 text-teal-800'
                : 'border-slate-200 text-slate-600'
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                health?.status === 'ok' ? 'bg-teal-500 animate-pulse' : 'bg-slate-400'
              }`}
            />
            {health?.status === 'ok' ? 'Platform Online · Models Ready' : 'Connecting...'}
          </span>
          <LanguageTranslatorMenu />
        </div>
      </header>

      {/* Center Minimal Hero + Authentication Card */}
      <main className="relative z-10 w-full max-w-6xl mx-auto px-6 py-10 lg:py-14 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-center">
        {/* Left Editorial Hero */}
        <div className="lg:col-span-7 space-y-7">
          <div className="gsap-landing-hero inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white border border-slate-200/90 text-[11px] font-semibold tracking-wide text-[#0F2942] shadow-2xs">
            <Waves className="h-3.5 w-3.5 text-teal-600" />
            SDG-04 · CGWB DWLR TELEMETRY &amp; CRISIS DECISION OS
          </div>

          <div className="gsap-landing-hero space-y-3">
            <h1 className="text-3xl sm:text-4xl lg:text-[42px] font-bold text-[#0F2942] leading-[1.12] tracking-tight">
              {tr('heroHeadline1', uiLang)}
              <br />
              <span className="text-teal-700">{tr('heroHeadline2', uiLang)}</span>
            </h1>
            <p className="text-sm sm:text-base text-slate-600 max-w-xl leading-relaxed">
              {tr('heroSub', uiLang)}
            </p>
          </div>

          {/* 3 Clean Highlight Metrics */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5 max-w-2xl">
            <div className="gsap-landing-pill bg-white/95 border border-slate-200/90 rounded-xl p-4 shadow-xs">
              <div className="text-xl font-bold text-[#0F2942] tabular-nums">&lt; 3 sec</div>
              <div className="text-xs font-semibold text-teal-700 mt-0.5">Live Fault Isolation</div>
              <div className="text-[11px] text-slate-500 mt-0.5">Spikes &amp; drift filtered</div>
            </div>
            <div className="gsap-landing-pill bg-white/95 border border-slate-200/90 rounded-xl p-4 shadow-xs">
              <div className="text-xl font-bold text-[#0F2942] tabular-nums">7d · 1m · 6m</div>
              <div className="text-xs font-semibold text-teal-700 mt-0.5">ML Forecasts</div>
              <div className="text-[11px] text-slate-500 mt-0.5">XGBoost, RF &amp; LSTM</div>
            </div>
            <div className="gsap-landing-pill bg-white/95 border border-slate-200/90 rounded-xl p-4 shadow-xs">
              <div className="text-xl font-bold text-[#0F2942] tabular-nums">23 Languages</div>
              <div className="text-xs font-semibold text-teal-700 mt-0.5">Policy &amp; Alerts</div>
              <div className="text-[11px] text-slate-500 mt-0.5">CGWB cited field action</div>
            </div>
          </div>
        </div>

        {/* Right Sign-In Card */}
        <div className="lg:col-span-5">
          <div className="gsap-landing-card bg-white border border-slate-200/90 rounded-2xl shadow-[0_20px_50px_-18px_rgba(15,41,66,0.16)] overflow-hidden">
            {/* Horizontal Sign In / Register Tabs */}
            <div className="flex border-b border-slate-200 bg-slate-50/80 text-xs font-semibold">
              <button
                type="button"
                onClick={() => setTab('login')}
                className={`flex-1 py-3 flex items-center justify-center gap-1.5 transition-colors ${
                  tab === 'login'
                    ? 'bg-white text-[#0F2942] border-b-2 border-[#0F2942]'
                    : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                <Lock className="h-3.5 w-3.5" /> {tr('signIn', uiLang)}
              </button>
              {authConfig?.self_registration_enabled !== false && (
                <button
                  type="button"
                  onClick={() => setTab('register')}
                  className={`flex-1 py-3 flex items-center justify-center gap-1.5 transition-colors ${
                    tab === 'register'
                      ? 'bg-white text-[#0F2942] border-b-2 border-[#0F2942]'
                      : 'text-slate-500 hover:text-slate-800'
                  }`}
                >
                  <UserPlus className="h-3.5 w-3.5" /> {tr('createAccount', uiLang)}
                </button>
              )}
            </div>

            <div className="p-6 space-y-5">
              {sessionNotice && (
                <div className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900 flex items-center justify-between gap-2">
                  <span>{sessionNotice}</span>
                  <button
                    type="button"
                    onClick={() => setSessionNotice(null)}
                    className="font-semibold hover:underline shrink-0"
                  >
                    Dismiss
                  </button>
                </div>
              )}

              {tab === 'login' ? (
                <SignInForm submitLoginLabel="Sign In to Workspace" />
              ) : (
                <RegisterForm />
              )}

              {authConfig?.demo_quick_login_enabled && (
                <div className="pt-4 border-t border-slate-100 space-y-2.5">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-semibold uppercase tracking-wider text-slate-400">
                      Quick Role Access
                    </span>
                    <span className="text-slate-400 flex items-center gap-1">
                      <ShieldCheck className="h-3 w-3 text-teal-600" /> Live JWT
                    </span>
                  </div>

                  {quickErr && (
                    <div className="p-2 rounded bg-red-50 border border-red-200 text-xs text-red-700">{quickErr}</div>
                  )}

                  <div className="grid grid-cols-2 gap-2">
                    {QUICK_USERS.map((qu) => (
                      <button
                        key={qu.username}
                        type="button"
                        disabled={quickLoading !== null}
                        onClick={() => handleQuickRole(qu.username, qu.role)}
                        className="group text-left p-2.5 rounded-xl border border-slate-200 bg-slate-50/70 hover:bg-white hover:border-[#0F2942]/40 hover:shadow-xs transition-all disabled:opacity-50"
                      >
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-semibold text-[#0F2942]">{qu.roleLabel}</span>
                          <ArrowRight className="h-3 w-3 text-slate-400 group-hover:text-teal-600 group-hover:translate-x-0.5 transition-all" />
                        </div>
                        <div className="text-[10px] text-slate-500 mt-0.5 truncate">
                          {quickLoading === qu.username ? 'Signing in...' : qu.summary}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </main>

      {/* Clean Minimal Footer */}
      <footer className="relative z-10 w-full max-w-6xl mx-auto px-6 pb-5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
        <span>AquaSentinel AI · CGWB · Atal Bhujal Yojana · Maharashtra Groundwater Act</span>
        <span>Nagpur &amp; Vidarbha Basin Evaluation</span>
      </footer>
    </div>
  );
};
