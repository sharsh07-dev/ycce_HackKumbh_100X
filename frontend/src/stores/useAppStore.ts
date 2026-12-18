import { create } from 'zustand';
import type { AuthConfig, AuthUser, NavPageId } from '../types';
import { switchAppLanguage } from '../i18n';
import { LANGUAGE_META_MAP } from '../i18n/languageConfig';
import { detectInitialLanguage } from '../i18n/languageDetector';

interface AppState {
  token: string | null;
  refreshToken: string | null;
  expiresAt: number | null;
  user: AuthUser | null;
  authConfig: AuthConfig | null;
  authModalOpen: boolean;
  sessionNotice: string | null;
  activePage: NavPageId;
  selectedStationCode: string;
  uiLang: string;
  setAuth: (token: string, user: AuthUser, refreshToken?: string | null, expiresInSec?: number) => void;
  clearAuth: (notice?: string | null) => void;
  setAuthConfig: (cfg: AuthConfig) => void;
  setAuthModalOpen: (open: boolean) => void;
  setSessionNotice: (notice: string | null) => void;
  syncFromStorage: () => void;
  setActivePage: (page: NavPageId) => void;
  setSelectedStationCode: (code: string) => void;
  setUiLang: (lang: string) => void;
}

const ACTIVE_ROLES = new Set<string>([
  'policymaker',
  'researcher',
  'water_manager',
  'field_officer',
  'drought_detection',
]);

function readJsonUser(): AuthUser | null {
  try {
    const raw = typeof window !== 'undefined' ? localStorage.getItem('aqua_user') : null;
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AuthUser;
    if (!parsed?.role || !ACTIVE_ROLES.has(parsed.role)) {
      localStorage.removeItem('aqua_token');
      localStorage.removeItem('aqua_refresh_token');
      localStorage.removeItem('aqua_expires_at');
      localStorage.removeItem('aqua_user');
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

function readExpiresAt(): number | null {
  try {
    const raw = typeof window !== 'undefined' ? localStorage.getItem('aqua_expires_at') : null;
    return raw ? Number(raw) : null;
  } catch {
    return null;
  }
}

const storedToken = typeof window !== 'undefined' ? localStorage.getItem('aqua_token') : null;
const storedRefresh = typeof window !== 'undefined' ? localStorage.getItem('aqua_refresh_token') : null;
const storedLang: string = detectInitialLanguage();

function readInitialActivePage(): NavPageId {
  if (typeof window === 'undefined') return 'jalrakshak-overview';
  const fromHash = window.location.hash.replace(/^#\/?/, '').trim();
  if (fromHash) return fromHash as NavPageId;
  const fromStorage = localStorage.getItem('aqua_active_page');
  if (fromStorage) return fromStorage as NavPageId;
  return 'jalrakshak-overview';
}

export const useAppStore = create<AppState>((set) => ({
  token: storedToken,
  refreshToken: storedRefresh,
  expiresAt: readExpiresAt(),
  user: readJsonUser(),
  authConfig: null,
  authModalOpen: false,
  sessionNotice: null,
  activePage: readInitialActivePage(),
  selectedStationCode: 'NGP-NAG-01',
  uiLang: storedLang,
  setAuth: (token, user, refreshToken, expiresInSec) => {
    localStorage.setItem('aqua_token', token);
    localStorage.setItem('aqua_user', JSON.stringify(user));
    let nextRefresh = refreshToken;
    if (refreshToken === undefined) {
      nextRefresh = localStorage.getItem('aqua_refresh_token');
    } else if (refreshToken) {
      localStorage.setItem('aqua_refresh_token', refreshToken);
    }
    let nextExp = readExpiresAt();
    if (expiresInSec) {
      nextExp = Date.now() + expiresInSec * 1000;
      localStorage.setItem('aqua_expires_at', String(nextExp));
    }
    set({ token, user, refreshToken: nextRefresh ?? null, expiresAt: nextExp, sessionNotice: null });
  },
  clearAuth: (notice = null) => {
    localStorage.removeItem('aqua_token');
    localStorage.removeItem('aqua_refresh_token');
    localStorage.removeItem('aqua_expires_at');
    localStorage.removeItem('aqua_user');
    set({ token: null, refreshToken: null, expiresAt: null, user: null, sessionNotice: notice });
  },
  setAuthConfig: (authConfig) => set({ authConfig }),
  setAuthModalOpen: (authModalOpen) => set({ authModalOpen }),
  setSessionNotice: (sessionNotice) => set({ sessionNotice }),
  syncFromStorage: () => {
    set({
      token: localStorage.getItem('aqua_token'),
      refreshToken: localStorage.getItem('aqua_refresh_token'),
      expiresAt: readExpiresAt(),
      user: readJsonUser(),
    });
  },
  setActivePage: (activePage) => {
    try {
      localStorage.setItem('aqua_active_page', activePage);
      if (typeof window !== 'undefined' && window.location.hash !== `#${activePage}`) {
        window.history.replaceState(null, '', `#${activePage}`);
      }
    } catch {
      // ignore storage/history errors
    }
    set({ activePage });
  },
  setSelectedStationCode: (selectedStationCode) => set({ selectedStationCode }),
  setUiLang: (uiLang) => {
    const safeLang = LANGUAGE_META_MAP[uiLang] ? uiLang : 'en';
    void switchAppLanguage(safeLang);
    set({ uiLang: safeLang });
  },
}));
