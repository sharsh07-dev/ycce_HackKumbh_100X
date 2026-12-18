import React, { useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { Check, ChevronDown, Languages } from 'lucide-react';
import { prefersReducedMotion } from '../hooks/useGsapAnimations';
import { useAppStore } from '../stores/useAppStore';
import { UI_LANGUAGES } from '../utils/i18n';

export const LanguageTranslatorMenu: React.FC = () => {
  const uiLang = useAppStore((s) => s.uiLang);
  const setUiLang = useAppStore((s) => s.setUiLang);
  const [open, setOpen] = useState(false);

  const wrapRef = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  const active = UI_LANGUAGES.find((l) => l.code === uiLang) || UI_LANGUAGES[0];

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

  return (
    <div ref={wrapRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border border-[#ECE2E7] bg-white hover:border-[#8B5CF6]/45 text-xs font-medium text-[#111116] transition-colors shadow-2xs"
        title="Translate dashboard language (English / Marathi / Hindi)"
        aria-label="Language translator"
      >
        <Languages className="h-4 w-4 text-[#EC4899]" />
        <span className="font-semibold">{active.badge}</span>
        <ChevronDown className={`h-3.5 w-3.5 text-[#8C858E] transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>

      {open && (
        <div
          ref={menuRef}
          className="absolute right-0 mt-1.5 w-44 bg-white border border-[#ECE2E7] rounded-2xl shadow-[0_14px_36px_-10px_rgba(139,92,246,0.22)] py-1 z-50"
        >
          <div className="px-3 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-[#8C858E] border-b border-[#F3EAEE]">
            Interface Language
          </div>
          {UI_LANGUAGES.map((lang) => {
            const selected = lang.code === uiLang;
            return (
              <button
                key={lang.code}
                type="button"
                onClick={() => {
                  setUiLang(lang.code);
                  setOpen(false);
                }}
                className={`w-full px-3 py-2 text-left text-xs flex items-center justify-between transition-colors ${
                  selected ? 'bg-[#FDF2F8] text-[#111116] font-semibold' : 'text-[#524E57] hover:bg-[#FDF7F9]'
                }`}
              >
                <span>
                  {lang.native}{' '}
                  <span className="text-[11px] text-[#8C858E] font-normal">({lang.label})</span>
                </span>
                {selected && <Check className="h-3.5 w-3.5 text-[#EC4899]" />}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
};
