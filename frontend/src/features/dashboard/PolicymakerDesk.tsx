import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertOctagon,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ClipboardCheck,
  Download,
  ExternalLink,
  FileSpreadsheet,
  MapPin,
  MessageSquareWarning,
  PlayCircle,
  RotateCcw,
  ShieldCheck,
  Sliders,
  Smartphone,
} from 'lucide-react';
import { AnimatedNumber } from '../../components/AnimatedNumber';
import { apiFetch, downloadExportFile } from '../../services/api';
import {
  updateAndroidReportStatus,
  type AndroidCitizenReport,
} from '../../services/firebaseRealtime';
import { useAppStore } from '../../stores/useAppStore';
import { useFirebaseSignalStore } from '../../stores/useFirebaseSignalStore';
import { tr } from '../../utils/i18n';

const TIER_BADGE: Record<string, string> = {
  'P1 Immediate': 'bg-red-600 text-white',
  'P2 High': 'bg-amber-600 text-white',
  'P3 Watch': 'bg-sky-700 text-white',
  'P4 Routine': 'bg-teal-700 text-white',
};

const RISK_BADGE: Record<string, string> = {
  EMERGENCY: 'bg-red-700 text-white',
  CRITICAL: 'bg-red-50 text-red-700 border border-red-200',
  WARNING: 'bg-amber-50 text-amber-800 border border-amber-200',
  WATCH: 'bg-sky-50 text-sky-800 border border-sky-200',
  NORMAL: 'bg-teal-50 text-teal-800 border border-teal-200',
};

const CGWB_CAT_BADGE: Record<string, string> = {
  'Over-Exploited': 'bg-red-600 text-white',
  Critical: 'bg-red-50 text-red-700 border border-red-300',
  'Semi-Critical': 'bg-amber-50 text-amber-800 border border-amber-300',
  Safe: 'bg-teal-50 text-teal-800 border border-teal-200',
  UNKNOWN: 'bg-slate-100 text-slate-600 border border-slate-200',
};

