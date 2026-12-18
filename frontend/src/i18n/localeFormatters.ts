import { getLanguageMeta } from './languageConfig';

const UNIT_WORDS: Record<string, { L: string; kL: string; km: string; ha: string; day: string }> = {
  en: { L: 'L', kL: 'kL', km: 'km', ha: 'ha', day: 'day' },
  mr: { L: 'लिटर', kL: 'कि.लिटर', km: 'कि.मी.', ha: 'हेक्टर', day: 'दिवस' },
  hi: { L: 'लीटर', kL: 'कि.ली.', km: 'कि.मी.', ha: 'हेक्टेयर', day: 'दिन' },
  ur: { L: 'لیٹر', kL: 'کلو لیٹر', km: 'کلومیٹر', ha: 'ہیکٹر', day: 'دن' },
  bn: { L: 'লিটার', kL: 'কি.লি.', km: 'কি.মি.', ha: 'হেক্টর', day: 'দিন' },
  gu: { L: 'લિટર', kL: 'કિ.લિ.', km: 'કિ.મી.', ha: 'હેક્ટર', day: 'દિવસ' },
  ta: { L: 'லி', kL: 'கி.லி.', km: 'கி.மீ.', ha: 'ஹெக்டேர்', day: 'நாள்' },
  te: { L: 'లీ', kL: 'కి.లీ.', km: 'కి.మీ.', ha: 'హెక్టార్', day: 'రోజు' },
  kn: { L: 'ಲೀ', kL: 'ಕಿ.ಲೀ.', km: 'ಕಿ.ಮೀ.', ha: 'ಹೆಕ್ಟೇರ್', day: 'ದಿನ' },
  ml: { L: 'ലി.', kL: 'കി.ലി.', km: 'കി.മീ.', ha: 'ഹെക്ടർ', day: 'ദിവസം' },
  pa: { L: 'ਲੀਟਰ', kL: 'ਕਿ.ਲੀ.', km: 'ਕਿ.ਮੀ.', ha: 'ਹੈਕਟੇਅਰ', day: 'ਦਿਨ' },
  or: { L: 'ଲିଟର', kL: 'କି.ଲି.', km: 'କି.ମି.', ha: 'ହେକ୍ଟର', day: 'ଦିନ' },
};

export function formatLocalizedNumber(value: number, langCode: string, maxDecimals = 1): string {
  const meta = getLanguageMeta(langCode);
  try {
    return new Intl.NumberFormat(meta.locale, { maximumFractionDigits: maxDecimals }).format(value);
  } catch {
    return new Intl.NumberFormat('en-IN', { maximumFractionDigits: maxDecimals }).format(value);
  }
}

export function formatWaterVolume(litres: number, langCode: string, asKilolitres = false): string {
  const u = UNIT_WORDS[langCode] || UNIT_WORDS.en;
  if (asKilolitres) {
    return `${formatLocalizedNumber(litres / 1000, langCode, 1)} ${u.kL}`;
  }
  return `${formatLocalizedNumber(litres, langCode, 0)} ${u.L}`;
}

export function formatDistanceKm(km: number, langCode: string): string {
  const u = UNIT_WORDS[langCode] || UNIT_WORDS.en;
  return `${formatLocalizedNumber(km, langCode, 1)} ${u.km}`;
}

export function formatInrCurrency(amount: number, langCode: string): string {
  const meta = getLanguageMeta(langCode);
  try {
    return new Intl.NumberFormat(meta.locale, {
      style: 'currency',
      currency: 'INR',
      maximumFractionDigits: 0,
    }).format(amount);
  } catch {
    return `₹${Math.round(amount).toLocaleString('en-IN')}`;
  }
}

export function formatLocalizedDateTime(iso: string, langCode: string): string {
  const meta = getLanguageMeta(langCode);
  try {
    return new Intl.DateTimeFormat(meta.locale, {
      dateStyle: 'medium',
      timeStyle: 'short',
    }).format(new Date(iso));
  } catch {
    return new Date(iso).toLocaleString();
  }
}
