import React, { useEffect, useMemo, useRef, useState } from 'react';
import gsap from 'gsap';
import { Check, ChevronDown, Globe, Languages, Search } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { prefersReducedMotion } from '../hooks/useGsapAnimations';
import { getLanguageMeta, SUPPORTED_LANGUAGES } from '../i18n/languageConfig';
import { getRecentLanguages } from '../i18n/languageDetector';
import { jalsankatFetch } from '../services/api';
import { useAppStore } from '../stores/useAppStore';

export const LanguageTranslatorMenu: React.FC = () => {
  const { t } = useTranslation();
  const uiLang = useAppStore((s) => s.uiLang);
  const user = useAppStore((s) => s.user);
  const setUiLang = useAppStore((s) => s.setUiLang);
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [recentCodes, setRecentCodes] = useState<string[]>(() => getRecentLanguages());

  const wrapRef = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  const active = getLanguageMeta(uiLang);

  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, []);

  useEffect(() => {
    if (!open || prefersReducedMotion() || !menuRef.current) return;
    gsap.fromTo(
      menuRef.current,
      { y: -6, scale: 0.96, opacity: 0 },
      { y: 0, scale: 1, opacity: 1, duration: 0.2, ease: 'power2.out', clearProps: 'transform,opacity' }
    );
  }, [open]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return SUPPORTED_LANGUAGES;
    return SUPPORTED_LANGUAGES.filter(
      (l) =>
        l.name.toLowerCase().includes(q) ||
        l.native.toLowerCase().includes(q) ||
        l.code.toLowerCase().includes(q)
    );
  }, [search]);

  async function selectLanguage(code: string) {
    setUiLang(code);
    setRecentCodes(getRecentLanguages());
    setOpen(false);
    setSearch('');
    if (user) {
      try {
        await jalsankatFetch('/auth/preferences', {
          method: 'PATCH',
          body: JSON.stringify({ preferred_language: code }),
        });
      } catch {
        // local choice still preserved gracefully when offline
      }
    }
  }

  return (
    <div ref={wrapRef} className="relative notranslate">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border border-[#ECE2E7] bg-white hover:border-[#8B5CF6]/45 text-xs font-medium text-[#111116] transition-colors shadow-2xs"
        aria-label={t('accessibility.languageSelectorAria')}
      >
        <Languages className="h-4 w-4 text-[#EC4899]" />
        <span className="font-semibold">{active.native}</span>
        <span className="text-[10px] text-[#8C858E] font-bold uppercase">({active.badge})</span>
        {active.dir === 'rtl' && (
          <span className="px-1.5 py-0.2 rounded bg-purple-100 text-purple-800 text-[9px] font-bold">RTL</span>
        )}
        <ChevronDown className={`h-3.5 w-3.5 text-[#8C858E] transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>

      {open && (
        <div
          ref={menuRef}
          className="absolute inset-inline-end-0 mt-1.5 w-80 bg-white border border-[#ECE2E7] rounded-2xl shadow-[0_18px_48px_-12px_rgba(139,92,246,0.28)] py-2 z-50"
          style={{ insetInlineEnd: 0 }}
        >
          <div className="px-3 pb-2 border-b border-[#F3EAEE] space-y-2">
            <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-[#6B6670]">
              <span className="flex items-center gap-1">
                <Globe className="h-3 w-3 text-[#EC4899]" />
                {t('settings.allLanguages')}
              </span>
              <span className="text-emerald-700">{t('settings.saveUserPref')}</span>
            </div>

            <div className="relative">
              <Search className="h-3.5 w-3.5 text-[#8C858E] absolute top-2.5 start-2.5" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={t('common.searchPlaceholder')}
                className="w-full ps-8 pe-3 py-1.5 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9] text-xs text-[#111116]"
              />
            </div>

            {!search && recentCodes.length > 0 && (
              <div className="flex flex-wrap items-center gap-1">
                <span className="text-[10px] text-[#8C858E] me-1">{t('settings.recentLanguages')}:</span>
                {recentCodes.map((rc) => {
                  const rm = getLanguageMeta(rc);
                  return (
                    <button
                      key={rc}
                      type="button"
                      onClick={() => selectLanguage(rc)}
                      className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border transition ${
                        rc === uiLang
                          ? 'bg-[#0E0E12] text-white border-[#0E0E12]'
                          : 'bg-[#FDF7F9] text-[#524E57] border-[#ECE2E7] hover:border-[#EC4899]'
                      }`}
                    >
                      {rm.native}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <div className="max-h-72 overflow-y-auto divide-y divide-[#F9F4F6]">
            {filtered.map((lang) => {
              const selected = lang.code === uiLang;
              return (
                <button
                  key={lang.code}
                  type="button"
                  onClick={() => selectLanguage(lang.code)}
                  className={`w-full px-3 py-2 text-start text-xs flex items-center justify-between transition-colors ${
                    selected ? 'bg-[#FDF2F8] text-[#111116] font-semibold' : 'text-[#524E57] hover:bg-[#FDF7F9]'
                  }`}
                >
                  <div>
                    <div className="flex items-center gap-1.5">
                      <span className="font-semibold text-[#111116]">{lang.native}</span>
                      <span className="text-[11px] text-[#8C858E]">({lang.name})</span>
                      {lang.dir === 'rtl' && (
                        <span className="px-1 rounded bg-purple-100 text-purple-800 text-[9px] font-bold">RTL</span>
                      )}
                    </div>
                    <div className="text-[10px] text-[#8C858E]">
                      {lang.script} · {lang.supportTier === 'GOOGLE_FULL' ? 'Google Translate (Full Page)' : 'Offline Locale Fallback'}
                    </div>
                  </div>
                  {selected && <Check className="h-3.5 w-3.5 text-[#EC4899] shrink-0" />}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
