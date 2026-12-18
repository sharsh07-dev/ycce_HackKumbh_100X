import React, { useEffect, useRef } from 'react';
import { getLanguageMeta, SUPPORTED_LANGUAGES } from '../i18n/languageConfig';
import { applyDocumentDirection } from '../i18n/directionManager';
import { useAppStore } from '../stores/useAppStore';

declare global {
  interface Window {
    google?: any;
    googleTranslateElementInit?: () => void;
    __gtWidgetReady?: boolean;
  }
}

const INCLUDED_GOOGLE_CODES = SUPPORTED_LANGUAGES.map((l) => l.googleCode)
  .filter((c): c is string => Boolean(c))
  .join(',');

function setGoogTransCookie(googleCode: string | null) {
  if (typeof document === 'undefined') return;
  if (!googleCode || googleCode === 'en') {
    document.cookie = 'googtrans=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT';
    document.cookie = `googtrans=; path=/; domain=${window.location.hostname}; expires=Thu, 01 Jan 1970 00:00:00 GMT`;
  } else {
    const val = `/en/${googleCode}`;
    document.cookie = `googtrans=${val}; path=/`;
    document.cookie = `googtrans=${val}; path=/; domain=${window.location.hostname}`;
  }
}

function triggerGoogleCombo(googleCode: string | null) {
  const select = document.querySelector<HTMLSelectElement>('select.goog-te-combo');
  if (!select) return false;

  if (!googleCode || googleCode === 'en') {
    // Click Google's native restore button inside hidden banner if active
    try {
      const iframe = document.querySelector<HTMLIFrameElement>('iframe.goog-te-banner-frame, iframe.VIpgJd-ZVi9od-ORHb-OEVmcd');
      const doc = iframe?.contentDocument || iframe?.contentWindow?.document;
      const restoreBtn = doc?.querySelector<HTMLElement>('button[id*="restore"], a[id*="restore"]');
      if (restoreBtn) {
        restoreBtn.click();
        return true;
      }
    } catch {
      // cross-origin guard fallback below
    }
    if (select.value !== '' && select.value !== 'en') {
      select.value = 'en';
      select.dispatchEvent(new Event('change', { bubbles: true }));
    }
    return true;
  }

  if (select.value !== googleCode) {
    select.value = googleCode;
    select.dispatchEvent(new Event('change', { bubbles: true }));
  }
  return true;
}

export const GoogleTranslateBridge: React.FC = () => {
  const uiLang = useAppStore((s) => s.uiLang);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    window.googleTranslateElementInit = () => {
      if (!window.google?.translate?.TranslateElement) return;
      const host = document.getElementById('google_translate_element');
      if (!host) return;
      host.innerHTML = '';
      new window.google.translate.TranslateElement(
        {
          pageLanguage: 'en',
          includedLanguages: INCLUDED_GOOGLE_CODES,
          autoDisplay: false,
          multilanguagePage: true,
        },
        'google_translate_element'
      );
      window.__gtWidgetReady = true;
      const meta = getLanguageMeta(useAppStore.getState().uiLang);
      if (meta.googleCode && meta.googleCode !== 'en') {
        window.setTimeout(() => triggerGoogleCombo(meta.googleCode), 250);
      }
    };

    if (!document.getElementById('google-translate-script')) {
      const s = document.createElement('script');
      s.id = 'google-translate-script';
      s.src = 'https://translate.google.com/translate_a/element.js?cb=googleTranslateElementInit';
      s.async = true;
      document.body.appendChild(s);
    }
  }, []);

  useEffect(() => {
    const meta = getLanguageMeta(uiLang);
    applyDocumentDirection(uiLang);
    setGoogTransCookie(meta.googleCode);

    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }

    // Trigger immediately or wait briefly until Google combo box initializes
    if (!triggerGoogleCombo(meta.googleCode)) {
      let tries = 0;
      timerRef.current = window.setInterval(() => {
        tries += 1;
        if (triggerGoogleCombo(meta.googleCode) || tries >= 20) {
          if (timerRef.current) {
            window.clearInterval(timerRef.current);
            timerRef.current = null;
          }
        }
      }, 250);
    }

    return () => {
      if (timerRef.current) {
        window.clearInterval(timerRef.current);
        timerRef.current = null;
      }
    };
  }, [uiLang]);

  return <div id="google_translate_element" className="hidden" aria-hidden="true" />;
};
