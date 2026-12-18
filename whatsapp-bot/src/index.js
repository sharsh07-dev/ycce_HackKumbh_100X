/**
 * AquaSentinel AI Real-Time WhatsApp Bot & Control Server (Baileys MD v7 + Firebase SSE + Trained NLU).
 * Starts BOTH:
 *  1) Live Baileys WhatsApp Web Multi-Device socket with auto-reconnect, QR/Pairing Code, & incoming Q&A handler.
 *  2) Real-time Firebase RTDB SSE watcher broadcasting crisis breaches & quarantined sensor faults automatically.
 *  3) HTTP JSON bridge on http://127.0.0.1:3001 for the Web Dashboard (QR view, subscribers, live simulator test, webhook).
 */

import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import makeWASocket, {
  Browsers,
  DisconnectReason,
  fetchLatestBaileysVersion,
  makeCacheableSignalKeyStore,
  useMultiFileAuthState,
} from '@whiskeysockets/baileys';
import pino from 'pino';
import QRCode from 'qrcode';
import qrcodeTerminal from 'qrcode-terminal';
import { AquaSentinelBotBrain } from './bot_brain.js';
import { startFirebaseLiveWatcher } from './firebase_stream.js';
import { jidToPhone, normalizePhoneToJid, SubscribersStore } from './subscribers_store.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const BOT_ROOT = path.resolve(__dirname, '..');
const AUTH_DIR = path.join(BOT_ROOT, 'auth_info');
const PORT = Number(process.env.WA_BOT_PORT || 3001);
const API_BASE = process.env.AQUASENTINEL_API_URL || 'http://127.0.0.1:8000/api/v1';

const logger = pino({ level: process.env.WA_LOG_LEVEL || 'silent' });
const subscribers = new SubscribersStore();
const brain = new AquaSentinelBotBrain({ subscribers, apiBase: API_BASE });

const sentMessageIds = new Set();
const activityLog = [];
function logActivity(entry) {
  activityLog.unshift({ timestamp: new Date().toISOString(), ...entry });
  if (activityLog.length > 35) activityLog.length = 35;
}

const state = {
  connection: 'initializing', // initializing | qr_ready | connected | reconnecting | logged_out | error
  qrRaw: null,
  qrDataUrl: null,
  pairingCode: null,
  connectedPhone: null,
  connectedName: null,
  firebaseStatus: 'connecting',
  lastError: null,
  lastFirebaseSignal: null,
};

let activeSock = null;
let reconnectTimer = null;
let isShuttingDown = false;

async function sendWhatsAppText(jid, text) {
  if (!activeSock || state.connection !== 'connected') {
    return { sent: false, queued: false, reason: `WhatsApp socket state is '${state.connection}' (scan QR or pair first)` };
  }
  const targetJid = normalizePhoneToJid(jid);
  if (!targetJid) return { sent: false, reason: 'Invalid target JID/phone' };

  const sent = await activeSock.sendMessage(targetJid, { text });
  if (sent?.key?.id) {
    sentMessageIds.add(sent.key.id);
    if (sentMessageIds.size > 500) {
      const oldest = sentMessageIds.values().next().value;
      if (oldest) sentMessageIds.delete(oldest);
    }
  }
  logActivity({ type: 'outbound', to: jidToPhone(targetJid), preview: text.slice(0, 120) });
  return { sent: true, id: sent?.key?.id || null, to: targetJid };
}

async function broadcastLiveSignal(signal) {
  state.lastFirebaseSignal = signal;
  brain.setLatestFirebaseSignal(signal);

  const targets = subscribers.listActive();
  logActivity({
    type: 'firebase_signal',
    mode: signal.mode,
    station_code: signal.station_code,
    subscribers_targeted: targets.length,
  });

  if (state.connection !== 'connected' || targets.length === 0) return;

  for (const sub of targets) {
    try {
      const msgText = await brain.formatLiveSignalBroadcast(signal, sub.lang || 'en');
      await sendWhatsAppText(sub.jid, msgText);
    } catch (err) {
      logActivity({ type: 'broadcast_error', to: sub.phone, error: String(err) });
    }
  }
}

