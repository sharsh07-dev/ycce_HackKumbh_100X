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

export interface AndroidCitizenReport {
  event_id: string;
  report_id: string;
  activityType: string;
  description: string;
  gpsLocation: string;
  latitude: number;
  longitude: number;
  imageUrl?: string;
  reporter?: string;
  status: string;
  severity?: string;
  source?: string;
  submittedAt: string;
}

const LATEST_REPORT_ENDPOINT = `${FIREBASE_CONFIG.databaseURL}/aquasentinel/latest_report.json`;
const ANDROID_REPORTS_ENDPOINT = `${FIREBASE_CONFIG.databaseURL}/aquasentinel/android_reports.json`;
const FIRESTORE_REPORTS_ENDPOINT = `https://firestore.googleapis.com/v1/projects/${FIREBASE_CONFIG.projectId}/databases/(default)/documents/reports`;

function parseGpsPair(gpsLocation: string, latVal: unknown, lngVal: unknown): { lat: number; lng: number } {
  const nLat = Number(latVal);
  const nLng = Number(lngVal);
  if (Number.isFinite(nLat) && Number.isFinite(nLng) && (nLat !== 0 || nLng !== 0)) {
    return { lat: nLat, lng: nLng };
  }
  const m = /Lat:\s*([-\d.]+)\s*,\s*Lng:\s*([-\d.]+)/i.exec(gpsLocation || '');
  if (m) {
    const pLat = Number(m[1]);
    const pLng = Number(m[2]);
    if (Number.isFinite(pLat) && Number.isFinite(pLng)) {
      return { lat: pLat, lng: pLng };
    }
  }
  return { lat: 21.1458, lng: 79.0882 };
}

function parseReport(raw: unknown, fallbackId?: string): AndroidCitizenReport | null {
  if (!raw || typeof raw !== 'object') return null;
  const obj = raw as Record<string, unknown>;
  const description = typeof obj.description === 'string' ? obj.description : '';
  const activityType =
    typeof obj.activityType === 'string' && obj.activityType.trim()
      ? obj.activityType
      : 'Water Complaint';
  const gpsLocation = typeof obj.gpsLocation === 'string' ? obj.gpsLocation : '';
  const { lat, lng } = parseGpsPair(gpsLocation, obj.latitude, obj.longitude);
  const reportId =
    (typeof obj.report_id === 'string' && obj.report_id) ||
    (typeof obj.reportId === 'string' && obj.reportId) ||
    fallbackId ||
    `rep_${Date.now()}`;
  const submittedAt =
    (typeof obj.submittedAt === 'string' && obj.submittedAt) || new Date().toISOString();
  const eventId =
    (typeof obj.event_id === 'string' && obj.event_id) || `rep_${reportId}_${submittedAt}`;

  return {
    event_id: eventId,
    report_id: reportId,
    activityType,
    description,
    gpsLocation: gpsLocation || `Lat: ${lat.toFixed(4)}, Lng: ${lng.toFixed(4)}`,
    latitude: lat,
    longitude: lng,
    imageUrl: typeof obj.imageUrl === 'string' ? obj.imageUrl : undefined,
    reporter: typeof obj.reporter === 'string' ? obj.reporter : 'Mobile Citizen',
    status: typeof obj.status === 'string' && obj.status.trim() ? obj.status : 'PENDING',
    severity: typeof obj.severity === 'string' ? obj.severity : 'MODERATE',
    source: typeof obj.source === 'string' ? obj.source : 'android_app',
    submittedAt,
  };
}

