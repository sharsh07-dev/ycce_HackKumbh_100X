/**
 * Grounded AquaSentinel AI WhatsApp Chatbot Engine.
 * Combines trained multilingual TF-IDF NLU intent classification, interactive multi-turn
 * enquiry prompting & logging, live FastAPI telemetry/forecasting/RAG endpoints, and
 * human-readable plain-language operational guidance backed by CGWB policy citations.
 */

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { buildAndSaveBotModel } from './train.js';
import { applyIdfAndNormalize, computeTfVector, cosineSparse, detectLanguageFromText, tokenize } from './text_utils.js';
import { jidToPhone } from './subscribers_store.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DATA_DIR = path.resolve(__dirname, '..', 'data');
const ENQUIRIES_PATH = path.join(DATA_DIR, 'enquiries.json');
const MODEL_PATH = path.resolve(__dirname, '..', 'models', 'trained_bot_model.json');
const DEFAULT_API_BASE = process.env.AQUASENTINEL_API_URL || 'http://127.0.0.1:8000/api/v1';

const STATION_ALIAS_MAP = {
  hingna: 'NGP-HNG-01',
  wanadongri: 'NGP-HNG-02',
  kalmeshwar: 'NGP-KLM-01',
  katol: 'NGP-KTL-01',
  kamptee: 'NGP-KMP-01',
  ramtek: 'NGP-RMT-01',
  nagpur: 'NGP-HNG-01',
  amravati: 'VRD-AMR-01',
  morshi: 'VRD-AMR-01',
  wardha: 'VRD-WRD-01',
  arvi: 'VRD-WRD-01',
  yavatmal: 'VRD-YVT-01',
  unseen: 'UNSEEN-NGP-STAGE-01',
};

const QUICK_MENU_MAP = {
  '1': 'station_status',
  '2': 'forecast_outlook',
  '3': 'fault_vs_depletion',
  '4': 'recharge_extraction',
  '5': 'policy_intervention',
  '6': 'log_enquiry',
};

function riskBadge(level) {
  const up = String(level || 'NORMAL').toUpperCase();
  if (up === 'EMERGENCY') return '🚨 EMERGENCY';
  if (up === 'CRITICAL') return '🔴 CRITICAL';
  if (up === 'WARNING') return '🟠 WARNING';
  if (up === 'WATCH') return '🔵 WATCH';
  return '🟢 NORMAL';
}

function cleanPolicySnippet(raw) {
  const text = String(raw || '')
    .replace(/\b(?:Manual on Artificial Recharge of Ground Water|Artificial Recharge Techniques and Designs|Planning of Artificial Recharge Schemes|Introduction)\b/gi, '')
    .replace(/\b(?:Fig|Table)\.\s*\d+(?:\.\d+)*[^\n.]*/gi, '')
    .replace(/^\s*(?:\d+(?:\.\d+)*\s+)+/, '')
    .replace(/\s+/g, ' ')
    .trim();
  const sentences = text.split(/(?<=[.!?])\s+/).filter((s) => s.length > 25);
  const chosen = (sentences.slice(0, 2).join(' ') || text).replace(/^(?:[ivx]+\)\s*|\d+\s+)/i, '').trim();
  return chosen.slice(0, 210);
}

export class AquaSentinelBotBrain {
  constructor({ subscribers, apiBase = DEFAULT_API_BASE }) {
    this.subscribers = subscribers;
    this.apiBase = apiBase;
    this.latestFirebaseSignal = null;
    this.pendingSessions = new Map();
    this.enquiries = this.loadEnquiries();
    this.model = null;
    this.loadOrTrainModel();
  }

  loadEnquiries() {
    try {
      fs.mkdirSync(DATA_DIR, { recursive: true });
      if (fs.existsSync(ENQUIRIES_PATH)) {
        return JSON.parse(fs.readFileSync(ENQUIRIES_PATH, 'utf-8'));
      }
    } catch {
      // ignore
    }
    return [];
  }

  saveEnquiryRecord(entry) {
    fs.mkdirSync(DATA_DIR, { recursive: true });
    this.enquiries.unshift(entry);
    if (this.enquiries.length > 200) this.enquiries.length = 200;
    fs.writeFileSync(ENQUIRIES_PATH, JSON.stringify(this.enquiries, null, 2), 'utf-8');
  }

  listEnquiries() {
    return this.enquiries;
  }

  loadOrTrainModel() {
    if (!fs.existsSync(MODEL_PATH)) {
      buildAndSaveBotModel();
    }
    this.model = JSON.parse(fs.readFileSync(MODEL_PATH, 'utf-8'));
    return this.model;
  }

  retrain() {
    const report = buildAndSaveBotModel();
    this.loadOrTrainModel();
    return report;
  }

  setLatestFirebaseSignal(signal) {
    this.latestFirebaseSignal = signal;
  }

  getModelSummary() {
    return {
      model_version: this.model?.model_version,
      trained_at: this.model?.trained_at,
      intents: this.model?.intents || [],
      training_utterances: this.model?.training_utterances || 0,
      vocab_size: this.model?.vocab_size || 0,
      policy_documents_indexed: this.model?.policy_documents_indexed || 0,
      policy_chunks_indexed: this.model?.policy_chunks_indexed || 0,
      validation_accuracy: this.model?.validation_accuracy || 0,
    };
  }

  hasExplicitStationHint(text) {
    const raw = String(text || '');
    if (/\b(?:NGP|VRD|AS|UNSEEN)(?:-[A-Z0-9]+){1,3}\b/i.test(raw)) return true;
    const lower = raw.toLowerCase();
    return Object.keys(STATION_ALIAS_MAP).some((alias) => lower.includes(alias));
  }