function extractIncomingText(msg) {
  const m = msg?.message;
  if (!m) return '';
  return (
    m.conversation ||
    m.extendedTextMessage?.text ||
    m.imageMessage?.caption ||
    m.videoMessage?.caption ||
    m.buttonsResponseMessage?.selectedDisplayText ||
    m.listResponseMessage?.title ||
    ''
  ).trim();
}

async function connectBaileys() {
  if (isShuttingDown) return;
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }

  fs.mkdirSync(AUTH_DIR, { recursive: true });
  state.connection = 'connecting';
  state.lastError = null;

  try {
    const { state: authState, saveCreds } = await useMultiFileAuthState(AUTH_DIR);
    let waVersion;
    try {
      const latest = await fetchLatestBaileysVersion();
      waVersion = latest.version;
    } catch {
      waVersion = undefined;
    }

    const sock = makeWASocket({
      version: waVersion,
      auth: {
        creds: authState.creds,
        keys: makeCacheableSignalKeyStore(authState.keys, logger),
      },
      logger,
      browser: Browsers.ubuntu('AquaSentinel'),
      printQRInTerminal: false,
      markOnlineOnConnect: true,
      syncFullHistory: false,
    });

    activeSock = sock;
    sock.ev.on('creds.update', saveCreds);

    sock.ev.on('connection.update', async (update) => {
      const { connection, lastDisconnect, qr } = update;

      if (qr) {
        state.qrRaw = qr;
        state.connection = 'qr_ready';
        state.pairingCode = null;
        try {
          state.qrDataUrl = await QRCode.toDataURL(qr, { width: 320, margin: 1 });
        } catch {
          state.qrDataUrl = null;
        }
        console.log('\n[AquaSentinel WhatsApp Bot] Scan this QR code in WhatsApp -> Linked Devices:');
        qrcodeTerminal.generate(qr, { small: true });
        logActivity({ type: 'qr_ready', detail: 'Scan WhatsApp QR code on terminal or Web Dashboard' });
      }

      if (connection === 'open') {
        state.connection = 'connected';
        state.qrRaw = null;
        state.qrDataUrl = null;
        state.pairingCode = null;
        state.lastError = null;
        state.connectedPhone = jidToPhone(sock.user?.id || '');
        state.connectedName = sock.user?.name || 'AquaSentinel Linked WhatsApp';
        console.log(`[AquaSentinel WhatsApp Bot] CONNECTED as +${state.connectedPhone} (${state.connectedName})`);
        logActivity({ type: 'connected', phone: state.connectedPhone, name: state.connectedName });

        // Auto-register linked device owner if no subscribers configured yet, and ask for enquiry immediately!
        if (sock.user?.id && subscribers.listAll().length === 0) {
          subscribers.upsert(`${state.connectedPhone}@s.whatsapp.net`, {
            name: `${state.connectedName} (Self)`,
            lang: 'en',
            subscribed: true,
          });
        }
        if (sock.user?.id && !state.welcomeSentForPhone) {
          state.welcomeSentForPhone = state.connectedPhone;
          const selfJid = `${state.connectedPhone}@s.whatsapp.net`;
          setTimeout(() => {
            void sendWhatsAppText(selfJid, brain.formatHelpMessage('en'));
          }, 1500);
        }
      }

      if (connection === 'close') {
        const statusCode = lastDisconnect?.error?.output?.statusCode;
        const loggedOut = statusCode === DisconnectReason.loggedOut;
        const errMsg = lastDisconnect?.error?.message || `Disconnect code ${statusCode ?? 'unknown'}`;
        state.lastError = errMsg;

        if (loggedOut) {
          state.connection = 'logged_out';
          state.connectedPhone = null;
          state.connectedName = null;
          state.qrDataUrl = null;
          console.warn('[AquaSentinel WhatsApp Bot] Logged out from WhatsApp. Clearing auth_info & generating new QR...');
          fs.rmSync(AUTH_DIR, { recursive: true, force: true });
          reconnectTimer = setTimeout(() => void connectBaileys(), 1500);
        } else if (!isShuttingDown) {
          state.connection = 'reconnecting';
          console.warn(`[AquaSentinel WhatsApp Bot] Connection closed (${errMsg}); reconnecting in 3s...`);
          reconnectTimer = setTimeout(() => void connectBaileys(), 3000);
        }
      }
    });

    sock.ev.on('messages.upsert', async ({ messages, type }) => {
      if (type !== 'notify') return;

      for (const msg of messages) {
        try {
          if (!msg?.message) continue;
          const msgId = msg.key?.id;
          if (msgId && sentMessageIds.has(msgId)) continue;

          const remoteJid = msg.key?.remoteJid;
          if (!remoteJid || remoteJid === 'status@broadcast') continue;

          // Ignore outgoing chats to third-party contacts; ONLY permit self-chat ("Message Yourself")
          const myPhone = jidToPhone(sock.user?.id || '');
          const senderPhone = jidToPhone(remoteJid);
          if (msg.key?.fromMe && senderPhone !== myPhone) continue;

          const text = extractIncomingText(msg);
          if (!text) continue;

          const replyJid = remoteJid.endsWith('@g.us') ? remoteJid : remoteJid;
          const result = await brain.generateReply({
            fromJid: remoteJid.endsWith('@g.us') ? null : replyJid,
            senderName: msg.pushName || `User ${senderPhone.slice(-4)}`,
            message: text,
          });

          logActivity({
            type: 'inbound_qa',
            from: senderPhone,
            intent: result.intent,
            confidence: result.confidence,
            question: text.slice(0, 100),
          });

          await sock.sendPresenceUpdate('composing', replyJid);
          await sendWhatsAppText(replyJid, result.reply);
          await sock.sendPresenceUpdate('paused', replyJid);
        } catch (err) {
          logActivity({ type: 'inbound_error', error: String(err) });
        }
      }
    });
  } catch (err) {
    state.connection = 'error';
    state.lastError = err instanceof Error ? err.message : String(err);
    reconnectTimer = setTimeout(() => void connectBaileys(), 5000);
  }
}

