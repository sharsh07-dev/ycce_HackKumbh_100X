import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  Activity,
  CloudRain,
  Droplets,
  FlaskConical,
  Radio,
  RefreshCw,
  ShieldAlert,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import { apiFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import { useFirebaseSignalStore } from '../../stores/useFirebaseSignalStore';
import { tr } from '../../utils/i18n';
import { StationSelectorBar } from '../stations/MonitoringAndTwinPages';
import { ResearcherWorkbench } from './ResearcherWorkbench';

export const ForecastStudioPage: React.FC = () => {
  const qc = useQueryClient();
  const { user, selectedStationCode, uiLang } = useAppStore();
  const [studioMode, setStudioMode] = useState<'researcher' | 'forecast'>(
    user?.role === 'researcher' ? 'researcher' : 'researcher'
  );

  useEffect(() => {
    if (!user) return;
    if (user.role === 'researcher') {
      setStudioMode('researcher');
    } else {
      setStudioMode('forecast');
    }
  }, [user]);

  const [horizon, setHorizon] = useState<'7d' | '1m' | '6m'>('7d');
  const [modelOverride, setModelOverride] = useState<string>('');

  const { data: twin } = useQuery({
    queryKey: ['digital-twin', selectedStationCode],
    queryFn: () => apiFetch(`/stations/${selectedStationCode}/profile?limit=90`),
  });
  const { data: fcMetrics } = useQuery({
    queryKey: ['forecast-metrics'],
    queryFn: () => apiFetch('/analytics/forecast-metrics'),
  });

  const refreshMut = useMutation({
    mutationFn: () =>
      apiFetch(`/analytics/forecasts/${selectedStationCode}/refresh${modelOverride ? `?model_choice=${modelOverride}` : ''}`, {
        method: 'POST',
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['digital-twin', selectedStationCode] }),
  });

  const activeFc = twin?.forecasts?.[horizon];
  const chartData = (activeFc?.points || []).map((p: any) => ({
    date: p.timestamp.slice(0, 10),
    predicted: p.predicted_depth_m,
    band: [p.lower_bound_m, p.upper_bound_m],
    lower: p.lower_bound_m,
    upper: p.upper_bound_m,
  }));

  const attrData = Object.entries(activeFc?.feature_attributions || {}).map(([feature, val]) => ({
    feature,
    contribution: Number(val),
  }));

  const comparisonRows = (fcMetrics?.comparison_table || []).filter((r: any) => r.horizon === horizon);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-[#111116]">{tr('forecastTitle', uiLang)}</h1>
          <p className="text-xs text-slate-600">
            {tr('forecastSub', uiLang)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded border border-slate-200 bg-white p-0.5 text-xs">
            <button
              onClick={() => setStudioMode('researcher')}
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded font-medium ${
                studioMode === 'researcher' ? 'bg-[#0E0E12] text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <FlaskConical className="h-3.5 w-3.5" />
              Researcher Scientific Workbench
            </button>
            <button
              onClick={() => setStudioMode('forecast')}
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded font-medium ${
                studioMode === 'forecast' ? 'bg-[#0E0E12] text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <TrendingUp className="h-3.5 w-3.5" />
              Forward Forecasts & SHAP
            </button>
          </div>
          {studioMode === 'forecast' && (
            <>
              <StationSelectorBar />
              <select
                value={modelOverride}
                onChange={(e) => setModelOverride(e.target.value)}
                className="px-2.5 py-1.5 border border-slate-300 rounded text-xs bg-white"
              >
                <option value="">Champion Auto-Select</option>
                <option value="random_forest">Random Forest</option>
                <option value="xgboost">XGBoost</option>
                <option value="lstm">PyTorch LSTM</option>
                <option value="hybrid_xgb_lstm">Hybrid XGB+LSTM</option>
                <option value="linear_trend">Linear Ridge</option>
                <option value="persistence">Persistence Baseline</option>
              </select>
              <button
                onClick={() => refreshMut.mutate()}
                disabled={refreshMut.isPending}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#0E0E12] text-white text-xs font-medium"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${refreshMut.isPending ? 'animate-spin' : ''}`} />
                Refresh Forecasts
              </button>
            </>
          )}
        </div>
      </div>

      {studioMode === 'researcher' ? (
        <ResearcherWorkbench />
      ) : (
        <>

      {/* Horizon Tabs */}
      <div className="flex items-center gap-2">
        {(['7d', '1m', '6m'] as const).map((h) => (
          <button
            key={h}
            onClick={() => setHorizon(h)}
            className={`px-4 py-1.5 rounded text-xs font-semibold border ${
              horizon === h ? 'bg-[#0E0E12] text-white border-[#8B5CF6]' : 'bg-white text-slate-700 border-slate-300'
            }`}
          >
            {h === '7d' ? '7-Day Horizon' : h === '1m' ? '1-Month Horizon' : '6-Month Horizon'}
          </button>
        ))}
      </div>

      {activeFc && (
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="bg-white border border-slate-200 rounded-lg p-3.5">
            <div className="text-[11px] text-slate-500">Active Model</div>
            <div className="text-sm font-semibold text-[#111116] mt-0.5">{activeFc.model_name}</div>
            <div className="text-[11px] text-slate-500">{activeFc.model_version}</div>
          </div>
          <div className="bg-white border border-slate-200 rounded-lg p-3.5">
            <div className="text-[11px] text-slate-500">Latest Valid Cutoff</div>
            <div className="text-sm font-semibold text-[#111116] mt-0.5 tabular-nums">{activeFc.latest_valid_observation_m} m_bgl</div>
            <div className="text-[11px] text-slate-500">{activeFc.input_cutoff.slice(0, 10)}</div>
          </div>
          <div className="bg-white border border-slate-200 rounded-lg p-3.5">
            <div className="text-[11px] text-slate-500">Predicted End Depth</div>
            <div className="text-sm font-semibold text-red-700 mt-0.5 tabular-nums">{activeFc.predicted_end_depth_m} m_bgl</div>
            <div className="text-[11px] text-slate-500">Stage proxy: {activeFc.predicted_stage_pct ?? 'N/A'}%</div>
          </div>
          <div className="bg-white border border-slate-200 rounded-lg p-3.5">
            <div className="text-[11px] text-slate-500">Confidence Label</div>
            <div className="text-sm font-semibold uppercase text-teal-700 mt-0.5">{activeFc.confidence_label}</div>
            <div className="text-[11px] text-slate-500">Holdout RMSE: {activeFc.metrics?.rmse_m ?? '—'}m</div>
          </div>
          <div className="bg-white border border-slate-200 rounded-lg p-3.5">
            <div className="text-[11px] text-slate-500">Weather Assumption</div>
            <div className="text-[11px] text-slate-700 mt-0.5 leading-snug">{activeFc.weather_assumption}</div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-lg p-5">
          <h2 className="text-sm font-semibold text-[#111116] mb-1">Forecast Path &amp; 90% Range</h2>
          <p className="text-xs text-slate-500 mb-4">Shaded area shows the 90% uncertainty range (m below ground).</p>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#EFE6EB" />
                <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                <YAxis reversed domain={['auto', 'auto']} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Area type="monotone" dataKey="upper" stroke="none" fill="#EDE9FE" fillOpacity={0.75} name="Upper 90%" />
                <Area type="monotone" dataKey="lower" stroke="none" fill="#FFFFFF" fillOpacity={1} name="Lower 90%" />
                <Line type="monotone" dataKey="predicted" name="Predicted Depth (m_bgl)" stroke="#111116" strokeWidth={2.5} dot={{ r: 3 }} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-lg p-5">
          <h2 className="text-sm font-semibold text-[#111116] mb-1">Key Forecast Drivers (SHAP)</h2>
          <p className="text-xs text-slate-500 mb-3">Main factors influencing this prediction.</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={attrData} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#EFE6EB" />
                <XAxis type="number" tick={{ fontSize: 10 }} />
                <YAxis dataKey="feature" type="category" width={115} tick={{ fontSize: 10 }} />
                <Tooltip />
                <Bar dataKey="contribution" fill="#EC4899" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Model Comparison Benchmark Table */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-[#111116]">
          Chronological Holdout Benchmark ({horizon} Horizon)
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-4 py-2">Model Family</th>
                <th className="px-4 py-2">Champion</th>
                <th className="px-4 py-2">MAE (m)</th>
                <th className="px-4 py-2">RMSE (m)</th>
                <th className="px-4 py-2">R²</th>
                <th className="px-4 py-2">90% PI Coverage</th>
                <th className="px-4 py-2">vs Persistence</th>
                <th className="px-4 py-2">Train Cutoff → Test Window</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {comparisonRows.map((r: any) => (
                <tr key={r.model_family} className={r.is_champion ? 'bg-teal-50/60 font-medium' : ''}>
                  <td className="px-4 py-2 font-semibold text-[#111116]">{r.model_family}</td>
                  <td className="px-4 py-2">{r.is_champion ? 'CHAMPION' : '—'}</td>
                  <td className="px-4 py-2 tabular-nums">{r.mae_m}</td>
                  <td className="px-4 py-2 tabular-nums">{r.rmse_m}</td>
                  <td className="px-4 py-2 tabular-nums">{r.r2}</td>
                  <td className="px-4 py-2 tabular-nums">{r.pi90_coverage_pct}%</td>
                  <td className="px-4 py-2 tabular-nums text-teal-700">+{r.persistence_improvement_pct}%</td>
                  <td className="px-4 py-2 text-slate-500 tabular-nums">
                    {r.train_cutoff} → {r.test_start}..{r.test_end}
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

export const RechargeAndExtractionPage: React.FC = () => {
  const { selectedStationCode, uiLang } = useAppStore();
  const firebaseEventId = useFirebaseSignalStore((s) => s.signal?.event_id);
  const [liveSync, setLiveSync] = useState(true);
  const [chartMode, setChartMode] = useState<'rise_and_index' | 'depth'>('rise_and_index');

  const {
    data: hydro,
    isLoading,
    isError,
    error,
    isFetching,
    dataUpdatedAt,
    refetch,
  } = useQuery({
    queryKey: ['station-analytics', selectedStationCode],
    queryFn: () => apiFetch(`/stations/${selectedStationCode}/analytics`),
    refetchInterval: liveSync ? 5000 : false,
  });

  useEffect(() => {
    if (firebaseEventId && liveSync) {
      void refetch();
    }
  }, [firebaseEventId, liveSync, refetch]);

  const trends = hydro?.trends || {};
  const rech = hydro?.recharge || {};
  const ext = hydro?.extraction || {};
  const aqRisk = hydro?.aquifer_risk || {};
  const qcMeta = hydro?.qc_pipeline || {};
  const dailySeries: Array<{
    date: string;
    depth_m: number;
    water_table_rise_m: number;
    daily_recharge_mm: number;
    daily_recharge_index: number;
    rainfall_mm: number;
  }> = hydro?.daily_series || hydro?.recent_series || [];

  const isInsufficient = hydro?.data_status === 'INSUFFICIENT_VALID_DATA';

  const riskBadgeStyle =
    aqRisk.risk_level === 'EMERGENCY' || aqRisk.risk_level === 'CRITICAL'
      ? 'bg-red-600 text-white border-red-700'
      : aqRisk.risk_level === 'WARNING'
      ? 'bg-amber-500 text-white border-amber-600'
      : aqRisk.risk_level === 'WATCH'
      ? 'bg-sky-600 text-white border-sky-700'
      : aqRisk.risk_level === 'NORMAL'
      ? 'bg-teal-600 text-white border-teal-700'
      : 'bg-slate-200 text-slate-700 border-slate-300';

  const cgwbBadgeStyle =
    ext.extraction_category === 'Over-Exploited'
      ? 'bg-red-100 text-red-800 border-red-300'
      : ext.extraction_category === 'Critical'
      ? 'bg-rose-100 text-rose-800 border-rose-300'
      : ext.extraction_category === 'Semi-Critical'
      ? 'bg-amber-100 text-amber-800 border-amber-300'
      : ext.extraction_category === 'Safe'
      ? 'bg-emerald-100 text-emerald-800 border-emerald-300'
      : 'bg-slate-100 text-slate-700 border-slate-300';

  const lastComputedLabel = hydro?.last_updated
    ? new Date(hydro.last_updated).toLocaleString()
    : dataUpdatedAt
    ? new Date(dataUpdatedAt).toLocaleTimeString()
    : 'Not yet computed';

  const formatSigned = (val: unknown, digits = 4) => {
    if (typeof val !== 'number' || Number.isNaN(val)) return 'Insufficient data';
    return `${val > 0 ? '+' : ''}${val.toFixed(digits)}`;
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-[#111116]">{tr('rechargeTitle', uiLang)}</h1>
          <p className="text-xs text-slate-600">
            {tr('rechargeSub', uiLang)} · Computed strictly from QC-VALID telemetry ({qcMeta.valid_readings_count ?? hydro?.valid_points ?? 0} valid
            {typeof qcMeta.faults_excluded_count === 'number' ? `, ${qcMeta.faults_excluded_count} fault(s) excluded` : ''}) · Last updated: {lastComputedLabel}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setLiveSync((v) => !v)}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border transition ${
              liveSync
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                : 'bg-white border-slate-200 text-slate-600'
            }`}
          >
            <Radio className={`h-3.5 w-3.5 ${liveSync ? 'text-emerald-600 animate-pulse' : 'text-slate-400'}`} />
            {liveSync ? 'Live Sync · 5s' : 'Paused'}
          </button>
          <button
            type="button"
            onClick={() => void refetch()}
            disabled={isFetching}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-[#111116] hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isFetching ? 'animate-spin' : ''}`} />
            Recompute
          </button>
          <StationSelectorBar />
        </div>
      </div>

      {isLoading ? (
        <div className="bg-white border border-slate-200 rounded-xl p-8 text-center text-xs text-slate-500">
          Loading live QC-cleaned telemetry and running recharge &amp; extraction analytics for {selectedStationCode}...
        </div>
      ) : isError ? (
        <div className="bg-red-50 border border-red-200 rounded-xl p-5 flex items-center justify-between gap-3">
          <div className="text-xs text-red-800">
            <strong>Analytics request failed:</strong> {(error as Error)?.message || 'Unable to compute live station analytics.'}
          </div>
          <button
            type="button"
            onClick={() => void refetch()}
            className="px-3 py-1.5 rounded-lg bg-white border border-red-300 text-xs font-semibold text-red-800 hover:bg-red-100"
          >
            Retry
          </button>
        </div>
      ) : isInsufficient ? (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-6 space-y-1.5">
          <div className="text-sm font-semibold text-amber-900">Insufficient Valid Telemetry for {selectedStationCode}</div>
          <p className="text-xs text-amber-800">
            Status: {hydro?.data_status}. {hydro?.message || 'Ingest at least 2 QC-validated readings to compute water-table slope, WTF recharge, rainfall lag correlation, and aquifer risk.'}
          </p>
        </div>
      ) : (
        <>
          {/* Real-Time Top Metric Strip (all 5 core analytics at a glance) */}
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3.5">
            <div className="bg-white border border-slate-200 rounded-xl p-4 border-t-2 border-t-teal-600">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400 flex items-center justify-between">
                <span>Recharge Index</span>
                <Droplets className="h-3.5 w-3.5 text-teal-600" />
              </div>
              <div className="text-xl font-bold text-[#111116] mt-1 tabular-nums">
                {typeof rech.daily_recharge_index === 'number' ? rech.daily_recharge_index : 'N/A'}{' '}
                <span className="text-xs font-medium text-slate-500">
                  / {typeof rech.seasonal_recharge_index === 'number' ? rech.seasonal_recharge_index : 'N/A'}
                </span>
              </div>
              <div className="text-[11px] text-slate-500 mt-1">Daily / Seasonal (0–100 · WTF Sy={rech.specific_yield_used ?? hydro?.specific_yield})</div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-4 border-t-2 border-t-sky-600">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400 flex items-center justify-between">
                <span>Water-Table Slope</span>
                {(trends.weekly_slope_m_per_day ?? 0) > 0 ? (
                  <TrendingDown className="h-3.5 w-3.5 text-amber-600" />
                ) : (
                  <TrendingUp className="h-3.5 w-3.5 text-teal-600" />
                )}
              </div>
              <div className="text-xl font-bold text-[#111116] mt-1 tabular-nums">
                {typeof trends.weekly_slope_m_per_day === 'number' ? formatSigned(trends.weekly_slope_m_per_day, 4) : 'Insufficient data'}{' '}
                {typeof trends.weekly_slope_m_per_day === 'number' && <span className="text-xs font-medium text-slate-500">m/day</span>}
              </div>
              <div className="text-[11px] text-slate-500 mt-1 flex items-center gap-1.5 flex-wrap">
                <span>7d OLS · {aqRisk.water_table_direction || 'Monitoring'}</span>
                {aqRisk.rapid_depletion_trend && (
                  <span className="px-1.5 py-0.5 rounded bg-red-100 text-red-700 font-semibold text-[10px]">Rapid Depletion</span>
                )}
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-4 border-t-2 border-t-[#8B5CF6]">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400 flex items-center justify-between">
                <span>Rainfall Corr.</span>
                <CloudRain className="h-3.5 w-3.5 text-[#8B5CF6]" />
              </div>
              <div className="text-xl font-bold text-[#111116] mt-1 tabular-nums">
                {typeof rech.rainfall_correlation_r === 'number' ? `r = ${rech.rainfall_correlation_r}` : 'Insufficient data'}
              </div>
              <div className="text-[11px] text-slate-500 mt-1">
                Optimal lag {rech.rainfall_lag_days !== null && rech.rainfall_lag_days !== undefined ? `${rech.rainfall_lag_days}d` : 'N/A'} ·{' '}
                {typeof rech.rainfall_total_mm_90d === 'number' ? `${rech.rainfall_total_mm_90d} mm (90d)` : 'No rain records'}
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-4 border-t-2 border-t-amber-500">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400 flex items-center justify-between">
                <span>Extraction Stage</span>
                <Activity className="h-3.5 w-3.5 text-amber-600" />
              </div>
              <div className="text-xl font-bold text-[#111116] mt-1 tabular-nums">
                {typeof ext.stage_of_extraction_pct === 'number' ? `${ext.stage_of_extraction_pct}%` : 'Insufficient data'}
              </div>
              <div className="text-[11px] text-slate-500 mt-1 flex items-center gap-1.5 flex-wrap">
                <span className={`px-1.5 py-0.5 rounded border text-[10px] font-semibold ${cgwbBadgeStyle}`}>
                  {ext.extraction_category || 'UNKNOWN'}
                </span>
                <span>({ext.data_status || 'INSUFFICIENT_DATA'})</span>
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-4 border-t-2 border-t-[#EC4899]">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400 flex items-center justify-between">
                <span>Aquifer Risk</span>
                <ShieldAlert className="h-3.5 w-3.5 text-[#EC4899]" />
              </div>
              <div className="mt-1.5 flex items-center gap-2">
                <span className={`px-2.5 py-0.5 rounded-full text-xs font-bold border ${riskBadgeStyle}`}>
                  {aqRisk.risk_level || 'UNKNOWN'}
                </span>
                <span className="text-sm font-bold text-[#111116] tabular-nums">
                  {typeof aqRisk.risk_score === 'number' ? `${aqRisk.risk_score}/100` : 'N/A'}
                </span>
              </div>
              <div className="text-[11px] text-slate-500 mt-1 truncate">{aqRisk.aquifer_class || hydro?.aquifer_type || 'Aquifer'}</div>
            </div>
          </div>

          {/* Detailed Cards: Trends, WTF Recharge, Extraction Stage & Aquifer Risk */}
          <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-4 gap-4">
            <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
              <h2 className="text-sm font-semibold text-[#111116]">Water-Table Slope &amp; Fluctuation</h2>
              <div className="space-y-2 text-xs">
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Daily Slope</span>
                  <span className="font-semibold tabular-nums">{typeof trends.daily_slope_m_per_day === 'number' ? `${formatSigned(trends.daily_slope_m_per_day)} m/day` : 'Insufficient data'}</span>
                </div>
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">7-Day Rolling Slope</span>
                  <span className="font-semibold tabular-nums">{typeof trends.weekly_slope_m_per_day === 'number' ? `${formatSigned(trends.weekly_slope_m_per_day)} m/day` : 'Insufficient data'}</span>
                </div>
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">30-Day Rolling Slope</span>
                  <span className="font-semibold tabular-nums">{typeof trends.monthly_slope_m_per_day === 'number' ? `${formatSigned(trends.monthly_slope_m_per_day)} m/day` : 'Insufficient data'}</span>
                </div>
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Seasonal Slope (120d)</span>
                  <span className="font-semibold tabular-nums">{typeof trends.seasonal_slope_m_per_day === 'number' ? `${formatSigned(trends.seasonal_slope_m_per_day)} m/day` : 'Insufficient data'}</span>
                </div>
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Pre-Monsoon Mean (Mar–May)</span>
                  <span className="font-semibold tabular-nums">{typeof trends.pre_monsoon_mean_m === 'number' ? `${trends.pre_monsoon_mean_m} m_bgl` : 'Unavailable'}</span>
                </div>
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Post-Monsoon Mean (Oct–Dec)</span>
                  <span className="font-semibold tabular-nums">{typeof trends.post_monsoon_mean_m === 'number' ? `${trends.post_monsoon_mean_m} m_bgl` : 'Unavailable'}</span>
                </div>
                <div className="flex justify-between py-1">
                  <span className="text-slate-500">Seasonal Anomaly</span>
                  <span className="font-semibold tabular-nums">{typeof trends.seasonal_groundwater_anomaly_m === 'number' ? `${formatSigned(trends.seasonal_groundwater_anomaly_m, 3)} m` : 'Unavailable'}</span>
                </div>
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
              <h2 className="text-sm font-semibold text-[#111116]">Recharge Indices &amp; Rainfall Corr.</h2>
              <div className="space-y-2 text-xs">
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Daily Recharge Index</span>
                  <span className="font-semibold tabular-nums">{typeof rech.daily_recharge_index === 'number' ? `${rech.daily_recharge_index} / 100` : 'Insufficient data'}</span>
                </div>
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Seasonal Recharge Index</span>
                  <span className="font-semibold tabular-nums">{typeof rech.seasonal_recharge_index === 'number' ? `${rech.seasonal_recharge_index} / 100` : 'Insufficient data'}</span>
                </div>
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Measured 90d Rise (Δh)</span>
                  <span className="font-semibold tabular-nums">{typeof rech.measured_water_table_rise_m_90d === 'number' ? `${rech.measured_water_table_rise_m_90d} m` : 'Insufficient data'}</span>
                </div>
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Estimated WTF Recharge (90d)</span>
                  <span className="font-semibold text-teal-700 tabular-nums">{typeof rech.estimated_wtf_recharge_mm_90d === 'number' ? `${rech.estimated_wtf_recharge_mm_90d} mm` : 'Insufficient data'}</span>
                </div>
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Modelled Rainfall Recharge</span>
                  <span className="font-semibold tabular-nums">{typeof rech.modelled_rainfall_recharge_mm_90d === 'number' ? `${rech.modelled_rainfall_recharge_mm_90d} mm` : 'Unavailable'}</span>
                </div>
                <div className="flex justify-between py-1">
                  <span className="text-slate-500">Rainfall Correlation / Lag (0–14d)</span>
                  <span className="font-semibold tabular-nums">
                    {typeof rech.rainfall_correlation_r === 'number'
                      ? `r = ${rech.rainfall_correlation_r} (lag ${rech.rainfall_lag_days ?? '—'}d)`
                      : 'Insufficient variance / data'}
                  </span>
                </div>
              </div>
              {rech.assumptions && (
                <div className="p-2.5 bg-slate-50 border border-slate-200 rounded text-[11px] text-slate-600">{rech.assumptions}</div>
              )}
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-[#111116]">CGWB Extraction Stage</h2>
                <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-300 text-[10px] font-semibold">
                  {ext.data_status || 'INSUFFICIENT_DATA'}
                </span>
              </div>
              <div className="text-3xl font-semibold text-[#111116] tabular-nums">
                {typeof ext.stage_of_extraction_pct === 'number' ? `${ext.stage_of_extraction_pct}%` : 'Insufficient Data'}
              </div>
              <div className="text-xs font-semibold text-teal-800">
                CGWB Category: {ext.extraction_category || 'UNKNOWN'} (≤70 Safe · ≤90 Semi-Critical · ≤100 Critical · &gt;100 Over-Exploited)
              </div>
              <div className="space-y-1.5 text-xs pt-2 border-t border-slate-100">
                <div className="flex justify-between">
                  <span className="text-slate-500">Annual Extraction</span>
                  <span className="tabular-nums">{typeof ext.annual_extraction_mcm === 'number' ? `${ext.annual_extraction_mcm} MCM` : 'Unavailable'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Annual Extractable Recharge</span>
                  <span className="tabular-nums">{typeof ext.annual_extractable_resource_mcm === 'number' ? `${ext.annual_extractable_resource_mcm} MCM` : 'Unavailable'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Assessment Year</span>
                  <span>{ext.source_year ?? 'N/A'}</span>
                </div>
              </div>
              {ext.source_reference && (
                <div className="p-2.5 bg-slate-50 border border-slate-200 rounded text-[11px] text-slate-600">{ext.source_reference}</div>
              )}
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-[#111116]">Aquifer Risk Classification</h2>
                <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${riskBadgeStyle}`}>
                  {aqRisk.risk_level || 'UNKNOWN'}
                </span>
              </div>
              <div className="flex items-baseline gap-2">
                <span className="text-3xl font-semibold text-[#111116] tabular-nums">
                  {typeof aqRisk.risk_score === 'number' ? aqRisk.risk_score : 'N/A'}
                </span>
                {typeof aqRisk.risk_score === 'number' && <span className="text-xs text-slate-500">/ 100 composite score</span>}
              </div>
              <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-teal-500 via-amber-500 to-red-600 rounded-full transition-all"
                  style={{ width: `${Math.min(100, Math.max(0, Number(aqRisk.risk_score ?? 0)))}%` }}
                />
              </div>
              <div className="flex justify-between text-xs pt-1 border-b border-slate-100 pb-1.5">
                <span className="text-slate-500">Margin to Critical</span>
                <span className="font-semibold tabular-nums">
                  {typeof aqRisk.depth_margin_to_critical_m === 'number'
                    ? `${aqRisk.depth_margin_to_critical_m} m`
                    : '—'}
                </span>
              </div>
              <ul className="space-y-1 text-[11px] text-slate-600">
                {(aqRisk.drivers || []).map((drv: string, idx: number) => (
                  <li key={idx} className="flex items-start gap-1.5">
                    <span className="text-[#EC4899] font-bold">•</span>
                    <span>{drv}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>

          {/* Interactive Daily Rainfall vs. Water-Table Rise / Daily Recharge Index Chart */}
          <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-[#111116]">
                  Daily Rainfall vs. Water-Table Rise &amp; Daily Recharge Index ({selectedStationCode})
                </h2>
                <p className="text-[11px] text-slate-500">
                  QC-cleaned daily series ({dailySeries.length} day(s)) · Decreasing m_bgl indicates groundwater rise/recharge
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-[11px]">
                  <button
                    type="button"
                    onClick={() => setChartMode('rise_and_index')}
                    className={`px-2.5 py-1 rounded-md font-semibold transition ${
                      chartMode === 'rise_and_index' ? 'bg-white text-[#111116] shadow-xs' : 'text-slate-600'
                    }`}
                  >
                    Rise &amp; Recharge Index
                  </button>
                  <button
                    type="button"
                    onClick={() => setChartMode('depth')}
                    className={`px-2.5 py-1 rounded-md font-semibold transition ${
                      chartMode === 'depth' ? 'bg-white text-[#111116] shadow-xs' : 'text-slate-600'
                    }`}
                  >
                    Water Depth (m_bgl)
                  </button>
                </div>
                <span className="text-xs font-medium text-slate-600 tabular-nums">
                  Latest Valid Depth: <strong>{hydro?.latest_valid_depth_m ?? '—'} m_bgl</strong>
                </span>
              </div>
            </div>

            {dailySeries.length === 0 ? (
              <div className="h-56 flex items-center justify-center bg-slate-50 border border-dashed border-slate-200 rounded-lg text-xs text-slate-500">
                No daily QC-valid observations available for plotting.
              </div>
            ) : (
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  {chartMode === 'rise_and_index' ? (
                    <ComposedChart data={dailySeries}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                      <YAxis
                        yAxisId="left"
                        tick={{ fontSize: 11 }}
                        domain={[0, 100]}
                        label={{ value: 'Recharge Index (0–100)', angle: -90, position: 'insideLeft', fontSize: 10 }}
                      />
                      <YAxis
                        yAxisId="right"
                        orientation="right"
                        tick={{ fontSize: 11 }}
                        label={{ value: 'Rain (mm) / Rise (mm)', angle: 90, position: 'insideRight', fontSize: 10 }}
                      />
                      <Tooltip />
                      <Bar yAxisId="right" dataKey="rainfall_mm" name="Rainfall (mm)" fill="#60A5FA" opacity={0.55} />
                      <Bar yAxisId="right" dataKey="daily_recharge_mm" name="WTF Recharge (mm)" fill="#14B8A6" opacity={0.75} />
                      <Line
                        yAxisId="left"
                        type="monotone"
                        dataKey="daily_recharge_index"
                        name="Daily Recharge Index (0–100)"
                        stroke="#8B5CF6"
                        strokeWidth={2.5}
                        dot={false}
                      />
                    </ComposedChart>
                  ) : (
                    <ComposedChart data={dailySeries}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                      <YAxis
                        yAxisId="left"
                        tick={{ fontSize: 11 }}
                        reversed
                        label={{ value: 'Depth (m bgl)', angle: -90, position: 'insideLeft', fontSize: 10 }}
                      />
                      <YAxis
                        yAxisId="right"
                        orientation="right"
                        tick={{ fontSize: 11 }}
                        label={{ value: 'Rain (mm)', angle: 90, position: 'insideRight', fontSize: 10 }}
                      />
                      <Tooltip />
                      <Bar yAxisId="right" dataKey="rainfall_mm" name="Rainfall (mm)" fill="#60A5FA" opacity={0.55} />
                      <Line
                        yAxisId="left"
                        type="monotone"
                        dataKey="depth_m"
                        name="Water Depth (m_bgl)"
                        stroke="#0F766E"
                        strokeWidth={2.5}
                        dot={false}
                      />
                    </ComposedChart>
                  )}
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
};
