import { LANGUAGE_META_MAP } from './languageConfig';

const LANG_STORAGE_KEY = 'aqua_ui_lang';
const RECENT_LANGS_KEY = 'jalsankat_recent_langs';

export function detectInitialLanguage(): string {
  if (typeof window === 'undefined') return 'en';
  try {
    const saved = localStorage.getItem(LANG_STORAGE_KEY);
    if (saved && LANGUAGE_META_MAP[saved]) return saved;
    const rawUser = localStorage.getItem('aqua_user');
    if (rawUser) {
      const parsed = JSON.parse(rawUser);
      if (parsed?.preferred_language && LANGUAGE_META_MAP[parsed.preferred_language]) {
        return parsed.preferred_language;
      }
    }
    const nav = navigator.language?.split('-')[0];
    if (nav && LANGUAGE_META_MAP[nav]) return nav;
  } catch {
    // ignore storage errors
  }
  return 'en';
}

export function persistLanguageChoice(code: string) {
  if (typeof window === 'undefined') return;
  try {
    localStorage.setItem(LANG_STORAGE_KEY, code);
    const prev = getRecentLanguages().filter((c) => c !== code);
    const next = [code, ...prev].slice(0, 5);
    localStorage.setItem(RECENT_LANGS_KEY, JSON.stringify(next));
  } catch {
    // ignore
  }
}

export function getRecentLanguages(): string[] {
  if (typeof window === 'undefined') return ['en', 'mr', 'hi'];
  try {
    const raw = localStorage.getItem(RECENT_LANGS_KEY);
    const parsed = raw ? JSON.parse(raw) : null;
    if (Array.isArray(parsed) && parsed.length > 0) return parsed;
  } catch {
    // ignore
  }
  return ['en', 'mr', 'hi'];
}
