import React, { useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import gsap from 'gsap';
import {
  AlertOctagon,
  BellOff,
  CheckCircle2,
  ExternalLink,
  Radio,
  ShieldAlert,
  Volume2,
  X,
  Zap,
} from 'lucide-react';
import {
  prefersReducedMotion,
  useGsapModalPop,
  useGsapToastPop,
} from '../hooks/useGsapAnimations';
import { alarmAudio } from '../services/alarmAudio';
import { apiFetch } from '../services/api';
import {
  pushFirebaseSignal,
  subscribeFirebaseLiveSignal,
  type FirebaseLiveSignal,
} from '../services/firebaseRealtime';
import { useAppStore } from '../stores/useAppStore';
import { useFirebaseSignalStore } from '../stores/useFirebaseSignalStore';

export const FirebaseLiveMonitor: React.FC = () => {
  const queryClient = useQueryClient();
  const user = useAppStore((s) => s.user);
  const setActivePage = useAppStore((s) => s.setActivePage);
  const setSelectedStationCode = useAppStore((s) => s.setSelectedStationCode);
  const setAuthModalOpen = useAppStore((s) => s.setAuthModalOpen);

  const signal = useFirebaseSignalStore((s) => s.signal);
  const alarmActive = useFirebaseSignalStore((s) => s.alarmActive);
  const alarmMuted = useFirebaseSignalStore((s) => s.alarmMuted);
  const audioArmed = useFirebaseSignalStore((s) => s.audioArmed);
  const setSignal = useFirebaseSignalStore((s) => s.setSignal);
  const setStatus = useFirebaseSignalStore((s) => s.setStatus);
  const setAudioState = useFirebaseSignalStore((s) => s.setAudioState);

  const [realSpikeModalOpen, setRealSpikeModalOpen] = useState(false);
  const [fakeSpikeBannerOpen, setFakeSpikeBannerOpen] = useState(false);
  const [normalToastOpen, setNormalToastOpen] = useState(false);
  const [ingestPending, setIngestPending] = useState(false);
  const [ingestFeedback, setIngestFeedback] = useState<string | null>(null);

  const lastEventIdRef = useRef<string | null>(null);
  const hasInitialFrameRef = useRef(false);
  const normalTimerRef = useRef<number | null>(null);

  const modalBackdropRef = useRef<HTMLDivElement>(null);
  const modalCardRef = useRef<HTMLDivElement>(null);
  const modalMetricRef = useRef<HTMLDivElement>(null);
  const fakeToastRef = useRef<HTMLDivElement>(null);
  const normalToastRef = useRef<HTMLDivElement>(null);

  useGsapModalPop(
    realSpikeModalOpen && signal?.mode === 'real_spike',
    modalBackdropRef,
    modalCardRef
  );
  useGsapToastPop(
    fakeSpikeBannerOpen && signal?.mode === 'fake_spike',
    fakeToastRef,
    signal?.event_id
  );
  useGsapToastPop(
    normalToastOpen && signal?.mode === 'normal',
    normalToastRef,
    signal?.event_id
  );

  // Stagger-pop emergency telemetry grid cells when Real Spike modal opens
  useEffect(() => {
    if (!realSpikeModalOpen || signal?.mode !== 'real_spike' || prefersReducedMotion()) return;
    const grid = modalMetricRef.current;
    if (!grid) return;

    const ctx = gsap.context(() => {
      gsap.fromTo(
        grid.children,
        { y: 12, scale: 0.94, opacity: 0 },
        {
          y: 0,
          scale: 1,
          opacity: 1,
          duration: 0.38,
          delay: 0.14,
          stagger: 0.05,
          ease: 'back.out(1.6)',
          clearProps: 'transform,opacity',
        }
      );
    }, grid);

    return () => ctx.revert();
  }, [realSpikeModalOpen, signal?.mode, signal?.event_id]);

  useEffect(() => {
    setAudioState(alarmAudio.getState());
    const unsubAudio = alarmAudio.subscribe(() => {
      setAudioState(alarmAudio.getState());
    });

    const unsubStream = subscribeFirebaseLiveSignal(
      (nextSignal: FirebaseLiveSignal | null) => {
        setSignal(nextSignal);
        if (!nextSignal) {
          alarmAudio.stopAlarmBeep();
          setRealSpikeModalOpen(false);
          setFakeSpikeBannerOpen(false);
          return;
        }

        const isNewEvent = nextSignal.event_id !== lastEventIdRef.current;
        const isFirstSnapshot = !hasInitialFrameRef.current;
        hasInitialFrameRef.current = true;
        lastEventIdRef.current = nextSignal.event_id;

        if (nextSignal.mode === 'real_spike') {
          setFakeSpikeBannerOpen(false);
          setNormalToastOpen(false);
          setRealSpikeModalOpen(true);
          if (isNewEvent || isFirstSnapshot) {
            setIngestFeedback(null);
            void alarmAudio.startAlarmBeep(nextSignal.event_id);
          }
        } else if (nextSignal.mode === 'fake_spike') {
          alarmAudio.stopAlarmBeep();
          setRealSpikeModalOpen(false);
          setNormalToastOpen(false);
          setFakeSpikeBannerOpen(true);
        } else {
          alarmAudio.stopAlarmBeep();
          setRealSpikeModalOpen(false);
          setFakeSpikeBannerOpen(false);
          if (isNewEvent && !isFirstSnapshot) {
            setNormalToastOpen(true);
            if (normalTimerRef.current !== null) {
              window.clearTimeout(normalTimerRef.current);
            }
            normalTimerRef.current = window.setTimeout(() => {
              setNormalToastOpen(false);
            }, 6500);
          }
        }
      },
      (status, message) => {
        setStatus(status, message);
      }
    );

    return () => {
      unsubStream();
      unsubAudio();
      alarmAudio.stopAlarmBeep();
      if (normalTimerRef.current !== null) {
        window.clearTimeout(normalTimerRef.current);
      }
    };
  }, [setAudioState, setSignal, setStatus]);

  const handleAcknowledgeSilence = () => {
    alarmAudio.stopAlarmBeep();
    setRealSpikeModalOpen(false);
  };

  const handleRunBackendPipeline = async () => {
    if (!signal) return;
    if (!user || !['policymaker', 'water_manager', 'researcher'].includes(user.role)) {
      setAuthModalOpen(true);
      return;
    }

    setIngestPending(true);
    setIngestFeedback(null);
    try {
      const now = Date.now();
      const iso = (offsetHours: number) => new Date(now + offsetHours * 3600_000).toISOString();
      const readings = [
        {
          station_code: signal.station_code,
          timestamp: iso(-12),
          water_level_depth_m: 15.8,
          discharge_lps: 4.5,
          rainfall_mm: 0.0,
          source: 'firebase_rtdb_live',
        },
        {
          station_code: signal.station_code,
          timestamp: iso(-6),
          water_level_depth_m: 18.2,
          discharge_lps: 6.8,
          rainfall_mm: 0.0,
          source: 'firebase_rtdb_live',
        },
        {
          station_code: signal.station_code,
          timestamp: signal.triggered_at || iso(0),
          water_level_depth_m: signal.water_level_depth_m,
          discharge_lps: signal.discharge_lps,
          rainfall_mm: signal.rainfall_mm ?? 0.0,
          source: 'firebase_rtdb_live',
        },
      ];

      const res = await apiFetch<{
        downstream?: Array<{
          station_code: string;
          risk_level: string;
          ticket?: { ticket_code: string } | null;
        }>;
        total_latency_ms?: number;
      }>('/telemetry/ingest', {
        method: 'POST',
        body: JSON.stringify({
          readings,
          source: 'firebase_apk_live',
          run_downstream_pipeline: true,
        }),
      });

      const entry = res.downstream?.[0];
      setSelectedStationCode(signal.station_code);
      setIngestFeedback(
        entry?.ticket?.ticket_code
          ? `Pipeline complete in ${res.total_latency_ms ?? 0} ms — Risk: ${entry.risk_level} · Ticket ${entry.ticket.ticket_code} dispatched.`
          : `Telemetry ingested (${res.total_latency_ms ?? 0} ms) — Risk: ${entry?.risk_level ?? 'UPDATED'}.`
      );
      void queryClient.invalidateQueries();
    } catch (err) {
      setIngestFeedback(err instanceof Error ? err.message : 'Backend telemetry ingestion failed.');
    } finally {
      setIngestPending(false);
    }
  };

  const handleOpenCrisisCommand = () => {
    if (signal?.station_code) {
      setSelectedStationCode(signal.station_code);
    }
    if (user?.role === 'field_officer') {
      setActivePage('field-operations');
    } else if (user?.role === 'researcher') {
      setActivePage('sensor-qc');
    } else {
      setActivePage('crisis-command');
    }
    setRealSpikeModalOpen(false);
  };

  const handleResetToNormal = async () => {
    try {
      await pushFirebaseSignal('normal', signal?.station_code ?? 'NGP-NAG-01', 'web_dashboard');
      alarmAudio.stopAlarmBeep();
      setRealSpikeModalOpen(false);
      setFakeSpikeBannerOpen(false);
    } catch {
      // Stream indicator surfaces connectivity state
    }
  };

  return (
    <>
      {/* Fake Spike Non-Crisis Quarantine Notification */}
      {fakeSpikeBannerOpen && signal?.mode === 'fake_spike' && (
        <div
          ref={fakeToastRef}
          role="status"
          aria-live="polite"
          className="fixed bottom-5 right-5 z-50 max-w-md w-full bg-[#0F172A]/95 backdrop-blur-xl border border-[#FBBF24]/40 border-l-4 border-l-[#FBBF24] rounded-xl shadow-[0_18px_40px_-12px_rgba(0,0,0,0.6)] p-4 text-[#E2E8F0]"
        >
          <div className="flex items-start gap-3">
            <div className="p-2 rounded-lg bg-[#FBBF24]/15 border border-[#FBBF24]/30 text-[#FBBF24] shrink-0">
              <ShieldAlert className="h-5 w-5" />
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-bold uppercase tracking-wider text-[#FBBF24]">
                  Fake Spike Detected · Sensor Fault Filtered
                </span>
                <button
                  onClick={() => setFakeSpikeBannerOpen(false)}
                  className="text-[#94A3B8] hover:text-[#F8FAFC] p-0.5 rounded"
                  aria-label="Dismiss fake spike alert"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <p className="text-sm font-semibold mt-1 text-[#F8FAFC]">
                Station {signal.station_code}: Isolated spike ({signal.water_level_depth_m} m_bgl) quarantined
              </p>
              <p className="text-xs text-slate-600 mt-1 leading-relaxed">
                Excluded from 7d/1m/6m forecasting and aquifer crisis triggers. No groundwater alarm sounded.
              </p>
              <div className="mt-3 flex items-center justify-between gap-2 text-[11px] text-slate-500">
                <span className="truncate font-mono">
                  {signal.source || 'RTDB'} · {new Date(signal.triggered_at).toLocaleTimeString()}
                </span>
                <button
                  onClick={handleResetToNormal}
                  className="px-2.5 py-1 rounded-md bg-amber-50 border border-amber-200 font-semibold text-amber-900 hover:bg-amber-100 shrink-0 transition-colors"
                >
                  Clear to Normal
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Normal Mode Restored Notification */}
      {normalToastOpen && signal?.mode === 'normal' && (
        <div
          ref={normalToastRef}
          role="status"
          aria-live="polite"
          className="fixed bottom-5 right-5 z-50 max-w-md w-full bg-[#0F172A]/95 backdrop-blur-xl border border-[#34D399]/35 border-l-4 border-l-[#34D399] rounded-xl shadow-[0_16px_36px_-12px_rgba(0,0,0,0.6)] p-4 text-[#E2E8F0]"
        >
          <div className="flex items-start gap-3">
            <div className="p-1.5 rounded-lg bg-[#34D399]/15 border border-[#34D399]/35 text-[#34D399] shrink-0">
              <CheckCircle2 className="h-4 w-4" />
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-[#34D399]">
                  Normal Mode Active
                </span>
                <button
                  onClick={() => setNormalToastOpen(false)}
                  className="text-[#94A3B8] hover:text-[#F8FAFC] rounded p-0.5"
                  aria-label="Close normal notice"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <p className="text-xs text-[#CBD5E1] mt-1 leading-relaxed">
                Station <strong className="text-[#38BDF8]">{signal.station_code}</strong> telemetry normalized (
                <span className="font-mono tabular-nums">{signal.water_level_depth_m} m_bgl</span> ·{' '}
                <span className="font-mono tabular-nums">{signal.discharge_lps} L/s</span>). Alarms cleared.
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Real Spike Emergency Crisis Modal Popup + Audible Alarm Controls */}
      {realSpikeModalOpen && signal?.mode === 'real_spike' && (
        <div
          ref={modalBackdropRef}
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="real-spike-modal-title"
          className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-[2px] flex items-center justify-center p-4"
        >
          <div
            ref={modalCardRef}
            className="max-w-lg w-full bg-[#0F172A]/95 backdrop-blur-xl rounded-2xl border border-[#EF4444]/40 shadow-[0_28px_70px_-14px_rgba(239,68,68,0.35)] overflow-hidden text-[#E2E8F0]"
          >
            <div className="bg-[#DC2626] px-5 py-4 text-[#F8FAFC] flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-xl bg-white/15">
                  <AlertOctagon className="h-6 w-6 text-white" />
                </div>
                <div>
                  <div className="text-[10px] font-bold uppercase tracking-[0.12em] text-red-100 flex items-center gap-1.5">
                    <Radio className="h-3 w-3" />
                    Live Firebase RTDB Crisis Breach
                  </div>
                  <h2 id="real-spike-modal-title" className="text-lg font-extrabold tracking-tight">
                    REAL SPIKE DETECTED — TAKE ACTION
                  </h2>
                </div>
              </div>
              <button
                onClick={handleAcknowledgeSilence}
                className="p-1.5 rounded-lg hover:bg-white/15 text-white transition-colors"
                title="Acknowledge & silence alarm"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="p-5 space-y-4">
              {(!audioArmed || alarmMuted) && (
                <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 flex items-center justify-between gap-3">
                  <span className="text-xs font-medium text-amber-950">
                    {alarmMuted
                      ? 'Alarm audio is currently muted in browser.'
                      : 'Browser requires one click to unlock sound — tap to play alarm.'}
                  </span>
                  <button
                    onClick={() => {
                      alarmAudio.setMuted(false);
                      void alarmAudio.startAlarmBeep(signal.event_id);
                    }}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-red-600 text-white text-xs font-bold hover:bg-red-700 shrink-0 transition-colors"
                  >
                    <Volume2 className="h-3.5 w-3.5" />
                    Sound Siren
                  </button>
                </div>
              )}

              <p className="text-sm text-[#CBD5E1] leading-relaxed">
                Confirmed genuine rapid groundwater depletion reported on{' '}
                <strong className="text-[#38BDF8]">{signal.station_code}</strong>. Immediate operational triage and
                field verification required.
              </p>

              <div
                ref={modalMetricRef}
                className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 bg-[#1E293B]/65 border border-white/10 rounded-xl p-3"
              >
                <div className="bg-[#0F172A]/75 rounded-lg p-2.5 border border-white/10">
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-[#94A3B8]">Station</div>
                  <div className="text-sm font-bold text-[#38BDF8] mt-0.5 font-mono">{signal.station_code}</div>
                </div>
                <div className="bg-[#0F172A]/75 rounded-lg p-2.5 border border-[#EF4444]/35">
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-[#94A3B8]">Water Depth</div>
                  <div className="text-sm font-bold text-[#FCA5A5] mt-0.5 tabular-nums">
                    {signal.water_level_depth_m} m_bgl
                  </div>
                </div>
                <div className="bg-[#0F172A]/75 rounded-lg p-2.5 border border-white/10">
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-[#94A3B8]">Discharge</div>
                  <div className="text-sm font-bold text-[#F8FAFC] mt-0.5 tabular-nums">{signal.discharge_lps} L/s</div>
                </div>
                <div className="bg-[#0F172A]/75 rounded-lg p-2.5 border border-[#EF4444]/35">
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-[#94A3B8]">Alarm</div>
                  <div className="text-sm font-bold text-red-600 mt-0.5 flex items-center gap-1.5">
                    {alarmActive && !alarmMuted ? (
                      <>
                        <span className="inline-flex items-end gap-0.5 h-3">
                          <span className="w-0.5 h-3 bg-red-600 rounded-full aqua-eq-bar" />
                          <span
                            className="w-0.5 h-3 bg-red-600 rounded-full aqua-eq-bar"
                            style={{ animationDelay: '0.18s' }}
                          />
                          <span
                            className="w-0.5 h-3 bg-red-600 rounded-full aqua-eq-bar"
                            style={{ animationDelay: '0.35s' }}
                          />
                        </span>
                        SIREN
                      </>
                    ) : alarmMuted ? (
                      'MUTED'
                    ) : (
                      'TRIGGERED'
                    )}
                  </div>
                </div>
              </div>

              {ingestFeedback && (
                <div className="p-2.5 rounded-lg bg-teal-50 border border-teal-200 text-xs text-teal-900 font-medium">
                  {ingestFeedback}
                </div>
              )}

              <div className="flex flex-wrap items-center gap-2 pt-1">
                <button
                  onClick={handleAcknowledgeSilence}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#38BDF8] text-[#0F172A] text-xs font-bold hover:opacity-90 transition-opacity"
                >
                  <BellOff className="h-3.5 w-3.5" />
                  Acknowledge &amp; Silence Alarm
                </button>
                <button
                  onClick={handleRunBackendPipeline}
                  disabled={ingestPending}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#DC2626] text-[#F8FAFC] text-xs font-semibold hover:bg-[#B91C1C] disabled:opacity-60 transition-colors"
                >
                  <Zap className="h-3.5 w-3.5" />
                  {ingestPending ? 'Running 60s QC + Dispatch...' : 'Run 60s QC & Dispatch Ticket'}
                </button>
                <button
                  onClick={handleOpenCrisisCommand}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white text-slate-800 text-xs font-semibold hover:bg-slate-50 transition-colors"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  {user?.role === 'field_officer'
                    ? 'Assigned Inspections'
                    : user?.role === 'researcher'
                      ? 'Sensor QC Centre'
                      : 'Crisis Command Centre'}
                </button>
                <button
                  onClick={handleResetToNormal}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-teal-200 bg-teal-50 text-teal-900 text-xs font-semibold hover:bg-teal-100 ml-auto transition-colors"
                >
                  Reset Normal
                </button>
              </div>

              <div className="text-[11px] text-slate-400 flex items-center justify-between border-t border-slate-100 pt-2.5 font-mono">
                <span>Source: {signal.source || 'android_apk_controller'}</span>
                <span>{new Date(signal.triggered_at).toLocaleString()}</span>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
};
