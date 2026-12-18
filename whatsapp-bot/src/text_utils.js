/**
 * Unicode-aware tokenizer and TF-IDF cosine vector helpers (supports Latin + Devanagari).
 */

const STOP_WORDS = new Set([
  'the', 'is', 'a', 'an', 'of', 'in', 'on', 'at', 'to', 'for', 'and', 'or', 'what', 'how',
  'tell', 'me', 'show', 'please', 'can', 'you', 'do', 'are', 'be', 'it', 'my', 'with',
  'का', 'के', 'की', 'को', 'में', 'से', 'है', 'हैं', 'और', 'या', 'क्या',
  'आहे', 'आहेत', 'आणि', 'मध्ये', 'काय', 'सांगा',
]);

export function tokenize(text) {
  if (!text || typeof text !== 'string') return [];
  const normalized = text
    .toLowerCase()
    .replace(/[?!.,;:()[\]{}"'`~@#$^*+=<>|/\\]/g, ' ')
    .trim();

  const rawTokens = normalized.split(/\s+/).filter(Boolean);
  const tokens = [];

  for (const tok of rawTokens) {
    if (STOP_WORDS.has(tok)) continue;
    tokens.push(tok);
    // Add word sub-parts around hyphens (e.g. NGP-HNG-01 -> ngp, hng, 01)
    if (tok.includes('-')) {
      for (const part of tok.split('-')) {
        if (part.length >= 2) tokens.push(part);
      }
    }
    // Add character 3-grams for inflectional robustness across English/Hindi/Marathi
    if (tok.length >= 4) {
      for (let i = 0; i <= tok.length - 3; i += 1) {
        tokens.push(`~${tok.slice(i, i + 3)}`);
      }
    }
  }
  return tokens;
}

export function computeTfVector(tokens) {
  const counts = new Map();
  for (const t of tokens) {
    counts.set(t, (counts.get(t) || 0) + 1);
  }
  const vec = {};
  const len = Math.max(1, tokens.length);
  for (const [k, c] of counts.entries()) {
    vec[k] = c / len;
  }
  return vec;
}

export function applyIdfAndNormalize(tfVec, idfMap) {
  const out = {};
  let sqSum = 0;
  for (const [term, tf] of Object.entries(tfVec)) {
    const idf = idfMap[term];
    if (idf === undefined) continue;
    const w = tf * idf;
    if (w > 0) {
      out[term] = w;
      sqSum += w * w;
    }
  }
  const norm = Math.sqrt(sqSum);
  if (norm > 0) {
    for (const k of Object.keys(out)) {
      out[k] /= norm;
    }
  }
  return out;
}

export function cosineSparse(vecA, vecB) {
  let dot = 0;
  const keysA = Object.keys(vecA);
  const smaller = keysA.length <= Object.keys(vecB).length ? vecA : vecB;
  const larger = smaller === vecA ? vecB : vecA;
  for (const [k, v] of Object.entries(smaller)) {
    const b = larger[k];
    if (b !== undefined) dot += v * b;
  }
  return dot;
}

export function detectLanguageFromText(text) {
  if (!text) return null;
  const lower = text.toLowerCase();
  if (/[\u0900-\u097F]/.test(text)) {
    // Distinguish common Marathi words/markers from Hindi
    if (/(आहे|काय|सांगा|पाणी|पातळी|पुढील|मध्ये|करा|सुरू|बंद|खोटी|बिघाड|उपाययोजना)/.test(text)) {
      return 'mr';
    }
    return 'hi';
  }
  if (/\b(marathi|mr)\b/.test(lower)) return 'mr';
  if (/\b(hindi|hi)\b/.test(lower)) return 'hi';
  if (/\b(english|en)\b/.test(lower)) return 'en';
  return null;
}
