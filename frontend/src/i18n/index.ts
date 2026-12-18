import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import { applyDocumentDirection } from './directionManager';
import { getLanguageMeta } from './languageConfig';
import { detectInitialLanguage, persistLanguageChoice } from './languageDetector';
import { cacheOfflineTranslationBundle, STATIC_RESOURCES } from './translationLoader';

const initialLng = detectInitialLanguage();
applyDocumentDirection(initialLng);
cacheOfflineTranslationBundle(initialLng);

function resolveI18nRenderLang(langCode: string): string {
  const meta = getLanguageMeta(langCode);
  const online = typeof navigator === 'undefined' ? true : navigator.onLine;
  // When Google Translate Website Translator handles full-page DOM translation online, keep React source uniform ('en')
  // so 100% of Vidarbha Overview, Forecasts, AquaSentinel & JalSankat translate cleanly without double-translation.
  // When offline or for Google-unsupported languages (brx, ks), render bundled i18next static strings directly.
  if (online && meta.googleCode && meta.googleCode !== 'en') {
    return 'en';
  }
  return langCode;
}

i18n.use(initReactI18next).init({
  resources: STATIC_RESOURCES,
  lng: resolveI18nRenderLang(initialLng),
  fallbackLng: 'en',
  interpolation: {
    escapeValue: false,
  },
  returnNull: false,
  returnEmptyString: false,
});

export async function switchAppLanguage(langCode: string) {
  applyDocumentDirection(langCode);
  persistLanguageChoice(langCode);
  cacheOfflineTranslationBundle(langCode);
  await i18n.changeLanguage(resolveI18nRenderLang(langCode));
}

export default i18n;
