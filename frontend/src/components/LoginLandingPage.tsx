import React, { useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { useQuery } from '@tanstack/react-query';
import { ArrowRight, Droplets, Lock, ShieldCheck, Sparkles, UserPlus } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { prefersReducedMotion } from '../hooks/useGsapAnimations';
import { devQuickLogin } from '../services/api';
import { useAppStore } from '../stores/useAppStore';
import type { RoleName } from '../types';
import { QUICK_USERS, ROLE_DEFAULT_PAGES } from '../utils/roles';
import { tr } from '../utils/i18n';
import { RegisterForm, SignInForm } from './AuthForms';
import { LanguageTranslatorMenu } from './LanguageTranslatorMenu';

export const LoginLandingPage: React.FC = () => {
  const { t } = useTranslation();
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
    /* Outer signature Livo Violet -> Pink -> Orange aura border */
    <div
      ref={rootRef}
      className="min-h-screen p-2.5 sm:p-4 bg-gradient-to-br from-[#8B5CF6]/55 via-[#EC4899]/40 to-[#F97316]/50 flex flex-col"
    >
      {/* Rounded Rose-Blush SaaS Canvas */}
      <div className="flex-1 flex flex-col justify-between rounded-[28px] bg-gradient-to-b from-[#FFFCFD] via-[#FDF2F5] to-[#FEF4F2] border border-white/90 shadow-[0_28px_90px_-20px_rgba(17,17,22,0.22)] overflow-hidden">
        {/* Clean Top Navigation Strip */}
        <header className="w-full max-w-6xl mx-auto px-6 sm:px-10 pt-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-2xl bg-[#0E0E12] text-white flex items-center justify-center shadow-[0_6px_18px_-4px_rgba(14,14,18,0.4)]">
              <Droplets className="h-5 w-5 text-white" />
            </div>
            <div>
              <div className="text-base font-bold tracking-tight text-[#111116]">AquaSentinel AI</div>
              <div className="text-[11px] text-[#6B6670] font-medium">{tr('regionTag', uiLang)}</div>
            </div>
          </div>

          <div className="hidden md:flex items-center gap-7 text-xs font-medium text-[#524E57]">
            <span>DWLR Quality Control</span>
            <span>ML Forecasts</span>
            <span>Drought Detection</span>
            <span>GIS Maps</span>
            <span>Policy RAG</span>
          </div>

          <div className="flex items-center gap-2.5">
            <span
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-[11px] font-semibold border bg-white/90 shadow-2xs ${
                health?.status === 'ok'
                  ? 'border-[#A7F3D0] text-[#047857]'
                  : 'border-[#ECE2E7] text-[#6B6670]'
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  health?.status === 'ok' ? 'bg-[#10B981] animate-pulse' : 'bg-[#8C858E]'
                }`}
              />
              {health?.status === 'ok' ? '5.0 · Models Ready' : 'Connecting...'}
            </span>
            <LanguageTranslatorMenu />
          </div>
        </header>

        {/* Hero Section */}
        <main className="w-full max-w-6xl mx-auto px-6 sm:px-10 py-10 lg:py-12 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-center">
          {/* Left Typography + Gradient CTA */}
          <div className="lg:col-span-6 space-y-6">
            <h1 className="gsap-landing-hero text-4xl sm:text-5xl lg:text-[54px] font-extrabold leading-[1.06] tracking-tight text-[#111116]">
              <span className="livo-gradient-text">AI intelligence</span>
              <br />
              for real-time
              <br />
              water &amp; drought
            </h1>

            <p className="gsap-landing-hero text-sm sm:text-base text-[#524E57] max-w-md leading-relaxed">
              {tr('heroSub', uiLang)}
            </p>

            {/* Primary Gradient Pill + Secondary Clean White Pill */}
            <div className="gsap-landing-hero flex flex-wrap items-center gap-3 pt-1">
              <button
                type="button"
                disabled={quickLoading !== null}
                onClick={() => handleQuickRole('policymaker', 'policymaker')}
                className="livo-gradient-btn inline-flex items-center gap-2 px-6 py-3 rounded-2xl text-sm font-semibold disabled:opacity-60"
              >
                <span className="h-5 w-5 rounded-full border border-white/45 flex items-center justify-center">
                  <ArrowRight className="h-3 w-3" />
                </span>
                {quickLoading === 'policymaker' ? 'Opening Workspace...' : 'Start for free'}
              </button>

              <button
                type="button"
                disabled={quickLoading !== null}
                onClick={() => handleQuickRole('drought', 'drought_detection')}
                className="inline-flex items-center gap-2 px-5 py-3 rounded-2xl bg-white/90 border border-[#DDD0D7] text-sm font-semibold text-[#111116] hover:bg-white hover:border-[#8B5CF6]/40 transition-all shadow-2xs"
              >
                <Sparkles className="h-4 w-4 text-[#EC4899]" />
                {quickLoading === 'drought' ? 'Launching Drought ML...' : 'Open Drought Detection'}
              </button>
            </div>

            <div className="gsap-landing-hero flex flex-wrap items-center gap-5 text-[11px] font-medium text-[#6B6670] pt-1">
              <span>° 1-Click Free Role Access</span>
              <span>° XGBoost 96% + RF + LSTM</span>
              <span>° 35 Maharashtra Districts</span>
            </div>
          </div>

          {/* Right Livo-Inspired Floating Dark Waveform Card + Crisp Auth Card */}
          <div className="lg:col-span-6 space-y-3">
            {/* Dark Jet-Black Live Signal Preview Pill (echoes the Livo waveform card) */}
            <div className="gsap-landing-pill bg-[#0E0E12] text-white rounded-3xl p-4 shadow-[0_20px_50px_-15px_rgba(14,14,18,0.45)] flex items-center justify-between gap-4 border border-white/10">
              <div className="space-y-1">
                <div className="inline-flex items-center gap-1.5 text-[10px] font-semibold px-2.5 py-0.5 rounded-full bg-gradient-to-r from-[#8B5CF6] via-[#EC4899] to-[#F97316] text-white">
                  <Sparkles className="h-2.5 w-2.5" /> Live DWLR &amp; CHIRPS Feed
                </div>
                <div className="text-sm font-semibold text-white">Nagpur Basin Telemetry Stream</div>
                <div className="text-[11px] text-white/60">Fault isolation &lt;3s · Validated forecasting active</div>
              </div>
              {/* Crisp white miniature waveform bars */}
              <div className="hidden sm:flex items-center gap-1 h-10 px-3 rounded-2xl bg-white/[0.06] border border-white/10">
                {[0.4, 0.9, 0.6, 1.0, 0.5, 0.85, 0.45, 0.95, 0.55].map((h, i) => (
                  <span
                    key={i}
                    className="w-0.5 rounded-full bg-gradient-to-t from-[#EC4899] to-white aqua-eq-bar"
                    style={{ height: `${Math.round(h * 28)}px`, animationDelay: `${i * 0.08}s` }}
                  />
                ))}
              </div>
            </div>

            {/* White Rounded Auth & One-Click Role Card */}
            <div className="gsap-landing-card bg-white border border-[#ECE2E7] rounded-3xl shadow-[0_24px_60px_-18px_rgba(139,92,246,0.2)] overflow-hidden">
              <div className="flex border-b border-[#ECE2E7] bg-[#FDF7F9] text-xs font-semibold">
                <button
                  type="button"
                  onClick={() => setTab('login')}
                  className={`flex-1 py-3 flex items-center justify-center gap-1.5 transition-colors ${
                    tab === 'login'
                      ? 'bg-white text-[#111116] border-b-2 border-[#EC4899]'
                      : 'text-[#6B6670] hover:text-[#111116]'
                  }`}
                >
                  <Lock className="h-3.5 w-3.5" /> {t('authentication.signIn')}
                </button>
                {authConfig?.self_registration_enabled !== false && (
                  <button
                    type="button"
                    onClick={() => setTab('register')}
                    className={`flex-1 py-3 flex items-center justify-center gap-1.5 transition-colors ${
                      tab === 'register'
                        ? 'bg-white text-[#111116] border-b-2 border-[#EC4899]'
                        : 'text-[#6B6670] hover:text-[#111116]'
                    }`}
                  >
                    <UserPlus className="h-3.5 w-3.5" /> {t('authentication.createAccount')}
                  </button>
                )}
              </div>

              <div className="p-6 space-y-5">
                {sessionNotice && (
                  <div className="p-2.5 rounded-xl bg-[#FFF7ED] border border-[#FED7AA] text-xs text-[#9A3412] flex items-center justify-between gap-2">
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
                  <div className="pb-4 border-b border-[#F3EAEE] space-y-2.5">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="font-bold uppercase tracking-wider livo-gradient-text">
                        {t('authentication.instantSignIn')}
                      </span>
                      <span className="text-[#047857] font-semibold flex items-center gap-1">
                        <ShieldCheck className="h-3 w-3" /> {t('authentication.freeJwt')}
                      </span>
                    </div>

                    {quickErr && (
                      <div className="p-2 rounded-xl bg-[#FFF1F2] border border-[#FECDD3] text-xs text-[#BE123C]">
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
                          className={`group text-left p-2.5 rounded-2xl border transition-all disabled:opacity-50 ${
                            idx === QUICK_USERS.length - 1 && QUICK_USERS.length % 2 === 1
                              ? 'col-span-2 bg-gradient-to-r from-[#F5F3FF] via-[#FDF2F8] to-[#FFF7ED] border-[#DDD6FE] hover:border-[#EC4899]/50'
                              : 'bg-[#FDF7F9] border-[#ECE2E7] hover:bg-white hover:border-[#8B5CF6]/45 hover:shadow-xs'
                          }`}
                        >
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-bold text-[#111116]">
                              {t(`authentication.roleLabels.${qu.role}`, qu.roleLabel)}
                            </span>
                            <ArrowRight className="h-3 w-3 text-[#8C858E] group-hover:text-[#EC4899] rtl-flip-icon transition-all" />
                          </div>
                          <div className="text-[10px] text-[#6B6670] mt-0.5 truncate">
                            {quickLoading === qu.username ? 'Signing in...' : qu.summary}
                          </div>
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {tab === 'login' ? (
                  <SignInForm submitLoginLabel={t('authentication.submitLogin')} />
                ) : (
                  <RegisterForm />
                )}
              </div>
            </div>
          </div>
        </main>

        {/* Bottom Clean White Partner Strip (exact Livo footer composition) */}
        <footer className="bg-white border-t border-[#ECE2E7] px-6 sm:px-10 py-5 space-y-3">
          <div className="text-center text-xs text-[#6B6670] flex flex-wrap items-center justify-center gap-2">
            <span>Full hydro-climate &amp; drought intelligence for Nagpur &amp; 35 Maharashtra districts —</span>
            <button
              type="button"
              onClick={() => handleQuickRole('drought', 'drought_detection')}
              className="inline-flex items-center gap-1 font-semibold livo-gradient-text hover:underline"
            >
              Launch Drought AI <ArrowRight className="h-3 w-3 text-[#F97316]" />
            </button>
          </div>
          <div className="max-w-4xl mx-auto flex flex-wrap items-center justify-around gap-6 text-xs font-bold text-[#111116]/80 tracking-tight pt-1">
            <span>CGWB DWLR</span>
            <span>CHIRPS + MODIS</span>
            <span>GLDAS Soil Moisture</span>
            <span>XGBoost · RF · LSTM</span>
            <span>Atal Bhujal Yojana</span>
          </div>
        </footer>
      </div>
    </div>
  );
};