  classifyIntent(text) {
    const cleaned = String(text || '').trim();
    const lower = cleaned.toLowerCase();

    if (QUICK_MENU_MAP[cleaned]) {
      return { intent: QUICK_MENU_MAP[cleaned], confidence: 1.0 };
    }

    if (lower.startsWith('/status')) return { intent: 'station_status', confidence: 1.0 };
    if (lower.startsWith('/forecast')) return { intent: 'forecast_outlook', confidence: 1.0 };
    if (lower.startsWith('/qc') || lower.startsWith('/fault')) return { intent: 'fault_vs_depletion', confidence: 1.0 };
    if (lower.startsWith('/recharge') || lower.startsWith('/extraction')) return { intent: 'recharge_extraction', confidence: 1.0 };
    if (lower.startsWith('/policy') || lower.startsWith('/rag')) return { intent: 'policy_intervention', confidence: 1.0 };
    if (lower.startsWith('/alerts') || lower.startsWith('/tickets')) return { intent: 'active_alerts_tickets', confidence: 1.0 };
    if (lower.startsWith('/enquiry') || lower.startsWith('/inquiry')) return { intent: 'log_enquiry', confidence: 1.0 };
    if (lower.startsWith('/subscribe')) return { intent: 'subscribe_alerts', confidence: 1.0 };
    if (lower.startsWith('/unsubscribe')) return { intent: 'unsubscribe_alerts', confidence: 1.0 };
    if (lower.startsWith('/lang')) return { intent: 'set_language', confidence: 1.0 };
    if (lower.startsWith('/help') || lower.startsWith('/menu')) return { intent: 'greeting_help', confidence: 1.0 };

    // Strip station IDs before NLU scoring so station codes never bias intent toward station_status
    const intentText = cleaned.replace(/\b(?:NGP|VRD|AS|UNSEEN)(?:-[A-Z0-9]+){1,3}\b/gi, ' ').trim() || cleaned;
    const { intentIdf, intentCentroids, intentExamples } = this.model;
    const qVec = applyIdfAndNormalize(computeTfVector(tokenize(intentText)), intentIdf);

    const scores = {};
    for (const [intent, cVec] of Object.entries(intentCentroids)) {
      scores[intent] = cosineSparse(qVec, cVec) * 0.65;
    }
    for (const ex of intentExamples) {
      const sim = cosineSparse(qVec, ex.vec);
      if (sim * 0.9 > (scores[ex.intent] || 0)) {
        scores[ex.intent] = sim * 0.9;
      }
    }

    if (/(policy|intervention|mitigation|guidelines|artificial recharge|recharge structure|recharge pit|recharge shaft|percolation|check dam|atal bhujal|atal jal|what should)/i.test(lower)) {
      scores.policy_intervention = (scores.policy_intervention || 0) + 0.45;
    }
    if (/(forecast|outlook|predict|prediction|7d|1m|6m|next month|6 month|7 day|भविष्य|पूर्वानुमान|अंदाज)/i.test(lower)) {
      scores.forecast_outlook = (scores.forecast_outlook || 0) + 0.45;
    }
    if (/(recharge|water balance|stage of extraction|extraction stage|specific yield|water table fluctuation|wtf|pre.?monsoon|post.?monsoon|पुनर्भरण|उपसा)/i.test(lower) && !/(structure|pit|shaft|percolation|check dam|policy|intervention)/i.test(lower)) {
      scores.recharge_extraction = (scores.recharge_extraction || 0) + 0.45;
    }
    if (/(fake spike|real spike|sensor fault|quarantine|flatline|drift|qc)/i.test(lower)) {
      scores.fault_vs_depletion = (scores.fault_vs_depletion || 0) + 0.45;
    }
    if (/\b(enquiry|inquiry|complaint|grievance|report issue|ask officer)\b/i.test(lower)) {
      scores.log_enquiry = (scores.log_enquiry || 0) + 0.45;
    }

    let bestIntent = 'greeting_help';
    let bestScore = 0;
    for (const [intent, sc] of Object.entries(scores)) {
      if (sc > bestScore) {
        bestScore = sc;
        bestIntent = intent;
      }
    }

    if (bestScore < 0.14) {
      if (/status|depth|level|reading|nagpur|hingna|wardha|amravati|kalmeshwar/i.test(lower)) {
        bestIntent = 'station_status';
      } else if (/forecast|predict|7d|1m|6m|horizon/i.test(lower)) {
        bestIntent = 'forecast_outlook';
      } else if (/policy|cgwb|atal|intervention|recharge shaft|percolation/i.test(lower)) {
        bestIntent = 'policy_intervention';
      } else if (/spike|fault|drift|flatline|qc/i.test(lower)) {
        bestIntent = 'fault_vs_depletion';
      } else if (/alert|ticket|crisis/i.test(lower)) {
        bestIntent = 'active_alerts_tickets';
      }
    }

    return { intent: bestIntent, confidence: Number(Math.min(1, bestScore).toFixed(3)) };
  }

  async apiGet(endpoint) {
    try {
      const resp = await fetch(`${this.apiBase}${endpoint}`, { signal: AbortSignal.timeout(4000) });
      if (!resp.ok) return null;
      return await resp.json();
    } catch {
      return null;
    }
  }

