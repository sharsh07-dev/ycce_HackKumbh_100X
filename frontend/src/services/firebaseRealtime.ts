/**
 * Real-time Firebase Realtime Database bridge for AquaSentinel AI.
 * Uses native Server-Sent Events (EventSource) on Firebase RTDB REST stream
 * plus REST PUT for bidirectional web <-> Android APK telemetry control.
 */

export const FIREBASE_CONFIG = {
  apiKey: 'AIzaSyArrCXPqibgdlw4Zw_U4x5iDn8nLt6lXFw',
  authDomain: 'hackkumbh.firebaseapp.com',
  databaseURL: 'https://hackkumbh-default-rtdb.firebaseio.com',
  projectId: 'hackkumbh',
  storageBucket: 'hackkumbh.firebasestorage.app',
  messagingSenderId: '700135123758',
  appId: '1:700135123758:web:11409373a228f4f994e8bf',
  measurementId: 'G-D2YFDF8N0K',
} as const;

export type LiveSignalMode = 'normal' | 'fake_spike' | 'real_spike';

export interface FirebaseLiveSignal {
  event_id: string;
  mode: LiveSignalMode;
  station_code: string;
  water_level_depth_m: number;
  discharge_lps: number;
  rainfall_mm?: number;
  label?: string;
  source?: string;
  triggered_at: string;
  seq?: number;
}

export type StreamConnectionStatus = 'connecting' | 'connected' | 'reconnecting' | 'error';

const LIVE_SIGNAL_ENDPOINT = `${FIREBASE_CONFIG.databaseURL}/aquasentinel/live_signal.json`;

function parseSignal(raw: unknown): FirebaseLiveSignal | null {
  if (!raw || typeof raw !== 'object') return null;
  const obj = raw as Record<string, unknown>;
  const modeRaw = typeof obj.mode === 'string' ? obj.mode : 'normal';
  const mode: LiveSignalMode =
    modeRaw === 'fake_spike' || modeRaw === 'real_spike' || modeRaw === 'normal'
      ? modeRaw
      : 'normal';

  const depth = Number(obj.water_level_depth_m ?? 12.65);
  const discharge = Number(obj.discharge_lps ?? 1.8);
  const stationCode =
    typeof obj.station_code === 'string' && obj.station_code.trim()
      ? obj.station_code
      : 'AS-NAG-001';
  const triggeredAt =
    typeof obj.triggered_at === 'string' && obj.triggered_at
      ? obj.triggered_at
      : new Date().toISOString();
  const eventId =
    typeof obj.event_id === 'string' && obj.event_id
      ? obj.event_id
      : `${mode}_${triggeredAt}`;

  return {
    event_id: eventId,
    mode,
    station_code: stationCode,
    water_level_depth_m: Number.isFinite(depth) ? depth : 12.65,
    discharge_lps: Number.isFinite(discharge) ? discharge : 1.8,
    rainfall_mm: obj.rainfall_mm !== undefined ? Number(obj.rainfall_mm) : 0,
    label: typeof obj.label === 'string' ? obj.label : undefined,
    source: typeof obj.source === 'string' ? obj.source : undefined,
    triggered_at: triggeredAt,
    seq: obj.seq !== undefined ? Number(obj.seq) : undefined,
  };
}

export function subscribeFirebaseLiveSignal(
  onSignal: (signal: FirebaseLiveSignal | null) => void,
  onStatus?: (status: StreamConnectionStatus, message?: string) => void
): () => void {
  let closed = false;
  let es: EventSource | null = null;
  let current: FirebaseLiveSignal | null = null;

  const connect = () => {
    if (closed) return;
    onStatus?.('connecting');
    try {
      es = new EventSource(LIVE_SIGNAL_ENDPOINT);

      es.onopen = () => {
        if (closed) return;
        onStatus?.('connected');
      };

      const handlePut = (ev: MessageEvent) => {
        if (closed) return;
        onStatus?.('connected');
        try {
          const parsed = JSON.parse(ev.data) as { path?: string; data?: unknown };
          if (parsed.path === '/' || !parsed.path) {
            if (parsed.data === null) {
              current = null;
              onSignal(null);
            } else {
              current = parseSignal(parsed.data);
              onSignal(current);
            }
          } else if (parsed.path && current) {
            const key = parsed.path.replace(/^\//, '');
            current = parseSignal({ ...current, [key]: parsed.data });
            onSignal(current);
          }
        } catch {
          // Ignore malformed keepalive frames
        }
      };

      const handlePatch = (ev: MessageEvent) => {
        if (closed) return;
        onStatus?.('connected');
        try {
          const parsed = JSON.parse(ev.data) as { path?: string; data?: Record<string, unknown> };
          if (parsed.data && typeof parsed.data === 'object') {
            current = parseSignal({ ...(current ?? {}), ...parsed.data });
            onSignal(current);
          }
        } catch {
          // Ignore malformed frames
        }
      };

      es.addEventListener('put', handlePut as EventListener);
      es.addEventListener('patch', handlePatch as EventListener);

      es.onerror = () => {
        if (closed) return;
        onStatus?.('reconnecting', 'Firebase RTDB SSE reconnecting...');
      };
    } catch (err) {
      onStatus?.('error', err instanceof Error ? err.message : 'Unable to open Firebase stream');
    }
  };

  connect();

  return () => {
    closed = true;
    es?.close();
    es = null;
  };
}

export async function pushFirebaseSignal(
  mode: LiveSignalMode,
  stationCode = 'AS-NAG-001',
  source = 'web_dashboard'
): Promise<FirebaseLiveSignal> {
  const presets: Record<LiveSignalMode, { depth: number; discharge: number; label: string }> = {
    fake_spike: {
      depth: 44.8,
      discharge: 1.9,
      label: 'FAKE SPIKE (Isolated Sensor Fault)',
    },
    real_spike: {
      depth: 20.85,
      discharge: 8.6,
      label: 'REAL SPIKE BREACH — TAKE ACTION',
    },
    normal: {
      depth: 12.65,
      discharge: 1.8,
      label: 'NORMAL MODE (Healthy Baseline)',
    },
  };

  const preset = presets[mode];
  const nowMs = Date.now();
  const payload: FirebaseLiveSignal = {
    event_id: `evt_${nowMs}_web`,
    mode,
    station_code: stationCode,
    water_level_depth_m: preset.depth,
    discharge_lps: preset.discharge,
    rainfall_mm: 0.0,
    label: preset.label,
    source,
    triggered_at: new Date(nowMs).toISOString(),
  };

  const res = await fetch(LIVE_SIGNAL_ENDPOINT, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(`Firebase RTDB write failed (${res.status})`);
  }
  return payload;
}
