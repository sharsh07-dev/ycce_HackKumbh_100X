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
      className="min-h-screen bg-gradient-to-br from-[#0F172A] to-[#1E293B] text-[#E2E8F0] flex flex-col justify-between relative overflow-hidden"
    >
      {/* Subtle Ambient Cyan / Indigo Mesh Glow */}
      <div
        className="pointer-events-none absolute inset-0"
        style={{
          backgroundImage:
            'radial-gradient(circle at 15% 18%, rgba(56, 189, 248, 0.16), transparent 45%), radial-gradient(circle at 85% 16%, rgba(129, 140, 248, 0.16), transparent 44%), radial-gradient(circle at 50% 92%, rgba(52, 211, 153, 0.10), transparent 42%)',
        }}
      />

      {/* Frosted Header Bar */}
      <header className="relative z-10 w-full bg-[#0F172A]/60 backdrop-blur-md border-b border-white/[0.06]">
        <div className="max-w-6xl mx-auto px-6 py-3.5 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-[#38BDF8] to-[#818CF8] text-[#0F172A] flex items-center justify-center shadow-[0_4px_16px_rgba(56,189,248,0.3)]">
              <Droplets className="h-5 w-5" />
            </div>
            <div>
              <div className="text-base font-bold tracking-tight text-[#F8FAFC]">AquaSentinel AI</div>
              <div className="text-[11px] text-[#94A3B8] font-medium">
                {tr('regionTag', uiLang)} · Drought &amp; Groundwater OS
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <span
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-semibold border backdrop-blur-md ${
                health?.status === 'ok'
                  ? 'bg-[#34D399]/15 border-[#34D399]/35 text-[#34D399]'
                  : 'bg-[#1E293B]/60 border-white/10 text-[#94A3B8]'
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  health?.status === 'ok' ? 'bg-[#34D399] animate-pulse' : 'bg-[#94A3B8]'
                }`}
              />
              {health?.status === 'ok' ? 'Platform Online · Models Ready' : 'Connecting...'}
            </span>
            <LanguageTranslatorMenu />
          </div>
        </div>
      </header>

      {/* Main Editorial Hero + Frosted Glass Auth Card */}
      <main className="relative z-10 w-full max-w-6xl mx-auto px-6 py-10 lg:py-14 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-center">
        <div className="lg:col-span-7 space-y-7">
          <div className="gsap-landing-hero inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[#38BDF8]/12 border border-[#38BDF8]/30 text-[#38BDF8] text-[11px] font-semibold tracking-wide">
            <Waves className="h-3.5 w-3.5" />
            MULTI-SOURCE ML DROUGHT PREDICTION &amp; DWLR TELEMETRY OS
          </div>

          <div className="gsap-landing-hero space-y-3">
            <h1 className="text-3xl sm:text-4xl lg:text-[42px] font-bold leading-[1.12] tracking-tight bg-gradient-to-r from-[#38BDF8] via-[#818CF8] to-[#A78BFA] bg-clip-text text-transparent">
              {tr('heroHeadline1', uiLang)}
              <br />
              {tr('heroHeadline2', uiLang)}
            </h1>
            <p className="text-sm sm:text-base text-[#94A3B8] max-w-xl leading-relaxed">
              {tr('heroSub', uiLang)}
            </p>
          </div>

          {/* 3 Frosted Glass Metric Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5 max-w-2xl">
            <div className="gsap-landing-pill glass-container p-4 border-t-2 border-t-[#38BDF8]">
              <div className="text-xl font-bold text-[#38BDF8] tabular-nums">&lt; 3 sec</div>
              <div className="text-xs font-semibold text-[#F8FAFC] mt-0.5">Live Fault Isolation</div>
              <div className="text-[11px] text-[#94A3B8] mt-0.5">Spikes &amp; drift filtered</div>
            </div>
            <div className="gsap-landing-pill glass-container p-4 border-t-2 border-t-[#34D399]">
              <div className="text-xl font-bold text-[#34D399] tabular-nums">96% XGBoost</div>
              <div className="text-xs font-semibold text-[#F8FAFC] mt-0.5">Drought &amp; ML Forecasts</div>
              <div className="text-[11px] text-[#94A3B8] mt-0.5">35 Districts · RF &amp; LSTM</div>
            </div>
            <div className="gsap-landing-pill glass-container p-4 border-t-2 border-t-[#A78BFA]">
              <div className="text-xl font-bold text-[#A78BFA] tabular-nums">23 Languages</div>
              <div className="text-xs font-semibold text-[#F8FAFC] mt-0.5">Policy &amp; Alerts</div>
              <div className="text-[11px] text-[#94A3B8] mt-0.5">CHIRPS · MODIS · CGWB</div>
            </div>
          </div>
        </div>

        {/* Right Frosted Sign-In Card */}
        <div className="lg:col-span-5">
          <div className="gsap-landing-card bg-[#1E293B]/55 backdrop-blur-xl border border-white/10 rounded-2xl shadow-[0_24px_60px_-15px_rgba(0,0,0,0.55)] overflow-hidden">
            <div className="flex border-b border-white/10 bg-[#0F172A]/55 text-xs font-semibold">
              <button
                type="button"
                onClick={() => setTab('login')}
                className={`flex-1 py-3 flex items-center justify-center gap-1.5 transition-colors ${
                  tab === 'login'
                    ? 'bg-[#1E293B]/70 text-[#38BDF8] border-b-2 border-[#38BDF8]'
                    : 'text-[#94A3B8] hover:text-[#F8FAFC]'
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
                      ? 'bg-[#1E293B]/70 text-[#38BDF8] border-b-2 border-[#38BDF8]'
                      : 'text-[#94A3B8] hover:text-[#F8FAFC]'
                  }`}
                >
                  <UserPlus className="h-3.5 w-3.5" /> {tr('createAccount', uiLang)}
                </button>
              )}
            </div>

            <div className="p-6 space-y-5">
              {sessionNotice && (
                <div className="p-2.5 rounded-lg bg-[#FBBF24]/15 border border-[#FBBF24]/35 text-xs text-[#FDE68A] flex items-center justify-between gap-2">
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

              {authConfig?.demo_quick_login_enabled !== false && (
                <div className="pb-4 border-b border-white/10 space-y-2.5">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-bold uppercase tracking-wider text-[#38BDF8]">
                      One-Click Instant Sign In
                    </span>
                    <span className="text-[#34D399] font-semibold flex items-center gap-1">
                      <ShieldCheck className="h-3 w-3" /> Free Access · Live JWT
                    </span>
                  </div>

                  {quickErr && (
                    <div className="p-2 rounded bg-[#EF4444]/15 border border-[#EF4444]/35 text-xs text-[#FCA5A5]">
                      {quickErr}
                    </div>
                  )}

                  <div className="grid grid-cols-2 gap-2">
                    {QUICK_USERS.map((qu, idx) => (
                      <button
                        key={qu.username}
                        type="button"
                        disabled={quickLoading !== null}
                        onClick={() => handleQuickRole(qu.username, qu.role)}
                        className={`group text-left p-2.5 rounded-xl border bg-[#0F172A]/60 hover:bg-[#38BDF8]/12 hover:border-[#38BDF8]/50 transition-all disabled:opacity-50 ${
                          idx === QUICK_USERS.length - 1 && QUICK_USERS.length % 2 === 1
                            ? 'col-span-2 border-[#818CF8]/40 bg-[#818CF8]/10'
                            : 'border-white/10'
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-bold text-[#F8FAFC]">{qu.roleLabel}</span>
                          <ArrowRight className="h-3 w-3 text-[#94A3B8] group-hover:text-[#38BDF8] group-hover:translate-x-0.5 transition-all" />
                        </div>
                        <div className="text-[10px] text-[#94A3B8] mt-0.5 truncate">
                          {quickLoading === qu.username ? 'Signing in...' : qu.summary}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {tab === 'login' ? (
                <SignInForm submitLoginLabel="Sign In to Workspace" />
              ) : (
                <RegisterForm />
              )}
            </div>
          </div>
        </div>
      </main>

      <footer className="relative z-10 w-full bg-[#0F172A]/60 backdrop-blur-md border-t border-white/[0.06]">
        <div className="max-w-6xl mx-auto px-6 py-3.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#94A3B8]">
          <span>AquaSentinel AI · Maharashtra Multi-Source Drought Prediction &amp; CGWB DWLR OS</span>
          <span>Built with FastAPI · React · XGBoost · Random Forest · LSTM</span>
        </div>
      </footer>
    </div>
  );
};
