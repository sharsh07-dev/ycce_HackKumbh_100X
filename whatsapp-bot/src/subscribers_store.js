import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DATA_DIR = path.resolve(__dirname, '..', 'data');
const SUB_FILE = path.join(DATA_DIR, 'subscribers.json');

export function normalizePhoneToJid(phoneOrJid) {
  const raw = String(phoneOrJid || '').trim();
  if (!raw) return null;
  if (raw.includes('@')) return raw;
  let digits = raw.replace(/[^\d]/g, '');
  if (!digits) return null;
  // Default India country code if user enters a 10-digit mobile number
  if (digits.length === 10) {
    digits = `91${digits}`;
  }
  return `${digits}@s.whatsapp.net`;
}

export function jidToPhone(jid) {
  return String(jid || '').split('@')[0].split(':')[0];
}

export class SubscribersStore {
  constructor() {
    fs.mkdirSync(DATA_DIR, { recursive: true });
    this.map = new Map();
    this.load();
  }

  load() {
    try {
      if (fs.existsSync(SUB_FILE)) {
        const list = JSON.parse(fs.readFileSync(SUB_FILE, 'utf-8'));
        for (const row of list) {
          if (row?.jid) this.map.set(row.jid, row);
        }
      }
    } catch {
      this.map = new Map();
    }
  }

  save() {
    fs.writeFileSync(SUB_FILE, JSON.stringify(Array.from(this.map.values()), null, 2), 'utf-8');
  }

  get(jid) {
    const norm = normalizePhoneToJid(jid);
    return norm ? this.map.get(norm) || null : null;
  }

  upsert(phoneOrJid, patch = {}) {
    const jid = normalizePhoneToJid(phoneOrJid);
    if (!jid) return null;
    const prev = this.map.get(jid) || {
      jid,
      phone: jidToPhone(jid),
      name: patch.name || `Officer ${jidToPhone(jid).slice(-4)}`,
      lang: 'en',
      subscribed: true,
      updated_at: new Date().toISOString(),
    };
    const next = {
      ...prev,
      ...patch,
      jid,
      phone: jidToPhone(jid),
      updated_at: new Date().toISOString(),
    };
    this.map.set(jid, next);
    this.save();
    return next;
  }

  remove(phoneOrJid) {
    const jid = normalizePhoneToJid(phoneOrJid);
    if (!jid) return false;
    const existed = this.map.delete(jid);
    if (existed) this.save();
    return existed;
  }

  listAll() {
    return Array.from(this.map.values());
  }

  listActive() {
    return this.listAll().filter((s) => s.subscribed !== false);
  }
}
