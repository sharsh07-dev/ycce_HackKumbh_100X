import { create } from 'zustand';
import type {
  AndroidCitizenReport,
  FirebaseLiveSignal,
  StreamConnectionStatus,
} from '../services/firebaseRealtime';

export interface BackendTransmissionEvent {
  id: string;
  entity: string;
  action: string;
  actor_role: string;
  data: Record<string, any>;
  timestamp: string;
}

interface FirebaseSignalState {
  signal: FirebaseLiveSignal | null;
  status: StreamConnectionStatus;
  statusMessage: string | null;
  alarmActive: boolean;
  alarmMuted: boolean;
  audioArmed: boolean;
  latestReport: AndroidCitizenReport | null;
  androidReports: AndroidCitizenReport[];
  activeReportPopup: AndroidCitizenReport | null;
  highlightedReportId: string | null;
  sseConnected: boolean;
  lastTransmission: BackendTransmissionEvent | null;
  recentTransmissions: BackendTransmissionEvent[];
  setSignal: (signal: FirebaseLiveSignal | null) => void;
  setStatus: (status: StreamConnectionStatus, message?: string) => void;
  setAudioState: (state: { active: boolean; muted: boolean; armed: boolean }) => void;
  setLatestReport: (report: AndroidCitizenReport | null) => void;
  mergeAndroidReports: (reports: AndroidCitizenReport[]) => void;
  setActiveReportPopup: (report: AndroidCitizenReport | null) => void;
  setHighlightedReportId: (id: string | null) => void;
  setSseConnected: (connected: boolean) => void;
  pushTransmission: (evt: BackendTransmissionEvent) => void;
}

export const useFirebaseSignalStore = create<FirebaseSignalState>((set) => ({
  signal: null,
  status: 'connecting',
  statusMessage: null,
  alarmActive: false,
  alarmMuted: false,
  audioArmed: false,
  latestReport: null,
  androidReports: [],
  activeReportPopup: null,
  highlightedReportId: null,
  sseConnected: false,
  lastTransmission: null,
  recentTransmissions: [],
  setSignal: (signal) => set({ signal }),
  setStatus: (status, message) => set({ status, statusMessage: message ?? null }),
  setAudioState: ({ active, muted, armed }) =>
    set({ alarmActive: active, alarmMuted: muted, audioArmed: armed }),
  setLatestReport: (latestReport) => set({ latestReport }),
  mergeAndroidReports: (incoming) =>
    set((state) => {
      const byId = new Map<string, AndroidCitizenReport>();
      for (const existing of state.androidReports) {
        byId.set(existing.report_id, existing);
      }
      for (const item of incoming) {
        byId.set(item.report_id, item);
      }
      const merged = Array.from(byId.values()).sort(
        (a, b) => new Date(b.submittedAt).getTime() - new Date(a.submittedAt).getTime()
      );
      return { androidReports: merged };
    }),
  setActiveReportPopup: (activeReportPopup) => set({ activeReportPopup }),
  setHighlightedReportId: (highlightedReportId) => set({ highlightedReportId }),
  setSseConnected: (sseConnected) => set({ sseConnected }),
  pushTransmission: (evt) =>
    set((state) => ({
      lastTransmission: evt,
      recentTransmissions: [evt, ...state.recentTransmissions].slice(0, 15),
    })),
}));
