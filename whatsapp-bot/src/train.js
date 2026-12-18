/**
 * Training pipeline for AquaSentinel WhatsApp Bot:
 * 1) Builds & evaluates a TF-IDF Intent Classifier over multilingual EN/HI/MR utterances.
 * 2) Indexes verified official CGWB / Atal Jal / Maharashtra policy chunks from policy_corpus.json.
 * 3) Persists trained model weights to models/trained_bot_model.json and report to models/training_report.json.
 */

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { INTENT_TRAINING_SAMPLES, VALIDATION_SPLIT } from './training_corpus.js';
import { applyIdfAndNormalize, computeTfVector, cosineSparse, tokenize } from './text_utils.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const BOT_ROOT = path.resolve(__dirname, '..');
const POLICY_CORPUS_PATH = path.resolve(BOT_ROOT, '..', 'policy_documents', 'processed', 'policy_corpus.json');
const MODELS_DIR = path.join(BOT_ROOT, 'models');
const MODEL_OUT = path.join(MODELS_DIR, 'trained_bot_model.json');
const REPORT_OUT = path.join(MODELS_DIR, 'training_report.json');

export function buildAndSaveBotModel() {
  fs.mkdirSync(MODELS_DIR, { recursive: true });

  // 1. Collect all intent documents for IDF
  const docTokensByIntent = [];
  const docFreq = new Map();

  for (const group of INTENT_TRAINING_SAMPLES) {
    for (const utt of group.examples) {
      const toks = tokenize(utt);
      docTokensByIntent.push({ intent: group.intent, utt, toks });
      const unique = new Set(toks);
      for (const term of unique) {
        docFreq.set(term, (docFreq.get(term) || 0) + 1);
      }
    }
  }

  const totalIntentDocs = docTokensByIntent.length;
  const intentIdf = {};
  for (const [term, df] of docFreq.entries()) {
    intentIdf[term] = Math.log((1 + totalIntentDocs) / (1 + df)) + 1.0;
  }

  // Build normalized example vectors + class centroids (Rocchio classifier)
  const intentCentroids = {};
  const intentExamples = [];
  const countsPerIntent = {};

  for (const item of docTokensByIntent) {
    const vec = applyIdfAndNormalize(computeTfVector(item.toks), intentIdf);
    intentExamples.push({ intent: item.intent, text: item.utt, vec });
    countsPerIntent[item.intent] = (countsPerIntent[item.intent] || 0) + 1;
    if (!intentCentroids[item.intent]) intentCentroids[item.intent] = {};
    for (const [k, v] of Object.entries(vec)) {
      intentCentroids[item.intent][k] = (intentCentroids[item.intent][k] || 0) + v;
    }
  }

  // L2-normalize centroids
  for (const intent of Object.keys(intentCentroids)) {
    const c = intentCentroids[intent];
    const sq = Object.values(c).reduce((acc, val) => acc + val * val, 0);
    const norm = Math.sqrt(sq);
    if (norm > 0) {
      for (const k of Object.keys(c)) c[k] /= norm;
    }
  }

  // 2. Index grounded CGWB / Atal Bhujal Policy Corpus chunks
  let policyDocumentsCount = 0;
  const rawChunks = [];
  if (fs.existsSync(POLICY_CORPUS_PATH)) {
    const corpus = JSON.parse(fs.readFileSync(POLICY_CORPUS_PATH, 'utf-8'));
    policyDocumentsCount = corpus.length;
    for (const doc of corpus) {
      for (const chunk of doc.chunks || []) {
        const searchBody = [
          doc.title,
          doc.issuing_authority,
          chunk.section_title,
          chunk.chunk_text,
          ...(chunk.keywords || []),
          ...(chunk.applicable_aquifers || []),
        ].join(' ');
        rawChunks.push({
          doc_key: doc.doc_key,
          document_title: doc.title,
          issuing_authority: doc.issuing_authority,
          source_url: doc.source_url,
          page_number: chunk.page_number,
          section: chunk.section_title,
          excerpt: String(chunk.chunk_text || '').slice(0, 340),
          applicable_risk_levels: chunk.applicable_risk_levels || [],
          applicable_aquifers: chunk.applicable_aquifers || [],
          toks: tokenize(searchBody),
        });
      }
    }
  }

  const policyDf = new Map();
  for (const ch of rawChunks) {
    for (const t of new Set(ch.toks)) {
      policyDf.set(t, (policyDf.get(t) || 0) + 1);
    }
  }
  const policyIdf = {};
  for (const [t, df] of policyDf.entries()) {
    policyIdf[t] = Math.log((1 + rawChunks.length) / (1 + df)) + 1.0;
  }

  const policyIndex = rawChunks.map((ch) => ({
    doc_key: ch.doc_key,
    document_title: ch.document_title,
    issuing_authority: ch.issuing_authority,
    source_url: ch.source_url,
    page_number: ch.page_number,
    section: ch.section,
    excerpt: ch.excerpt,
    applicable_risk_levels: ch.applicable_risk_levels,
    applicable_aquifers: ch.applicable_aquifers,
    vec: applyIdfAndNormalize(computeTfVector(ch.toks), policyIdf),
  }));

  // 3. Evaluate on holdout validation split
  const predictIntentLocal = (query) => {
    const qVec = applyIdfAndNormalize(computeTfVector(tokenize(query)), intentIdf);
    const scores = {};
    for (const [intent, cVec] of Object.entries(intentCentroids)) {
      scores[intent] = cosineSparse(qVec, cVec) * 0.6;
    }
    // Nearest-neighbor boost from individual training utterances
    for (const ex of intentExamples) {
      const sim = cosineSparse(qVec, ex.vec);
      if (sim * 0.85 > (scores[ex.intent] || 0) * 0.5) {
        scores[ex.intent] = Math.max(scores[ex.intent] || 0, sim * 0.9);
      }
    }
    let bestIntent = 'station_status';
    let bestScore = -1;
    for (const [intent, sc] of Object.entries(scores)) {
      if (sc > bestScore) {
        bestScore = sc;
        bestIntent = intent;
      }
    }
    return { intent: bestIntent, confidence: Number(Math.min(1, bestScore).toFixed(4)) };
  };

  let correct = 0;
  const predictions = VALIDATION_SPLIT.map((sample) => {
    const pred = predictIntentLocal(sample.text);
    const ok = pred.intent === sample.expected;
    if (ok) correct += 1;
    return {
      text: sample.text,
      expected: sample.expected,
      predicted: pred.intent,
      confidence: pred.confidence,
      correct: ok,
    };
  });

  const accuracy = Number((correct / Math.max(1, VALIDATION_SPLIT.length)).toFixed(4));
  const trainedAt = new Date().toISOString();

  const modelPayload = {
    model_version: 'aquasentinel-wa-nlu-v1.0.0',
    trained_at: trainedAt,
    intents: Object.keys(countsPerIntent),
    vocab_size: Object.keys(intentIdf).length,
    training_utterances: totalIntentDocs,
    policy_documents_indexed: policyDocumentsCount,
    policy_chunks_indexed: policyIndex.length,
    validation_accuracy: accuracy,
    intentIdf,
    intentCentroids,
    intentExamples,
    policyIdf,
    policyIndex,
  };

  const reportPayload = {
    model_version: modelPayload.model_version,
    trained_at: trainedAt,
    training_utterances: totalIntentDocs,
    counts_per_intent: countsPerIntent,
    vocab_size: modelPayload.vocab_size,
    policy_documents_indexed: policyDocumentsCount,
    policy_chunks_indexed: policyIndex.length,
    validation_samples: VALIDATION_SPLIT.length,
    validation_correct: correct,
    validation_accuracy: accuracy,
    predictions,
  };

  fs.writeFileSync(MODEL_OUT, JSON.stringify(modelPayload), 'utf-8');
  fs.writeFileSync(REPORT_OUT, JSON.stringify(reportPayload, null, 2), 'utf-8');
  return reportPayload;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const report = buildAndSaveBotModel();
  console.log('AquaSentinel WhatsApp Bot NLU + Policy Index trained:');
  console.log(JSON.stringify(report, null, 2));
}
