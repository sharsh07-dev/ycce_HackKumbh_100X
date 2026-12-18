/**
 * Web Audio API sound controller for real-time DWLR crisis alerts.
 * Guarantees ONLY ONE finite pure-sine police siren (~1.8 seconds) plays per
 * real_spike event across tabs and HMR reloads, with zero background/secondary beeps.
 */

type Listener = () => void;

const STORAGE_KEY = 'aqua_last_siren_event_id';
const GLOBAL_SINGLETON_KEY = '__aquaSentinelAudioManager';
const CHANNEL_NAME = 'aquasentinel_siren_channel';
const TAB_ID = `tab_${Math.random().toString(36).slice(2, 10)}`;

class AlarmAudioManager {
  private ctx: AudioContext | null = null;
  private sirenOsc: OscillatorNode | null = null;
  private sirenGain: GainNode | null = null;
  private active = false;
  private muted = false;
  private armed = false;
  private pendingEventId: string | null = null;
  private inFlightEventId: string | null = null;
  private lastPlayedEventId: string | null = null;
  private armPromise: Promise<boolean> | null = null;
  private listeners = new Set<Listener>();
  private unlockBound = false;
  private unlockHandler: (() => void) | null = null;
  private channel: BroadcastChannel | null = null;

  constructor() {
    this.lastPlayedEventId = this.readStoredEventId();
    this.bindGestureUnlock();
    this.bindBroadcastChannel();
  }

  private readStoredEventId(): string | null {
    try {
      if (typeof window !== 'undefined') {
        return window.localStorage.getItem(STORAGE_KEY);
      }
    } catch {
      // ignore storage errors
    }
    return null;
  }

  private markEventPlayed(eventId?: string): void {
    if (!eventId) return;
    this.lastPlayedEventId = eventId;
    try {
      if (typeof window !== 'undefined') {
        window.localStorage.setItem(STORAGE_KEY, eventId);
      }
    } catch {
      // ignore storage errors
    }
  }

  private hasAlreadyPlayed(eventId?: string): boolean {
    if (!eventId) return false;
    if (this.inFlightEventId === eventId || this.lastPlayedEventId === eventId) return true;
    const stored = this.readStoredEventId();
    if (stored === eventId) {
      this.lastPlayedEventId = stored;
      return true;
    }
    return false;
  }

  private bindBroadcastChannel(): void {
    if (typeof window === 'undefined' || typeof BroadcastChannel === 'undefined') return;
    try {
      this.channel = new BroadcastChannel(CHANNEL_NAME);
      this.channel.onmessage = (ev: MessageEvent<{ type?: string; sender?: string }>) => {
        if (ev.data?.sender && ev.data.sender !== TAB_ID && ev.data.type === 'SILENCE_ALL') {
          this.stopCurrentSiren(true);
        }
      };
    } catch {
      this.channel = null;
    }
  }

  private ensureContext(): AudioContext | null {
    if (typeof window === 'undefined') return null;
    if (!this.ctx || this.ctx.state === 'closed') {
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (AudioCtx) {
        this.ctx = new AudioCtx();
      }
    }
    return this.ctx;
  }

  private bindGestureUnlock(): void {
    if (typeof window === 'undefined' || this.unlockBound) return;
    this.unlockBound = true;
    this.unlockHandler = () => {
      void this.armAudioContext();
    };
    window.addEventListener('pointerdown', this.unlockHandler, { passive: true });
    window.addEventListener('keydown', this.unlockHandler, { passive: true });
    window.addEventListener('touchstart', this.unlockHandler, { passive: true });
  }

  public dispose(): void {
    this.stopCurrentSiren(false);
    if (typeof window !== 'undefined' && this.unlockHandler) {
      window.removeEventListener('pointerdown', this.unlockHandler);
      window.removeEventListener('keydown', this.unlockHandler);
      window.removeEventListener('touchstart', this.unlockHandler);
    }
    if (this.channel) {
      this.channel.close();
      this.channel = null;
    }
    if (this.ctx && this.ctx.state !== 'closed') {
      void this.ctx.close().catch(() => undefined);
    }
    this.ctx = null;
    this.listeners.clear();
  }

  private notify(): void {
    this.listeners.forEach((fn) => fn());
  }

  public subscribe(listener: Listener): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  public getState(): { active: boolean; muted: boolean; armed: boolean } {
    return {
      active: this.active,
      muted: this.muted,
      armed: this.armed || this.ctx?.state === 'running',
    };
  }