export const PolicymakerDesk: React.FC = () => {
  const qc = useQueryClient();
  const { user, setActivePage, setSelectedStationCode, uiLang } = useAppStore();
  const androidReports = useFirebaseSignalStore((s) => s.androidReports);
  const latestReport = useFirebaseSignalStore((s) => s.latestReport);
  const highlightedReportId = useFirebaseSignalStore((s) => s.highlightedReportId);
  const mergeAndroidReports = useFirebaseSignalStore((s) => s.mergeAndroidReports);
  const setActiveReportPopup = useFirebaseSignalStore((s) => s.setActiveReportPopup);
  const [district, setDistrict] = useState<string>('all');
  const [deskSection, setDeskSection] = useState<'regional' | 'reports' | 'villages' | 'interventions'>('regional');
  const [expandedStation, setExpandedStation] = useState<string | null>(null);
  const [updatingReportId, setUpdatingReportId] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);

  useEffect(() => {
    if (highlightedReportId) {
      setDeskSection('reports');
    }
  }, [highlightedReportId]);

  const androidDbQuery = useQuery<any[]>({
    queryKey: ['android-reports'],
    queryFn: () => apiFetch('/governance/android-reports'),
  });

  const handleAndroidReportStatus = async (rep: AndroidCitizenReport, nextStatus: string) => {
    setUpdatingReportId(rep.report_id);
    try {
      await updateAndroidReportStatus(
        rep.report_id,
        nextStatus,
        latestReport?.report_id === rep.report_id
      );
      if (canApprove) {
        await apiFetch(`/governance/android-reports/${encodeURIComponent(rep.report_id)}/status`, {
          method: 'PATCH',
          body: JSON.stringify({ status: nextStatus }),
        }).catch(() => undefined);
      }
      mergeAndroidReports([{ ...rep, status: nextStatus }]);
      setActionErr(null);
      setActionMsg(
        nextStatus === 'RESOLVED'
          ? `Report "${rep.activityType}" marked as Resolved.`
          : `Report "${rep.activityType}" updated to ${nextStatus}.`
      );
      qc.invalidateQueries({ queryKey: ['android-reports'] });
    } catch (e: any) {
      setActionErr(e?.message || 'Failed to update report status.');
    } finally {
      setUpdatingReportId(null);
    }
  };

  const briefQuery = useQuery({
    queryKey: ['policymaker-brief', district],
    queryFn: () =>
      apiFetch(`/analytics/policymaker/brief${district !== 'all' ? `?district=${encodeURIComponent(district)}` : ''}`),
  });

  const approveMutation = useMutation({
    mutationFn: (v: any) =>
      apiFetch('/governance/interventions', {
        method: 'POST',
        body: JSON.stringify({
          station_code: v.station_code,
          title: `Priority #${v.priority_rank} Intervention — ${v.village_name} (${v.taluka})`,
          intervention_type: v.recommended_intervention_type,
          description: v.recommended_intervention,
          target_extraction_cut_pct: v.risk_level === 'CRITICAL' || v.risk_level === 'EMERGENCY' ? 25.0 : 15.0,
          target_recharge_mm: 65.0,
          approve_immediately: true,
          dispatch_ticket: true,
        }),
      }),
    onSuccess: (res) => {
      setActionErr(null);
      setActionMsg(
        `Approved & funded intervention for ${res.station_code} (Status: ${res.status}${
          res.ticket_code ? `, Field Ticket: ${res.ticket_code}` : ''
        }).`
      );
      qc.invalidateQueries({ queryKey: ['policymaker-brief'] });
      qc.invalidateQueries({ queryKey: ['alerts'] });
      qc.invalidateQueries({ queryKey: ['tickets'] });
      qc.invalidateQueries({ queryKey: ['overview'] });
    },
    onError: (e: any) => {
      setActionMsg(null);
      setActionErr(e.message || 'Approval requires Policymaker or Water Manager sign-in.');
    },
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiFetch(`/governance/interventions/${id}/status`, {
        method: 'POST',
        body: JSON.stringify({
          status,
          notes: `Status transitioned to ${status} from Policymaker Intervention Monitor.`,
        }),
      }),
    onSuccess: (res) => {
      setActionErr(null);
      setActionMsg(`Intervention ${res.id.slice(0, 8)} updated: ${res.previous_status} -> ${res.status}.`);
      qc.invalidateQueries({ queryKey: ['policymaker-brief'] });
    },
    onError: (e: any) => {
      setActionMsg(null);
      setActionErr(e.message || 'Status update failed.');
    },
  });

  const editInterventionMut = useMutation({
    mutationFn: ({ id, title, target_extraction_cut_pct }: { id: string; title: string; target_extraction_cut_pct: number }) =>
      apiFetch(`/governance/interventions/${id}`, {
        method: 'PATCH',
        body: JSON.stringify({ title, target_extraction_cut_pct }),
      }),
    onSuccess: () => {
      setActionErr(null);
      setActionMsg('Intervention updated and broadcast across dashboards.');
      qc.invalidateQueries({ queryKey: ['policymaker-brief'] });
    },
    onError: (e: any) => setActionErr(e.message || 'Failed to edit intervention.'),
  });

  const deleteInterventionMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/governance/interventions/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      setActionErr(null);
      setActionMsg('Intervention deleted and synced across dashboards.');
      qc.invalidateQueries({ queryKey: ['policymaker-brief'] });
    },
    onError: (e: any) => setActionErr(e.message || 'Delete requires Policymaker role.'),
  });

  const deleteAndroidReportMut = useMutation({
    mutationFn: (reportId: string) =>
      apiFetch(`/governance/android-reports/${encodeURIComponent(reportId)}`, { method: 'DELETE' }),
    onSuccess: () => {
      setActionErr(null);
      setActionMsg('Citizen report deleted from backend database.');
      qc.invalidateQueries({ queryKey: ['android-reports'] });
    },
    onError: (e: any) => setActionErr(e.message || 'Failed to delete citizen report.'),
  });

  const brief = briefQuery.data;
  const summary = brief?.summary;
  const blocks = brief?.blocks || [];
  const criticalAreas = brief?.critical_and_overexploited_areas || [];
  const villages = brief?.village_priority_ranking || [];
  const interventions = brief?.interventions || [];
  const canApprove = user?.role === 'policymaker' || user?.role === 'water_manager';

  const districtQueryParam = district !== 'all' ? `?district=${encodeURIComponent(district)}` : '';

  return (
    <div className="space-y-6">
      {/* Compact Filter & Administrative Export Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter District"
            value={district}
            onChange={(e) => setDistrict(e.target.value)}
            className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-medium text-slate-800"
          >
            <option value="all">All Districts (Nagpur & Vidarbha)</option>
            <option value="Nagpur">Nagpur District</option>
            <option value="Wardha">Wardha District</option>
            <option value="Amravati">Amravati District</option>
          </select>
          <span className="text-xs text-slate-500">
            {blocks.length} assessment blocks · {villages.length} monitored sites
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() =>
              downloadExportFile(
                `/analytics/exports/district-brief.pdf${districtQueryParam}`,
                `aquasentinel_${district}_administrative_brief.pdf`
              )
            }
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0E0E12] text-white text-xs font-medium hover:bg-[#27272F]"
          >
            <Download className="h-3.5 w-3.5" />
            District Brief (PDF)
          </button>

          <button
            onClick={() =>
              downloadExportFile(
                `/analytics/exports/district-priority.csv${districtQueryParam}`,
                `aquasentinel_${district}_priority_villages.csv`
              )
            }
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-[#111116] text-xs font-medium hover:bg-slate-50"
          >
            <FileSpreadsheet className="h-3.5 w-3.5" />
            Priority Villages (CSV)
          </button>
        </div>
      </div>

      {actionMsg && <div className="p-3 rounded bg-teal-50 border border-teal-200 text-xs text-teal-900">{actionMsg}</div>}
      {actionErr && <div className="p-3 rounded bg-red-50 border border-red-200 text-xs text-red-700">{actionErr}</div>}

      {!canApprove && (
        <div className="p-3 rounded bg-amber-50 border border-amber-200 text-xs text-amber-900">
          Read-only mode. Switch to <strong>Policymaker</strong> above to approve projects.
        </div>
      )}

      {/* Executive Summary Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-[#8B5CF6]">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Districts / Blocks</div>
          <div className="text-2xl font-bold text-[#111116] mt-1.5 tabular-nums">
            <AnimatedNumber value={summary?.districts_count} /> / <AnimatedNumber value={summary?.blocks_count} />
          </div>
          <div className="text-[11px] text-slate-500 mt-1">CGWB Assessment Units</div>
        </div>
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-red-600">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Critical / Over-Exploited</div>
          <div className="text-2xl font-bold text-red-600 mt-1.5 tabular-nums">
            <AnimatedNumber value={summary?.critical_overexploited_blocks} />
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Statutory + Live DWLR Stress</div>
        </div>
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-red-700">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">P1 Immediate Villages</div>
          <div className="text-2xl font-bold text-red-700 mt-1.5 tabular-nums">
            <AnimatedNumber value={summary?.p1_immediate_villages} />
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            +{summary?.p2_high_villages ?? 0} P2 High priority sites
          </div>
        </div>
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-[#8B5CF6]">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Active Interventions</div>
          <div className="text-2xl font-bold text-[#111116] mt-1.5 tabular-nums">
            <AnimatedNumber value={summary?.interventions_approved_or_active ?? 0} />
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Approved / In Progress</div>
        </div>
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-teal-600">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Completed Mitigations</div>
          <div className="text-2xl font-bold text-teal-700 mt-1.5 tabular-nums">
            <AnimatedNumber value={summary?.interventions_completed ?? 0} /> /{' '}
            <AnimatedNumber value={summary?.interventions_total ?? 0} />
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Verified field outcomes</div>
        </div>
      </div>

      {/* Section Switcher + Active Report Alert + Dedicated Tab Views */}
      {(() => {
        const mergedMap = new Map<string, AndroidCitizenReport>();
        for (const row of androidDbQuery.data || []) {
          const rid = String(row.report_id || row.id);
          mergedMap.set(rid, {
            event_id: `db_${rid}`,
            report_id: rid,
            activityType: row.activityType || 'Water Complaint',
            description: row.description || '',
            gpsLocation: `Lat: ${Number(row.latitude || 21.1458).toFixed(4)}, Lng: ${Number(row.longitude || 79.0882).toFixed(4)}`,
            latitude: Number(row.latitude || 21.1458),
            longitude: Number(row.longitude || 79.0882),
            imageUrl: row.imageUrl || undefined,
            reporter: row.reporter || 'Mobile Citizen',
            status: row.status === 'SUBMITTED' ? 'PENDING' : row.status || 'PENDING',
            severity: 'MODERATE',
            source: 'android_app',
            submittedAt: row.created_at || new Date().toISOString(),
          });
        }
        for (const rtdbRep of androidReports) {
          mergedMap.set(rtdbRep.report_id, rtdbRep);
        }
        const combinedReports = Array.from(mergedMap.values()).sort(
          (a, b) => new Date(b.submittedAt).getTime() - new Date(a.submittedAt).getTime()
        );
        const activeReports = combinedReports.filter((r) => r.status !== 'RESOLVED' && r.status !== 'REJECTED');
        const resolvedReports = combinedReports.filter((r) => r.status === 'RESOLVED' || r.status === 'REJECTED');
        const pendingCount = activeReports.length;

        const renderReportRow = (rep: AndroidCitizenReport, isResolved: boolean) => {
          const isHighlighted = highlightedReportId === rep.report_id;
          const isBusy = updatingReportId === rep.report_id;
          return (
            <div
              key={rep.report_id}
              className={`p-4 flex flex-wrap items-center justify-between gap-4 transition-colors ${
                isHighlighted
                  ? 'bg-[#FDF2F8]/70 ring-1 ring-inset ring-[#EC4899]/40'
                  : isResolved
                  ? 'bg-slate-50/50'
                  : 'bg-white hover:bg-slate-50/40'
              }`}
            >
              <div className="space-y-1.5 flex-1 min-w-[260px]">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-bold text-[#111116]">{rep.activityType}</span>
                  <span
                    className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-bold ${
                      rep.status === 'RESOLVED'
                        ? 'bg-emerald-100 text-emerald-800 border border-emerald-200'
                        : rep.status === 'VERIFIED'
                        ? 'bg-teal-100 text-teal-800 border border-teal-200'
                        : rep.status === 'INVESTIGATING'
                        ? 'bg-sky-100 text-sky-800 border border-sky-200'
                        : 'bg-amber-100 text-amber-800 border border-amber-200'
                    }`}
                  >
                    {rep.status === 'RESOLVED' && <CheckCircle2 className="h-3 w-3" />}
                    {rep.status}
                  </span>
                  <span className="text-[11px] text-slate-500">
                    {rep.reporter || 'Mobile Citizen'} · {new Date(rep.submittedAt).toLocaleString()}
                  </span>
                </div>
                <p className="text-xs text-slate-700">{rep.description || 'No additional description provided.'}</p>
                <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
                  <span className="inline-flex items-center gap-1 font-mono">
                    <MapPin className="h-3 w-3 text-[#EC4899]" />
                    {rep.gpsLocation}
                  </span>
                  {rep.imageUrl && (
                    <a
                      href={rep.imageUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-teal-700 font-semibold hover:underline"
                    >
                      <ExternalLink className="h-3 w-3" />
                      View Photo Evidence
                    </a>
                  )}
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                {!isResolved ? (
                  <>
                    <button
                      disabled={isBusy}
                      onClick={() => handleAndroidReportStatus(rep, 'INVESTIGATING')}
                      className={`px-2.5 py-1.5 rounded-lg text-[11px] font-semibold border transition ${
                        rep.status === 'INVESTIGATING'
                          ? 'bg-sky-600 text-white border-sky-600'
                          : 'bg-sky-50 text-sky-800 border-sky-200 hover:bg-sky-100'
                      } disabled:opacity-50`}
                    >
                      Investigating
                    </button>
                    <button
                      disabled={isBusy}
                      onClick={() => handleAndroidReportStatus(rep, 'VERIFIED')}
                      className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[11px] font-semibold transition ${
                        rep.status === 'VERIFIED'
                          ? 'bg-teal-800 text-white ring-2 ring-teal-300'
                          : 'bg-teal-700 text-white hover:bg-teal-800'
                      } disabled:opacity-50`}
                    >
                      <ClipboardCheck className="h-3 w-3" />
                      Verify
                    </button>
                    <button
                      disabled={isBusy}
                      onClick={() => handleAndroidReportStatus(rep, 'RESOLVED')}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#0E0E12] text-white text-[11px] font-semibold hover:bg-[#27272F] disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-3 w-3" />
                      {isBusy ? 'Saving...' : 'Mark Resolved'}
                    </button>
                  </>
                ) : (
                    <button
                      disabled={isBusy}
                      onClick={() => handleAndroidReportStatus(rep, 'PENDING')}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-600 text-[11px] font-semibold hover:bg-slate-50 disabled:opacity-50"
                    >
                      <RotateCcw className="h-3 w-3" />
                      Reopen
                    </button>
                )}
                {canApprove && (
                  <button
                    disabled={isBusy}
                    onClick={() => {
                      if (window.confirm('Delete this citizen report from database?')) {
                        deleteAndroidReportMut.mutate(rep.report_id);
                      }
                    }}
                    className="px-2 py-1.5 rounded-lg border border-red-200 bg-white text-red-700 text-[11px] font-semibold hover:bg-red-50 disabled:opacity-50"
                  >
                    Delete
                  </button>
                )}
              </div>
            </div>
          );
        };

        return (
          <div className="space-y-4">
            {/* Clean 4-Tab Section Bar */}
            <div className="flex flex-wrap items-center justify-between gap-3 bg-white border border-slate-200 rounded-xl p-1.5 shadow-2xs">
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  onClick={() => setDeskSection('regional')}
                  className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-semibold transition ${
                    deskSection === 'regional'
                      ? 'bg-[#0E0E12] text-white shadow-xs'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-[#111116]'
                  }`}
                >
                  <AlertOctagon className={`h-3.5 w-3.5 ${deskSection === 'regional' ? 'text-[#F472B6]' : 'text-red-500'}`} />
                  1. Regional Risk &amp; Blocks
                  <span className="px-1.5 py-0.5 rounded bg-white/15 text-[10px] tabular-nums">
                    {blocks.length}
                  </span>
                </button>

                <button
                  onClick={() => setDeskSection('reports')}
                  className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-semibold transition ${
                    deskSection === 'reports'
                      ? 'bg-[#0E0E12] text-white shadow-xs'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-[#111116]'
                  }`}
                >
                  <Smartphone className={`h-3.5 w-3.5 ${deskSection === 'reports' ? 'text-[#F472B6]' : 'text-[#EC4899]'}`} />
                  2. Citizen Reports
                  {pendingCount > 0 ? (
                    <span className="px-1.5 py-0.5 rounded-full bg-[#EC4899] text-white text-[10px] font-bold tabular-nums">
                      {pendingCount} Active
                    </span>
                  ) : (
                    <span className={`px-1.5 py-0.5 rounded text-[10px] tabular-nums ${deskSection === 'reports' ? 'bg-white/15' : 'bg-slate-100 text-slate-600'}`}>
                      {combinedReports.length}
                    </span>
                  )}
                </button>

                <button
                  onClick={() => setDeskSection('villages')}
                  className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-semibold transition ${
                    deskSection === 'villages'
                      ? 'bg-[#0E0E12] text-white shadow-xs'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-[#111116]'
                  }`}
                >
                  <ShieldCheck className={`h-3.5 w-3.5 ${deskSection === 'villages' ? 'text-[#F472B6]' : 'text-teal-600'}`} />
                  3. Village Priorities
                  <span className={`px-1.5 py-0.5 rounded text-[10px] tabular-nums ${deskSection === 'villages' ? 'bg-white/15' : 'bg-slate-100 text-slate-600'}`}>
                    {villages.length}
                  </span>
                </button>

                <button
                  onClick={() => setDeskSection('interventions')}
                  className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-semibold transition ${
                    deskSection === 'interventions'
                      ? 'bg-[#0E0E12] text-white shadow-xs'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-[#111116]'
                  }`}
                >
                  <CheckCircle2 className={`h-3.5 w-3.5 ${deskSection === 'interventions' ? 'text-[#F472B6]' : 'text-sky-600'}`} />
                  4. Funded Interventions
                  <span className={`px-1.5 py-0.5 rounded text-[10px] tabular-nums ${deskSection === 'interventions' ? 'bg-white/15' : 'bg-slate-100 text-slate-600'}`}>
                    {interventions.length}
                  </span>
                </button>
              </div>

              {pendingCount > 0 && deskSection !== 'reports' && (
                <button
                  onClick={() => setDeskSection('reports')}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#FDF2F8] border border-[#FBCFE8] text-[11px] font-bold text-[#9D174D] hover:bg-[#FCE7F3]"
                >
                  <MessageSquareWarning className="h-3.5 w-3.5" />
                  {pendingCount} Active Mobile Report{pendingCount > 1 ? 's' : ''} → Review
                </button>
              )}
            </div>

            {deskSection === 'reports' && (
              <div className="space-y-4">
                <div className="bg-white border border-slate-200 rounded-xl overflow-hidden shadow-2xs">
                  <div className="px-5 py-3.5 border-b border-slate-200 bg-slate-50/70 flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h3 className="text-sm font-semibold text-[#111116]">
                        Active Citizen Reports &amp; Complaints ({activeReports.length})
                      </h3>
                      <p className="text-[11px] text-slate-600">
                        Submitted from the mobile app — review evidence, verify on ground, or mark resolved.
                      </p>
                    </div>
                    {combinedReports.length > 0 && (
                      <button
                        onClick={() => setActiveReportPopup(combinedReports[0])}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-[#111116] hover:bg-slate-50"
                      >
                        <MessageSquareWarning className="h-3.5 w-3.5 text-[#EC4899]" />
                        Inspect Latest Popup
                      </button>
                    )}
                  </div>

                  {activeReports.length === 0 ? (
                    <div className="px-5 py-6 text-xs text-slate-500 flex items-center gap-2">
                      <CheckCircle2 className="h-4 w-4 text-teal-600" />
                      All citizen reports are resolved. New reports from Android will pop up automatically here.
                    </div>
                  ) : (
                    <div className="divide-y divide-slate-100">
                      {activeReports.map((rep) => renderReportRow(rep, false))}
                    </div>
                  )}
                </div>

                {resolvedReports.length > 0 && (
                  <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
                    <div className="px-5 py-3 border-b border-slate-200 bg-emerald-50/40 flex items-center justify-between">
                      <div className="flex items-center gap-2 text-xs font-semibold text-emerald-900">
                        <CheckCircle2 className="h-4 w-4 text-emerald-700" />
                        Resolved Citizen Reports ({resolvedReports.length})
                      </div>
                      <span className="text-[11px] text-slate-500">Closed cases</span>
                    </div>
                    <div className="divide-y divide-slate-100">
                      {resolvedReports.map((rep) => renderReportRow(rep, true))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        );
      })()}

      {/* Section 1: Regional Risk & Blocks */}
      {deskSection === 'regional' && (
        <>
          <div className="bg-white border border-red-200 rounded-xl p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertOctagon className="h-4 w-4 text-red-600" />
            <h3 className="text-sm font-semibold text-[#111116]">
              Critical, Over-Exploited & High-Stress Groundwater Areas ({criticalAreas.length})
            </h3>
          </div>
          <span className="text-[11px] text-slate-500">
            CGWB assessment + live station status
          </span>
        </div>

        {criticalAreas.length === 0 ? (
          <div className="text-xs text-slate-500 py-2">No Critical or Over-Exploited blocks matched current filter.</div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {criticalAreas.map((area: any) => (
              <div
                key={area.unit_code}
                className={`p-3.5 rounded-lg border space-y-1.5 ${
                  area.critical_or_overexploited
                    ? 'border-red-200 bg-red-50/40'
                    : 'border-amber-200 bg-amber-50/40'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="text-xs font-semibold text-[#111116]">
                    {area.taluka} Block · {area.district}
                  </div>
                  <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${CGWB_CAT_BADGE[area.cgwb_category] || CGWB_CAT_BADGE.UNKNOWN}`}>
                    {area.cgwb_category}
                  </span>
                </div>
                <div className="text-[11px] text-slate-700 tabular-nums">
                  Stage:{' '}
                  <strong>
                    {area.stage_of_extraction_pct !== null ? `${area.stage_of_extraction_pct}%` : 'UNKNOWN'}
                  </strong>{' '}
                  <span className="text-slate-500">({area.stage_data_status})</span> · Live Risk:{' '}
                  <strong>{area.worst_live_risk}</strong>
                </div>
                <div className="text-[11px] text-slate-600">{area.status_reasons.join(' · ')}</div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Requirements #1, #3, #4: District & Block-wise Groundwater Availability, Recharge & Forecasts */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-[#111116]">
              District & Block Groundwater Availability, Extraction & Recharge Matrix
            </h3>
            <p className="text-[11px] text-slate-500">
              CGWB Dynamic Resource Allocation (MCM), Stage of Extraction (%), WTF Recharge (mm), and 7d / 1m / 6m Block Means.
            </p>
          </div>
          <span className="text-xs text-slate-500">{blocks.length} assessment blocks</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-4 py-2.5 font-semibold">Block / District</th>
                <th className="px-4 py-2.5 font-semibold">CGWB Status</th>
                <th className="px-4 py-2.5 font-semibold">Extractable (MCM)</th>
                <th className="px-4 py-2.5 font-semibold">Extraction (MCM)</th>
                <th className="px-4 py-2.5 font-semibold">Net Balance</th>
                <th className="px-4 py-2.5 font-semibold">Stage (%)</th>
                <th className="px-4 py-2.5 font-semibold">Avg Recharge</th>
                <th className="px-4 py-2.5 font-semibold">Forecasts (7d / 1m / 6m)</th>
                <th className="px-4 py-2.5 font-semibold">Live Risk</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {blocks.map((b: any) => (
                <tr key={b.unit_code} className={b.critical_or_overexploited ? 'bg-red-50/20' : ''}>
                  <td className="px-4 py-2.5">
                    <div className="font-semibold text-[#111116]">
                      {b.taluka}, {b.district}
                    </div>
                    <div className="text-[11px] text-slate-500">{b.unit_code} · {b.monitored_villages} site(s)</div>
                  </td>
                  <td className="px-4 py-2.5">
                    <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${CGWB_CAT_BADGE[b.cgwb_category] || CGWB_CAT_BADGE.UNKNOWN}`}>
                      {b.cgwb_category}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 tabular-nums">
                    {b.annual_extractable_resource_mcm !== null ? `${b.annual_extractable_resource_mcm} MCM` : 'UNKNOWN'}
                  </td>
                  <td className="px-4 py-2.5 tabular-nums">
                    {b.annual_extraction_mcm !== null ? `${b.annual_extraction_mcm} MCM` : 'UNKNOWN'}
                  </td>
                  <td className="px-4 py-2.5 tabular-nums font-medium">
                    {b.net_available_balance_mcm !== null ? (
                      <span className={b.net_available_balance_mcm < 0 ? 'text-red-700 font-semibold' : 'text-teal-700'}>
                        {b.net_available_balance_mcm > 0 ? `+${b.net_available_balance_mcm}` : b.net_available_balance_mcm} MCM
                      </span>
                    ) : (
                      '—'
                    )}
                  </td>
                  <td className="px-4 py-2.5 tabular-nums">
                    {b.stage_of_extraction_pct !== null ? `${b.stage_of_extraction_pct}%` : 'UNKNOWN'}{' '}
                    <span className="text-[10px] text-slate-500">({b.stage_data_status})</span>
                  </td>
                  <td className="px-4 py-2.5 tabular-nums">
                    {b.avg_recharge_mm !== null ? `${b.avg_recharge_mm} mm` : '—'}
                  </td>
                  <td className="px-4 py-2.5 tabular-nums text-[11px] text-slate-700">
                    {b.avg_forecast_7d_m ?? '—'}m / {b.avg_forecast_1m_m ?? '—'}m / <strong>{b.avg_forecast_6m_m ?? '—'}m</strong>
                  </td>
                  <td className="px-4 py-2.5">
                    <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${RISK_BADGE[b.worst_live_risk] || RISK_BADGE.NORMAL}`}>
                      {b.worst_live_risk}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
        </>
      )}

      {/* Section 3: Village Priorities */}
      {deskSection === 'villages' && (
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-[#111116]">
              Priority-Wise Villages Requiring Government Attention & Funding
            </h3>
            <p className="text-[11px] text-slate-500">
              Ranked by composite risk severity, threshold proximity, 6-month projected drawdown, CGWB extraction pressure, and active alerts. Click Policy Evidence for exact CGWB citations.
            </p>
          </div>
          <button
            onClick={() => setActivePage('intervention-simulator')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-slate-300 text-xs font-medium text-[#111116] hover:bg-slate-50"
          >
            <Sliders className="h-3.5 w-3.5" /> Open Budget & What-If Simulator
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-3 py-2.5 font-semibold">Rank / Tier</th>
                <th className="px-3 py-2.5 font-semibold">Village / DWLR Site</th>
                <th className="px-3 py-2.5 font-semibold">Valid Depth</th>
                <th className="px-3 py-2.5 font-semibold">7d Forecast</th>
                <th className="px-3 py-2.5 font-semibold">1m Forecast</th>
                <th className="px-3 py-2.5 font-semibold">6m Forecast</th>
                <th className="px-3 py-2.5 font-semibold">Stage & Recharge</th>
                <th className="px-3 py-2.5 font-semibold">Est. Budget</th>
                <th className="px-3 py-2.5 font-semibold">CGWB Evidence</th>
                <th className="px-3 py-2.5 font-semibold">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {villages.map((v: any) => {
                const isOpen = expandedStation === v.station_code;
                const er = v.extraction_recharge;
                const fc7 = v.forecasts?.['7d'];
                const fc1m = v.forecasts?.['1m'];
                const fc6m = v.forecasts?.['6m'];
                const intvStatus = v.governance?.intervention_status;

                return (
                  <React.Fragment key={v.station_code}>
                    <tr className="hover:bg-slate-50/70">
                      <td className="px-3 py-2.5">
                        <div className="flex items-center gap-1.5">
                          <span className="font-bold text-[#111116] tabular-nums">#{v.priority_rank}</span>
                          <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${TIER_BADGE[v.priority_tier] || TIER_BADGE['P4 Routine']}`}>
                            {v.priority_tier}
                          </span>
                        </div>
                        <div className="text-[10px] text-slate-500 mt-0.5 tabular-nums">Score: {v.priority_score}/100</div>
                      </td>

                      <td className="px-3 py-2.5">
                        <button
                          onClick={() => {
                            setSelectedStationCode(v.station_code);
                            setActivePage('digital-twin');
                          }}
                          className="font-semibold text-[#111116] hover:underline text-left"
                        >
                          {v.village_name}
                        </button>
                        <div className="text-[11px] text-slate-500">
                          {v.taluka}, {v.district} · {v.station_code}
                        </div>
                      </td>

                      <td className="px-3 py-2.5 tabular-nums">
                        <div className="font-semibold text-[#111116]">
                          {v.latest_valid_depth_m !== null ? `${v.latest_valid_depth_m} m` : '—'}
                        </div>
                        <span className={`inline-block mt-0.5 px-1.5 py-0.2 rounded text-[10px] font-semibold ${RISK_BADGE[v.risk_level] || RISK_BADGE.NORMAL}`}>
                          {v.risk_level}
                        </span>
                      </td>

                      {[fc7, fc1m, fc6m].map((f, idx) => (
                        <td key={idx} className="px-3 py-2.5 tabular-nums">
                          {f ? (
                            <div>
                              <span className="font-medium text-slate-800">{f.predicted_depth_m} m</span>
                              <div className={`text-[10px] ${f.delta_m > 0.2 ? 'text-red-600' : f.delta_m < -0.2 ? 'text-teal-700' : 'text-slate-500'}`}>
                                {f.delta_m > 0 ? `+${f.delta_m}m drop` : `${f.delta_m}m`}
                              </div>
                            </div>
                          ) : (
                            '—'
                          )}
                        </td>
                      ))}

                      <td className="px-3 py-2.5 tabular-nums">
                        <div>
                          {er.stage_of_extraction_pct !== null ? `${er.stage_of_extraction_pct}%` : 'UNKNOWN'}{' '}
                          <span className="text-[10px] text-slate-500">({er.extraction_data_status})</span>
                        </div>
                        <div className="text-[10px] text-teal-800">
                          WTF Recharge: {er.estimated_recharge_mm !== null ? `${er.estimated_recharge_mm} mm` : '—'}
                        </div>
                      </td>

                      <td className="px-3 py-2.5 tabular-nums">
                        <div className="font-semibold text-[#111116]">₹{v.indicative_budget_lakhs_inr} L</div>
                        <div className="text-[10px] text-slate-500">Indicative est.</div>
                      </td>

                      <td className="px-3 py-2.5">
                        <button
                          onClick={() => setExpandedStation(isOpen ? null : v.station_code)}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-300 bg-white text-[11px] font-medium text-[#111116] hover:bg-slate-50"
                        >
                          <BookOpen className="h-3 w-3 text-teal-700" />
                          {v.policy_citations?.length || 0} Docs
                          {isOpen ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
                        </button>
                      </td>

                      <td className="px-3 py-2.5">
                        {intvStatus ? (
                          <span className="inline-flex items-center gap-1 px-2 py-1 rounded bg-teal-50 border border-teal-200 text-[11px] font-semibold text-teal-800">
                            <CheckCircle2 className="h-3 w-3" /> {intvStatus}
                          </span>
                        ) : (
                          <button
                            disabled={!canApprove || approveMutation.isPending}
                            onClick={() => approveMutation.mutate(v)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#0E0E12] text-white text-[11px] font-medium hover:bg-[#27272F] disabled:opacity-40"
                          >
                            <ShieldCheck className="h-3 w-3" />
                            Approve & Fund
                          </button>
                        )}
                      </td>
                    </tr>

                    {isOpen && (
                      <tr className="bg-slate-50">
                        <td colSpan={10} className="px-4 py-3 space-y-2.5 border-b border-slate-200">
                          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                            <div>
                              <strong className="text-[#111116]">Recommended Conservation Intervention:</strong>{' '}
                              <span className="text-slate-800">{v.recommended_intervention}</span>
                            </div>
                            <span className="text-[11px] text-slate-500 tabular-nums">
                              Score Breakdown: Risk {v.score_breakdown.risk_severity_pts} + Threshold {v.score_breakdown.threshold_proximity_pts} + 6m Fcst {v.score_breakdown.forecast_6m_deficit_pts} + Stage {v.score_breakdown.extraction_stage_pts} + Alert {v.score_breakdown.active_alert_bonus_pts}
                            </span>
                          </div>

                          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                            {(v.policy_citations || []).map((c: any, cIdx: number) => (
                              <div key={cIdx} className="p-3 bg-white border border-teal-200 rounded space-y-1 text-xs">
                                <div className="font-semibold text-[#111116]">{c.document_title}</div>
                                <div className="text-[11px] text-teal-800">
                                  {c.issuing_authority} · {c.section} (Page {c.page_number}, {c.document_date})
                                </div>
                                <div className="text-[11px] text-slate-600">"{c.supporting_excerpt}"</div>
                              </div>
                            ))}
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
      )}

      {/* Section 4: Funded Interventions */}
      {deskSection === 'interventions' && (
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-[#111116]">
              Conservation Intervention Approvals & Field Execution Monitor ({interventions.length})
            </h3>
            <p className="text-[11px] text-slate-500">
              Track approved interventions through field officer ticket assignment, GPS inspection reports, and verified outcome closure.
            </p>
          </div>
          <button
            onClick={() => setActivePage('field-operations')}
            className="text-xs text-teal-700 font-medium hover:underline"
          >
            Inspect Field Officer Reports →
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-4 py-2.5 font-semibold">Intervention & Location</th>
                <th className="px-4 py-2.5 font-semibold">Targets</th>
                <th className="px-4 py-2.5 font-semibold">Approval Authority</th>
                <th className="px-4 py-2.5 font-semibold">Field Monitoring</th>
                <th className="px-4 py-2.5 font-semibold">Status</th>
                <th className="px-4 py-2.5 font-semibold">Monitor Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {interventions.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                    No interventions formally approved yet. Click <strong>Approve & Fund</strong> on any village above to authorize conservation work.
                  </td>
                </tr>
              )}
              {interventions.map((iv: any) => (
                <tr key={iv.id}>
                  <td className="px-4 py-2.5">
                    <div className="font-semibold text-[#111116]">{iv.title}</div>
                    <div className="text-[11px] text-slate-500">
                      {iv.village_name} ({iv.taluka}, {iv.district}) · {iv.intervention_type}
                    </div>
                  </td>
                  <td className="px-4 py-2.5 tabular-nums">
                    <div>-{iv.target_extraction_cut_pct}% extraction</div>
                    <div className="text-[11px] text-teal-700">+{iv.target_recharge_mm} mm MAR target</div>
                  </td>
                  <td className="px-4 py-2.5 text-[11px] text-slate-700">
                    {iv.approved_by || 'Pending'}
                    {iv.approved_at && <div className="text-slate-500">{iv.approved_at.slice(0, 10)}</div>}
                  </td>
                  <td className="px-4 py-2.5 text-[11px]">
                    {iv.monitoring?.ticket_code ? (
                      <div>
                        <span className="font-medium text-[#111116]">{iv.monitoring.ticket_code}</span> ({iv.monitoring.ticket_status})
                        <div className="text-slate-500">
                          {iv.monitoring.field_reports_count} report(s) ·{' '}
                          {iv.monitoring.outcome_status || iv.monitoring.latest_supervisor_status || 'Field pending'}
                        </div>
                      </div>
                    ) : (
                      <span className="text-slate-500">No linked ticket</span>
                    )}
                  </td>
                  <td className="px-4 py-2.5">
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                        iv.status === 'COMPLETED'
                          ? 'bg-teal-600 text-white'
                          : iv.status === 'IN_PROGRESS'
                          ? 'bg-sky-600 text-white'
                          : 'bg-[#0E0E12] text-white'
                      }`}
                    >
                      {iv.status}
                    </span>
                  </td>
                  <td className="px-4 py-2.5">
                    <div className="flex flex-wrap gap-1.5">
                      {iv.status === 'PROPOSED' && (
                        <button
                          disabled={!canApprove || statusMutation.isPending}
                          onClick={() => statusMutation.mutate({ id: iv.id, status: 'APPROVED' })}
                          className="px-2 py-1 rounded bg-[#0E0E12] text-white text-[11px] disabled:opacity-40"
                        >
                          Approve
                        </button>
                      )}
                      {iv.status === 'APPROVED' && (
                        <button
                          disabled={!canApprove || statusMutation.isPending}
                          onClick={() => statusMutation.mutate({ id: iv.id, status: 'IN_PROGRESS' })}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded border border-sky-600 text-sky-700 hover:bg-sky-50 text-[11px] disabled:opacity-40"
                        >
                          <PlayCircle className="h-3 w-3" /> Start Execution
                        </button>
                      )}
                      {(iv.status === 'APPROVED' || iv.status === 'IN_PROGRESS') && (
                        <button
                          disabled={!canApprove || statusMutation.isPending}
                          onClick={() => statusMutation.mutate({ id: iv.id, status: 'COMPLETED' })}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded bg-teal-700 text-white text-[11px] disabled:opacity-40"
                        >
                          <CheckCircle2 className="h-3 w-3" /> Mark Completed
                        </button>
                      )}
                      {canApprove && (
                        <>
                          <button
                            onClick={() => {
                              const nextTitle = window.prompt('Update intervention title:', iv.title);
                              const nextCut = window.prompt('Target extraction cut (%):', String(iv.target_extraction_cut_pct ?? 20));
                              if (nextTitle && nextCut) {
                                editInterventionMut.mutate({
                                  id: iv.id,
                                  title: nextTitle.trim(),
                                  target_extraction_cut_pct: Number(nextCut) || 20,
                                });
                              }
                            }}
                            className="px-2 py-1 rounded border border-slate-300 bg-white text-[11px] text-slate-700 hover:bg-slate-50"
                          >
                            Edit
                          </button>
                          <button
                            onClick={() => {
                              if (window.confirm(`Delete intervention "${iv.title}"?`)) {
                                deleteInterventionMut.mutate(iv.id);
                              }
                            }}
                            className="px-2 py-1 rounded border border-red-200 bg-white text-[11px] text-red-700 hover:bg-red-50"
                          >
                            Delete
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      )}
    </div>
  );
};