export function subscribeFirebaseLatestReport(
  onReport: (report: AndroidCitizenReport | null) => void
): () => void {
  let closed = false;
  let es: EventSource | null = null;
  let current: AndroidCitizenReport | null = null;

  try {
    es = new EventSource(LATEST_REPORT_ENDPOINT);
    es.addEventListener('put', ((ev: MessageEvent) => {
      if (closed) return;
      try {
        const parsed = JSON.parse(ev.data) as { path?: string; data?: unknown };
        if (parsed.path === '/' || !parsed.path) {
          current = parsed.data ? parseReport(parsed.data) : null;
          onReport(current);
        } else if (parsed.path && current) {
          const key = parsed.path.replace(/^\//, '');
          current = parseReport({ ...current, [key]: parsed.data }, current.report_id);
          onReport(current);
        }
      } catch {
        // Ignore malformed SSE keepalives
      }
    }) as EventListener);
    es.addEventListener('patch', ((ev: MessageEvent) => {
      if (closed) return;
      try {
        const parsed = JSON.parse(ev.data) as { data?: Record<string, unknown> };
        if (parsed.data && typeof parsed.data === 'object') {
          current = parseReport({ ...(current ?? {}), ...parsed.data }, current?.report_id);
          onReport(current);
        }
      } catch {
        // Ignore malformed patch frames
      }
    }) as EventListener);
  } catch {
    // EventSource unavailable
  }

  return () => {
    closed = true;
    es?.close();
    es = null;
  };
}

export function subscribeFirebaseAndroidReports(
  onReports: (reports: AndroidCitizenReport[]) => void
): () => void {
  let closed = false;
  let es: EventSource | null = null;
  const recordMap = new Map<string, AndroidCitizenReport>();

  const emitSorted = () => {
    const sorted = Array.from(recordMap.values()).sort(
      (a, b) => new Date(b.submittedAt).getTime() - new Date(a.submittedAt).getTime()
    );
    onReports(sorted);
  };

  try {
    es = new EventSource(ANDROID_REPORTS_ENDPOINT);
    es.addEventListener('put', ((ev: MessageEvent) => {
      if (closed) return;
      try {
        const parsed = JSON.parse(ev.data) as { path?: string; data?: unknown };
        if (parsed.path === '/' || !parsed.path) {
          recordMap.clear();
          if (parsed.data && typeof parsed.data === 'object') {
            for (const [id, val] of Object.entries(parsed.data as Record<string, unknown>)) {
              const r = parseReport(val, id);
              if (r) recordMap.set(r.report_id, r);
            }
          }
          emitSorted();
        } else {
          const cleanPath = parsed.path.replace(/^\//, '');
          const [docId, fieldKey] = cleanPath.split('/');
          if (!docId) return;
          if (!fieldKey) {
            if (parsed.data === null) {
              recordMap.delete(docId);
            } else {
              const r = parseReport(parsed.data, docId);
              if (r) recordMap.set(r.report_id, r);
            }
          } else {
            const existing = recordMap.get(docId);
            if (existing) {
              const updated = parseReport({ ...existing, [fieldKey]: parsed.data }, docId);
              if (updated) recordMap.set(docId, updated);
            }
          }
          emitSorted();
        }
      } catch {
        // Ignore malformed SSE frames
      }
    }) as EventListener);
  } catch {
    // EventSource unavailable
  }

  return () => {
    closed = true;
    es?.close();
    es = null;
  };
}

export async function fetchFirestoreReports(): Promise<AndroidCitizenReport[]> {
  try {
    const res = await fetch(`${FIRESTORE_REPORTS_ENDPOINT}?pageSize=30`);
    if (!res.ok) return [];
    const data = (await res.json()) as {
      documents?: Array<{
        name: string;
        createTime?: string;
        fields?: Record<
          string,
          { stringValue?: string; doubleValue?: number; integerValue?: string; timestampValue?: string }
        >;
      }>;
    };
    const out: AndroidCitizenReport[] = [];
    for (const doc of data.documents || []) {
      const id = doc.name.split('/').pop() || doc.name;
      const f = doc.fields || {};
      const gpsLocation = f.gpsLocation?.stringValue || '';
      const { lat, lng } = parseGpsPair(
        gpsLocation,
        f.latitude?.doubleValue ?? f.latitude?.integerValue,
        f.longitude?.doubleValue ?? f.longitude?.integerValue
      );
      const submittedAt = f.timestamp?.timestampValue || doc.createTime || new Date().toISOString();
      out.push({
        event_id: `fs_${id}`,
        report_id: f.reportId?.stringValue || id,
        activityType: f.activityType?.stringValue || 'Water Complaint',
        description: f.description?.stringValue || '',
        gpsLocation: gpsLocation || `Lat: ${lat.toFixed(4)}, Lng: ${lng.toFixed(4)}`,
        latitude: lat,
        longitude: lng,
        imageUrl: f.imageUrl?.stringValue || undefined,
        reporter: f.reporter?.stringValue || 'Mobile Citizen',
        status: f.status?.stringValue || 'PENDING',
        severity: 'MODERATE',
        source: f.source?.stringValue || 'android_firestore',
        submittedAt,
      });
    }
    return out.sort((a, b) => new Date(b.submittedAt).getTime() - new Date(a.submittedAt).getTime());
  } catch {
    return [];
  }
}

export async function updateAndroidReportStatus(
  reportId: string,
  nextStatus: string,
  isLatestMatch = false
): Promise<void> {
  const patchBody = JSON.stringify({ status: nextStatus });
  await fetch(`${FIREBASE_CONFIG.databaseURL}/aquasentinel/android_reports/${encodeURIComponent(reportId)}.json`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: patchBody,
  }).catch(() => undefined);

  if (isLatestMatch) {
    await fetch(LATEST_REPORT_ENDPOINT, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: patchBody,
    }).catch(() => undefined);
  }

  await fetch(
    `${FIRESTORE_REPORTS_ENDPOINT}/${encodeURIComponent(reportId)}?updateMask.fieldPaths=status`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fields: { status: { stringValue: nextStatus } } }),
    }
  ).catch(() => undefined);
}