  public async armAudioContext(): Promise<boolean> {
    if (this.armPromise) return this.armPromise;

    this.armPromise = (async () => {
      const ctx = this.ensureContext();
      if (!ctx) return false;
      try {
        if (ctx.state === 'suspended') {
          await ctx.resume();
        }
        this.armed = ctx.state === 'running';
        if (
          this.armed &&
          this.pendingEventId &&
          !this.hasAlreadyPlayed(this.pendingEventId) &&
          !this.muted &&
          !this.sirenOsc
        ) {
          const evt = this.pendingEventId;
          this.pendingEventId = null;
          this.playOneShotPoliceSiren(evt);
        }
        this.notify();
        return this.armed;
      } catch {
        this.armed = false;
        this.notify();
        return false;
      } finally {
        this.armPromise = null;
      }
    })();

    return this.armPromise;
  }

  private playOneShotPoliceSiren(eventId?: string): void {
    const ctx = this.ensureContext();
    if (!ctx || ctx.state !== 'running' || this.muted) return;
    if (this.hasAlreadyPlayed(eventId)) return;
    if (this.sirenOsc) return;

    if (eventId) {
      this.inFlightEventId = eventId;
      this.markEventPlayed(eventId);
    }
    this.pendingEventId = null;

    // Ensure no background browser tab keeps another audio source running
    try {
      this.channel?.postMessage({ type: 'SILENCE_ALL', sender: TAB_ID });
    } catch {
      // ignore
    }

    const now = ctx.currentTime;
    const duration = 1.8;

    const osc = ctx.createOscillator();
    const gain = ctx.createGain();

    // Pure single sine-wave police siren sweep (580 Hz -> 1180 Hz -> 580 Hz), zero extra harmonics or beeps
    osc.type = 'sine';
    osc.frequency.setValueAtTime(580, now);
    osc.frequency.exponentialRampToValueAtTime(1180, now + 0.85);
    osc.frequency.exponentialRampToValueAtTime(580, now + duration);

    gain.gain.setValueAtTime(0, now);
    gain.gain.linearRampToValueAtTime(0.32, now + 0.08);
    gain.gain.setValueAtTime(0.32, now + duration - 0.16);
    gain.gain.linearRampToValueAtTime(0, now + duration);

    osc.connect(gain);
    gain.connect(ctx.destination);

    this.active = true;
    this.sirenOsc = osc;
    this.sirenGain = gain;

    osc.onended = () => {
      if (this.sirenOsc === osc) {
        this.sirenOsc = null;
        this.sirenGain = null;
        this.inFlightEventId = null;
        this.active = false;
        this.notify();
      }
      try {
        osc.disconnect();
        gain.disconnect();
      } catch {
        // ignore cleanup errors
      }
    };

    osc.start(now);
    osc.stop(now + duration + 0.02);
    this.notify();
  }

  private stopCurrentSiren(notifyListeners = true): void {
    const osc = this.sirenOsc;
    const gain = this.sirenGain;
    const ctx = this.ctx;

    this.pendingEventId = null;
    this.inFlightEventId = null;
    this.active = false;
    this.sirenOsc = null;
    this.sirenGain = null;

    if (osc && gain && ctx) {
      try {
        const now = ctx.currentTime;
        gain.gain.cancelScheduledValues(now);
        gain.gain.setValueAtTime(gain.gain.value, now);
        gain.gain.linearRampToValueAtTime(0, now + 0.03);
        osc.stop(now + 0.04);
      } catch {
        try {
          osc.stop();
          osc.disconnect();
          gain.disconnect();
        } catch {
          // ignore
        }
      }
    }

    if (notifyListeners) {
      this.notify();
    }
  }

  public async startAlarmBeep(eventId?: string): Promise<void> {
    if (this.muted) {
      this.pendingEventId = null;
      this.active = false;
      this.notify();
      return;
    }
    if (this.hasAlreadyPlayed(eventId) || this.sirenOsc) {
      return;
    }
    const ok = await this.armAudioContext();
    if (!ok) {
      this.pendingEventId = eventId ?? `siren_${Date.now()}`;
      this.notify();
      return;
    }
    this.playOneShotPoliceSiren(eventId);
  }

  public stopAlarmBeep(): void {
    this.stopCurrentSiren(true);
  }

  public setMuted(nextMuted: boolean): void {
    this.muted = nextMuted;
    if (nextMuted) {
      this.stopCurrentSiren(false);
    }
    this.notify();
  }
}

function getSingletonManager(): AlarmAudioManager {
  const g = globalThis as unknown as Record<string, AlarmAudioManager | undefined>;
  if (g[GLOBAL_SINGLETON_KEY]) {
    g[GLOBAL_SINGLETON_KEY]!.dispose();
  }
  const inst = new AlarmAudioManager();
  g[GLOBAL_SINGLETON_KEY] = inst;
  return inst;
}

export const alarmAudio = getSingletonManager();

const viteHot = (import.meta as unknown as { hot?: { dispose: (cb: () => void) => void } }).hot;
if (viteHot) {
  viteHot.dispose(() => {
    alarmAudio.dispose();
  });
}
