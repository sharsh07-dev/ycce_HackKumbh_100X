export interface LanguageMeta {
  code: string;
  googleCode: string | null;
  name: string;
  native: string;
  script: string;
  dir: 'ltr' | 'rtl';
  locale: string;
  supportTier: 'GOOGLE_FULL' | 'STATIC_FALLBACK';
  badge: string;
}

export const SUPPORTED_LANGUAGES: LanguageMeta[] = [
  { code: 'en', googleCode: 'en', name: 'English', native: 'English', script: 'Latin', dir: 'ltr', locale: 'en-IN', supportTier: 'GOOGLE_FULL', badge: 'EN' },
  { code: 'hi', googleCode: 'hi', name: 'Hindi', native: 'हिन्दी', script: 'Devanagari', dir: 'ltr', locale: 'hi-IN', supportTier: 'GOOGLE_FULL', badge: 'हि' },
  { code: 'mr', googleCode: 'mr', name: 'Marathi', native: 'मराठी', script: 'Devanagari', dir: 'ltr', locale: 'mr-IN', supportTier: 'GOOGLE_FULL', badge: 'म' },
  { code: 'gu', googleCode: 'gu', name: 'Gujarati', native: 'ગુજરાતી', script: 'Gujarati', dir: 'ltr', locale: 'gu-IN', supportTier: 'GOOGLE_FULL', badge: 'ગુ' },
  { code: 'bn', googleCode: 'bn', name: 'Bengali', native: 'বাংলা', script: 'Bengali', dir: 'ltr', locale: 'bn-IN', supportTier: 'GOOGLE_FULL', badge: 'বা' },
  { code: 'ta', googleCode: 'ta', name: 'Tamil', native: 'தமிழ்', script: 'Tamil', dir: 'ltr', locale: 'ta-IN', supportTier: 'GOOGLE_FULL', badge: 'த' },
  { code: 'te', googleCode: 'te', name: 'Telugu', native: 'తెలుగు', script: 'Telugu', dir: 'ltr', locale: 'te-IN', supportTier: 'GOOGLE_FULL', badge: 'తె' },
  { code: 'kn', googleCode: 'kn', name: 'Kannada', native: 'ಕನ್ನಡ', script: 'Kannada', dir: 'ltr', locale: 'kn-IN', supportTier: 'GOOGLE_FULL', badge: 'ಕ' },
  { code: 'ml', googleCode: 'ml', name: 'Malayalam', native: 'മലയാളം', script: 'Malayalam', dir: 'ltr', locale: 'ml-IN', supportTier: 'GOOGLE_FULL', badge: 'മ' },
  { code: 'pa', googleCode: 'pa', name: 'Punjabi', native: 'ਪੰਜਾਬੀ', script: 'Gurmukhi', dir: 'ltr', locale: 'pa-IN', supportTier: 'GOOGLE_FULL', badge: 'ਪੰ' },
  { code: 'or', googleCode: 'or', name: 'Odia', native: 'ଓଡ଼ିଆ', script: 'Odia', dir: 'ltr', locale: 'or-IN', supportTier: 'GOOGLE_FULL', badge: 'ଓ' },
  { code: 'as', googleCode: 'as', name: 'Assamese', native: 'অসমীয়া', script: 'Bengali-Assamese', dir: 'ltr', locale: 'as-IN', supportTier: 'GOOGLE_FULL', badge: 'অ' },
  { code: 'ur', googleCode: 'ur', name: 'Urdu', native: 'اردو', script: 'Perso-Arabic', dir: 'rtl', locale: 'ur-IN', supportTier: 'GOOGLE_FULL', badge: 'ار' },
  { code: 'sa', googleCode: 'sa', name: 'Sanskrit', native: 'संस्कृतम्', script: 'Devanagari', dir: 'ltr', locale: 'sa-IN', supportTier: 'GOOGLE_FULL', badge: 'सं' },
  { code: 'kok', googleCode: 'gom', name: 'Konkani', native: 'कोंकणी', script: 'Devanagari', dir: 'ltr', locale: 'kok-IN', supportTier: 'GOOGLE_FULL', badge: 'को' },
  { code: 'mni', googleCode: 'mni-Mtei', name: 'Manipuri (Meitei)', native: 'ꯃꯩꯇꯩꯂꯣꯟ', script: 'Meitei Mayek', dir: 'ltr', locale: 'mni-IN', supportTier: 'GOOGLE_FULL', badge: 'ꯃ' },
  { code: 'mai', googleCode: 'mai', name: 'Maithili', native: 'मैथिली', script: 'Devanagari', dir: 'ltr', locale: 'mai-IN', supportTier: 'GOOGLE_FULL', badge: 'मै' },
  { code: 'doi', googleCode: 'doi', name: 'Dogri', native: 'डोगरी', script: 'Devanagari', dir: 'ltr', locale: 'doi-IN', supportTier: 'GOOGLE_FULL', badge: 'डो' },
  { code: 'sd', googleCode: 'sd', name: 'Sindhi', native: 'سنڌي / सिंधी', script: 'Perso-Arabic', dir: 'rtl', locale: 'sd-IN', supportTier: 'GOOGLE_FULL', badge: 'س' },
  { code: 'sat', googleCode: 'sat', name: 'Santali', native: 'ᱥᱟᱱᱛᱟᱲᱤ', script: 'Ol Chiki', dir: 'ltr', locale: 'sat-IN', supportTier: 'GOOGLE_FULL', badge: 'ᱥ' },
  { code: 'ks', googleCode: null, name: 'Kashmiri', native: 'कॉशुर / کشیر', script: 'Perso-Arabic', dir: 'rtl', locale: 'ks-IN', supportTier: 'STATIC_FALLBACK', badge: 'ک' },
  { code: 'brx', googleCode: null, name: 'Bodo', native: 'बड़ो', script: 'Devanagari', dir: 'ltr', locale: 'brx-IN', supportTier: 'STATIC_FALLBACK', badge: 'ब' },
];

export const LANGUAGE_META_MAP: Record<string, LanguageMeta> = Object.fromEntries(
  SUPPORTED_LANGUAGES.map((l) => [l.code, l])
);

export const RTL_LANGUAGES = new Set(['ur', 'ks', 'sd']);

export function getLanguageMeta(code?: string): LanguageMeta {
  return (code && LANGUAGE_META_MAP[code]) || SUPPORTED_LANGUAGES[0];
}
