import React, { useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import gsap from 'gsap';
import {
  AlertOctagon,
  BellOff,
  CheckCircle2,
  ClipboardCheck,
  ExternalLink,
  MapPin,
  MessageSquareWarning,
  Radio,
  ShieldAlert,
  Smartphone,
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
  fetchFirestoreReports,
  pushFirebaseSignal,
  subscribeFirebaseAndroidReports,
  subscribeFirebaseLatestReport,
  subscribeFirebaseLiveSignal,
  updateAndroidReportStatus,
  type AndroidCitizenReport,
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
  const activeReportPopup = useFirebaseSignalStore((s) => s.activeReportPopup);
  const latestReport = useFirebaseSignalStore((s) => s.latestReport);
  const setSignal = useFirebaseSignalStore((s) => s.setSignal);
  const setStatus = useFirebaseSignalStore((s) => s.setStatus);
  const setAudioState = useFirebaseSignalStore((s) => s.setAudioState);
  const setLatestReport = useFirebaseSignalStore((s) => s.setLatestReport);
  const mergeAndroidReports = useFirebaseSignalStore((s) => s.mergeAndroidReports);
  const setActiveReportPopup = useFirebaseSignalStore((s) => s.setActiveReportPopup);
  const setHighlightedReportId = useFirebaseSignalStore((s) => s.setHighlightedReportId);
  const setSseConnected = useFirebaseSignalStore((s) => s.setSseConnected);
  const pushTransmission = useFirebaseSignalStore((s) => s.pushTransmission);

  const [realSpikeModalOpen, setRealSpikeModalOpen] = useState(false);
  const [fakeSpikeBannerOpen, setFakeSpikeBannerOpen] = useState(false);
  const [normalToastOpen, setNormalToastOpen] = useState(false);
  const [ingestPending, setIngestPending] = useState(false);
  const [ingestFeedback, setIngestFeedback] = useState<string | null>(null);
  const [reportActionPending, setReportActionPending] = useState(false);

  const lastEventIdRef = useRef<string | null>(null);
  const hasInitialFrameRef = useRef(false);
  const lastReportEventIdRef = useRef<string | null>(null);
  const hasInitialReportFrameRef = useRef(false);
  const syncedReportIdsRef = useRef<Set<string>>(new Set());
  const normalTimerRef = useRef<number | null>(null);

  const modalBackdropRef = useRef<HTMLDivElement>(null);
  const modalCardRef = useRef<HTMLDivElement>(null);
  const reportBackdropRef = useRef<HTMLDivElement>(null);
  const reportCardRef = useRef<HTMLDivElement>(null);
  const modalMetricRef = useRef<HTMLDivElement>(null);
  const fakeToastRef = useRef<HTMLDivElement>(null);
  const normalToastRef = useRef<HTMLDivElement>(null);

  useGsapModalPop(Boolean(activeReportPopup), reportBackdropRef, reportCardRef);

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

  useEffect(() => {
    const syncToBackend = async (rep: AndroidCitizenReport) => {
      if (syncedReportIdsRef.current.has(rep.report_id)) return;
      syncedReportIdsRef.current.add(rep.report_id);
      try {
        await apiFetch('/governance/android-reports', {
          method: 'POST',
          body: JSON.stringify({
            report_id: rep.report_id,
            activityType: rep.activityType,
            description: rep.description,
            gpsLocation: rep.gpsLocation,
            latitude: rep.latitude,
            longitude: rep.longitude,
            imageUrl: rep.imageUrl || '',
            reporter: rep.reporter || 'Mobile Citizen',
            status: rep.status,
            severity: rep.severity || 'MODERATE',
            submittedAt: rep.submittedAt,
          }),
        });
        void queryClient.invalidateQueries({ queryKey: ['android-reports'] });
        void queryClient.invalidateQueries({ queryKey: ['policymaker-brief'] });
        void queryClient.invalidateQueries({ queryKey: ['alerts'] });
      } catch {
        syncedReportIdsRef.current.delete(rep.report_id);
      }
    };

    const unsubLatestReport = subscribeFirebaseLatestReport((nextReport) => {
      setLatestReport(nextReport);
      if (!nextReport) return;

      mergeAndroidReports([nextReport]);
      void syncToBackend(nextReport);

      const isNew = nextReport.event_id !== lastReportEventIdRef.current;
      const isFirst = !hasInitialReportFrameRef.current;
      hasInitialReportFrameRef.current = true;
      lastReportEventIdRef.current = nextReport.event_id;

      const dismissedId =
        typeof window !== 'undefined' ? sessionStorage.getItem('aqua_dismissed_report_id') : null;
      const shouldPopup =
        (isNew && !isFirst) ||
        (nextReport.status === 'PENDING' && dismissedId !== nextReport.event_id);

      if (shouldPopup) {
        setActiveReportPopup(nextReport);
      }
    });

    const unsubReportsMap = subscribeFirebaseAndroidReports((reports) => {
      if (reports.length > 0) {
        mergeAndroidReports(reports);
        reports.slice(0, 5).forEach((r) => {
          void syncToBackend(r);
        });
      }
    });

    void fetchFirestoreReports().then((fsReports) => {
      if (fsReports.length > 0) {
        mergeAndroidReports(fsReports);
        fsReports.slice(0, 5).forEach((r) => {
          void syncToBackend(r);
        });
      }
    });

    const fsTimer = window.setInterval(() => {
      void fetchFirestoreReports().then((fsReports) => {
        if (fsReports.length > 0) {
          mergeAndroidReports(fsReports);
        }
      });
    }, 15_000);

    return () => {
      unsubLatestReport();
      unsubReportsMap();
      window.clearInterval(fsTimer);
    };
  }, [mergeAndroidReports, queryClient, setActiveReportPopup, setLatestReport]);

  // Global Backend SSE Stream (/api/v1/events/stream) for real-time cross-dashboard CRUD transmission
  useEffect(() => {
    if (typeof window === 'undefined' || typeof EventSource === 'undefined') return;
    let es: EventSource | null = null;
    try {
      es = new EventSource('/api/v1/events/stream');
      es.addEventListener('connected', () => setSseConnected(true));
      es.addEventListener('transmission', ((ev: MessageEvent) => {
        setSseConnected(true);
        try {
          const parsed = JSON.parse(ev.data);
          pushTransmission(parsed);
          void queryClient.invalidateQueries();
        } catch {
          // ignore malformed SSE frame
        }
      }) as EventListener);
      es.onerror = () => setSseConnected(false);
    } catch {
      setSseConnected(false);
    }
    return () => {
      setSseConnected(false);
      es?.close();
    };
  }, [pushTransmission, queryClient, setSseConnected]);

  const dismissReportPopup = () => {
    if (activeReportPopup && typeof window !== 'undefined') {
      sessionStorage.setItem('aqua_dismissed_report_id', activeReportPopup.event_id);
    }
    setActiveReportPopup(null);
  };

  const handleReportStatusFromPopup = async (nextStatus: 'INVESTIGATING' | 'VERIFIED' | 'RESOLVED') => {
    if (!activeReportPopup) return;
    setReportActionPending(true);
    try {
      await updateAndroidReportStatus(
        activeReportPopup.report_id,
        nextStatus,
        latestReport?.report_id === activeReportPopup.report_id
      );
      if (user && ['policymaker', 'water_manager', 'field_officer'].includes(user.role)) {
        await apiFetch(`/governance/android-reports/${encodeURIComponent(activeReportPopup.report_id)}/status`, {
          method: 'PATCH',
          body: JSON.stringify({ status: nextStatus }),
        }).catch(() => undefined);
      }
      const updated = { ...activeReportPopup, status: nextStatus };
      mergeAndroidReports([updated]);
      setActiveReportPopup(updated);
      void queryClient.invalidateQueries({ queryKey: ['android-reports'] });
      void queryClient.invalidateQueries({ queryKey: ['policymaker-brief'] });
    } finally {
      setReportActionPending(false);
    }
  };

  const handleOpenPolicyCheckerFromReport = () => {
    if (activeReportPopup) {
      setHighlightedReportId(activeReportPopup.report_id);
    }
    dismissReportPopup();
    setActivePage('overview');
  };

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
          className="fixed bottom-5 right-5 z-50 max-w-md w-full bg-white border border-[#FED7AA] border-l-4 border-l-[#F97316] rounded-2xl shadow-[0_18px_40px_-12px_rgba(249,115,22,0.22)] p-4 text-[#111116]"
        >
          <div className="flex items-start gap-3">
            <div className="p-2 rounded-xl bg-[#FFF7ED] border border-[#FED7AA] text-[#EA580C] shrink-0">
              <ShieldAlert className="h-5 w-5" />
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-bold uppercase tracking-wider text-[#EA580C]">
                  Fake Spike Detected · Sensor Fault Filtered
                </span>
                <button
                  onClick={() => setFakeSpikeBannerOpen(false)}
                  className="text-[#8C858E] hover:text-[#111116] p-0.5 rounded"
                  aria-label="Dismiss fake spike alert"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <p className="text-sm font-semibold mt-1 text-[#111116]">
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
          className="fixed bottom-5 right-5 z-50 max-w-md w-full bg-white border border-[#A7F3D0] border-l-4 border-l-[#10B981] rounded-2xl shadow-[0_16px_36px_-12px_rgba(16,185,129,0.18)] p-4 text-[#111116]"
        >
          <div className="flex items-start gap-3">
            <div className="p-1.5 rounded-xl bg-[#ECFDF5] border border-[#A7F3D0] text-[#059669] shrink-0">
              <CheckCircle2 className="h-4 w-4" />
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-[#059669]">
                  Normal Mode Active
                </span>
                <button
                  onClick={() => setNormalToastOpen(false)}
                  className="text-[#8C858E] hover:text-[#111116] rounded p-0.5"
                  aria-label="Close normal notice"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <p className="text-xs text-[#524E57] mt-1 leading-relaxed">
                Station <strong className="text-[#111116]">{signal.station_code}</strong> telemetry normalized (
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
            className="max-w-lg w-full bg-white rounded-3xl border border-[#FECDD3] shadow-[0_28px_70px_-14px_rgba(225,29,72,0.32)] overflow-hidden text-[#111116]"
          >
            <div className="bg-[#0E0E12] px-5 py-4 text-white flex items-center justify-between border-b-2 border-[#EC4899]">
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

              <p className="text-sm text-[#524E57] leading-relaxed">
                Confirmed genuine rapid groundwater depletion reported on{' '}
                <strong className="text-[#111116]">{signal.station_code}</strong>. Immediate operational triage and
                field verification required.
              </p>

              <div
                ref={modalMetricRef}
                className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 bg-[#FDF7F9] border border-[#ECE2E7] rounded-2xl p-3"
              >
                <div className="bg-white rounded-xl p-2.5 border border-[#ECE2E7]">
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-[#8C858E]">Station</div>
                  <div className="text-sm font-bold text-[#111116] mt-0.5 font-mono">{signal.station_code}</div>
                </div>
                <div className="bg-white rounded-xl p-2.5 border border-[#FECDD3]">
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-[#8C858E]">Water Depth</div>
                  <div className="text-sm font-bold text-[#BE123C] mt-0.5 tabular-nums">
                    {signal.water_level_depth_m} m_bgl
                  </div>
                </div>
                <div className="bg-white rounded-xl p-2.5 border border-[#ECE2E7]">
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-[#8C858E]">Discharge</div>
                  <div className="text-sm font-bold text-[#111116] mt-0.5 tabular-nums">{signal.discharge_lps} L/s</div>
                </div>
                <div className="bg-white rounded-xl p-2.5 border border-[#FECDD3]">
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-[#8C858E]">Alarm</div>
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
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-2xl bg-[#0E0E12] text-white text-xs font-semibold hover:bg-[#27272F] transition-colors"
                >
                  <BellOff className="h-3.5 w-3.5" />
                  Acknowledge &amp; Silence Alarm
                </button>
                <button
                  onClick={handleRunBackendPipeline}
                  disabled={ingestPending}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-2xl livo-gradient-btn text-xs font-semibold disabled:opacity-60"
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

      {/* Android Citizen Report / Complaint Popup Modal for Policy Checker Web Dashboard */}
      {activeReportPopup && (
        <div
          ref={reportBackdropRef}
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="android-report-modal-title"
          className="fixed inset-0 z-50 bg-slate-950/55 backdrop-blur-[2px] flex items-center justify-center p-4"
        >
          <div
            ref={reportCardRef}
            className="max-w-lg w-full bg-white rounded-3xl border border-[#DDD6FE] shadow-[0_28px_70px_-14px_rgba(139,92,246,0.32)] overflow-hidden text-[#111116]"
          >
            <div className="bg-[#0E0E12] px-5 py-4 text-white flex items-center justify-between border-b-2 border-[#EC4899]">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-xl bg-gradient-to-br from-[#8B5CF6] to-[#EC4899]">
                  <Smartphone className="h-5 w-5 text-white" />
                </div>
                <div>
                  <div className="text-[10px] font-bold uppercase tracking-[0.12em] text-pink-200 flex items-center gap-1.5">
                    <MessageSquareWarning className="h-3 w-3" />
                    Incoming Android Citizen Report / Complaint
                  </div>
                  <h2 id="android-report-modal-title" className="text-base font-extrabold tracking-tight">
                    {activeReportPopup.activityType}
                  </h2>
                </div>
              </div>
              <button
                onClick={dismissReportPopup}
                className="p-1.5 rounded-lg hover:bg-white/15 text-white transition-colors"
                aria-label="Dismiss citizen report popup"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#FDF2F8] border border-[#FBCFE8] font-bold text-[#9D174D]">
                  Severity: {activeReportPopup.severity || 'MODERATE'}
                </span>
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-50 border border-amber-200 font-bold text-amber-800">
                  Status: {activeReportPopup.status}
                </span>
              </div>

              <div className="p-3.5 rounded-2xl bg-[#FDF7F9] border border-[#ECE2E7] space-y-1.5">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-[#8C858E]">
                  Complaint Description
                </div>
                <p className="text-sm text-[#111116] leading-relaxed">
                  {activeReportPopup.description || 'Citizen submitted a water safety / drought complaint.'}
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
                <div className="p-2.5 rounded-xl border border-[#ECE2E7] bg-white">
                  <div className="text-[10px] font-semibold uppercase text-[#8C858E]">GPS Location</div>
                  <div className="font-mono text-[#111116] mt-0.5 flex items-center gap-1">
                    <MapPin className="h-3.5 w-3.5 text-[#EC4899] shrink-0" />
                    <span className="truncate">{activeReportPopup.gpsLocation}</span>
                  </div>
                </div>
                <div className="p-2.5 rounded-xl border border-[#ECE2E7] bg-white">
                  <div className="text-[10px] font-semibold uppercase text-[#8C858E]">Reporter &amp; Time</div>
                  <div className="font-medium text-[#111116] mt-0.5 truncate">
                    {activeReportPopup.reporter || 'Mobile Citizen'} ·{' '}
                    {new Date(activeReportPopup.submittedAt).toLocaleTimeString()}
                  </div>
                </div>
              </div>

              {activeReportPopup.imageUrl && (
                <a
                  href={activeReportPopup.imageUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="block rounded-2xl overflow-hidden border border-[#ECE2E7] hover:opacity-95 transition"
                >
                  <img
                    src={activeReportPopup.imageUrl}
                    alt="Android report evidence"
                    className="w-full max-h-44 object-cover"
                  />
                </a>
              )}

              <div className="flex flex-wrap items-center gap-2 pt-1">
                <button
                  onClick={handleOpenPolicyCheckerFromReport}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-2xl livo-gradient-btn text-xs font-semibold"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  Open Citizen Reports
                </button>
                {activeReportPopup.status !== 'RESOLVED' ? (
                  <>
                    <button
                      disabled={reportActionPending}
                      onClick={() => handleReportStatusFromPopup('INVESTIGATING')}
                      className="inline-flex items-center gap-1 px-3 py-2 rounded-xl border border-sky-300 bg-sky-50 text-sky-900 text-xs font-semibold hover:bg-sky-100 disabled:opacity-50"
                    >
                      Investigate
                    </button>
                    <button
                      disabled={reportActionPending}
                      onClick={() => handleReportStatusFromPopup('VERIFIED')}
                      className="inline-flex items-center gap-1 px-3 py-2 rounded-xl bg-teal-700 text-white text-xs font-semibold hover:bg-teal-800 disabled:opacity-50"
                    >
                      <ClipboardCheck className="h-3.5 w-3.5" />
                      Verify
                    </button>
                    <button
                      disabled={reportActionPending}
                      onClick={() => handleReportStatusFromPopup('RESOLVED')}
                      className="inline-flex items-center gap-1 px-3 py-2 rounded-xl bg-[#0E0E12] text-white text-xs font-semibold hover:bg-[#27272F] disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Resolve
                    </button>
                  </>
                ) : (
                  <span className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-bold">
                    <CheckCircle2 className="h-3.5 w-3.5" /> Resolved
                  </span>
                )}
                <button
                  disabled={reportActionPending}
                  onClick={dismissReportPopup}
                  className="inline-flex items-center gap-1 px-3 py-2 rounded-xl border border-slate-200 text-slate-700 text-xs font-semibold hover:bg-slate-50 ml-auto"
                >
                  Dismiss
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
};
