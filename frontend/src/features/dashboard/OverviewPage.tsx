import React, { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { AlertTriangle, CheckCircle2, Clock, Landmark, LayoutGrid, ShieldAlert } from 'lucide-react';
import { AnimatedNumber } from '../../components/AnimatedNumber';
import { apiFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import type { AlertItem, StationSummary } from '../../types';
import { formatSensorHealth } from '../../utils/labels';
import { tr } from '../../utils/i18n';
import { PolicymakerDesk } from './PolicymakerDesk';

export const OverviewPage: React.FC = () => {
  const { user, setActivePage, setSelectedStationCode, uiLang } = useAppStore();
  const [viewMode, setViewMode] = useState<'operational' | 'policymaker'>(
    user?.role === 'policymaker' ? 'policymaker' : 'policymaker'
  );

  useEffect(() => {
    if (!user) return;
    if (user.role === 'policymaker') {
      setViewMode('policymaker');
    } else {
      setViewMode('operational');
    }
  }, [user]);

  const { data: overview } = useQuery({ queryKey: ['overview'], queryFn: () => apiFetch('/analytics/overview') });
  const { data: stationsData } = useQuery({ queryKey: ['stations'], queryFn: () => apiFetch('/stations') });
  const { data: alerts } = useQuery<AlertItem[]>({ queryKey: ['alerts'], queryFn: () => apiFetch('/governance/alerts') });

  const stations: StationSummary[] = stationsData?.stations || [];
  const riskDist = overview?.risk_distribution || {};
  const chartData = Object.entries(riskDist).map(([level, count]) => ({ level, count }));
  const latestEval = overview?.recent_evaluation_runs?.[0];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold text-[#0F2942]">
            {tr('overviewTitle', uiLang)}
          </h1>
          <p className="text-xs text-slate-600">
            {tr('overviewSub', uiLang)}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded border border-slate-200 bg-white p-0.5 text-xs">
            <button
              onClick={() => setViewMode('policymaker')}
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded font-medium transition-colors ${
                viewMode === 'policymaker' ? 'bg-[#0F2942] text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Landmark className="h-3.5 w-3.5" />
              Policymaker Decision Desk
            </button>
            <button
              onClick={() => setViewMode('operational')}
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded font-medium transition-colors ${
                viewMode === 'operational' ? 'bg-[#0F2942] text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <LayoutGrid className="h-3.5 w-3.5" />
              Network Telemetry Summary
            </button>
          </div>

          {latestEval && (
            <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded border border-teal-200 bg-teal-50 text-xs text-teal-900">
              <Clock className="h-3.5 w-3.5 text-teal-700" />
              <span>
                Last Live Evaluation: <strong className="tabular-nums">{latestEval.total_latency_ms} ms</strong> (
                {latestEval.within_60s_sla ? 'Within 60s SLA' : 'Exceeded'})
              </span>
            </div>
          )}
        </div>
      </div>

      {viewMode === 'policymaker' ? (
        <PolicymakerDesk />
      ) : (
        <>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-[#0F2942]">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Stations</div>
          <div className="text-2xl font-bold text-[#0F2942] mt-1.5 tabular-nums">
            <AnimatedNumber value={overview?.total_stations} />
          </div>
          <div className="text-[11px] text-slate-500 mt-1">6-hour monitoring</div>
        </div>
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-teal-600">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Clean Readings</div>
          <div className="text-2xl font-bold text-teal-700 mt-1.5 tabular-nums">
            <AnimatedNumber value={overview?.valid_readings_count} />
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Verified valid data</div>
        </div>
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-amber-500">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Faults Blocked</div>
          <div className="text-2xl font-bold text-amber-600 mt-1.5 tabular-nums">
            <AnimatedNumber value={overview?.sensor_faults_filtered} />
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Spikes &amp; drift isolated</div>
        </div>
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-red-600">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Active Alerts</div>
          <div className="text-2xl font-bold text-red-600 mt-1.5 tabular-nums">
            <AnimatedNumber value={overview?.active_alerts} />
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            {overview?.critical_emergency_stations ?? 0} high-risk stations
          </div>
        </div>
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-[#0F2942]">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Field Tickets</div>
          <div className="text-2xl font-bold text-[#0F2942] mt-1.5 tabular-nums">
            <AnimatedNumber value={overview?.open_tickets ?? 0} /> Open /{' '}
            <AnimatedNumber value={overview?.closed_tickets ?? 0} /> Closed
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Field verification</div>
        </div>
      </div>

      {/* Charts + Active Crisis Feed */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white border border-slate-200 rounded-lg p-5">
          <h2 className="text-sm font-semibold text-[#0F2942] mb-1">Station Risk Summary</h2>
          <p className="text-xs text-slate-500 mb-4">Risk levels from verified clean sensor data.</p>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="level" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#0F2942" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-lg p-5 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-[#0F2942]">Priority Crisis & Sensor QC Queue</h2>
            <button onClick={() => setActivePage('crisis-command')} className="text-xs text-teal-700 font-medium hover:underline">
              Open Command Centre
            </button>
          </div>
          <div className="space-y-2.5 overflow-y-auto max-h-56">
            {(alerts || []).slice(0, 5).map((al) => (
              <div key={al.id} className="p-3 border border-slate-200 rounded bg-slate-50/70 space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-[#0F2942] flex items-center gap-1.5">
                    {al.alert_category === 'SENSOR_FAULT' ? (
                      <ShieldAlert className="h-3.5 w-3.5 text-amber-600" />
                    ) : (
                      <AlertTriangle className="h-3.5 w-3.5 text-red-600" />
                    )}
                    {al.title}
                  </span>
                  <span className="text-[10px] px-2 py-0.5 rounded bg-white border border-slate-200 font-semibold">{al.status}</span>
                </div>
                <p className="text-xs text-slate-600 line-clamp-2">{al.summary_en}</p>
              </div>
            ))}
            {(!alerts || alerts.length === 0) && (
              <div className="text-xs text-slate-500 flex items-center gap-2 py-8 justify-center">
                <CheckCircle2 className="h-4 w-4 text-teal-600" /> No active alerts. Run Evaluation Lab or ingest telemetry to test crisis response.
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Station Registry Table */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-[#0F2942]">Nagpur & Vidarbha DWLR Station Status</h2>
          <span className="text-xs text-slate-500">{stations.length} stations loaded</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-4 py-2.5 font-semibold">Station</th>
                <th className="px-4 py-2.5 font-semibold">Taluka / District</th>
                <th className="px-4 py-2.5 font-semibold">Aquifer (Sy)</th>
                <th className="px-4 py-2.5 font-semibold">Valid Depth</th>
                <th className="px-4 py-2.5 font-semibold">Stage (%)</th>
                <th className="px-4 py-2.5 font-semibold">Sensor Health</th>
                <th className="px-4 py-2.5 font-semibold">Risk</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {stations.map((s) => (
                <tr
                  key={s.station_code}
                  onClick={() => {
                    setSelectedStationCode(s.station_code);
                    setActivePage('digital-twin');
                  }}
                  className="hover:bg-slate-50 cursor-pointer"
                >
                  <td className="px-4 py-2.5 font-semibold text-[#0F2942]">
                    {s.station_code}
                    <div className="font-normal text-[11px] text-slate-500">{s.name}</div>
                  </td>
                  <td className="px-4 py-2.5 text-slate-700">
                    {s.taluka}, {s.district}
                  </td>
                  <td className="px-4 py-2.5 text-slate-700">
                    {s.aquifer_type} ({s.specific_yield})
                  </td>
                  <td className="px-4 py-2.5 tabular-nums font-medium">
                    {s.latest_valid_depth_m !== null ? `${s.latest_valid_depth_m} m_bgl` : '—'}
                  </td>
                  <td className="px-4 py-2.5 tabular-nums">
                    {s.stage_of_extraction_pct !== null ? `${s.stage_of_extraction_pct}%` : 'UNKNOWN'}{' '}
                    <span className="text-[10px] text-slate-500">({s.extraction_data_status})</span>
                  </td>
                  <td className="px-4 py-2.5">{formatSensorHealth(s.sensor_health)}</td>
                  <td className="px-4 py-2.5">
                    <span
                      className={`px-2 py-0.5 rounded text-[11px] font-semibold ${
                        s.risk_level === 'CRITICAL' || s.risk_level === 'EMERGENCY'
                          ? 'bg-red-50 text-red-700 border border-red-200'
                          : s.risk_level === 'WARNING'
                          ? 'bg-amber-50 text-amber-700 border border-amber-200'
                          : 'bg-teal-50 text-teal-700 border border-teal-200'
                      }`}
                    >
                      {s.risk_level}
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
    </div>
  );
};
