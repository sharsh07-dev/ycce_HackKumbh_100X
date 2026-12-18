import { create } from 'zustand';
import type {
  FirebaseLiveSignal,
  StreamConnectionStatus,
} from '../services/firebaseRealtime';

interface FirebaseSignalState {
  signal: FirebaseLiveSignal | null;
  status: StreamConnectionStatus;
  statusMessage: string | null;
  alarmActive: boolean;
  alarmMuted: boolean;
  audioArmed: boolean;
  setSignal: (signal: FirebaseLiveSignal | null) => void;
  setStatus: (status: StreamConnectionStatus, message?: string) => void;
  setAudioState: (state: { active: boolean; muted: boolean; armed: boolean }) => void;
}

export const useFirebaseSignalStore = create<FirebaseSignalState>((set) => ({
  signal: null,
  status: 'connecting',
  statusMessage: null,
  alarmActive: false,
  alarmMuted: false,
  audioArmed: false,
  setSignal: (signal) => set({ signal }),
  setStatus: (status, message) => set({ status, statusMessage: message ?? null }),
  setAudioState: ({ active, muted, armed }) =>
    set({ alarmActive: active, alarmMuted: muted, audioArmed: armed }),
}));
