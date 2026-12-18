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
import { FlaskConical, RefreshCw, TrendingUp } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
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
  const { data: hydro } = useQuery({
    queryKey: ['recharge', selectedStationCode],
    queryFn: () => apiFetch(`/analytics/recharge/${selectedStationCode}`),
  });

  const trends = hydro?.trends || {};
  const rech = hydro?.recharge || {};
  const ext = hydro?.extraction || {};

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-[#111116]">{tr('rechargeTitle', uiLang)}</h1>
          <p className="text-xs text-slate-600">
            {tr('rechargeSub', uiLang)}
          </p>
        </div>
        <StationSelectorBar />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[#111116]">Water-Table Trends & Seasonal Fluctuation</h2>
          <div className="space-y-2 text-xs">
            <div className="flex justify-between py-1 border-b border-slate-100">
              <span className="text-slate-500">Daily Slope</span>
              <span className="font-semibold tabular-nums">{trends.daily_slope_m_per_day ?? '—'} m/day</span>
            </div>
            <div className="flex justify-between py-1 border-b border-slate-100">
              <span className="text-slate-500">Weekly Slope</span>
              <span className="font-semibold tabular-nums">{trends.weekly_slope_m_per_day ?? '—'} m/day</span>
            </div>
            <div className="flex justify-between py-1 border-b border-slate-100">
              <span className="text-slate-500">Monthly Slope</span>
              <span className="font-semibold tabular-nums">{trends.monthly_slope_m_per_day ?? '—'} m/day</span>
            </div>
            <div className="flex justify-between py-1 border-b border-slate-100">
              <span className="text-slate-500">Pre-Monsoon Mean (Mar–May)</span>
              <span className="font-semibold tabular-nums">{trends.pre_monsoon_mean_m ?? 'N/A'} m_bgl</span>
            </div>
            <div className="flex justify-between py-1 border-b border-slate-100">
              <span className="text-slate-500">Post-Monsoon Mean (Oct–Dec)</span>
              <span className="font-semibold tabular-nums">{trends.post_monsoon_mean_m ?? 'N/A'} m_bgl</span>
            </div>
            <div className="flex justify-between py-1">
              <span className="text-slate-500">Seasonal Anomaly</span>
              <span className="font-semibold tabular-nums">{trends.seasonal_groundwater_anomaly_m ?? '—'} m</span>
            </div>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[#111116]">WTF Recharge Estimation</h2>
          <div className="space-y-2 text-xs">
            <div className="flex justify-between py-1 border-b border-slate-100">
              <span className="text-slate-500">Measured 90d Rise (Δh)</span>
              <span className="font-semibold tabular-nums">{rech.measured_water_table_rise_m_90d ?? '—'} m</span>
            </div>
            <div className="flex justify-between py-1 border-b border-slate-100">
              <span className="text-slate-500">Specific Yield (Sy)</span>
              <span className="font-semibold tabular-nums">{rech.specific_yield_used ?? '—'}</span>
            </div>
            <div className="flex justify-between py-1 border-b border-slate-100">
              <span className="text-slate-500">Estimated WTF Recharge (90d)</span>
              <span className="font-semibold text-teal-700 tabular-nums">{rech.estimated_wtf_recharge_mm_90d ?? '—'} mm</span>
            </div>
            <div className="flex justify-between py-1 border-b border-slate-100">
              <span className="text-slate-500">Modelled Rainfall Recharge (90d)</span>
              <span className="font-semibold tabular-nums">{rech.modelled_rainfall_recharge_mm_90d ?? '—'} mm</span>
            </div>
            <div className="flex justify-between py-1 border-b border-slate-100">
              <span className="text-slate-500">Daily / Seasonal Recharge Index</span>
              <span className="font-semibold tabular-nums">
                {rech.daily_recharge_index ?? 0} / {rech.seasonal_recharge_index ?? 0}
              </span>
            </div>
            <div className="flex justify-between py-1">
              <span className="text-slate-500">Rainfall Correlation / Lag</span>
              <span className="font-semibold tabular-nums">
                r = {rech.rainfall_correlation_r ?? 'N/A'} (lag {rech.rainfall_lag_days ?? '—'}d)
              </span>
            </div>
          </div>
          <div className="p-2.5 bg-slate-50 border border-slate-200 rounded text-[11px] text-slate-600">{rech.assumptions}</div>
        </div>

        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#111116]">CGWB Extraction Stage</h2>
            <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-300 text-[10px] font-semibold">
              {ext.data_status || 'UNKNOWN'}
            </span>
          </div>
          <div className="text-3xl font-semibold text-[#111116] tabular-nums">
            {ext.stage_of_extraction_pct !== null && ext.stage_of_extraction_pct !== undefined ? `${ext.stage_of_extraction_pct}%` : 'UNKNOWN'}
          </div>
          <div className="text-xs font-semibold text-teal-800">Category: {ext.extraction_category || 'UNKNOWN'}</div>
          <div className="space-y-1.5 text-xs pt-2 border-t border-slate-100">
            <div className="flex justify-between">
              <span className="text-slate-500">Annual Extraction</span>
              <span className="tabular-nums">{ext.annual_extraction_mcm !== null && ext.annual_extraction_mcm !== undefined ? `${ext.annual_extraction_mcm} MCM` : 'Unavailable'}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Annual Extractable Resource</span>
              <span className="tabular-nums">{ext.annual_extractable_resource_mcm !== null && ext.annual_extractable_resource_mcm !== undefined ? `${ext.annual_extractable_resource_mcm} MCM` : 'Unavailable'}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Assessment Year</span>
              <span>{ext.source_year ?? 'N/A'}</span>
            </div>
          </div>
          <div className="p-2.5 bg-slate-50 border border-slate-200 rounded text-[11px] text-slate-600">{ext.source_reference}</div>
        </div>
      </div>
    </div>
  );
};
