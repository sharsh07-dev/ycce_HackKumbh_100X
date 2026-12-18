import React from 'react';
import { useQuery } from '@tanstack/react-query';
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
import { ShieldAlert, ShieldCheck } from 'lucide-react';
import { AnimatedNumber } from '../../components/AnimatedNumber';
import { apiFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import { formatFaultType, formatSensorHealth, formatTrend, formatCrisisStatus } from '../../utils/labels';
import { tr } from '../../utils/i18n';
import { StationSelectorBar } from '../stations/MonitoringAndTwinPages';

export const SensorQcCentrePage: React.FC = () => {
  const { selectedStationCode, uiLang } = useAppStore();
  const { data: twin } = useQuery({
    queryKey: ['digital-twin', selectedStationCode],
    queryFn: () => apiFetch(`/stations/${selectedStationCode}/profile?limit=180`),
  });
  const { data: qcEvents } = useQuery({
    queryKey: ['qc-events', selectedStationCode],
    queryFn: () => apiFetch(`/telemetry/qc-events?station_code=${selectedStationCode}&limit=50`),
  });

  const series = (twin?.series || []).map((s: any) => ({
    time: s.timestamp.slice(5, 16).replace('T', ' '),
    raw: s.raw_value_m_bgl,
    validated: s.validated_value_m_bgl,
    qc_status: s.qc_status,
  }));

  const health = twin?.sensor_health || {};

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-[#111116]">{tr('qcTitle', uiLang)}</h1>
          <p className="text-xs text-slate-600">
            {tr('qcSub', uiLang)}
          </p>
        </div>
        <StationSelectorBar />
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-[#8B5CF6]">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Sensor Score</div>
          <div className="text-2xl font-bold text-[#111116] mt-1.5 tabular-nums">
            <AnimatedNumber value={health.overall_score} suffix="/100" />
          </div>
          <div className="text-[11px] text-teal-700 font-semibold mt-1">{formatSensorHealth(health.status)}</div>
        </div>
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-teal-600">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Data Completeness</div>
          <div className="text-2xl font-bold text-teal-700 mt-1.5 tabular-nums">
            <AnimatedNumber value={health.data_completeness_pct ?? 0} decimals={1} suffix="%" />
          </div>
          <div className="text-[11px] text-slate-500 mt-1">6-hour expected cadence</div>
        </div>
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-amber-500">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Fault Rate</div>
          <div className="text-2xl font-bold text-amber-600 mt-1.5 tabular-nums">
            <AnimatedNumber value={health.fault_rate_pct ?? 0} decimals={1} suffix="%" />
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Quarantined prior to ML</div>
        </div>
        <div className="aqua-pop-card gsap-pop gsap-hover-pop p-4 border-t-2 border-t-[#8B5CF6]">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">RTU Battery / Signal</div>
          <div className="text-xl font-bold text-[#111116] mt-1.5 tabular-nums font-mono">
            {health.battery_voltage ?? '—'}V / {health.signal_csq ?? '—'} CSQ
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Hardware telemetry health</div>
        </div>
      </div>

      <div className="bg-white border border-slate-200 rounded-lg p-5">
        <h2 className="text-sm font-semibold text-[#111116] mb-1">Raw vs. Cleaned Water Level</h2>
        <p className="text-xs text-slate-500 mb-4">Red dashed spikes are removed; only the clean teal line is used for alerts and forecasts.</p>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series}>
              <CartesianGrid strokeDasharray="3 3" stroke="#EFE6EB" />
              <XAxis dataKey="time" tick={{ fontSize: 10 }} minTickGap={24} />
              <YAxis reversed domain={['auto', 'auto']} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Line type="monotone" dataKey="raw" name="Raw Input (m_bgl)" stroke="#F97316" strokeDasharray="3 3" dot={false} />
              <Line type="monotone" dataKey="validated" name="Validated Clean Series (m_bgl)" stroke="#10B981" strokeWidth={2} dot={false} connectNulls={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 font-semibold text-sm text-[#111116]">Detected Faults &amp; Gaps Log</div>
        <div className="overflow-x-auto max-h-72">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-4 py-2 font-semibold">Timestamp</th>
                <th className="px-4 py-2 font-semibold">Type</th>
                <th className="px-4 py-2 font-semibold">Issue</th>
                <th className="px-4 py-2 font-semibold">Status</th>
                <th className="px-4 py-2 font-semibold">Scores (Fault / Drop)</th>
                <th className="px-4 py-2 font-semibold">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(qcEvents || []).map((ev: any) => (
                <tr key={ev.id}>
                  <td className="px-4 py-2 tabular-nums whitespace-nowrap">{ev.timestamp.slice(0, 19).replace('T', ' ')}</td>
                  <td className="px-4 py-2 font-semibold">{ev.event_category}</td>
                  <td className="px-4 py-2">{formatFaultType(ev.fault_type)}</td>
                  <td className="px-4 py-2">{ev.qc_status}</td>
                  <td className="px-4 py-2 tabular-nums">
                    {ev.sensor_fault_score} / {ev.depletion_score}
                  </td>
                  <td className="px-4 py-2 text-slate-600">{ev.explanation}</td>
                </tr>
              ))}
              {(!qcEvents || qcEvents.length === 0) && (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                    No fault or gap events detected for {selectedStationCode}.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export const FaultVsDepletionPage: React.FC = () => {
  const { selectedStationCode, uiLang } = useAppStore();
  const { data: twin } = useQuery({
    queryKey: ['digital-twin', selectedStationCode],
    queryFn: () => apiFetch(`/stations/${selectedStationCode}/profile?limit=60`),
  });
  const { data: readings } = useQuery({
    queryKey: ['validated-readings', selectedStationCode],
    queryFn: () => apiFetch(`/telemetry/validated-readings?station_code=${selectedStationCode}&limit=40`),
  });

  const risk = twin?.risk_assessment || {};

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-[#111116]">{tr('faultDropTitle', uiLang)}</h1>
          <p className="text-xs text-slate-600">
            {tr('faultDropSub', uiLang)}
          </p>
        </div>
        <StationSelectorBar />
      </div>

      {/* 5-Assessment Matrix */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        {[
          { k: '1. Sensor Status', v: formatSensorHealth(risk.sensor_health_status) },
          { k: '2. Water Trend', v: formatTrend(risk.groundwater_trend) },
          { k: '3. Depletion Risk', v: risk.depletion_risk_level || '—' },
          { k: '4. Confidence', v: risk.data_confidence || '—' },
          { k: '5. Overall Verdict', v: formatCrisisStatus(risk.crisis_status) },
        ].map((item) => (
          <div key={item.k} className="bg-white border border-slate-200 rounded-lg p-3.5">
            <div className="text-[10px] font-semibold text-slate-500 uppercase tracking-wide">{item.k}</div>
            <div className="text-sm font-semibold text-[#111116] mt-1">{item.v}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-1.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-amber-800">
            <ShieldAlert className="h-4 w-4 text-amber-600" />
            Fake Sensor Faults Blocked
          </div>
          <p className="text-xs text-slate-600">
            Spikes, error codes (-999), stuck values, and drift are isolated so they never trigger false water alerts.
          </p>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-1.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-teal-800">
            <ShieldCheck className="h-4 w-4 text-teal-600" />
            Real Aquifer Drops Caught
          </div>
          <p className="text-xs text-slate-600">
            Sustained multi-step drops supported by pumping data or nearby stations raise verified crisis alerts.
          </p>
        </div>
      </div>

      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-[#111116]">
          Reading-Level Scores ({selectedStationCode})
        </div>
        <div className="overflow-x-auto max-h-80">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-4 py-2">Timestamp</th>
                <th className="px-4 py-2">Raw Depth (m)</th>
                <th className="px-4 py-2">Status</th>
                <th className="px-4 py-2">Fault Score</th>
                <th className="px-4 py-2">Drop Score</th>
                <th className="px-4 py-2">Used in Forecast</th>
                <th className="px-4 py-2">Checks Run</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(readings || []).map((r: any) => (
                <tr key={r.id}>
                  <td className="px-4 py-2 tabular-nums">{r.timestamp.slice(0, 19).replace('T', ' ')}</td>
                  <td className="px-4 py-2 tabular-nums">{r.raw_value_m_bgl}</td>
                  <td className="px-4 py-2 font-medium">{r.qc_status}</td>
                  <td className="px-4 py-2 tabular-nums">{r.sensor_fault_score}</td>
                  <td className="px-4 py-2 tabular-nums">{r.depletion_score}</td>
                  <td className="px-4 py-2">{r.forecast_eligible ? 'Yes' : 'Blocked'}</td>
                  <td className="px-4 py-2 text-slate-600">{r.detection_method}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
