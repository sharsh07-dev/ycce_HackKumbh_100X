import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  ClipboardCheck,
  Download,
  FileSpreadsheet,
  MapPin,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  XCircle,
} from 'lucide-react';
import { AnimatedNumber } from '../../components/AnimatedNumber';
import { apiFetch, downloadExportFile } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import type { AlertItem, TicketItem } from '../../types';
import { NagpurGisMap } from '../gis/NagpurGisMap';

type WmTab = 'jurisdiction' | 'alerts' | 'inspections';
type AlertFilter = 'all' | 'depletion' | 'fault' | 'unack' | 'escalated';
type TicketFilter = 'pending' | 'completed' | 'escalated' | 'all';

export const WaterManagerDesk: React.FC = () => {
  const qc = useQueryClient();
  const { user, setActivePage, setSelectedStationCode } = useAppStore();
  const [district, setDistrict] = useState<string>(user?.district || 'ALL');
  const [subTab, setSubTab] = useState<WmTab>('jurisdiction');
  const [alertFilter, setAlertFilter] = useState<AlertFilter>('all');
  const [ticketFilter, setTicketFilter] = useState<TicketFilter>('pending');
  const [selectedOfficerByStation, setSelectedOfficerByStation] = useState<Record<string, string>>({});
  const [selectedOfficerByTicket, setSelectedOfficerByTicket] = useState<Record<string, string>>({});
  const [reviewFeedback, setReviewFeedback] = useState<Record<string, string>>({});
  const [escalateReason, setEscalateReason] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const canAct = user?.role === 'water_manager' || user?.role === 'policymaker';

  const { data: ws } = useQuery({
    queryKey: ['water-manager-workspace', district],
    queryFn: () =>
      apiFetch(`/analytics/water-manager/workspace${district !== 'ALL' ? `?district=${encodeURIComponent(district)}` : ''}`),
  });
  const { data: alerts } = useQuery<AlertItem[]>({ queryKey: ['alerts'], queryFn: () => apiFetch('/governance/alerts') });
  const { data: tickets } = useQuery<TicketItem[]>({
    queryKey: ['tickets', user?.id],
    queryFn: () => apiFetch('/governance/tickets'),
    enabled: Boolean(user),
  });
  const { data: officers } = useQuery<any[]>({
    queryKey: ['field-officers'],
    queryFn: () => apiFetch('/auth/users?role=field_officer'),
    enabled: canAct,
  });

  const invalidateAll = () => {
    qc.invalidateQueries({ queryKey: ['water-manager-workspace'] });
    qc.invalidateQueries({ queryKey: ['alerts'] });
    qc.invalidateQueries({ queryKey: ['tickets'] });
    qc.invalidateQueries({ queryKey: ['overview'] });
    qc.invalidateQueries({ queryKey: ['gis-layers'] });
  };

  const ackMut = useMutation({
    mutationFn: (alertId: string) =>
      apiFetch(`/governance/alerts/${alertId}/acknowledge`, { method: 'POST', body: JSON.stringify({}) }),
    onSuccess: (r) => {
      setErr(null);
      setMsg(`Alert acknowledged (${r.previous_status} → ${r.status}).`);
      invalidateAll();
    },
    onError: (e: any) => setErr(e.message),
  });

  const verifyAlertMut = useMutation({
    mutationFn: ({ alertId, outcome }: { alertId: string; outcome: string }) =>
      apiFetch(`/governance/alerts/${alertId}/verify`, {
        method: 'POST',
        body: JSON.stringify({ verification_outcome: outcome, dispatch_ticket: outcome !== 'FALSE_ALARM' }),
      }),
    onSuccess: (r) => {
      setErr(null);
      setMsg(`Alert verified as ${r.verification_outcome} (Status: ${r.status}${r.ticket_code ? `, Ticket: ${r.ticket_code}` : ''}).`);
      invalidateAll();
    },
    onError: (e: any) => setErr(e.message),
  });

  const dispatchStationTaskMut = useMutation({
    mutationFn: ({ stationCode, officerId, risk }: { stationCode: string; officerId?: string; risk: string }) =>
      apiFetch('/governance/tickets', {
        method: 'POST',
        body: JSON.stringify({
          station_code: stationCode,
          officer_id: officerId || null,
          reason: `Regional Water Manager operational inspection for ${stationCode} (${risk})`,
          risk_level: risk === 'NORMAL' ? 'WATCH' : risk,
        }),
      }),
    onSuccess: (r) => {
      setErr(null);
      setMsg(`Inspection ticket ${r.ticket_code} created & assigned (${r.status}).`);
      invalidateAll();
    },
    onError: (e: any) => setErr(e.message),
  });

  const assignTicketMut = useMutation({
    mutationFn: ({ ticketId, officerId }: { ticketId: string; officerId: string }) =>
      apiFetch(`/governance/tickets/${ticketId}/assign`, {
        method: 'POST',
        body: JSON.stringify({ officer_id: officerId }),
      }),
    onSuccess: (r) => {
      setErr(null);
      setMsg(`Assigned ticket ${r.ticket_id.slice(0, 8)} to field officer.`);
      invalidateAll();
    },
    onError: (e: any) => setErr(e.message),
  });

  const verifyReportMut = useMutation({
    mutationFn: ({ reportId, approved, feedback }: { reportId: string; approved: boolean; feedback: string }) =>
      apiFetch(`/governance/field-reports/${reportId}/verify`, {
        method: 'POST',
        body: JSON.stringify({
          approved,
          supervisor_feedback: feedback || (approved ? 'Verified by Water Manager.' : 'Returned for field re-check.'),
          outcome_status: approved ? 'MITIGATED' : 'MONITORING_ONGOING',
        }),
      }),
    onSuccess: (r) => {
      setErr(null);
      setMsg(`Field report review saved: ${r.report_status} (Ticket status: ${r.ticket_status}).`);
      invalidateAll();
    },
    onError: (e: any) => setErr(e.message),
  });

  const escalateMut = useMutation({
    mutationFn: ({ ticketId, reason }: { ticketId: string; reason: string }) =>
      apiFetch(`/governance/tickets/${ticketId}/escalate`, {
        method: 'POST',
        body: JSON.stringify({ reason: reason || 'Critical drawdown escalation to District Nodal / State level', new_risk_level: 'EMERGENCY' }),
      }),
    onSuccess: (r) => {
      setErr(null);
      setMsg(`Case ${r.ticket_code} ESCALATED to ${r.risk_level} priority.`);
      invalidateAll();
    },
    onError: (e: any) => setErr(e.message),
  });

  const editAlertMut = useMutation({
    mutationFn: ({ alertId, risk_level, status }: { alertId: string; risk_level?: string; status?: string }) =>
      apiFetch(`/governance/alerts/${alertId}`, {
        method: 'PATCH',
        body: JSON.stringify({ risk_level, status }),
      }),
    onSuccess: () => {
      setErr(null);
      setMsg('Alert updated and synced across dashboards.');
      invalidateAll();
    },
    onError: (e: any) => setErr(e.message),
  });

  const deleteAlertMut = useMutation({
    mutationFn: (alertId: string) => apiFetch(`/governance/alerts/${alertId}`, { method: 'DELETE' }),
    onSuccess: () => {
      setErr(null);
      setMsg('Alert deleted and removed across dashboards.');
      invalidateAll();
    },
    onError: (e: any) => setErr(e.message),
  });

  const deleteTicketMut = useMutation({
    mutationFn: (ticketId: string) => apiFetch(`/governance/tickets/${ticketId}`, { method: 'DELETE' }),
    onSuccess: () => {
      setErr(null);
      setMsg('Ticket deleted and synced across dashboards.');
      invalidateAll();
    },
    onError: (e: any) => setErr(e.message),
  });

  const sum = ws?.summary || {};
  const stations = ws?.stations || [];
  const officerList = officers || [];

  const filteredAlerts = (alerts || []).filter((a) => {
    if (alertFilter === 'depletion') return a.alert_category !== 'SENSOR_FAULT';
    if (alertFilter === 'fault') return a.alert_category === 'SENSOR_FAULT';
    if (alertFilter === 'unack') return a.status === 'OPEN';
    if (alertFilter === 'escalated') return a.status === 'ESCALATED' || a.risk_level === 'EMERGENCY';
    return true;
  });

  const filteredTickets = (tickets || []).filter((t) => {
    if (ticketFilter === 'pending') return t.status !== 'CLOSED';
    if (ticketFilter === 'completed') return t.status === 'CLOSED';
    if (ticketFilter === 'escalated') return t.status === 'ESCALATED' || t.risk_level === 'EMERGENCY';
    return true;
  });

  const dQuery = district !== 'ALL' ? `?district=${encodeURIComponent(district)}` : '';

  return (
    <div className="space-y-5">
      {/* Header + Jurisdiction Selector + Regional Report Exports */}
      <div className="bg-white border border-slate-200 rounded-lg p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold text-[#111116]">
            Water Manager Operations Desk
          </h2>
          <p className="text-xs text-slate-600 mt-0.5">
            Track stations, verify alerts, dispatch officers, and review field inspections.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={district}
            onChange={(e) => setDistrict(e.target.value)}
            className="px-3 py-1.5 rounded border border-slate-300 bg-white text-xs font-medium text-slate-800"
          >
            <option value="Nagpur">Assigned Region: Nagpur District</option>
            <option value="Wardha">Region: Wardha Basin</option>
            <option value="Amravati">Region: Amravati (Morshi)</option>
            <option value="ALL">All Regional Basins</option>
          </select>

          <button
            onClick={() => downloadExportFile(`/analytics/exports/district-brief.pdf${dQuery}`, `regional_brief_${district}.pdf`)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#0E0E12] text-white text-xs font-medium hover:bg-[#27272F]"
          >
            <Download className="h-3.5 w-3.5" /> Regional Report (PDF)
          </button>

          <button
            onClick={() => downloadExportFile('/analytics/exports/stations.csv', `stations_health_${district}.csv`)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-slate-300 bg-white text-[#111116] text-xs font-medium hover:bg-slate-50"
          >
            <FileSpreadsheet className="h-3.5 w-3.5" /> Stations & Risk (CSV)
          </button>

          <button
            onClick={() => downloadExportFile('/analytics/exports/tickets.csv', `inspections_sla_${district}.csv`)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-slate-300 bg-white text-[#111116] text-xs font-medium hover:bg-slate-50"
          >
            <ClipboardCheck className="h-3.5 w-3.5" /> Inspections SLA (CSV)
          </button>
        </div>
      </div>

      {msg && <div className="p-3 rounded bg-teal-50 border border-teal-200 text-xs text-teal-900">{msg}</div>}
      {err && <div className="p-3 rounded bg-red-50 border border-red-200 text-xs text-red-700">{err}</div>}
      {!canAct && (
        <div className="p-3 rounded bg-amber-50 border border-amber-200 text-xs text-amber-900">
          Switch to <strong>Water Manager</strong> above to verify alerts and assign officers.
        </div>
      )}

      {/* Operational KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-[#8B5CF6]">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Jurisdiction Stations</div>
          <div className="text-2xl font-bold text-[#111116] mt-1.5 tabular-nums">
            <AnimatedNumber value={sum.stations_monitored} />
          </div>
          <div className="text-[11px] text-teal-700 mt-1">
            {sum.healthy_sensors ?? 0} Healthy · {sum.degraded_or_faulty_sensors ?? 0} Degraded/Faulty
          </div>
        </div>
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-[#8B5CF6]">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Depletion vs Fault Alerts</div>
          <div className="text-2xl font-bold text-[#111116] mt-1.5 tabular-nums">
            <AnimatedNumber value={sum.depletion_alerts_total ?? 0} /> /{' '}
            <AnimatedNumber value={sum.fault_alerts_total ?? 0} />
          </div>
          <div className="text-[11px] text-amber-700 mt-1">{sum.unacknowledged_alerts ?? 0} Unacknowledged (OPEN)</div>
        </div>
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-amber-500">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Pending Inspections</div>
          <div className="text-2xl font-bold text-amber-700 mt-1.5 tabular-nums">
            <AnimatedNumber value={sum.pending_inspections ?? 0} />
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Open / Assigned / Report Review</div>
        </div>
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-teal-600">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Completed Inspections</div>
          <div className="text-2xl font-bold text-teal-700 mt-1.5 tabular-nums">
            <AnimatedNumber value={sum.completed_inspections ?? 0} />
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Supervisor Verified &amp; Closed</div>
        </div>
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-red-600">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Escalated Critical Cases</div>
          <div className="text-2xl font-bold text-red-600 mt-1.5 tabular-nums">
            <AnimatedNumber value={sum.escalated_cases ?? 0} />
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Elevated to Emergency SLA</div>
        </div>
      </div>

      {/* Sub-Tabs */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: 'jurisdiction', label: '1. Map & Forecasts', icon: MapPin },
          { id: 'alerts', label: '2. Alert Triage', icon: ShieldAlert },
          { id: 'inspections', label: '3. Officer Dispatch', icon: UserCheck },
        ].map((t) => {
          const Icon = t.icon;
          const active = subTab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => setSubTab(t.id as WmTab)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold border transition-colors ${
                active ? 'bg-[#0E0E12] text-white border-[#8B5CF6]' : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
              }`}
            >
              <Icon className={`h-3.5 w-3.5 ${active ? 'text-teal-300' : 'text-teal-700'}`} />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: Jurisdiction GIS + Station Readings, Health, Risk & 7d/1m/6m Forecasts + Direct Dispatch */}
      {subTab === 'jurisdiction' && (
        <div className="space-y-5">
          <div className="bg-white border border-slate-200 rounded-lg p-4">
            <NagpurGisMap defaultDistrict={district} compact />
          </div>

          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-[#111116]">
                Station Readings, Sensor Health, Village Risk & 7d/1m/6m Forecasts ({stations.length} stations)
              </h3>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="px-3 py-2.5">Village / Station</th>
                    <th className="px-3 py-2.5">Valid Reading</th>
                    <th className="px-3 py-2.5">Sensor Health</th>
                    <th className="px-3 py-2.5">Risk Classification</th>
                    <th className="px-3 py-2.5">7d / 1m / 6m Forecasts</th>
                    <th className="px-3 py-2.5">Inspection Status</th>
                    <th className="px-3 py-2.5">Assign Officer Task</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {stations.map((s: any) => {
                    const f7 = s.forecasts?.['7d']?.predicted_depth_m ?? '—';
                    const f1 = s.forecasts?.['1m']?.predicted_depth_m ?? '—';
                    const f6 = s.forecasts?.['6m']?.predicted_depth_m ?? '—';
                    const chosenOff = selectedOfficerByStation[s.station_code] || officerList[0]?.id || '';
                    return (
                      <tr key={s.station_code} className="hover:bg-slate-50/70">
                        <td className="px-3 py-2.5">
                          <button
                            onClick={() => {
                              setSelectedStationCode(s.station_code);
                              setActivePage('digital-twin');
                            }}
                            className="font-semibold text-[#111116] hover:underline text-left"
                          >
                            {s.name}
                          </button>
                          <div className="text-[11px] text-slate-500">
                            {s.station_code} · {s.taluka}, {s.district}
                          </div>
                        </td>
                        <td className="px-3 py-2.5 tabular-nums font-medium">
                          {s.latest_valid_depth_m !== null ? `${s.latest_valid_depth_m} m_bgl` : '—'}
                          <div className="text-[10px] text-slate-500">{s.latest_timestamp ? s.latest_timestamp.slice(0, 16).replace('T', ' ') : ''}</div>
                        </td>
                        <td className="px-3 py-2.5">
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                              s.sensor_health === 'HEALTHY'
                                ? 'bg-teal-50 text-teal-800 border border-teal-200'
                                : 'bg-amber-50 text-amber-800 border border-amber-200'
                            }`}
                          >
                            {s.sensor_health} ({s.health_score ?? '—'}/100)
                          </span>
                          <div className="text-[10px] text-slate-500 mt-0.5">{s.faults_quarantined} faults filtered</div>
                        </td>
                        <td className="px-3 py-2.5">
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                              s.risk_level === 'CRITICAL' || s.risk_level === 'EMERGENCY'
                                ? 'bg-red-600 text-white'
                                : s.risk_level === 'WARNING'
                                ? 'bg-amber-50 text-amber-800 border border-amber-200'
                                : 'bg-teal-50 text-teal-800 border border-teal-200'
                            }`}
                          >
                            {s.risk_level}
                          </span>
                        </td>
                        <td className="px-3 py-2.5 tabular-nums text-[11px]">
                          {f7}m / {f1}m / <strong>{f6}m</strong>
                        </td>
                        <td className="px-3 py-2.5 text-[11px]">
                          {s.open_ticket_code ? (
                            <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200 font-medium">
                              {s.open_ticket_code} ({s.open_ticket_status})
                            </span>
                          ) : (
                            <span className="text-slate-400">No active ticket</span>
                          )}
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="flex items-center gap-1.5">
                            <select
                              disabled={!canAct}
                              value={chosenOff}
                              onChange={(e) =>
                                setSelectedOfficerByStation((prev) => ({ ...prev, [s.station_code]: e.target.value }))
                              }
                              className="px-2 py-1 border border-slate-300 rounded text-[11px] bg-white max-w-[130px]"
                            >
                              {officerList.map((o) => (
                                <option key={o.id} value={o.id}>
                                  {o.full_name.split('(')[0].trim()}
                                </option>
                              ))}
                            </select>
                            <button
                              disabled={!canAct || dispatchStationTaskMut.isPending}
                              onClick={() =>
                                dispatchStationTaskMut.mutate({
                                  stationCode: s.station_code,
                                  officerId: chosenOff,
                                  risk: s.risk_level,
                                })
                              }
                              className="px-2 py-1 rounded bg-[#0E0E12] text-white text-[11px] font-medium disabled:opacity-40 whitespace-nowrap"
                            >
                              Dispatch Task
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: Fault vs Depletion Alerts — Acknowledge, Verify & Escalate */}
      {subTab === 'alerts' && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2">
            {[
              { id: 'all', label: `All (${(alerts || []).length})` },
              { id: 'depletion', label: 'Genuine Aquifer Depletion' },
              { id: 'fault', label: 'Sensor Fault Alerts' },
              { id: 'unack', label: 'Unacknowledged (OPEN)' },
              { id: 'escalated', label: 'Escalated / Emergency' },
            ].map((f) => (
              <button
                key={f.id}
                onClick={() => setAlertFilter(f.id as AlertFilter)}
                className={`px-3 py-1 rounded text-xs font-medium border ${
                  alertFilter === f.id ? 'bg-[#0E0E12] text-white border-[#8B5CF6]' : 'bg-white text-slate-600 border-slate-300'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>

          <div className="space-y-3">
            {filteredAlerts.map((al) => (
              <div key={al.id} className="bg-white border border-slate-200 rounded-lg p-4 space-y-2.5">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                          al.risk_level === 'EMERGENCY' || al.risk_level === 'CRITICAL'
                            ? 'bg-red-600 text-white'
                            : al.risk_level === 'WARNING'
                            ? 'bg-amber-600 text-white'
                            : 'bg-slate-700 text-white'
                        }`}
                      >
                        {al.risk_level}
                      </span>
                      <span className="text-[11px] font-semibold text-teal-800">{al.alert_category}</span>
                      <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200 text-[10px] font-semibold">{al.status}</span>
                    </div>
                    <h3 className="text-sm font-semibold text-[#111116] mt-1">{al.title}</h3>
                    <div className="text-[11px] text-slate-500">
                      Station: {al.station_code} · Triggered: {al.triggered_at.slice(0, 19).replace('T', ' ')}
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    {al.status === 'OPEN' && (
                      <button
                        disabled={!canAct || ackMut.isPending}
                        onClick={() => ackMut.mutate(al.id)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 bg-white text-xs font-medium text-[#111116] hover:bg-slate-50 disabled:opacity-40"
                      >
                        <Check className="h-3.5 w-3.5" /> Acknowledge
                      </button>
                    )}
                    {al.status !== 'VERIFIED' && al.status !== 'RESOLVED' && al.status !== 'FALSE_ALARM' && (
                      <>
                        <button
                          disabled={!canAct || verifyAlertMut.isPending}
                          onClick={() =>
                            verifyAlertMut.mutate({
                              alertId: al.id,
                              outcome: al.alert_category === 'SENSOR_FAULT' ? 'CONFIRMED_SENSOR_FAULT' : 'CONFIRMED_CRISIS',
                            })
                          }
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-teal-700 text-white text-xs font-medium disabled:opacity-40"
                        >
                          <ShieldCheck className="h-3.5 w-3.5" />
                          {al.alert_category === 'SENSOR_FAULT' ? 'Verify Sensor Fault' : 'Verify & Dispatch'}
                        </button>
                        <button
                          disabled={!canAct || verifyAlertMut.isPending}
                          onClick={() => verifyAlertMut.mutate({ alertId: al.id, outcome: 'FALSE_ALARM' })}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 text-xs text-slate-600 hover:bg-slate-50 disabled:opacity-40"
                        >
                          False Alarm
                        </button>
                      </>
                    )}
                    {al.status !== 'ESCALATED' && al.alert_category !== 'SENSOR_FAULT' && (
                      <button
                        disabled={!canAct || verifyAlertMut.isPending}
                        onClick={() => verifyAlertMut.mutate({ alertId: al.id, outcome: 'ESCALATED' })}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-red-600 text-white text-xs font-medium disabled:opacity-40"
                      >
                        <AlertTriangle className="h-3.5 w-3.5" /> Escalate Case
                      </button>
                    )}
                    {canAct && (
                      <>
                        <button
                          onClick={() => {
                            const nextRisk = window.prompt('Update risk level (WATCH, WARNING, CRITICAL, EMERGENCY):', al.risk_level);
                            if (nextRisk && nextRisk.trim()) {
                              editAlertMut.mutate({ alertId: al.id, risk_level: nextRisk.trim().toUpperCase() });
                            }
                          }}
                          className="px-2 py-1 rounded border border-slate-300 bg-white text-[11px] text-slate-700 hover:bg-slate-50"
                        >
                          Edit
                        </button>
                        <button
                          onClick={() => {
                            if (window.confirm('Delete this alert across all dashboards?')) {
                              deleteAlertMut.mutate(al.id);
                            }
                          }}
                          className="px-2 py-1 rounded border border-red-200 bg-white text-[11px] text-red-700 hover:bg-red-50"
                        >
                          Delete
                        </button>
                      </>
                    )}
                  </div>
                </div>
                <p className="text-xs text-slate-700 bg-slate-50 border border-slate-200 p-2.5 rounded">{al.summary_en}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 3: Inspections Tracker (Pending vs Completed) + Officer Assign + Report Review & Escalation */}
      {subTab === 'inspections' && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2">
            {[
              { id: 'pending', label: `Pending / Active (${(tickets || []).filter((t) => t.status !== 'CLOSED').length})` },
              { id: 'completed', label: `Completed / Closed (${(tickets || []).filter((t) => t.status === 'CLOSED').length})` },
              { id: 'escalated', label: 'Escalated Cases' },
              { id: 'all', label: `All (${(tickets || []).length})` },
            ].map((f) => (
              <button
                key={f.id}
                onClick={() => setTicketFilter(f.id as TicketFilter)}
                className={`px-3 py-1 rounded text-xs font-medium border ${
                  ticketFilter === f.id ? 'bg-[#0E0E12] text-white border-[#8B5CF6]' : 'bg-white text-slate-600 border-slate-300'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>

          {!user && (
            <div className="p-4 bg-white border border-slate-200 rounded-lg text-xs text-slate-600">
              Sign in as <strong>Water Manager</strong> to load assigned and pending field inspection tickets.
            </div>
          )}

          <div className="space-y-3">
            {filteredTickets.map((t) => {
              const chosenOff = selectedOfficerByTicket[t.id] || t.assigned_officer?.id || officerList[0]?.id || '';
              return (
                <div key={t.id} className="bg-white border border-slate-200 rounded-lg p-4 space-y-3">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-bold text-[#111116]">{t.ticket_code}</span>
                        <span className="px-2 py-0.5 rounded bg-red-50 border border-red-200 text-red-700 text-[10px] font-semibold">
                          {t.risk_level}
                        </span>
                        <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200 text-[10px] font-semibold">
                          {t.status}
                        </span>
                      </div>
                      <div className="text-xs text-slate-700 mt-1">{t.location_label}</div>
                      <div className="text-[11px] text-slate-500">
                        Assigned: <strong>{t.assigned_officer?.full_name || 'Unassigned'}</strong> · SLA Deadline:{' '}
                        {t.sla_deadline.slice(0, 16).replace('T', ' ')}
                      </div>
                    </div>

                    {t.status !== 'CLOSED' && (
                      <div className="flex flex-wrap items-center gap-2">
                        <select
                          disabled={!canAct}
                          value={chosenOff}
                          onChange={(e) => setSelectedOfficerByTicket((prev) => ({ ...prev, [t.id]: e.target.value }))}
                          className="px-2 py-1 border border-slate-300 rounded text-xs bg-white"
                        >
                          {officerList.map((o) => (
                            <option key={o.id} value={o.id}>
                              {o.full_name}
                            </option>
                          ))}
                        </select>
                        <button
                          disabled={!canAct || !chosenOff || assignTicketMut.isPending}
                          onClick={() => assignTicketMut.mutate({ ticketId: t.id, officerId: chosenOff })}
                          className="px-2.5 py-1 rounded bg-[#0E0E12] text-white text-xs font-medium disabled:opacity-40"
                        >
                          Assign Officer
                        </button>
                        {canAct && (
                          <button
                            onClick={() => {
                              if (window.confirm(`Delete ticket ${t.ticket_code}?`)) {
                                deleteTicketMut.mutate(t.id);
                              }
                            }}
                            className="px-2 py-1 rounded border border-red-200 bg-white text-xs text-red-700 hover:bg-red-50"
                          >
                            Delete
                          </button>
                        )}
                      </div>
                    )}
                  </div>

                  <div className="text-xs text-slate-700 bg-slate-50 border border-slate-200 p-2.5 rounded">
                    <strong>Evidence / Purpose:</strong> {t.evidence_summary}
                  </div>

                  {t.field_reports?.map((fr) => (
                    <div key={fr.id} className="p-3 bg-slate-50 border border-slate-200 rounded space-y-2 text-xs">
                      <div className="flex items-center justify-between font-semibold">
                        <span>
                          Field Report · Depth {fr.observed_water_depth_m ?? '—'}m · GPS ({fr.gps_latitude.toFixed(4)}, {fr.gps_longitude.toFixed(4)})
                        </span>
                        <span className="text-teal-700">{fr.supervisor_status}</span>
                      </div>
                      <div className="text-slate-700">{fr.observations}</div>
                      {fr.supervisor_status === 'PENDING_VERIFICATION' && canAct && (
                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          <input
                            value={reviewFeedback[fr.id] ?? 'GPS, photo evidence and tape reading verified.'}
                            onChange={(e) => setReviewFeedback((prev) => ({ ...prev, [fr.id]: e.target.value }))}
                            className="flex-1 min-w-[200px] px-2.5 py-1 border border-slate-300 rounded text-xs bg-white"
                          />
                          <button
                            onClick={() =>
                              verifyReportMut.mutate({
                                reportId: fr.id,
                                approved: true,
                                feedback: reviewFeedback[fr.id] || 'Verified by Water Manager.',
                              })
                            }
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-teal-700 text-white text-[11px] font-medium"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" /> Verify & Close
                          </button>
                          <button
                            onClick={() =>
                              verifyReportMut.mutate({
                                reportId: fr.id,
                                approved: false,
                                feedback: reviewFeedback[fr.id] || 'Returned for additional pump/tape verification.',
                              })
                            }
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-amber-500 text-amber-800 hover:bg-amber-50 text-[11px] font-medium"
                          >
                            <XCircle className="h-3.5 w-3.5" /> Return for Re-Check
                          </button>
                        </div>
                      )}
                    </div>
                  ))}

                  {t.status !== 'CLOSED' && t.status !== 'ESCALATED' && canAct && (
                    <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-slate-100">
                      <input
                        placeholder="Escalation reason (e.g. severe depletion confirmed in field, need emergency pumping ban)"
                        value={escalateReason[t.id] || ''}
                        onChange={(e) => setEscalateReason((prev) => ({ ...prev, [t.id]: e.target.value }))}
                        className="flex-1 min-w-[220px] px-2.5 py-1 border border-slate-300 rounded text-xs bg-white"
                      />
                      <button
                        onClick={() =>
                          escalateMut.mutate({
                            ticketId: t.id,
                            reason: escalateReason[t.id] || 'Severe groundwater drawdown escalated for emergency district intervention.',
                          })
                        }
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-red-600 text-white text-[11px] font-medium"
                      >
                        <AlertTriangle className="h-3.5 w-3.5" /> Escalate Critical Case
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
