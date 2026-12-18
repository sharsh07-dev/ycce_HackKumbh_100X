import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AlertTriangle, BookOpen, CheckCircle2, Search, ShieldAlert, Sliders, Smartphone } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import { useFirebaseSignalStore } from '../../stores/useFirebaseSignalStore';
import { tr } from '../../utils/i18n';
import type { AlertItem, PolicyCitation } from '../../types';
import { StationSelectorBar } from '../stations/MonitoringAndTwinPages';
import { WaterManagerDesk } from './WaterManagerDesk';

export const CrisisCommandCentrePage: React.FC = () => {
  const qc = useQueryClient();
  const { user, uiLang } = useAppStore();
  const [mode, setMode] = useState<'manager' | 'feed'>(user?.role === 'water_manager' ? 'manager' : 'manager');

  useEffect(() => {
    if (!user) return;
    if (user.role === 'water_manager') setMode('manager');
    else setMode('feed');
  }, [user]);

  const { data: alerts } = useQuery<AlertItem[]>({ queryKey: ['alerts'], queryFn: () => apiFetch('/governance/alerts') });
  const [msg, setMsg] = useState<string | null>(null);

  const approveMut = useMutation({
    mutationFn: (alertId: string) =>
      apiFetch(`/governance/alerts/${alertId}/approve`, { method: 'POST', body: JSON.stringify({}) }),
    onSuccess: (res) => {
      setMsg(`Approved alert and synchronized intervention ${res.intervention_id} & ticket ${res.ticket_id}`);
      qc.invalidateQueries();
    },
    onError: (e: any) => setMsg(`Error: ${e.message}`),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-[#111116]">{tr('crisisTitle', uiLang)}</h1>
          <p className="text-xs text-slate-600">
            {tr('crisisSub', uiLang)}
          </p>
        </div>

        <div className="inline-flex rounded border border-slate-200 bg-white p-0.5 text-xs">
          <button
            onClick={() => setMode('manager')}
            className={`inline-flex items-center gap-1.5 px-3 py-1 rounded font-medium ${
              mode === 'manager' ? 'bg-[#0E0E12] text-white' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <ShieldAlert className="h-3.5 w-3.5" />
            Water Manager Operations Desk
          </button>
          <button
            onClick={() => setMode('feed')}
            className={`inline-flex items-center gap-1.5 px-3 py-1 rounded font-medium ${
              mode === 'feed' ? 'bg-[#0E0E12] text-white' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <AlertTriangle className="h-3.5 w-3.5" />
            Full Crisis Alert Feed
          </button>
        </div>
      </div>

      {mode === 'manager' ? (
        <WaterManagerDesk />
      ) : (
        <>

      {msg && <div className="p-3 rounded bg-teal-50 border border-teal-200 text-xs text-teal-900">{msg}</div>}

      <div className="space-y-4">
        {(alerts || []).map((al) => (
          <div key={al.id} className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <span
                    className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                      al.risk_level === 'CRITICAL' || al.risk_level === 'EMERGENCY'
                        ? 'bg-red-600 text-white'
                        : al.risk_level === 'WARNING'
                        ? 'bg-amber-600 text-white'
                        : 'bg-slate-700 text-white'
                    }`}
                  >
                    {al.risk_level}
                  </span>
                  <span className="text-[11px] font-semibold text-slate-500">{al.alert_category}</span>
                  <span className="text-[11px] px-2 py-0.5 rounded bg-slate-100 border border-slate-200">{al.status}</span>
                </div>
                <h2 className="text-base font-semibold text-[#111116] mt-1">{al.title}</h2>
                <div className="text-xs text-slate-500">
                  Role: {al.responsible_role} · Timeline: {al.expected_timeline} · Triggered: {al.triggered_at.slice(0, 19).replace('T', ' ')}
                </div>
              </div>

              {al.status === 'OPEN' && al.alert_category !== 'SENSOR_FAULT' && (
                <button
                  disabled={!user || approveMut.isPending}
                  onClick={() => approveMut.mutate(al.id)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#0E0E12] text-white text-xs font-medium disabled:opacity-40"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Approve Intervention & Dispatch
                </button>
              )}
            </div>

            <div className="text-xs text-slate-800 bg-slate-50 border border-slate-200 p-3 rounded">{al.summary_en}</div>
            <div className="text-xs text-slate-700">
              <strong>Recommended Intervention:</strong> {al.recommended_intervention}
            </div>
            <div className="text-[11px] text-slate-500 italic">{al.uncertainty_note}</div>

            {al.evidence?.length > 0 && (
              <div className="pt-2 border-t border-slate-100 space-y-2">
                <div className="text-xs font-semibold text-[#111116]">Grounded Policy Citations ({al.evidence.length})</div>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  {al.evidence.map((ev, idx) => (
                    <div key={idx} className="p-3 rounded border border-slate-200 bg-slate-50/50 text-xs space-y-1">
                      <div className="font-semibold text-[#111116]">{ev.document_title}</div>
                      <div className="text-[11px] text-teal-800">
                        {ev.section} · p.{ev.page_number} ({ev.document_date})
                      </div>
                      <div className="text-[11px] text-slate-600 line-clamp-3">"{ev.supporting_excerpt}"</div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
        </>
      )}
    </div>
  );
};

export const PolicyIntelligencePage: React.FC = () => {
  const { uiLang, setActivePage } = useAppStore();
  const androidReports = useFirebaseSignalStore((s) => s.androidReports);
  const setActiveReportPopup = useFirebaseSignalStore((s) => s.setActiveReportPopup);
  const [query, setQuery] = useState('Deccan basalt over-exploited watershed recharge percolation tank Nagpur');
  const [riskLevel, setRiskLevel] = useState('CRITICAL');
  const [aquiferType, setAquiferType] = useState('Deccan Basalt');

  const { data: docs } = useQuery({ queryKey: ['policy-docs'], queryFn: () => apiFetch('/analytics/policy/documents') });
  const ragMut = useMutation({
    mutationFn: () =>
      apiFetch<{ citations: PolicyCitation[] }>('/analytics/policy/retrieve', {
        method: 'POST',
        body: JSON.stringify({ query, risk_level: riskLevel, aquifer_type: aquiferType, top_k: 4 }),
      }),
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-[#111116]">{tr('policyTitle', uiLang)}</h1>
        <p className="text-xs text-slate-600">
          {tr('policySub', uiLang)}
        </p>
      </div>

      {androidReports.filter((r) => r.status === 'PENDING' || r.status === 'SUBMITTED').length > 0 && (
        <div className="p-4 rounded-xl bg-gradient-to-r from-[#FDF2F8] via-white to-[#F5F3FF] border border-[#FBCFE8] flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 text-xs">
            <Smartphone className="h-4 w-4 text-[#EC4899] shrink-0" />
            <div>
              <strong className="text-[#111116]">
                {androidReports.filter((r) => r.status === 'PENDING' || r.status === 'SUBMITTED').length} Live Android Citizen Report(s)
              </strong>{' '}
              awaiting policy check &amp; verification.
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setActiveReportPopup(androidReports[0])}
              className="px-3 py-1.5 rounded-lg bg-[#0E0E12] text-white text-xs font-semibold"
            >
              Inspect Popup
            </button>
            <button
              onClick={() => setActivePage('overview')}
              className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-[#111116]"
            >
              Open Policy Desk
            </button>
          </div>
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
        <div className="flex flex-wrap gap-2">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="flex-1 min-w-[260px] px-3 py-2 border border-slate-300 rounded text-xs"
            placeholder="Query policy guidelines by aquifer, risk state, or intervention..."
          />
          <select value={riskLevel} onChange={(e) => setRiskLevel(e.target.value)} className="px-3 py-2 border border-slate-300 rounded text-xs bg-white">
            <option value="WATCH">WATCH</option>
            <option value="WARNING">WARNING</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="EMERGENCY">EMERGENCY</option>
          </select>
          <select value={aquiferType} onChange={(e) => setAquiferType(e.target.value)} className="px-3 py-2 border border-slate-300 rounded text-xs bg-white">
            <option value="Deccan Basalt">Deccan Basalt</option>
            <option value="Alluvium">Kanhan Alluvium</option>
            <option value="Sandstone / Basalt">Gondwana Fringe</option>
          </select>
          <button
            onClick={() => ragMut.mutate()}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-[#0E0E12] text-white text-xs font-medium"
          >
            <Search className="h-3.5 w-3.5" />
            Retrieve Grounded Evidence
          </button>
        </div>

        {ragMut.data?.citations && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2">
            {ragMut.data.citations.map((c, idx) => (
              <div key={idx} className="p-4 border border-teal-200 bg-teal-50/30 rounded-lg space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-[#111116]">{c.document_title}</span>
                  <span className="text-[10px] px-2 py-0.5 rounded bg-white border border-teal-200 font-semibold text-teal-800">
                    Score {c.relevance_score}
                  </span>
                </div>
                <div className="text-[11px] text-slate-600">
                  {c.issuing_authority} · {c.document_date} · <strong>{c.section}</strong> (Page {c.page_number})
                </div>
                <p className="text-xs text-slate-800 bg-white p-2.5 rounded border border-slate-200">"{c.supporting_excerpt}"</p>
                <div className="text-[11px] text-teal-900">{c.relevance_reason}</div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex items-center gap-2 text-sm font-semibold text-[#111116]">
          <BookOpen className="h-4 w-4" /> Verified Indexed Policy Corpus
        </div>
        <table className="w-full text-xs text-left">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
            <tr>
              <th className="px-4 py-2">Title</th>
              <th className="px-4 py-2">Authority</th>
              <th className="px-4 py-2">Date / Version</th>
              <th className="px-4 py-2">Scope</th>
              <th className="px-4 py-2">Pages</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {(docs || []).map((d: any) => (
              <tr key={d.id}>
                <td className="px-4 py-2 font-medium text-[#111116]">{d.title}</td>
                <td className="px-4 py-2 text-slate-600">{d.issuing_authority}</td>
                <td className="px-4 py-2">
                  {d.document_date} ({d.version})
                </td>
                <td className="px-4 py-2">{d.region_scope}</td>
                <td className="px-4 py-2 tabular-nums">{d.total_pages}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export const InterventionSimulatorPage: React.FC = () => {
  const { selectedStationCode, uiLang } = useAppStore();
  const [extCut, setExtCut] = useState(25);
  const [rwhMm, setRwhMm] = useState(90);
  const [marPct, setMarPct] = useState(40);
  const [microPct, setMicroPct] = useState(35);
  const [durationDays, setDurationDays] = useState(180);
  const [budgetLakhs, setBudgetLakhs] = useState(18);

  const simMut = useMutation({
    mutationFn: () =>
      apiFetch('/analytics/simulate', {
        method: 'POST',
        body: JSON.stringify({
          station_code: selectedStationCode,
          scenario_name: `${selectedStationCode} Policy Mix`,
          extraction_reduction_pct: extCut,
          rainwater_harvesting_mm: rwhMm,
          artificial_recharge_pct: marPct,
          micro_irrigation_pct: microPct,
          conservation_campaign_pct: 25,
          duration_days: durationDays,
          budget_lakhs_inr: budgetLakhs,
        }),
      }),
  });

  const merged = (simMut.data?.baseline_trajectory || []).map((b: any, i: number) => ({
    date: b.date,
    baseline: b.depth_m,
    simulated: simMut.data?.simulated_trajectory?.[i]?.depth_m,
  }));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-[#111116]">{tr('simTitle', uiLang)}</h1>
          <p className="text-xs text-slate-600">
            {tr('simSub', uiLang)}
          </p>
        </div>
        <StationSelectorBar />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
          <h2 className="text-sm font-semibold text-[#111116] flex items-center gap-2">
            <Sliders className="h-4 w-4" /> Intervention Parameters
          </h2>
          {[
            { label: `Extraction Reduction: ${extCut}%`, val: extCut, set: setExtCut, min: 0, max: 50 },
            { label: `Rainwater Harvesting Capture: ${rwhMm} mm`, val: rwhMm, set: setRwhMm, min: 0, max: 250 },
            { label: `Artificial Recharge (MAR): ${marPct}%`, val: marPct, set: setMarPct, min: 0, max: 100 },
            { label: `Micro-Irrigation Adoption: ${microPct}%`, val: microPct, set: setMicroPct, min: 0, max: 100 },
            { label: `Duration: ${durationDays} days`, val: durationDays, set: setDurationDays, min: 30, max: 180 },
            { label: `District Allocation: ₹${budgetLakhs} Lakhs`, val: budgetLakhs, set: setBudgetLakhs, min: 5, max: 100 },
          ].map((ctrl) => (
            <div key={ctrl.label} className="space-y-1">
              <div className="text-xs font-medium text-slate-700">{ctrl.label}</div>
              <input
                type="range"
                min={ctrl.min}
                max={ctrl.max}
                value={ctrl.val}
                onChange={(e) => ctrl.set(Number(e.target.value))}
                className="w-full accent-[#EC4899]"
              />
            </div>
          ))}
          <button
            onClick={() => simMut.mutate()}
            disabled={simMut.isPending}
            className="w-full py-2 rounded bg-[#0E0E12] text-white text-xs font-medium"
          >
            {simMut.isPending ? 'Simulating...' : 'Run Modelled Scenario'}
          </button>
        </div>

        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-lg p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#111116]">Baseline vs Modelled Intervention Trajectory</h2>
            <span className="px-2 py-0.5 rounded bg-amber-50 border border-amber-200 text-[10px] font-semibold text-amber-800">
              MODELLED SCREENING SCENARIO
            </span>
          </div>

          {simMut.data ? (
            <>
              <div className="grid grid-cols-3 gap-3 text-xs">
                <div className="p-3 bg-slate-50 border border-slate-200 rounded">
                  <div className="text-slate-500">Baseline End Depth</div>
                  <div className="text-lg font-semibold text-red-700 tabular-nums">{simMut.data.summary_metrics.baseline_end_depth_m} m</div>
                </div>
                <div className="p-3 bg-slate-50 border border-slate-200 rounded">
                  <div className="text-slate-500">Simulated End Depth</div>
                  <div className="text-lg font-semibold text-teal-700 tabular-nums">{simMut.data.summary_metrics.simulated_end_depth_m} m</div>
                </div>
                <div className="p-3 bg-slate-50 border border-slate-200 rounded">
                  <div className="text-slate-500">Net Recovery Benefit</div>
                  <div className="text-lg font-semibold text-[#111116] tabular-nums">
                    {simMut.data.summary_metrics.water_table_recovery_benefit_m} m
                  </div>
                </div>
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={merged}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#EFE6EB" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                    <YAxis reversed domain={['auto', 'auto']} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Line type="monotone" dataKey="baseline" name="Baseline Forecast (m_bgl)" stroke="#F97316" strokeWidth={2} />
                    <Line type="monotone" dataKey="simulated" name="Modelled Intervention (m_bgl)" stroke="#8B5CF6" strokeWidth={2.5} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div className="text-[11px] text-slate-500">{simMut.data.summary_metrics.uncertainty_note}</div>
            </>
          ) : (
            <div className="h-72 flex items-center justify-center text-xs text-slate-500">
              Adjust intervention sliders and click "Run Modelled Scenario" to compare trajectories.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