  async apiPost(endpoint, body) {
    try {
      const resp = await fetch(`${this.apiBase}${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(4500),
      });
      if (!resp.ok) return null;
      return await resp.json();
    } catch {
      return null;
    }
  }

  async resolveStationCode(text, fallbackCode = null) {
    const upperMatch = String(text || '').toUpperCase().match(/\b(?:NGP|VRD|AS|UNSEEN)(?:-[A-Z0-9]+){1,3}\b/);
    if (upperMatch) return upperMatch[0];

    const lower = String(text || '').toLowerCase();
    for (const [alias, code] of Object.entries(STATION_ALIAS_MAP)) {
      if (lower.includes(alias)) return code;
    }

    if (fallbackCode) return fallbackCode;

    const list = await this.apiGet('/stations');
    if (list?.stations?.length) {
      const sorted = [...list.stations].sort((a, b) => (b.risk_score || 0) - (a.risk_score || 0));
      return sorted[0].station_code;
    }
    return 'NGP-HNG-01';
  }

  retrieveLocalPolicyChunks(query, topK = 2) {
    const { policyIdf, policyIndex } = this.model;
    const qVec = applyIdfAndNormalize(computeTfVector(tokenize(query)), policyIdf);
    return [...policyIndex]
      .map((ch) => ({ ...ch, score: cosineSparse(qVec, ch.vec) }))
      .sort((a, b) => b.score - a.score)
      .slice(0, topK);
  }

  formatEnquiryFooter(lang) {
    if (lang === 'mr') {
      return '\n\n💬 *पुढील चौकशी करायची आहे का?*\n*1-6* मधील पर्याय पाठवा, स्टेशनचे नाव लिहा किंवा *enquiry <तपशील>* लिहा.';
    }
    if (lang === 'hi') {
      return '\n\n💬 *क्या आपकी कोई और पूछताछ है?*\n*1-6* चुनें, किसी स्टेशन का नाम लिखें, या *enquiry <विवरण>* भेजें।';
    }
    return '\n\n💬 *Have another enquiry?*\nReply *1-6* for quick options, ask about any station/village, or type *enquiry <details>* to log a request.';
  }

  formatStationPrompt(lang, targetLabel = 'enquiry') {
    if (lang === 'mr') {
      return [
        '📍 *तुम्हाला कोणत्या DWLR केंद्राबद्दल माहिती हवी आहे?*',
        'कृपया खालीलपैकी नाव किंवा कोड पाठवा:',
        '• *NGP-HNG-01* (हिंगणा MIDC)',
        '• *NGP-KLM-01* (कळमेश्वर)',
        '• *VRD-AMR-01* (अमरावती / मोर्शी)',
        '• *VRD-WRD-01* (वर्धा / आर्वी)',
        '• *NGP-KTL-01* (काटोल)',
      ].join('\n');
    }
    if (lang === 'hi') {
      return [
        '📍 *आप किस DWLR स्टेशन के बारे में जानकारी चाहते हैं?*',
        'कृपया नीचे से कोड या शहर का नाम लिखें:',
        '• *NGP-HNG-01* (हिंगणा MIDC)',
        '• *NGP-KLM-01* (कलमेश्वर)',
        '• *VRD-AMR-01* (अमरावती / मोर्शी)',
        '• *VRD-WRD-01* (वर्धा / आर्वी)',
        '• *NGP-KTL-01* (काटोल)',
      ].join('\n');
    }
    return [
      `📍 *Which groundwater station would you like to check?* (${targetLabel})`,
      'Reply with a town name or code:',
      '• *Hingna* (`NGP-HNG-01`)',
      '• *Kalmeshwar* (`NGP-KLM-01`)',
      '• *Amravati / Morshi* (`VRD-AMR-01`)',
      '• *Wardha / Arvi* (`VRD-WRD-01`)',
      '• *Katol* (`NGP-KTL-01`)',
    ].join('\n');
  }

  formatHelpMessage(lang) {
    if (lang === 'mr') {
      return [
        '*AquaSentinel AI · नागपूर व विदर्भ भूजल सहाय्यक*',
        'मी तुम्हाला कशी मदत करू शकतो? कृपया *1-6* पाठवा किंवा थेट प्रश्न विचारा:',
        '1️⃣ *सध्याची पाणी पातळी व धोका स्थिती*',
        '2️⃣ *पुढील 7-दिवस / 1-महिना / 6-महिने अंदाज*',
        '3️⃣ *फेक स्पाइक व खरी टंचाई तपासणी (Sensor QC)*',
        '4️⃣ *पुनर्भरण व उपसा टक्केवारी (Water Balance)*',
        '5️⃣ *CGWB सरकारी उपाययोजना व शिफारशी*',
        '6️⃣ *नवीन भूजल तक्रार / चौकशी नोंदवा*',
        '',
        'इतर: *alerts* · *subscribe* · *lang en | hi | mr*',
      ].join('\n');
    }
    if (lang === 'hi') {
      return [
        '*AquaSentinel AI · नागपुर और विदर्भ भूजल सहायक*',
        'मैं आपकी किस प्रकार मदद कर सकता हूँ? कृपया *1-6* भेजें या प्रश्न पूछें:',
        '1️⃣ *वर्तमान जल स्तर और जोखिम स्थिति*',
        '2️⃣ *अगले 7-दिन / 1-माह / 6-माह का पूर्वानुमान*',
        '3️⃣ *फेक स्पाइक बनाम असली संकट जांच (Sensor QC)*',
        '4️⃣ *भूजल रीचार्ज और निकासी प्रतिशत (Water Balance)*',
        '5️⃣ *CGWB प्रमाणित बचाव और नीति उपाय*',
        '6️⃣ *नई भूजल पूछताछ या शिकायत दर्ज करें*',
        '',
        'अन्य कमांड: *alerts* · *subscribe* · *lang en | hi | mr*',
      ].join('\n');
    }
    return [
      '*AquaSentinel AI · Groundwater Enquiry & Decision Bot*',
      'How can I help today? Reply with a number (*1-6*) or ask naturally:',
      '1️⃣ *Live Water Depth & Stress Level*',
      '2️⃣ *7-Day / 1-Month / 6-Month Forecasts*',
      '3️⃣ *Fake Spike vs. Real Depletion Check*',
      '4️⃣ *Recharge & Extraction Water Balance (%)*',
      '5️⃣ *Recommended CGWB Actions & Policy*',
      '6️⃣ *Submit a Groundwater / Field Enquiry*',
      '',
      'More: *alerts* · *subscribe* · *lang en | hi | mr*',
    ].join('\n');
  }

  recommendedActionHint(riskLevel, lang) {
    const up = String(riskLevel || 'NORMAL').toUpperCase();
    if (lang === 'mr') {
      if (up === 'CRITICAL' || up === 'EMERGENCY') return 'तात्काळ उपाय: पंप उपसा 20-25% कमी करा, सूक्ष्म सिंचन वापरा व रिचार्ज शाफ्ट तपासा.';
      if (up === 'WARNING') return 'दक्षता उपाय: सिंचन वेळापत्रक नियंत्रित ठेवा व स्थानिक पाझर तलावांची तपासणी करा.';
      return 'स्थिती नियंत्रणात: नियमित 6-तासांची DWLR देखरेख सुरू ठेवा.';
    }
    if (lang === 'hi') {
      if (up === 'CRITICAL' || up === 'EMERGENCY') return 'तत्काल कदम: बोरवेल निकासी 20-25% घटाएं, ड्रिप सिंचाई अपनाएं व रीचार्ज ढांचे जांचें।';
      if (up === 'WARNING') return 'सावधानी कदम: पंपिंग अवधि सीमित रखें और नजदीकी परकोलेशन टैंक/रीचार्ज शॉफ्ट जांचें।';
      return 'सामान्य स्थिति: 6-घंटे की नियमित DWLR निगरानी जारी रखें।';
    }
    if (up === 'CRITICAL' || up === 'EMERGENCY') {
      return 'Urgent Action: Cut peak pumping by 20-25%, shift to drip/micro-irrigation, and dispatch field check on nearby MAR recharge shafts.';
    }
    if (up === 'WARNING') {
      return 'Advisory Action: Moderate heavy borewell pumping hours and inspect check-dams/percolation tanks before dry-season drawdown deepens.';
    }
    return 'Steady State: Continue routine 6-hourly DWLR monitoring and pre-monsoon recharge maintenance.';
  }

  async generateReply({
    fromJid = null,
    senderName = null,
    message = '',
    stationCodeOverride = null,
    langOverride = null,
    sessionId = null,
  }) {
    const cleanMsg = String(message || '').trim();
    const convKey = fromJid || sessionId || null;
    const sub = fromJid ? this.subscribers.get(fromJid) : null;
    const detectedLang = detectLanguageFromText(cleanMsg);
    let lang = langOverride || sub?.lang || detectedLang || 'en';

    const pending = convKey ? this.pendingSessions.get(convKey) : null;

    if (pending && /^(cancel|menu|help|exit|back|0)$/i.test(cleanMsg)) {
      this.pendingSessions.delete(convKey);
      return { intent: 'greeting_help', confidence: 1.0, lang, station_code: null, reply: this.formatHelpMessage(lang) };
    }

    if (pending && !cleanMsg.startsWith('/') && !QUICK_MENU_MAP[cleanMsg]) {
      if (pending.step === 'awaiting_station') {
        const pickedStation = await this.resolveStationCode(cleanMsg, null);
        this.pendingSessions.delete(convKey);
        return this.executeIntent({
          intent: pending.targetIntent,
          confidence: 0.95,
          cleanMsg,
          stationCode: pickedStation,
          lang,
          fromJid,
          senderName,
        });
      }

      if (pending.step === 'awaiting_enquiry_station') {
        const pickedStation = this.hasExplicitStationHint(cleanMsg)
          ? await this.resolveStationCode(cleanMsg, null)
          : cleanMsg.toUpperCase().slice(0, 32);
        this.pendingSessions.set(convKey, {
          step: 'awaiting_enquiry_details',
          stationCode: pickedStation,
        });
        const askDetails =
          lang === 'mr'
            ? `नोंदले (*${pickedStation}*). कृपया तुमची *चौकशी किंवा समस्या सविस्तर लिहा* (उदा. बोअरवेल पाणी अचानक घटले / सेन्सर बिघाड):`
            : lang === 'hi'
              ? `स्टेशन नोट किया गया (*${pickedStation}*)। कृपया अपनी *पूछताछ या समस्या विस्तार से लिखें*:`
              : `Noted (*${pickedStation}*). Please describe your *groundwater enquiry or issue* in brief so we can log it for the water officer:`;
        return { intent: 'log_enquiry', confidence: 0.98, lang, station_code: pickedStation, reply: askDetails };
      }

      if (pending.step === 'awaiting_enquiry_details') {
        const stCode = pending.stationCode || 'NGP-HNG-01';
        this.pendingSessions.delete(convKey);
        const enqId = `ENQ-${Math.floor(1000 + Math.random() * 9000)}`;
        const record = {
          id: enqId,
          station_code: stCode,
          from_phone: fromJid ? jidToPhone(fromJid) : 'web-dashboard',
          sender_name: senderName || 'WhatsApp Officer',
          message: cleanMsg,
          lang,
          status: 'LOGGED',
          created_at: new Date().toISOString(),
        };
        this.saveEnquiryRecord(record);

        const doneMsg =
          lang === 'mr'
            ? `✅ तुमची चौकशी *${enqId}* नोंदवली आहे (*${stCode}*).\nसंदेश: "${cleanMsg}"\nजिल्हा जल अधिकारी लवकरच संपर्क साधतील.${this.formatEnquiryFooter(lang)}`
            : lang === 'hi'
              ? `✅ आपकी पूछताछ *${enqId}* दर्ज हो गई है (*${stCode}*)।\nविवरण: "${cleanMsg}"\nक्षेत्रीय जल अधिकारी शीघ्र समीक्षा करेंगे।${this.formatEnquiryFooter(lang)}`
              : `✅ Logged your enquiry *${enqId}* for *${stCode}*.\nSummary: "${cleanMsg}"\nRouted to the Nagpur/Vidarbha Water Manager queue.${this.formatEnquiryFooter(lang)}`;
        return { intent: 'log_enquiry', confidence: 1.0, lang, station_code: stCode, enquiry: record, reply: doneMsg };
      }
    }

    const { intent, confidence } = this.classifyIntent(cleanMsg);
    const hasExplicitStation = Boolean(stationCodeOverride) || this.hasExplicitStationHint(cleanMsg);

    const stationScopedIntents = new Set(['station_status', 'forecast_outlook', 'fault_vs_depletion', 'recharge_extraction']);
    if (convKey && stationScopedIntents.has(intent) && !hasExplicitStation && (QUICK_MENU_MAP[cleanMsg] || cleanMsg.split(/\s+/).length <= 2)) {
      this.pendingSessions.set(convKey, { step: 'awaiting_station', targetIntent: intent });
      return {
        intent,
        confidence,
        lang,
        station_code: null,
        awaiting: 'station',
        reply: this.formatStationPrompt(lang, intent.replace('_', ' ')),
      };
    }

    if (intent === 'log_enquiry') {
      const stripped = cleanMsg.replace(/^\/?(?:enquiry|inquiry|6)\s*/i, '').trim();
      if (stripped.length >= 12) {
        const stCode = await this.resolveStationCode(stripped, stationCodeOverride);
        const enqId = `ENQ-${Math.floor(1000 + Math.random() * 9000)}`;
        const record = {
          id: enqId,
          station_code: stCode,
          from_phone: fromJid ? jidToPhone(fromJid) : 'web-dashboard',
          sender_name: senderName || 'WhatsApp Officer',
          message: stripped,
          lang,
          status: 'LOGGED',
          created_at: new Date().toISOString(),
        };
        this.saveEnquiryRecord(record);
        return {
          intent,
          confidence,
          lang,
          station_code: stCode,
          enquiry: record,
          reply: `✅ Logged your enquiry *${enqId}* for *${stCode}*.\nSummary: "${stripped}"\nRouted to the regional Water Manager.${this.formatEnquiryFooter(lang)}`,
        };
      }
      if (convKey) {
        this.pendingSessions.set(convKey, { step: 'awaiting_enquiry_station' });
      }
      const askStationForEnquiry =
        lang === 'mr'
          ? '📝 *नवीन भूजल चौकशी नोंदणी:*\nही चौकशी कोणत्या *स्टेशन कोड किंवा गावाबद्दल* आहे? (उदा. _NGP-HNG-01_ किंवा _हिंगणा_)'
          : lang === 'hi'
            ? '📝 *नई भूजल पूछताछ दर्ज करें:*\nयह पूछताछ किस *स्टेशन कोड या क्षेत्र* से संबंधित है? (जैसे _NGP-HNG-01_ या _हिंगणा_)'
            : '📝 *Log a Groundwater Enquiry:*\nWhich *station code, village, or taluka* is your enquiry about? (e.g. _NGP-HNG-01_ or _Hingna_)';
      return { intent, confidence, lang, station_code: null, awaiting: 'enquiry_station', reply: askStationForEnquiry };
    }

    const stationCode = await this.resolveStationCode(cleanMsg, stationCodeOverride);
    return this.executeIntent({ intent, confidence, cleanMsg, stationCode, lang, fromJid, senderName });
  }

  async executeIntent({ intent, confidence, cleanMsg, stationCode, lang, fromJid, senderName }) {
    if (intent === 'set_language') {
      const detectedLang = detectLanguageFromText(cleanMsg);
      const nextLang = detectedLang || (/\bmr\b/i.test(cleanMsg) ? 'mr' : /\bhi\b/i.test(cleanMsg) ? 'hi' : 'en');
      if (fromJid) {
        this.subscribers.upsert(fromJid, { name: senderName || undefined, lang: nextLang });
      }
      const ack =
        nextLang === 'mr'
          ? `WhatsApp सूचना व उत्तरे आता *मराठी (mr)* मध्ये सेट केली आहेत.${this.formatEnquiryFooter(nextLang)}`
          : nextLang === 'hi'
            ? `WhatsApp अलर्ट और जवाब अब *हिन्दी (hi)* में सेट कर दिए गए हैं।${this.formatEnquiryFooter(nextLang)}`
            : `WhatsApp alerts & replies set to *English*.${this.formatEnquiryFooter(nextLang)}`;
      return { intent, confidence, lang: nextLang, station_code: stationCode, reply: ack };
    }

    if (intent === 'subscribe_alerts') {
      if (fromJid) {
        this.subscribers.upsert(fromJid, { name: senderName || undefined, lang, subscribed: true });
      }
      const msg =
        lang === 'mr'
          ? `✅ तुम्ही *AquaSentinel AI थेट अलर्ट* साठी नोंदणीकृत आहात.${this.formatEnquiryFooter(lang)}`
          : lang === 'hi'
            ? `✅ आप *AquaSentinel AI लाइव अलर्ट* के लिए सब्सक्राइब हो गए हैं।${this.formatEnquiryFooter(lang)}`
            : `✅ Subscribed! You will receive real-time crisis & sensor-fault alerts here.${this.formatEnquiryFooter(lang)}`;
      return { intent, confidence, lang, station_code: stationCode, reply: msg };
    }

    if (intent === 'unsubscribe_alerts') {
      if (fromJid) {
        this.subscribers.upsert(fromJid, { subscribed: false });
      }
      return {
        intent,
        confidence,
        lang,
        station_code: stationCode,
        reply: 'Real-time push alerts paused. Reply *subscribe* anytime to resume, or send *1-6* for any enquiry.',
      };
    }

    if (intent === 'greeting_help') {
      return { intent, confidence, lang, station_code: stationCode, reply: this.formatHelpMessage(lang) };
    }

    let profile = await this.apiGet(`/stations/${encodeURIComponent(stationCode)}/profile?limit=30`);
    if (!profile) {
      const list = await this.apiGet('/stations');
      const fallbackCode = list?.stations?.[0]?.station_code;
      if (fallbackCode && fallbackCode !== stationCode) {
        profile = await this.apiGet(`/stations/${encodeURIComponent(fallbackCode)}/profile?limit=30`);
      }
    }

    const hydro = profile?.hydrology || {};
    const ext = hydro.extraction || {};
    const rec = hydro.recharge || {};
    const tr = hydro.trends || {};

    if (intent === 'station_status') {
      if (!profile) {
        return {
          intent,
          confidence,
          lang,
          station_code: stationCode,
          reply: `Live server unreachable for ${stationCode}. Ensure FastAPI backend is running on port 8000.${this.formatEnquiryFooter(lang)}`,
        };
      }
      const st = profile.station;
      const risk = profile.risk_assessment;
      const health = profile.sensor_health;
      const lastSeries = profile.series?.[profile.series.length - 1];
      const depthVal = Number(lastSeries?.validated_value_m_bgl ?? profile.forecasts?.['7d']?.latest_valid_observation_m);
      const depthStr = Number.isFinite(depthVal) ? `${depthVal.toFixed(2)} m below ground` : 'N/A';

      const extPct = ext.stage_of_extraction_pct;
      const extCat = ext.extraction_category || 'UNKNOWN';
      const extLine = extPct != null ? `*${extPct}% extracted* (${extCat} · ${ext.data_status || 'CGWB'})` : `*${extCat}*`;

      const slope = tr.monthly_slope_m_per_day;
      const trendWord =
        slope == null ? 'Steady' : slope > 0.01 ? `Declining (+${slope.toFixed(3)} m/day deeper)` : slope < -0.01 ? `Recovering (${Math.abs(slope).toFixed(3)} m/day rise)` : 'Stable (~0 m/day)';

      const watchM = st.thresholds?.watch ?? '—';
      const actionLine = this.recommendedActionHint(risk.depletion_risk_level, lang);
      const liveBanner =
        this.latestFirebaseSignal && this.latestFirebaseSignal.station_code === st.station_code
          ? `\n📡 *Live Stream:* ${this.latestFirebaseSignal.mode.toUpperCase()} (${this.latestFirebaseSignal.water_level_depth_m} m_bgl @ ${this.latestFirebaseSignal.discharge_lps} L/s)`
          : '';

      if (lang === 'mr') {
        const mrReply =
          [
            `${riskBadge(risk.depletion_risk_level)} · *${st.name}* (\`${st.station_code}\`)`,
            `📍 तालुका: ${st.taluka}, जिल्हा: ${st.district} (${st.aquifer_type})`,
            `💧 *सध्याची पाणी पातळी:* जमिनीखाली *${depthStr}* (दक्षता मर्यादा: ${watchM} m)`,
            `📊 *पाणी उपसा स्थिती:* ${extLine}`,
            `📈 *कल:* ${trendWord} · 90-दिवस पुनर्भरण: *${rec.estimated_wtf_recharge_mm_90d ?? '—'} mm*`,
            `🛡️ *सेन्सर तपासणी:* ${health.status} (${health.overall_score ?? '—'}/100) — सदोष नोंदी आपोआप वगळल्या जातात.`,
            `👉 *${actionLine}*${liveBanner}`,
          ].join('\n') + this.formatEnquiryFooter(lang);
        return { intent, confidence, lang, station_code: st.station_code, reply: mrReply };
      }

      if (lang === 'hi') {
        const hiReply =
          [
            `${riskBadge(risk.depletion_risk_level)} · *${st.name}* (\`${st.station_code}\`)`,
            `📍 तहसील: ${st.taluka}, जिला: ${st.district} (${st.aquifer_type})`,
            `💧 *वर्तमान जल स्तर:* जमीन से *${depthStr}* नीचे (चेतावनी सीमा: ${watchM} m)`,
            `📊 *भूजल दोहन:* ${extLine}`,
            `📈 *रुझान:* ${trendWord} · 90-दिन रीचार्ज: *${rec.estimated_wtf_recharge_mm_90d ?? '—'} mm*`,
            `🛡️ *सेंसर स्वास्थ्य:* ${health.status} (${health.overall_score ?? '—'}/100) — फर्जी स्पाइक स्वचालित रूप से अलग।`,
            `👉 *${actionLine}*${liveBanner}`,
          ].join('\n') + this.formatEnquiryFooter(lang);
        return { intent, confidence, lang, station_code: st.station_code, reply: hiReply };
      }

      const enReply =
        [
          `${riskBadge(risk.depletion_risk_level)} · *${st.name}* (\`${st.station_code}\`)`,
          `📍 ${st.taluka}, ${st.district} · Aquifer: ${st.aquifer_type} (Well depth: ${st.well_depth_m} m)`,
          `💧 *Water Level Now:* *${depthStr}* (Watch threshold: ${watchM} m)`,
          `📊 *Aquifer Extraction:* ${extLine}`,
          `📈 *30-Day Trend:* ${trendWord} · 90d Recharge: *${rec.estimated_wtf_recharge_mm_90d ?? '—'} mm*`,
          `🛡️ *Sensor Trust:* ${health.status} (*${health.overall_score ?? '—'}/100*) — false sensor spikes are filtered out automatically.`,
          `👉 *${actionLine}*${liveBanner}`,
        ].join('\n') + this.formatEnquiryFooter(lang);
      return { intent, confidence, lang, station_code: st.station_code, reply: enReply };
    }

    if (intent === 'forecast_outlook') {
      const f7 = profile?.forecasts?.['7d'];
      const f1m = profile?.forecasts?.['1m'];
      const f6m = profile?.forecasts?.['6m'];
      const stCode = profile?.station?.station_code || stationCode;
      const stName = profile?.station?.name || stCode;
      if (!f7 && !f1m && !f6m) {
        return {
          intent,
          confidence,
          lang,
          station_code: stCode,
          reply: `No precomputed forecasts found for ${stCode} yet.${this.formatEnquiryFooter(lang)}`,
        };
      }
      const cur = Number(f7?.latest_valid_observation_m);
      const watchM = profile?.station?.thresholds?.watch;
      const fmtDelta = (f) => {
        if (!f || !Number.isFinite(cur)) return 'N/A';
        const d = Number(f.predicted_end_depth_m) - cur;
        const dir = d > 0.05 ? `(${d.toFixed(2)} m deeper)` : d < -0.05 ? `(${Math.abs(d).toFixed(2)} m rise)` : '(steady)';
        return `*${Number(f.predicted_end_depth_m).toFixed(2)} m* below ground ${dir}`;
      };

      const end6m = Number(f6m?.predicted_end_depth_m);
      const thresholdHint =
        watchM && Number.isFinite(end6m)
          ? end6m >= watchM
            ? `⚠️ Expected to cross the *${watchM} m Watch level* within 6 months — early recharge & demand moderation advised.`
            : `✅ Expected to remain safer than the *${watchM} m Watch limit* over the next 6 months under normal rainfall.`
          : '';

      const reply =
        [
          `🔮 *Groundwater Outlook — ${stName}* (\`${stCode}\`)`,
          `💧 Starting Baseline Today: *${Number.isFinite(cur) ? cur.toFixed(2) : '—'} m* below ground`,
          `• *Next 7 Days:* ${fmtDelta(f7)}`,
          `• *Next 1 Month:* ${fmtDelta(f1m)}`,
          `• *Next 6 Months:* ${fmtDelta(f6m)} (Confidence: ${f6m?.confidence_label || 'High'})`,
          thresholdHint,
        ]
          .filter(Boolean)
          .join('\n') + this.formatEnquiryFooter(lang);
      return { intent, confidence, lang, station_code: stCode, reply };
    }

    if (intent === 'fault_vs_depletion') {
      const stCode = profile?.station?.station_code || stationCode;
      const evs = (profile?.qc_events || []).slice(0, 2);
      const lines = [
        `🛡️ *Fault vs. Real Depletion Check — ${stCode}*`,
        `How AquaSentinel protects you from false alarms:`,
        `• *Fake Spike (Sensor Fault):* Sudden single jump or stuck flatline with *zero pumping change* → automatically quarantined.`,
        `• *Real Spike (True Depletion):* Sustained water drop matching *active pumping/nearby wells* → triggers crisis alert.`,
      ];
      if (this.latestFirebaseSignal) {
        lines.push(
          `📡 *Live Stream Status (${this.latestFirebaseSignal.station_code}):* ${this.latestFirebaseSignal.mode.toUpperCase()} (*${this.latestFirebaseSignal.water_level_depth_m} m*, Flow *${this.latestFirebaseSignal.discharge_lps} L/s*)`
        );
      }
      if (evs.length) {
        lines.push('', '*Recent QC Checks on this Station:*');
        for (const e of evs) {
          lines.push(`• [${e.event_category}] ${e.fault_type}: ${e.explanation}`);
        }
      }
      return { intent, confidence, lang, station_code: stCode, reply: lines.join('\n') + this.formatEnquiryFooter(lang) };
    }

    if (intent === 'recharge_extraction') {
      const st = profile?.station || {};
      const stCode = st.station_code || stationCode;
      const extPct = ext.stage_of_extraction_pct;
      const extCat = ext.extraction_category || 'UNKNOWN';
      const rain90 = rec.rainfall_total_mm_90d;
      const wtfMm = rec.estimated_wtf_recharge_mm_90d;
      const fluct = tr.water_table_fluctuation_m;

      const interp =
        extPct == null
          ? 'Official block extraction data is unavailable for this site.'
          : extPct > 100
            ? '⚠️ *Over-Exploited:* More water is pumped out each year than rainfall refills — urgent conservation needed.'
            : extPct > 90
              ? '🔴 *Critical:* Extraction is nearing 100% of annual recharge.'
              : extPct > 70
                ? '🟠 *Semi-Critical:* Safe buffer is narrowing — manage dry-season pumping.'
                : '🟢 *Safe:* Extraction remains well within annual groundwater replenishment.';

      const reply =
        [
          `⚖️ *Water Balance & Recharge — ${st.name || stCode}* (\`${stCode}\`)`,
          `📊 *Stage of Extraction:* *${extPct ?? 'UNKNOWN'}%* (*${extCat}* · ${ext.data_status || 'CGWB'})`,
          interp,
          `🌧️ *90-Day Rainfall -> Aquifer Refill:* ${rain90 ?? '—'} mm rain produced *${wtfMm ?? '—'} mm* groundwater recharge (Water-Table Fluctuation: ${fluct ?? '—'} m)`,
        ].join('\n') + this.formatEnquiryFooter(lang);
      return { intent, confidence, lang, station_code: stCode, reply };
    }

    if (intent === 'policy_intervention') {
      const riskLevel = profile?.risk_assessment?.depletion_risk_level || 'CRITICAL';
      const aquifer = profile?.station?.aquifer_type || 'Deccan Basalt';
      const ragRes = await this.apiPost('/analytics/policy/retrieve', {
        query: cleanMsg,
        risk_level: riskLevel,
        aquifer_type: aquifer,
        top_k: 2,
      });

      const hits = ragRes?.citations?.length
        ? ragRes.citations
        : this.retrieveLocalPolicyChunks(`${cleanMsg} ${aquifer}`, 2);

      const actionLead =
        aquifer.toLowerCase().includes('basalt')
          ? [
              '1. *Recharge Shafts & Check Dams:* Channel monsoon runoff into weathered basalt lineaments.',
              '2. *Micro-Irrigation & Pump Rostering:* Adopt drip irrigation and cut peak dry-season draft by 15–25%.',
            ]
          : [
              '1. *Alluvial Recharge Trenches:* Restore riverfront spreading basins and village ponds.',
              '2. *Atal Jal Water Budgeting:* Regulate high-discharge irrigation pumps via Gram Panchayat roster.',
            ];

      const lines = [
        `📋 *Recommended Field & Policy Actions (${aquifer} · ${riskLevel})*`,
        ...actionLead,
        '',
        '*Official CGWB Supporting Evidence:*',
      ];
      for (const hit of hits) {
        const ref = `${hit.document_title} (${hit.section || 'Policy Guidance'}, p.${hit.page_number ?? '—'})`;
        const cleanExcerpt = cleanPolicySnippet(hit.excerpt || hit.supporting_excerpt || '');
        lines.push(`• *${ref}*\n  "${cleanExcerpt}"`);
      }
      return { intent, confidence, lang, station_code: stationCode, reply: lines.join('\n') + this.formatEnquiryFooter(lang) };
    }

    if (intent === 'active_alerts_tickets') {
      const alerts = await this.apiGet('/governance/alerts');
      const openAlerts = (Array.isArray(alerts) ? alerts : []).filter((a) => !['CLOSED', 'RESOLVED'].includes(a.status)).slice(0, 4);
      if (!openAlerts.length) {
        return {
          intent,
          confidence,
          lang,
          station_code: stationCode,
          reply: `✅ Good news — zero unresolved crisis alerts right now across Nagpur & Vidarbha stations.${this.formatEnquiryFooter(lang)}`,
        };
      }
      const lines = [`🚨 *Active Groundwater & Sensor Alerts (${openAlerts.length} Open)*`];
      for (const a of openAlerts) {
        lines.push(`• ${riskBadge(a.risk_level)} *${a.title}*\n  ${a.summary_en}`);
      }
      return { intent, confidence, lang, station_code: stationCode, reply: lines.join('\n') + this.formatEnquiryFooter(lang) };
    }

    return { intent, confidence, lang, station_code: stationCode, reply: this.formatHelpMessage(lang) };
  }