function readJsonBody(req) {
  return new Promise((resolve, reject) => {
    let raw = '';
    req.on('data', (chunk) => {
      raw += chunk;
      if (raw.length > 1024 * 1024) {
        reject(new Error('Body too large'));
      }
    });
    req.on('end', () => {
      if (!raw.trim()) return resolve({});
      try {
        resolve(JSON.parse(raw));
      } catch {
        reject(new Error('Invalid JSON body'));
      }
    });
    req.on('error', reject);
  });
}

function sendJson(res, status, data) {
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type, Authorization',
  });
  res.end(JSON.stringify(data));
}

const httpServer = http.createServer(async (req, res) => {
  if (req.method === 'OPTIONS') {
    res.writeHead(204, {
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type, Authorization',
    });
    return res.end();
  }

  const reqUrl = new URL(req.url || '/', `http://127.0.0.1:${PORT}`);
  const route = reqUrl.pathname;

  try {
    if (req.method === 'GET' && route === '/qr.png') {
      if (!state.qrDataUrl || !state.qrDataUrl.startsWith('data:image/png;base64,')) {
        return sendJson(res, 404, { detail: 'No active QR code (already connected or initializing)', connection: state.connection });
      }
      const pngBuf = Buffer.from(state.qrDataUrl.split(',', 2)[1], 'base64');
      res.writeHead(200, { 'Content-Type': 'image/png', 'Cache-Control': 'no-store' });
      return res.end(pngBuf);
    }

    if (req.method === 'GET' && route === '/qr') {
      const html = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>AquaSentinel WhatsApp Link</title>
<style>body{font-family:system-ui,sans-serif;background:#f8fafc;color:#0f2942;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0}
.card{background:#fff;border:1px solid #cbd5e1;border-radius:16px;padding:28px;max-width:380px;width:92%;text-align:center;box-shadow:0 16px 40px -12px rgba(15,41,66,.15)}
.badge{display:inline-block;padding:4px 10px;border-radius:999px;font-size:12px;font-weight:700;background:#f0fdfa;color:#0d9488;border:1px solid #99f6e4;margin-bottom:10px}
img{width:260px;height:260px;border:1px solid #e2e8f0;border-radius:10px;margin:12px auto;display:block}
input{width:100%;box-sizing:border-box;padding:9px 11px;border:1px solid #cbd5e1;border-radius:8px;font-size:13px;margin-top:8px}
button{width:100%;padding:9px;border:0;border-radius:8px;background:#0f2942;color:#fff;font-weight:600;font-size:13px;margin-top:8px;cursor:pointer}
</style></head><body><div class="card">
<div class="badge" id="status">CONNECTING...</div>
<h2 style="margin:4px 0 6px;font-size:18px">Link AquaSentinel WhatsApp Bot</h2>
<p style="margin:0;font-size:12px;color:#475569">Open WhatsApp &rarr; Settings / &#8942; &rarr; <b>Linked Devices</b> &rarr; <b>Link a Device</b></p>
<div id="qrBox" style="min-height:284px;display:flex;align-items:center;justify-content:center;color:#64748b;font-size:13px">Loading QR...</div>
<input id="ph" placeholder="Or phone with country code (9198XXXXXXXX)" />
<button onclick="reqPair()">Get 8-Digit Pairing Code</button>
<div id="pairOut" style="margin-top:8px;font-family:monospace;font-weight:700;color:#b45309"></div>
</div>
<script>
async function refresh(){
  try{
    const r = await fetch('/status'); const s = await r.json();
    document.getElementById('status').textContent = s.connection === 'connected' ? 'CONNECTED +' + s.connected_phone : s.connection.toUpperCase();
    const box = document.getElementById('qrBox');
    if (s.connection === 'connected') {
      box.innerHTML = '<div style="padding:20px;color:#0f766e;font-weight:700">WhatsApp Linked as +' + s.connected_phone + '<br/>Real-time crisis alerts &amp; Q&amp;A active!</div>';
    } else if (s.qr_data_url) {
      box.innerHTML = '<img src="' + s.qr_data_url + '" alt="WhatsApp QR" />';
    }
  }catch(e){}
}
async function reqPair(){
  const phoneNumber = document.getElementById('ph').value;
  const r = await fetch('/pair',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({phoneNumber})});
  const d = await r.json();
  document.getElementById('pairOut').textContent = d.pairing_code ? ('CODE: ' + d.pairing_code) : (d.detail || 'Error');
}
refresh(); setInterval(refresh, 1800);
</script></body></html>`;
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      return res.end(html);
    }

    if (req.method === 'GET' && (route === '/health' || route === '/status')) {
      return sendJson(res, 200, {
        service: 'AquaSentinel Baileys WhatsApp Bot',
        connection: state.connection,
        connected_phone: state.connectedPhone,
        connected_name: state.connectedName,
        qr_data_url: state.qrDataUrl,
        pairing_code: state.pairingCode,
        firebase_stream_status: state.firebaseStatus,
        last_firebase_signal: state.lastFirebaseSignal,
        last_error: state.lastError,
        trained_model: brain.getModelSummary(),
        subscribers: subscribers.listAll(),
        enquiries: brain.listEnquiries().slice(0, 15),
        activity_log: activityLog.slice(0, 20),
      });
    }

    if (req.method === 'GET' && route === '/enquiries') {
      return sendJson(res, 200, { enquiries: brain.listEnquiries() });
    }

    if (req.method === 'POST' && route === '/pair') {
      const body = await readJsonBody(req);
      const phoneDigits = String(body.phoneNumber || '').replace(/[^\d]/g, '');
      if (phoneDigits.length < 10) {
        return sendJson(res, 400, { detail: 'Provide full phone number with country code (e.g. 9198XXXXXXXX)' });
      }
      if (!activeSock) {
        return sendJson(res, 503, { detail: 'Baileys socket is still initializing' });
      }
      const code = await activeSock.requestPairingCode(phoneDigits);
      state.pairingCode = code;
      logActivity({ type: 'pairing_code_requested', phone: phoneDigits });
      return sendJson(res, 200, { pairing_code: code, phone: phoneDigits });
    }

    if (req.method === 'GET' && route === '/subscribers') {
      return sendJson(res, 200, { subscribers: subscribers.listAll() });
    }

    if (req.method === 'POST' && route === '/subscribers') {
      const body = await readJsonBody(req);
      const saved = subscribers.upsert(body.phone || body.jid, {
        name: body.name,
        lang: body.lang || 'en',
        subscribed: body.subscribed !== false,
      });
      if (!saved) return sendJson(res, 400, { detail: 'Valid phone number required' });
      logActivity({ type: 'subscriber_saved', phone: saved.phone, lang: saved.lang });
      return sendJson(res, 200, { subscriber: saved });
    }

    if (req.method === 'DELETE' && route === '/subscribers') {
      const target = reqUrl.searchParams.get('phone') || reqUrl.searchParams.get('jid');
      const ok = subscribers.remove(target);
      return sendJson(res, 200, { removed: ok });
    }

    if (req.method === 'POST' && route === '/ask') {
      const body = await readJsonBody(req);
      if (!body.message || !String(body.message).trim()) {
        return sendJson(res, 400, { detail: 'message field is required' });
      }
      const out = await brain.generateReply({
        message: body.message,
        stationCodeOverride: body.station_code || null,
        langOverride: body.lang || null,
        sessionId: body.session_id || 'web-dashboard-tester',
      });
      return sendJson(res, 200, out);
    }

    if (req.method === 'POST' && route === '/send') {
      const body = await readJsonBody(req);
      const result = await sendWhatsAppText(body.to, String(body.message || ''));
      return sendJson(res, result.sent ? 200 : 202, result);
    }

    if (req.method === 'POST' && route === '/webhook/alert') {
      const body = await readJsonBody(req);
      const notifications = Array.isArray(body.notifications) ? body.notifications : [];
      const targets = subscribers.listActive();
      const results = [];

      for (const sub of targets) {
        const match =
          notifications.find((n) => n.language_code === (sub.lang || 'en')) ||
          notifications.find((n) => n.language_code === 'en') ||
          notifications[0];
        const msgText = match?.message_text || body.fallback_text || '';
        if (!msgText) continue;
        const r = await sendWhatsAppText(sub.jid, msgText);
        results.push({ phone: sub.phone, lang: sub.lang, ...r });
      }
      logActivity({
        type: 'backend_alert_webhook',
        station_code: body.station_code,
        risk_level: body.risk_level,
        delivered: results.filter((r) => r.sent).length,
      });
      return sendJson(res, 200, { targets: targets.length, results });
    }

    if (req.method === 'POST' && route === '/retrain') {
      const report = brain.retrain();
      logActivity({ type: 'model_retrained', accuracy: report.validation_accuracy });
      return sendJson(res, 200, report);
    }

    if (req.method === 'POST' && route === '/logout') {
      try {
        await activeSock?.logout();
      } catch {
        // ignore
      }
      fs.rmSync(AUTH_DIR, { recursive: true, force: true });
      state.connection = 'logged_out';
      state.connectedPhone = null;
      state.connectedName = null;
      state.qrDataUrl = null;
      reconnectTimer = setTimeout(() => void connectBaileys(), 1000);
      return sendJson(res, 200, { ok: true });
    }

    return sendJson(res, 404, { detail: 'Not found' });
  } catch (err) {
    return sendJson(res, 500, { detail: err instanceof Error ? err.message : String(err) });
  }
});

// Boot Firebase Live Stream + HTTP Bridge + Baileys WhatsApp Socket
const stopFirebase = startFirebaseLiveWatcher({
  onSignal: (sig) => {
    void broadcastLiveSignal(sig);
  },
  onStatus: (s) => {
    state.firebaseStatus = s;
  },
});

httpServer.listen(PORT, '127.0.0.1', () => {
  console.log(`[AquaSentinel WhatsApp Bot] HTTP control & webhook listening on http://127.0.0.1:${PORT}`);
  void connectBaileys();
});

process.on('SIGINT', () => {
  isShuttingDown = true;
  stopFirebase();
  httpServer.close();
  process.exit(0);
});
