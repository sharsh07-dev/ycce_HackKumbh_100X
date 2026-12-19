import React, { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  CloudOff,
  Clock,
  MapPin,
  Navigation,
  RefreshCw,
  UploadCloud,
  Wifi,
  WifiOff,
  XCircle,
} from 'lucide-react';
import { apiFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import { tr } from '../../utils/i18n';
import type { TicketItem } from '../../types';

interface QueuedOfflineReport {
  local_id: string;
  ticket_id: string;
  ticket_code: string;
  gps_latitude: number;
  gps_longitude: number;
  gps_accuracy_m: number;
  observed_water_depth_m: number | null;
  pump_status: string;
  observations: string;
  action_taken: string;
  photo_paths: string[];
  inspection_timestamp: string;
  queued_at: string;
}

const OFFLINE_QUEUE_KEY = 'aquasentinel_offline_report_queue';

function readQueue(): QueuedOfflineReport[] {
  try {
    const raw = localStorage.getItem(OFFLINE_QUEUE_KEY);
    return raw ? (JSON.parse(raw) as QueuedOfflineReport[]) : [];
  } catch {
    return [];
  }
}

function writeQueue(q: QueuedOfflineReport[]) {
  try {
    localStorage.setItem(OFFLINE_QUEUE_KEY, JSON.stringify(q));
  } catch {
    // ignore storage errors
  }
}

function toLocalDateTimeInput(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export const FieldOperationsWorkbench: React.FC = () => {
  const qc = useQueryClient();
  const { user, token, uiLang } = useAppStore();
  const { data: tickets } = useQuery<TicketItem[]>({
    queryKey: ['tickets', user?.id],
    queryFn: () => apiFetch('/governance/tickets'),
    enabled: Boolean(user),
  });

  const canManage = user?.role === 'water_manager' || user?.role === 'policymaker';
  const { data: officers } = useQuery<any[]>({
    queryKey: ['field-officers'],
    queryFn: () => apiFetch('/auth/users?role=field_officer'),
    enabled: canManage,
  });

  const [taskFilter, setTaskFilter] = useState<'all' | 'pending' | 'in_progress' | 'completed'>('all');
  const [selectedTicketId, setSelectedTicketId] = useState<string>('');
  const [lat, setLat] = useState<string>('21.1286');
  const [lon, setLon] = useState<string>('79.0352');
  const [accuracyM, setAccuracyM] = useState<string>('7.5');
  const [inspectionTime, setInspectionTime] = useState<string>(() => toLocalDateTimeInput(new Date()));
  const [obsDepth, setObsDepth] = useState<string>('18.6');
  const [pumpStatus, setPumpStatus] = useState<string>('heavy_pumping');
  const [observations, setObservations] = useState<string>('Physical inspection confirmed high drawdown and continuous agricultural pumping.');
  const [actionTaken, setActionTaken] = useState<string>('Recorded manual tape measurement, geo-tagged wellhead photos, and briefed community water committee.');
  const [uploadedPhotos, setUploadedPhotos] = useState<Array<{ path: string; label: string }>>([]);
  const [simulateOffline, setSimulateOffline] = useState<boolean>(false);
  const [browserOnline, setBrowserOnline] = useState<boolean>(() => (typeof navigator !== 'undefined' ? navigator.onLine : true));
  const [offlineQueue, setOfflineQueue] = useState<QueuedOfflineReport[]>(() => readQueue());
  const [verifyFeedback, setVerifyFeedback] = useState<string>('GPS coordinates & manual depth verified against telemetry.');
  const [assignOfficerMap, setAssignOfficerMap] = useState<Record<string, string>>({});
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [syncing, setSyncing] = useState<boolean>(false);

  const isOffline = simulateOffline || !browserOnline;

  useEffect(() => {
    const onOnline = () => setBrowserOnline(true);
    const onOffline = () => setBrowserOnline(false);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, []);

  // Auto-select first ticket once loaded so WHY-assigned card is immediately populated
  useEffect(() => {
    if (!selectedTicketId && tickets && tickets.length > 0) {
      const first = tickets[0];
      setSelectedTicketId(first.id);
      setLat(first.latitude.toFixed(5));
      setLon(first.longitude.toFixed(5));
    }
  }, [tickets, selectedTicketId]);

  const selectedTicket = useMemo(
    () => (tickets || []).find((t) => t.id === selectedTicketId) || null,
    [tickets, selectedTicketId]
  );

  const ticketStatusMut = useMutation({
    mutationFn: ({ ticketId, status }: { ticketId: string; status: string }) =>
      apiFetch(`/governance/tickets/${ticketId}/status`, {
        method: 'POST',
        body: JSON.stringify({ status }),
      }),
    onSuccess: (r) => {
      setErrMsg(null);
      setStatusMsg(`Ticket ${r.ticket_code} status updated to ${r.status}.`);
      qc.invalidateQueries({ queryKey: ['tickets'] });
      qc.invalidateQueries({ queryKey: ['overview'] });
    },
    onError: (e: any) => setErrMsg(e.message),
  });

  const assignMut = useMutation({
    mutationFn: ({ ticketId, officerId }: { ticketId: string; officerId: string }) =>
      apiFetch(`/governance/tickets/${ticketId}/assign`, { method: 'POST', body: JSON.stringify({ officer_id: officerId }) }),
    onSuccess: () => {
      setErrMsg(null);
      setStatusMsg('Inspection task reassigned.');
      qc.invalidateQueries({ queryKey: ['tickets'] });
    },
    onError: (e: any) => setErrMsg(e.message),
  });

  const verifyMut = useMutation({
    mutationFn: ({ reportId, approved }: { reportId: string; approved: boolean }) =>
      apiFetch(`/governance/field-reports/${reportId}/verify`, {
        method: 'POST',
        body: JSON.stringify({
          approved,
          supervisor_feedback: verifyFeedback,
          outcome_status: approved ? 'MITIGATED' : 'MONITORING_ONGOING',
          extraction_reduction_achieved_pct: approved ? 22.0 : null,
        }),
      }),
    onSuccess: (r) => {
      setErrMsg(null);
      setStatusMsg(`Supervisor decision logged: ${r.report_status} (Ticket: ${r.ticket_status}).`);
      qc.invalidateQueries();
    },
    onError: (e: any) => setErrMsg(e.message),
  });

  const escalateMut = useMutation({
    mutationFn: (ticketId: string) =>
      apiFetch(`/governance/tickets/${ticketId}/escalate`, {
        method: 'POST',
        body: JSON.stringify({ reason: 'Escalated after field inspection confirmation of severe depletion.' }),
      }),
    onSuccess: (r) => {
      setErrMsg(null);
      setStatusMsg(`Ticket ${r.ticket_code} ESCALATED to ${r.risk_level}.`);
      qc.invalidateQueries();
    },
    onError: (e: any) => setErrMsg(e.message),
  });

  const syncServerDraftMut = useMutation({
    mutationFn: (reportId: string) =>
      apiFetch(`/governance/field-reports/${reportId}/sync`, { method: 'POST' }),
    onSuccess: (r) => {
      setErrMsg(null);
      setStatusMsg(`Offline server draft ${r.report_id.slice(0, 8)} synchronized.`);
      qc.invalidateQueries({ queryKey: ['tickets'] });
    },
    onError: (e: any) => setErrMsg(e.message),
  });

  const editFieldReportMut = useMutation({
    mutationFn: ({ reportId, depth, observations: obsText }: { reportId: string; depth?: number; observations?: string }) =>
      apiFetch(`/governance/field-reports/${reportId}`, {
        method: 'PATCH',
        body: JSON.stringify({
          observed_water_depth_m: depth,
          observations: obsText,
        }),
      }),
    onSuccess: () => {
      setErrMsg(null);
      setStatusMsg('Field inspection report updated and broadcast to all dashboards.');
      qc.invalidateQueries({ queryKey: ['tickets'] });
    },
    onError: (e: any) => setErrMsg(e.message),
  });

  const deleteFieldReportMut = useMutation({
    mutationFn: (reportId: string) =>
      apiFetch(`/governance/field-reports/${reportId}`, { method: 'DELETE' }),
    onSuccess: () => {
      setErrMsg(null);
      setStatusMsg('Field report deleted and synchronized across dashboards.');
      qc.invalidateQueries({ queryKey: ['tickets'] });
    },
    onError: (e: any) => setErrMsg(e.message),
  });

  function captureBrowserGps() {
    if (!navigator.geolocation) {
      setStatusMsg('Browser geolocation unavailable; retain/edit coordinates manually.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLat(pos.coords.latitude.toFixed(5));
        setLon(pos.coords.longitude.toFixed(5));
        setAccuracyM(pos.coords.accuracy ? pos.coords.accuracy.toFixed(1) : '10.0');
        setStatusMsg(`Captured GPS (${pos.coords.latitude.toFixed(5)}, ${pos.coords.longitude.toFixed(5)} ±${Math.round(pos.coords.accuracy || 10)}m).`);
      },
      () => setStatusMsg('Browser GPS permission denied; retaining station reference coordinates.')
    );
  }

  async function handlePhotoUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files || []);
    if (!files.length) return;
    if (isOffline || !token) {
      const offlinePhotos = files.map((f) => ({
        path: `offline_geotagged_${Date.now()}_${f.name}`,
        label: `${f.name} (geo-tagged offline @ ${lat},${lon})`,
      }));
      setUploadedPhotos((prev) => [...prev, ...offlinePhotos]);
      setStatusMsg(`Tagged ${files.length} photo(s) locally for offline queue sync.`);
      return;
    }

    const uploaded: Array<{ path: string; label: string }> = [];
    for (const file of files) {
      try {
        const fd = new FormData();
        fd.append('file', file);
        fd.append('gps_latitude', lat);
        fd.append('gps_longitude', lon);
        fd.append('captured_at', new Date(inspectionTime).toISOString());
        const res = await fetch('/api/v1/governance/photos/upload', {
          method: 'POST',
          headers: { Authorization: `Bearer ${token}` },
          body: fd,
        });
        if (!res.ok) throw new Error(`Photo upload failed (${res.status})`);
        const data = await res.json();
        uploaded.push({
          path: data.photo_path,
          label: `${data.filename} (${Math.round(data.size_bytes / 1024)} KB · GPS ${lat},${lon})`,
        });
      } catch {
        uploaded.push({
          path: `cached_${file.name}`,
          label: `${file.name} (queued fallback)`,
        });
      }
    }
    setUploadedPhotos((prev) => [...prev, ...uploaded]);
    setStatusMsg(`Attached ${uploaded.length} geo-tagged photo(s).`);
  }

  async function syncOfflineQueue() {
    const q = readQueue();
    if (!q.length) return;
    if (isOffline) {
      setErrMsg('Cannot sync while Offline Mode is active. Switch back online first.');
      return;
    }
    setSyncing(true);
    setErrMsg(null);
    const remaining: QueuedOfflineReport[] = [];
    let syncedCount = 0;

    for (const item of q) {
      try {
        await apiFetch(`/governance/tickets/${item.ticket_id}/field-report`, {
          method: 'POST',
          body: JSON.stringify({
            gps_latitude: item.gps_latitude,
            gps_longitude: item.gps_longitude,
            gps_accuracy_m: item.gps_accuracy_m,
            observed_water_depth_m: item.observed_water_depth_m,
            pump_status: item.pump_status,
            observations: item.observations,
            action_taken: item.action_taken,
            photo_paths: item.photo_paths,
            is_offline_draft: false,
            inspection_timestamp: item.inspection_timestamp,
          }),
        });
        syncedCount += 1;
      } catch {
        remaining.push(item);
      }
    }
    writeQueue(remaining);
    setOfflineQueue(remaining);
    setSyncing(false);
    if (syncedCount > 0) {
      setStatusMsg(`Synchronized ${syncedCount} offline inspection report(s) cleanly to database.`);
      qc.invalidateQueries({ queryKey: ['tickets'] });
      qc.invalidateQueries({ queryKey: ['overview'] });
    } else if (remaining.length) {
      setErrMsg('Sync failed; drafts remain safely stored locally.');
    }
  }

  // Auto-sync when connectivity returns and simulateOffline is false
  useEffect(() => {
    if (!isOffline && offlineQueue.length > 0 && user) {
      syncOfflineQueue();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOffline]);

  async function handleSubmitReport() {
    if (!selectedTicketId || !user) return;
    setErrMsg(null);
    const isoObs = new Date(inspectionTime).toISOString();
    const photoList = uploadedPhotos.length ? uploadedPhotos.map((p) => p.path) : [`geotag_${selectedTicket?.station_code || 'site'}_${Date.now()}.jpg`];

    const queueItem: QueuedOfflineReport = {
      local_id: `off_${Date.now()}`,
      ticket_id: selectedTicketId,
      ticket_code: selectedTicket?.ticket_code || selectedTicketId,
      gps_latitude: Number(lat),
      gps_longitude: Number(lon),
      gps_accuracy_m: Number(accuracyM) || 10.0,
      observed_water_depth_m: obsDepth ? Number(obsDepth) : null,
      pump_status: pumpStatus,
      observations,
      action_taken: actionTaken,
      photo_paths: photoList,
      inspection_timestamp: isoObs,
      queued_at: new Date().toISOString(),
    };

    if (isOffline) {
      const next = [...readQueue(), queueItem];
      writeQueue(next);
      setOfflineQueue(next);
      setStatusMsg(`Offline Mode: Saved inspection report for ${queueItem.ticket_code} to local sync queue (${next.length} pending).`);
      return;
    }

    try {
      const res = await apiFetch(`/governance/tickets/${selectedTicketId}/field-report`, {
        method: 'POST',
        body: JSON.stringify({
          gps_latitude: queueItem.gps_latitude,
          gps_longitude: queueItem.gps_longitude,
          gps_accuracy_m: queueItem.gps_accuracy_m,
          observed_water_depth_m: queueItem.observed_water_depth_m,
          pump_status: queueItem.pump_status,
          observations: queueItem.observations,
          action_taken: queueItem.action_taken,
          photo_paths: queueItem.photo_paths,
          is_offline_draft: false,
          inspection_timestamp: queueItem.inspection_timestamp,
        }),
      });
      setStatusMsg(`Submitted geo-tagged inspection report ${res.report_id.slice(0, 8)} (${res.supervisor_status}).`);
      setUploadedPhotos([]);
      qc.invalidateQueries({ queryKey: ['tickets'] });
    } catch (e: any) {
      // Network failure fallback -> store locally in offline queue cleanly
      if (String(e?.message || '').toLowerCase().includes('fetch') || !navigator.onLine) {
        const next = [...readQueue(), queueItem];
        writeQueue(next);
        setOfflineQueue(next);
        setStatusMsg(`Network unreachable — cached report in offline sync queue (${next.length} queued).`);
      } else {
        setErrMsg(e.message || 'Submission failed');
      }
    }
  }

  const filteredTickets = (tickets || []).filter((t) => {
    const st = t.status.toUpperCase();
    if (taskFilter === 'pending') return st === 'OPEN' || st === 'ASSIGNED' || st === 'PENDING';
    if (taskFilter === 'in_progress') return st === 'IN_PROGRESS';
    if (taskFilter === 'completed') return st === 'COMPLETED' || st === 'REPORT_SUBMITTED' || st === 'CLOSED';
    return true;
  });

  return (
    <div className="space-y-5">
      {/* Header + Offline Sync Status Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-[#111116]">{tr('fieldTitle', uiLang)}</h1>
          <p className="text-xs text-slate-600">
            {tr('fieldSub', uiLang)}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded border font-medium ${
              isOffline ? 'bg-amber-50 border-amber-300 text-amber-900' : 'bg-teal-50 border-teal-200 text-teal-800'
            }`}
          >
            {isOffline ? <WifiOff className="h-3.5 w-3.5" /> : <Wifi className="h-3.5 w-3.5" />}
            {isOffline ? 'Offline Queue Mode Active' : 'Online · Auto-Sync Active'}
          </span>

          <button
            onClick={() => setSimulateOffline((v) => !v)}
            className="px-2.5 py-1.5 rounded border border-slate-300 bg-white hover:bg-slate-50 font-medium text-[#111116]"
          >
            {simulateOffline ? 'Go Back Online' : 'Simulate Offline Mode'}
          </button>

          {offlineQueue.length > 0 && (
            <button
              disabled={isOffline || syncing}
              onClick={syncOfflineQueue}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-teal-700 text-white font-medium disabled:opacity-40"
            >
              <UploadCloud className="h-3.5 w-3.5" />
              {syncing ? 'Syncing...' : `Sync Queued (${offlineQueue.length})`}
            </button>
          )}
        </div>
      </div>

      {!user && (
        <div className="p-4 bg-amber-50 border border-amber-200 rounded-lg text-xs text-amber-900">
          Sign in via the top role switcher as <strong>Field Officer</strong> (or <strong>Water Manager</strong>) to view assigned inspection tasks and submit GPS-tagged reports.
        </div>
      )}
      {statusMsg && <div className="p-3 bg-teal-50 border border-teal-200 rounded text-xs text-teal-900">{statusMsg}</div>}
      {errMsg && <div className="p-3 bg-red-50 border border-red-200 rounded text-xs text-red-700">{errMsg}</div>}

      {/* Task Status Filter Tabs */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: 'all', label: `All Tasks (${(tickets || []).length})` },
          { id: 'pending', label: `Pending (${(tickets || []).filter((t) => ['OPEN', 'ASSIGNED', 'PENDING'].includes(t.status)).length})` },
          { id: 'in_progress', label: `In Progress (${(tickets || []).filter((t) => t.status === 'IN_PROGRESS').length})` },
          { id: 'completed', label: `Completed / Closed (${(tickets || []).filter((t) => ['COMPLETED', 'REPORT_SUBMITTED', 'CLOSED'].includes(t.status)).length})` },
        ].map((f) => (
          <button
            key={f.id}
            onClick={() => setTaskFilter(f.id as any)}
            className={`px-3 py-1 rounded text-xs font-medium border ${
              taskFilter === f.id ? 'bg-[#0E0E12] text-white border-[#8B5CF6]' : 'bg-white text-slate-600 border-slate-300'
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Left Column: Assigned Tasks with Location, Why Assigned & Status Controls */}
        <div className="space-y-3">
          {filteredTickets.map((t) => {
            const isSel = selectedTicketId === t.id;
            const chosenOff = assignOfficerMap[t.id] || t.assigned_officer?.id || (officers?.[0]?.id ?? '');
            return (
              <div
                key={t.id}
                className={`bg-white rounded-lg p-4 space-y-2.5 border ${
                  isSel ? 'border-[#8B5CF6] ring-1 ring-[#8B5CF6]' : 'border-slate-200'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold text-[#111116]">{t.ticket_code}</span>
                      {t.station_code && <span className="text-[11px] font-medium text-teal-800">{t.station_code}</span>}
                    </div>
                    <div className="text-xs text-slate-700 flex items-center gap-1 mt-0.5 font-medium">
                      <MapPin className="h-3.5 w-3.5 text-teal-700 shrink-0" />
                      {t.location_label} · GPS ({t.latitude.toFixed(4)}, {t.longitude.toFixed(4)})
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="px-2 py-0.5 rounded bg-red-50 text-red-700 border border-red-200 text-[10px] font-semibold">
                      {t.risk_level}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-800 text-[10px] font-semibold">{t.status}</span>
                  </div>
                </div>

                {/* Why Inspection Was Assigned */}
                <div className="p-2.5 bg-slate-50 border border-slate-200 rounded text-xs space-y-1">
                  <div className="font-semibold text-[#111116]">
                    Why Inspection Assigned {t.alert_category ? `(${t.alert_category})` : ''}:
                  </div>
                  {t.alert_title && <div className="text-slate-800 font-medium">{t.alert_title}</div>}
                  <div className="text-slate-600">{t.evidence_summary}</div>
                  <div className="text-[11px] text-teal-800">
                    <strong>Recommended Field Action:</strong> {t.recommended_intervention}
                  </div>
                  {t.latest_valid_depth_m !== null && t.latest_valid_depth_m !== undefined && (
                    <div className="text-[11px] text-slate-500">
                      Latest Validated Telemetry: <strong>{t.latest_valid_depth_m} m_bgl</strong> · Aquifer: {t.aquifer_type || 'N/A'}
                    </div>
                  )}
                </div>

                <div className="text-[11px] text-slate-500">
                  Assigned Officer: <strong>{t.assigned_officer?.full_name || 'Unassigned'}</strong> · SLA:{' '}
                  {t.sla_deadline.slice(0, 16).replace('T', ' ')}
                </div>

                {/* Action Controls: Select, Navigation, Status Progress (Pending / In Progress / Completed) */}
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    onClick={() => {
                      setSelectedTicketId(t.id);
                      setLat(t.latitude.toFixed(5));
                      setLon(t.longitude.toFixed(5));
                    }}
                    className="px-2.5 py-1 rounded bg-[#0E0E12] text-white text-[11px] font-medium"
                  >
                    {isSel ? 'Selected for Report' : 'Inspect & Report'}
                  </button>

                  <a
                    href={`https://www.openstreetmap.org/?mlat=${t.latitude}&mlon=${t.longitude}#map=15/${t.latitude}/${t.longitude}`}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 text-[11px] text-slate-700 hover:bg-slate-50"
                  >
                    <Navigation className="h-3 w-3 text-teal-700" /> OSM Map
                  </a>

                  <a
                    href={`https://www.google.com/maps/dir/?api=1&destination=${t.latitude},${t.longitude}`}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 text-[11px] text-slate-700 hover:bg-slate-50"
                  >
                    <Navigation className="h-3 w-3" /> Directions
                  </a>

                  {t.status !== 'CLOSED' && user && (
                    <div className="inline-flex items-center gap-1 ml-auto">
                      {[
                        { s: 'PENDING', label: 'Pending' },
                        { s: 'IN_PROGRESS', label: 'In Progress' },
                        { s: 'COMPLETED', label: 'Completed' },
                      ].map((btn) => (
                        <button
                          key={btn.s}
                          onClick={() => ticketStatusMut.mutate({ ticketId: t.id, status: btn.s })}
                          className={`px-2 py-0.5 rounded border text-[10px] font-semibold ${
                            t.status === btn.s
                              ? 'bg-teal-700 text-white border-teal-700'
                              : 'bg-white text-slate-600 border-slate-300 hover:bg-slate-50'
                          }`}
                        >
                          {btn.label}
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                {/* Manager/Policymaker Officer Reassignment */}
                {canManage && t.status !== 'CLOSED' && officers && officers.length > 0 && (
                  <div className="flex items-center gap-2 pt-1.5 border-t border-slate-100 text-xs">
                    <select
                      value={chosenOff}
                      onChange={(e) => setAssignOfficerMap((prev) => ({ ...prev, [t.id]: e.target.value }))}
                      className="px-2 py-1 border border-slate-300 rounded text-[11px] bg-white"
                    >
                      {officers.map((o) => (
                        <option key={o.id} value={o.id}>
                          {o.full_name}
                        </option>
                      ))}
                    </select>
                    <button
                      onClick={() => assignMut.mutate({ ticketId: t.id, officerId: chosenOff })}
                      className="px-2 py-1 rounded border border-slate-300 bg-white text-[11px] font-medium hover:bg-slate-50"
                    >
                      Assign Officer
                    </button>
                    {t.status !== 'ESCALATED' && (
                      <button
                        onClick={() => escalateMut.mutate(t.id)}
                        className="inline-flex items-center gap-1 ml-auto px-2 py-1 rounded bg-red-600 text-white text-[11px] font-medium"
                      >
                        <AlertTriangle className="h-3 w-3" /> Escalate
                      </button>
                    )}
                  </div>
                )}

                {/* Submitted Field Reports + Supervisor Verification */}
                {t.field_reports?.map((fr) => (
                  <div key={fr.id} className="mt-2 p-2.5 bg-slate-50 border border-slate-200 rounded text-xs space-y-1.5">
                    <div className="flex flex-wrap justify-between gap-2 font-semibold">
                      <span>
                        Report @ {fr.submitted_at.slice(0, 16).replace('T', ' ')} · GPS ({fr.gps_latitude.toFixed(4)}, {fr.gps_longitude.toFixed(4)})
                      </span>
                      <span className="text-teal-700">{fr.supervisor_status}</span>
                    </div>
                    <div className="text-slate-700">
                      Tape Depth: <strong>{fr.observed_water_depth_m ?? '—'} m</strong> · Pump: {fr.pump_status} · {fr.observations}
                    </div>
                    {user && (
                      <div className="flex flex-wrap items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => {
                            const nextObs = window.prompt('Update field observations:', fr.observations);
                            if (nextObs !== null && nextObs.trim()) {
                              editFieldReportMut.mutate({ reportId: fr.id, observations: nextObs.trim() });
                            }
                          }}
                          className="px-2 py-0.5 rounded border border-slate-300 bg-white text-[10px] font-medium text-slate-700 hover:bg-slate-100"
                        >
                          Edit Report
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            if (window.confirm('Delete this field inspection report?')) {
                              deleteFieldReportMut.mutate(fr.id);
                            }
                          }}
                          className="px-2 py-0.5 rounded border border-red-200 bg-white text-[10px] font-medium text-red-700 hover:bg-red-50"
                        >
                          Delete
                        </button>
                      </div>
                    )}
                    {fr.photo_paths?.length > 0 && (
                      <div className="text-[11px] text-slate-500">
                        Geo-tagged Photos ({fr.photo_paths.length}): {fr.photo_paths.join(', ')}
                      </div>
                    )}
                    {fr.is_offline_draft && (
                      <button
                        onClick={() => syncServerDraftMut.mutate(fr.id)}
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-600 text-white text-[11px]"
                      >
                        <RefreshCw className="h-3 w-3" /> Sync Draft
                      </button>
                    )}
                    {fr.supervisor_status === 'PENDING_VERIFICATION' && canManage && (
                      <div className="flex flex-wrap gap-2 pt-1">
                        <input
                          value={verifyFeedback}
                          onChange={(e) => setVerifyFeedback(e.target.value)}
                          className="flex-1 min-w-[160px] px-2 py-1 border border-slate-300 rounded text-xs bg-white"
                        />
                        <button
                          onClick={() => verifyMut.mutate({ reportId: fr.id, approved: true })}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-teal-700 text-white text-[11px] font-medium"
                        >
                          <CheckCircle2 className="h-3 w-3" /> Verify & Close
                        </button>
                        <button
                          onClick={() => verifyMut.mutate({ reportId: fr.id, approved: false })}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-amber-500 text-amber-800 text-[11px] font-medium"
                        >
                          <XCircle className="h-3 w-3" /> Reject
                        </button>
                      </div>
                    )}
                  </div>
                ))}

                {t.outcome && (
                  <div className="p-2 bg-teal-50 border border-teal-200 rounded text-[11px] text-teal-900">
                    <strong>Outcome Closed ({t.outcome.outcome_status}):</strong> {t.outcome.notes}
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* Right Column: Geo-Tagged Physical Inspection Report Form + Offline Queue */}
        <div className="space-y-4 h-fit">
          <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-[#111116]">Submit Physical Field Inspection Report</h2>
              <button
                onClick={captureBrowserGps}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 text-xs text-slate-700 hover:bg-slate-50"
              >
                <MapPin className="h-3 w-3 text-teal-700" /> Use Device GPS
              </button>
            </div>
            <div className="text-xs text-slate-600">
              Active Task:{' '}
              <strong className="text-[#111116]">
                {selectedTicket ? `${selectedTicket.ticket_code} (${selectedTicket.station_code || selectedTicket.location_label})` : 'Select a task on the left'}
              </strong>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block text-slate-600 mb-1">GPS Latitude</label>
                <input value={lat} onChange={(e) => setLat(e.target.value)} className="w-full px-2.5 py-1.5 border border-slate-300 rounded" />
              </div>
              <div>
                <label className="block text-slate-600 mb-1">GPS Longitude</label>
                <input value={lon} onChange={(e) => setLon(e.target.value)} className="w-full px-2.5 py-1.5 border border-slate-300 rounded" />
              </div>
              <div>
                <label className="block text-slate-600 mb-1 flex items-center gap-1">
                  <Clock className="h-3 w-3" /> Inspection Date & Time
                </label>
                <input
                  type="datetime-local"
                  value={inspectionTime}
                  onChange={(e) => setInspectionTime(e.target.value)}
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded"
                />
              </div>
              <div>
                <label className="block text-slate-600 mb-1">GPS Accuracy (m)</label>
                <input value={accuracyM} onChange={(e) => setAccuracyM(e.target.value)} className="w-full px-2.5 py-1.5 border border-slate-300 rounded" />
              </div>
              <div>
                <label className="block text-slate-600 mb-1">Manual Tape Depth (m_bgl)</label>
                <input value={obsDepth} onChange={(e) => setObsDepth(e.target.value)} className="w-full px-2.5 py-1.5 border border-slate-300 rounded" />
              </div>
              <div>
                <label className="block text-slate-600 mb-1">Pump / Well Condition</label>
                <select value={pumpStatus} onChange={(e) => setPumpStatus(e.target.value)} className="w-full px-2.5 py-1.5 border border-slate-300 rounded bg-white">
                  <option value="heavy_pumping">Heavy Agricultural / Industrial Pumping</option>
                  <option value="operational">Operational / Normal Seasonal Draw</option>
                  <option value="sensor_damaged">DWLR Sensor Siltation / Damage</option>
                  <option value="dry_well">Observation Well Dry / Desaturated</option>
                </select>
              </div>
            </div>

            <div className="text-xs">
              <label className="block text-slate-600 mb-1">Physical Field Findings & Aquifer Condition</label>
              <textarea value={observations} onChange={(e) => setObservations(e.target.value)} rows={2} className="w-full px-2.5 py-1.5 border border-slate-300 rounded" />
            </div>
            <div className="text-xs">
              <label className="block text-slate-600 mb-1">Immediate Action / Advisory Taken</label>
              <textarea value={actionTaken} onChange={(e) => setActionTaken(e.target.value)} rows={2} className="w-full px-2.5 py-1.5 border border-slate-300 rounded" />
            </div>

            {/* Geo-Tagged Photo Upload / Camera */}
            <div className="p-3 border border-dashed border-slate-300 rounded bg-slate-50/70 space-y-2 text-xs">
              <label className="flex items-center gap-2 font-medium text-[#111116] cursor-pointer">
                <Camera className="h-4 w-4 text-teal-700" />
                Capture / Attach Geo-Tagged Field Photographs
                <input type="file" accept="image/*" capture="environment" multiple onChange={handlePhotoUpload} className="hidden" />
                <span className="ml-auto px-2 py-0.5 rounded bg-white border border-slate-300 text-[11px]">Choose Photos</span>
              </label>
              {uploadedPhotos.length > 0 && (
                <ul className="space-y-1 text-[11px] text-teal-800">
                  {uploadedPhotos.map((p, idx) => (
                    <li key={idx}>• {p.label}</li>
                  ))}
                </ul>
              )}
            </div>

            <button
              disabled={!selectedTicketId || !user}
              onClick={handleSubmitReport}
              className="w-full py-2 rounded bg-[#0E0E12] text-white text-xs font-medium disabled:opacity-40"
            >
              {isOffline ? 'Save Report to Offline Queue' : 'Submit Geo-Tagged Inspection Report'}
            </button>
          </div>

          {/* Pending Offline Sync Queue Panel */}
          {offlineQueue.length > 0 && (
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 space-y-2 text-xs">
              <div className="flex items-center justify-between font-semibold text-amber-900">
                <span className="flex items-center gap-1.5">
                  <CloudOff className="h-4 w-4" /> Pending Offline Sync Queue ({offlineQueue.length})
                </span>
                <button
                  disabled={isOffline || syncing}
                  onClick={syncOfflineQueue}
                  className="px-2.5 py-1 rounded bg-[#0E0E12] text-white text-[11px] disabled:opacity-40"
                >
                  Sync Now
                </button>
              </div>
              {offlineQueue.map((item) => (
                <div key={item.local_id} className="p-2 bg-white border border-amber-200 rounded text-[11px] text-slate-700">
                  <strong>{item.ticket_code}</strong> · Depth {item.observed_water_depth_m ?? '—'}m · GPS ({item.gps_latitude.toFixed(4)}, {item.gps_longitude.toFixed(4)}) · Captured {item.inspection_timestamp.slice(0, 16).replace('T', ' ')}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
