import { RTL_LANGUAGES } from './languageConfig';

export function applyDocumentDirection(langCode: string) {
  if (typeof document === 'undefined') return;
  const isRtl = RTL_LANGUAGES.has(langCode);
  document.documentElement.dir = isRtl ? 'rtl' : 'ltr';
  document.documentElement.lang = langCode;
  document.documentElement.setAttribute('data-script-dir', isRtl ? 'rtl' : 'ltr');
}

export function isRtlLanguage(langCode: string): boolean {
  return RTL_LANGUAGES.has(langCode);
}