  async formatLiveSignalBroadcast(signal, lang = 'en') {
    const mode = signal?.mode || 'normal';
    const stCode = signal?.station_code || 'NGP-NAG-01';
    const depth = signal?.water_level_depth_m ?? '—';
    const discharge = signal?.discharge_lps ?? '—';
    const ts = signal?.triggered_at || new Date().toISOString();

    if (mode === 'fake_spike') {
      if (lang === 'mr') {
        return `🛡️ *[AquaSentinel सेन्सर तपासणी]* स्थानक *${stCode}*: *${depth} m_bgl* हा अचानक *FAKE SPIKE (सेन्सर बिघाड)* आढळला व वगळला. भूजल संकट नाही.${this.formatEnquiryFooter(lang)}`;
      }
      if (lang === 'hi') {
        return `🛡️ *[AquaSentinel सेंसर जांच]* स्टेशन *${stCode}*: *${depth} m_bgl* एक अलग *FAKE SPIKE (सेंसर त्रुटि)* थी जिसे फिल्टर कर दिया गया। कोई जल संकट नहीं है।${this.formatEnquiryFooter(lang)}`;
      }
      return `🛡️ *[AquaSentinel Sensor Check]* Station *${stCode}*: Sudden spike (*${depth} m_bgl*) detected as *FAKE SPIKE (Sensor Fault)* and blocked automatically — *no false crisis triggered*.${this.formatEnquiryFooter(lang)}`;
    }

    if (mode === 'real_spike') {
      const profile = await this.apiGet(`/stations/${encodeURIComponent(stCode)}/profile?limit=10`);
      const f7 = profile?.forecasts?.['7d']?.predicted_end_depth_m;
      const f1m = profile?.forecasts?.['1m']?.predicted_end_depth_m;
      const f6m = profile?.forecasts?.['6m']?.predicted_end_depth_m;
      const aquifer = profile?.station?.aquifer_type || 'Deccan Basalt';
      const hits = this.retrieveLocalPolicyChunks(`${aquifer} critical depletion recharge extraction`, 1);
      const cit = hits[0]
        ? `${hits[0].document_title} (${hits[0].section}, p.${hits[0].page_number})`
        : 'CGWB Manual on Artificial Recharge of Ground Water';
      const fcLine =
        f7 !== undefined ? `Outlook: 7d *${Number(f7).toFixed(2)} m* · 1m *${Number(f1m).toFixed(2)} m* · 6m *${Number(f6m).toFixed(2)} m* below ground` : 'Forecast horizons updated in Dashboard';

      if (lang === 'mr') {
        return (
          [
            `🚨 *[AquaSentinel आणीबाणी | REAL SPIKE — तात्काळ कार्यवाही करा]*`,
            `केंद्र: *${stCode}* (${aquifer})`,
            `💧 पाणी पातळी: *${depth} m* जमिनीखाली · उपसा प्रवाह: *${discharge} L/s*`,
            fcLine,
            `👉 *काय करावे:* पंप उपसा तात्काळ नियंत्रित करा आणि फील्ड अधिकाऱ्याला तपासणीसाठी पाठवा.`,
            `संदर्भ: ${cit} | ${ts}`,
          ].join('\n') + this.formatEnquiryFooter(lang)
        );
      }
      if (lang === 'hi') {
        return (
          [
            `🚨 *[AquaSentinel आपातकाल | REAL SPIKE — तुरंत कार्रवाई करें]*`,
            `स्टेशन: *${stCode}* (${aquifer})`,
            `💧 जल स्तर: *${depth} m* नीचे · पंपिंग प्रवाह: *${discharge} L/s*`,
            fcLine,
            `👉 *तत्काल कदम:* भूजल निकासी कम करें और फील्ड अधिकारी को मौके पर भेजें।`,
            `संदर्भ: ${cit} | ${ts}`,
          ].join('\n') + this.formatEnquiryFooter(lang)
        );
      }
      return (
        [
          `🚨 *[AquaSentinel EMERGENCY | REAL SPIKE DETECTED — TAKE ACTION]*`,
          `Station: *${stCode}* (${aquifer})`,
          `💧 Verified Depth: *${depth} m* below ground · Active Pumping: *${discharge} L/s*`,
          fcLine,
          `👉 *Immediate Step:* Reduce borewell pumping now, shift to micro-irrigation, and dispatch field verification.`,
          `Ref: ${cit} | ${ts}`,
        ].join('\n') + this.formatEnquiryFooter(lang)
      );
    }

    if (lang === 'mr') {
      return `✅ *[AquaSentinel स्थिती सामान्य]* केंद्र *${stCode}*: पाणी पातळी सामान्य (*${depth} m* जमिनीखाली, *${discharge} L/s*). अलर्ट बंद.${this.formatEnquiryFooter(lang)}`;
    }
    if (lang === 'hi') {
      return `✅ *[AquaSentinel स्थिति सामान्य]* स्टेशन *${stCode}*: जल स्तर सामान्य (*${depth} m* नीचे, *${discharge} L/s*). अलर्ट समाप्त।${this.formatEnquiryFooter(lang)}`;
    }
    return `✅ *[AquaSentinel Normal Baseline]* Station *${stCode}*: Water level healthy at *${depth} m* below ground (*${discharge} L/s*). Alert cleared.${this.formatEnquiryFooter(lang)}`;
  }
}
