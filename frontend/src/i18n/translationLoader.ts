import en from './locales/en/translation.json';
import hi from './locales/hi/translation.json';
import mr from './locales/mr/translation.json';
import ur from './locales/ur/translation.json';
import bn from './locales/bn/translation.json';
import gu from './locales/gu/translation.json';
import ta from './locales/ta/translation.json';
import te from './locales/te/translation.json';
import kn from './locales/kn/translation.json';
import ml from './locales/ml/translation.json';
import pa from './locales/pa/translation.json';
import orLang from './locales/or/translation.json';
import asLang from './locales/as/translation.json';
import sa from './locales/sa/translation.json';
import ks from './locales/ks/translation.json';
import kok from './locales/kok/translation.json';
import mni from './locales/mni/translation.json';
import brx from './locales/brx/translation.json';
import sat from './locales/sat/translation.json';
import sd from './locales/sd/translation.json';
import doi from './locales/doi/translation.json';
import mai from './locales/mai/translation.json';

export const STATIC_RESOURCES = {
  en: { translation: en },
  hi: { translation: hi },
  mr: { translation: mr },
  ur: { translation: ur },
  bn: { translation: bn },
  gu: { translation: gu },
  ta: { translation: ta },
  te: { translation: te },
  kn: { translation: kn },
  ml: { translation: ml },
  pa: { translation: pa },
  or: { translation: orLang },
  as: { translation: asLang },
  sa: { translation: sa },
  ks: { translation: ks },
  kok: { translation: kok },
  mni: { translation: mni },
  brx: { translation: brx },
  sat: { translation: sat },
  sd: { translation: sd },
  doi: { translation: doi },
  mai: { translation: mai },
};

export function cacheOfflineTranslationBundle(lang: string) {
  try {
    const res = (STATIC_RESOURCES as any)[lang]?.translation;
    if (res && typeof localStorage !== 'undefined') {
      localStorage.setItem(`jalsankat_locale_cache_${lang}`, JSON.stringify(res));
    }
  } catch {
    // ignore storage quota errors
  }
}
