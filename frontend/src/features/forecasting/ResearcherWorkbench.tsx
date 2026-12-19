import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  Activity,
  CloudRain,
  Database,
  Download,
  FileSpreadsheet,
  FlaskConical,
  GitCompare,
  ShieldAlert,
} from 'lucide-react';
import { apiFetch, downloadExportFile } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import { StationSelectorBar } from '../stations/MonitoringAndTwinPages';

type ResearcherTab = 'backtest' | 'historical' | 'hydromet' | 'raw_qc' | 'crud';

export const ResearcherWorkbench: React.FC = () => {
  const qc = useQueryClient();
  const { selectedStationCode, setSelectedStationCode, user } = useAppStore();
  const [horizon, setHorizon] = useState<'7d' | '1m' | '6m'>('7d');
  const [qcFilter, setQcFilter] = useState<string>('ALL');
  const [subTab, setSubTab] = useState<ResearcherTab>('backtest');
  const [crudMsg, setCrudMsg] = useState<string | null>(null);
  const [crudErr, setCrudErr] = useState<string | null>(null);

  const [newCode, setNewCode] = useState('');
  const [newName, setNewName] = useState('');
  const [newDistrict, setNewDistrict] = useState('Nagpur');
  const [newTaluka, setNewTaluka] = useState('Nagpur');
  const [newCriticalM, setNewCriticalM] = useState('18.0');
  const [editCriticalM, setEditCriticalM] = useState('');
  const [inputDepthM, setInputDepthM] = useState('15.5');
  const [inputDischarge, setInputDischarge] = useState('3.2');
  const [inputRainfall, setInputRainfall] = useState('0.0');

  const canWrite = Boolean(user && ['researcher', 'water_manager', 'policymaker'].includes(user.role));

  const createStationMut = useMutation({
    mutationFn: () =>
      apiFetch('/stations', {
        method: 'POST',
        body: JSON.stringify({
          station_code: newCode.trim().toUpperCase(),
          name: newName.trim(),
          district: newDistrict.trim(),
          taluka: newTaluka.trim(),
          critical_threshold_m: Number(newCriticalM) || 18.0,
        }),
      }),
    onSuccess: (st: any) => {
      setCrudErr(null);
      setCrudMsg(`Created station ${st.station_code} and broadcast to all 4 dashboards.`);
      setNewCode('');
      setNewName('');
      setSelectedStationCode(st.station_code);
      qc.invalidateQueries();
    },
    onError: (e: any) => setCrudErr(e.message || 'Station create failed'),
  });

  const updateStationMut = useMutation({
    mutationFn: () =>
      apiFetch(`/stations/${encodeURIComponent(selectedStationCode)}`, {
        method: 'PATCH',
        body: JSON.stringify({ critical_threshold_m: Number(editCriticalM) || 18.0 }),
      }),
    onSuccess: (st: any) => {
      setCrudErr(null);
      setCrudMsg(`Updated ${st.station_code} critical threshold to ${st.thresholds?.critical}m across all dashboards.`);
      qc.invalidateQueries();
    },
    onError: (e: any) => setCrudErr(e.message || 'Station update failed'),
  });

  const deleteStationMut = useMutation({
    mutationFn: (code: string) => apiFetch(`/stations/${encodeURIComponent(code)}`, { method: 'DELETE' }),
    onSuccess: () => {
      setCrudErr(null);
      setCrudMsg(`Deleted station ${selectedStationCode} across all dashboards.`);
      setSelectedStationCode('NGP-NAG-01');
      qc.invalidateQueries();
    },
    onError: (e: any) => setCrudErr(e.message || 'Delete requires Policymaker or Water Manager role'),
  });

  const ingestLiveReadingMut = useMutation({
    mutationFn: () =>
      apiFetch('/telemetry/ingest', {
        method: 'POST',
        body: JSON.stringify({
          source: 'researcher_live_input',
          run_downstream_pipeline: true,
          readings: [
            {
              station_id: selectedStationCode,
              timestamp: new Date().toISOString(),
              water_level_depth_m: Number(inputDepthM),
              discharge_lps: Number(inputDischarge) || 0,
              rainfall_mm: Number(inputRainfall) || 0,
            },
          ],
        }),
      }),
    onSuccess: (res: any) => {
      setCrudErr(null);
      setCrudMsg(
        `Ingested reading for ${selectedStationCode} (Valid: ${res.valid_readings}, Faults Filtered: ${res.faults_filtered}) — propagated to Hydrology, Forecasts, Alerts & all 4 dashboards.`
      );
      qc.invalidateQueries();
    },
    onError: (e: any) => setCrudErr(e.message || 'Reading ingest failed'),
  });

  const updateReadingMut = useMutation({
    mutationFn: ({ id, val, status }: { id: string; val: number; status: string }) =>
      apiFetch(`/telemetry/validated-readings/${id}`, {
        method: 'PATCH',
        body: JSON.stringify({ validated_value_m_bgl: val, qc_status: status }),
      }),
    onSuccess: () => {
      setCrudErr(null);
      setCrudMsg('Reading updated and hydrology recalculated across dashboards.');
      qc.invalidateQueries();
    },
    onError: (e: any) => setCrudErr(e.message || 'Reading update failed'),
  });

  const deleteReadingMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/telemetry/validated-readings/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      setCrudErr(null);
      setCrudMsg('Reading deleted and hydrology recalculated across dashboards.');
      qc.invalidateQueries();
    },
    onError: (e: any) => setCrudErr(e.message || 'Reading delete failed'),
  });

  const { data: dsData, isLoading: dsLoading } = useQuery({
    queryKey: ['researcher-datasets', selectedStationCode, qcFilter],
    queryFn: () =>
      apiFetch(
        `/analytics/researcher/datasets?station_code=${encodeURIComponent(selectedStationCode)}&qc_status=${qcFilter}&limit=200`
      ),
  });

  const { data: backtest, isLoading: btLoading } = useQuery({
    queryKey: ['researcher-backtest', selectedStationCode, horizon],
    queryFn: () =>
      apiFetch(
        `/analytics/researcher/actual-vs-predicted?station_code=${encodeURIComponent(selectedStationCode)}&horizon=${horizon}`
      ),
  });

  const { data: fcMetrics } = useQuery({
    queryKey: ['forecast-metrics'],
    queryFn: () => apiFetch('/analytics/forecast-metrics'),
  });

  const stMeta = dsData?.station || {};
  const qcSummary = dsData?.qc_summary || {};
  const hydroSummary = dsData?.hydrology_summary || {};
  const hmStats = dsData?.hydromet_stats || {};
  const globalBenchmarks = (fcMetrics?.comparison_table || []).filter((r: any) => r.horizon === horizon);

  const stationMetricEntries = Object.entries(backtest?.station_metrics || {}) as Array<[string, any]>;

  return (
    <div className="space-y-5">
      {/* Researcher Export & Controls Bar */}
      <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-[#111116]">
              Researcher Data &amp; Model Lab
            </h2>
            <p className="text-xs text-slate-600">
              Inspect clean vs. raw readings, climate datasets, and model holdout accuracy.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <StationSelectorBar />
            <div className="inline-flex rounded border border-slate-300 bg-slate-50 p-0.5 text-xs">
              {(['7d', '1m', '6m'] as const).map((h) => (
                <button
                  key={h}
                  onClick={() => setHorizon(h)}
                  className={`px-2.5 py-1 rounded font-semibold ${
                    horizon === h ? 'bg-[#0E0E12] text-white' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {h}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Scientific CSV Export Ribbon (Requirement #9) */}
        <div className="pt-3 border-t border-slate-100 flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-semibold text-slate-500 mr-1 flex items-center gap-1">
            <Download className="h-3.5 w-3.5 text-[#111116]" /> Scientific Exports:
          </span>
          {[
            {
              label: 'Validated + Hydromet (CSV)',
              ds: 'validated_hydromet',
              file: `${selectedStationCode}_validated_hydromet.csv`,
            },
            {
              label: 'Raw Sensor + QC Flags (CSV)',
              ds: 'raw_qc',
              file: `${selectedStationCode}_raw_qc_flags.csv`,
            },
            {
              label: '10-Yr Daily Archive (CSV)',
              ds: 'historical_10yr_daily',
              file: `${selectedStationCode}_10yr_daily.csv`,
              disabled: !dsData?.ten_year_archive_available,
            },
            {
              label: `Actual vs Predicted (${horizon} CSV)`,
              ds: 'actual_vs_predicted',
              file: `${selectedStationCode}_${horizon}_actual_vs_predicted.csv`,
              disabled: !backtest?.available,
            },
            {
              label: 'Multi-Horizon Benchmarks (CSV)',
              ds: 'model_benchmarks',
              file: 'aquasentinel_model_benchmarks.csv',
            },
          ].map((btn) => (
            <button
              key={btn.ds}
              disabled={btn.disabled}
              onClick={() =>
                downloadExportFile(
                  `/analytics/exports/research-dataset.csv?station_code=${encodeURIComponent(selectedStationCode)}&dataset=${btn.ds}&horizon=${horizon}`,
                  btn.file
                )
              }
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded border border-slate-300 bg-white text-[11px] font-medium text-[#111116] hover:bg-slate-50 disabled:opacity-40"
            >
              <FileSpreadsheet className="h-3 w-3 text-teal-700" />
              {btn.label}
            </button>
          ))}
        </div>
      </div>

      {/* Sub-Navigation Pills */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: 'backtest', label: '1. Model Comparison', icon: GitCompare },
          { id: 'historical', label: '2. 10-Yr Trends', icon: Activity },
          { id: 'hydromet', label: '3. Climate & Recharge', icon: CloudRain },
          { id: 'raw_qc', label: '4. Raw vs. QC Logs', icon: ShieldAlert },
          { id: 'crud', label: '5. Station & Telemetry CRUD', icon: Database },
        ].map((t) => {
          const Icon = t.icon;
          const active = subTab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => setSubTab(t.id as ResearcherTab)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold border transition-colors ${
                active
                  ? 'bg-[#0E0E12] text-white border-[#8B5CF6]'
                  : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
              }`}
            >
              <Icon className={`h-3.5 w-3.5 ${active ? 'text-teal-300' : 'text-teal-700'}`} />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: Requirements #7 & #8 — Actual vs Predicted + XGBoost / RF / LSTM Comparison */}
      {subTab === 'backtest' && (
        <div className="space-y-5">
          {btLoading ? (
            <div className="bg-white border border-slate-200 rounded-lg p-6 text-xs text-slate-500">
              Evaluating chronological holdout predictions across Random Forest, XGBoost, and PyTorch LSTM...
            </div>
          ) : backtest?.available ? (
            <>
              <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-[#111116]">
                      Actual vs Predicted Groundwater Depth ({selectedStationCode} · {horizon} Chronological Holdout)
                    </h3>
                    <p className="text-xs text-slate-500">
                      Train Cutoff: <strong>{backtest.train_cutoff}</strong> → Out-of-Sample Window:{' '}
                      <strong>
                        {backtest.test_start} to {backtest.test_end}
                      </strong>{' '}
                      ({backtest.holdout_samples} observations · Zero Future Leakage)
                    </p>
                  </div>
                  <span className="px-2.5 py-1 rounded bg-teal-50 border border-teal-200 text-[11px] font-semibold text-teal-800">
                    Global Champion ({horizon}): {backtest.champion_model}
                  </span>
                </div>

                <div className="h-80">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={backtest.points}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#EFE6EB" />
                      <XAxis dataKey="target_date" tick={{ fontSize: 10 }} minTickGap={18} />
                      <YAxis reversed domain={['auto', 'auto']} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend wrapperStyle={{ fontSize: 12 }} />
                      <Line type="monotone" dataKey="actual_depth_m" name="Actual Observed (m_bgl)" stroke="#111116" strokeWidth={2.5} dot={false} />
                      <Line type="monotone" dataKey="xgboost_m" name="XGBoost" stroke="#8B5CF6" strokeWidth={1.8} dot={false} />
                      <Line type="monotone" dataKey="random_forest_m" name="Random Forest" stroke="#EC4899" strokeWidth={1.6} strokeDasharray="4 2" dot={false} />
                      <Line type="monotone" dataKey="lstm_m" name="PyTorch LSTM" stroke="#F97316" strokeWidth={1.6} strokeDasharray="2 2" dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* Per-Station Holdout Metrics Table */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
                  <div className="px-4 py-3 border-b border-slate-200 text-xs font-semibold text-[#111116]">
                    Station-Level Holdout Error Comparison ({selectedStationCode} · {horizon})
                  </div>
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="px-4 py-2">Model Family</th>
                        <th className="px-4 py-2">MAE (m)</th>
                        <th className="px-4 py-2">RMSE (m)</th>
                        <th className="px-4 py-2">R²</th>
                        <th className="px-4 py-2">Bias (m)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {stationMetricEntries.map(([modelName, m]) => (
                        <tr
                          key={modelName}
                          className={['xgboost', 'random_forest', 'lstm'].includes(modelName) ? 'bg-slate-50/60 font-medium' : ''}
                        >
                          <td className="px-4 py-2 font-semibold text-[#111116]">{modelName}</td>
                          <td className="px-4 py-2 tabular-nums">{m.mae_m ?? '—'}</td>
                          <td className="px-4 py-2 tabular-nums">{m.rmse_m ?? '—'}</td>
                          <td className="px-4 py-2 tabular-nums">{m.r2 ?? '—'}</td>
                          <td className="px-4 py-2 tabular-nums">{m.bias_m ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {/* Actual vs Predicted Residual Inspection Sample */}
                <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
                  <div className="px-4 py-3 border-b border-slate-200 text-xs font-semibold text-[#111116]">
                    Holdout Residual Table (Recent 25 Targets · m_bgl)
                  </div>
                  <div className="overflow-y-auto max-h-72">
                    <table className="w-full text-[11px] text-left">
                      <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 sticky top-0">
                        <tr>
                          <th className="px-3 py-2">Target Date</th>
                          <th className="px-3 py-2">Actual</th>
                          <th className="px-3 py-2">RF (Err)</th>
                          <th className="px-3 py-2">XGB (Err)</th>
                          <th className="px-3 py-2">LSTM (Err)</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 tabular-nums">
                        {backtest.points.slice(-25).reverse().map((p: any) => (
                          <tr key={p.target_date}>
                            <td className="px-3 py-1.5 text-slate-600">{p.target_date}</td>
                            <td className="px-3 py-1.5 font-semibold text-[#111116]">{p.actual_depth_m}</td>
                            <td className="px-3 py-1.5">
                              {p.random_forest_m} <span className="text-slate-500">({p.residual_rf_m >= 0 ? `+${p.residual_rf_m}` : p.residual_rf_m})</span>
                            </td>
                            <td className="px-3 py-1.5">
                              {p.xgboost_m} <span className="text-slate-500">({p.residual_xgb_m >= 0 ? `+${p.residual_xgb_m}` : p.residual_xgb_m})</span>
                            </td>
                            <td className="px-3 py-1.5">
                              {p.lstm_m} <span className="text-slate-500">({p.residual_lstm_m >= 0 ? `+${p.residual_lstm_m}` : p.residual_lstm_m})</span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            </>
          ) : (
            <div className="bg-white border border-amber-200 rounded-lg p-5 text-xs text-amber-900">
              {backtest?.reason || `Multi-year holdout backtest unavailable for unseen site ${selectedStationCode}. Select a 10-year benchmark station (e.g. NGP-HNG-01, NGP-NAG-01, VRD-AMR-01).`}
            </div>
          )}

          {/* Global Network Benchmark Reference */}
          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 text-xs font-semibold text-[#111116]">
              Network-Wide Chronological Holdout Comparison ({horizon} · 12 Nagpur/Vidarbha Stations)
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="px-4 py-2">Model</th>
                    <th className="px-4 py-2">Champion</th>
                    <th className="px-4 py-2">MAE (m)</th>
                    <th className="px-4 py-2">RMSE (m)</th>
                    <th className="px-4 py-2">R²</th>
                    <th className="px-4 py-2">90% PI Coverage</th>
                    <th className="px-4 py-2">vs Persistence</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {globalBenchmarks.map((r: any) => (
                    <tr key={r.model_family} className={r.is_champion ? 'bg-teal-50/50 font-medium' : ''}>
                      <td className="px-4 py-2 font-semibold text-[#111116]">{r.model_family}</td>
                      <td className="px-4 py-2">{r.is_champion ? 'CHAMPION' : '—'}</td>
                      <td className="px-4 py-2 tabular-nums">{r.mae_m}</td>
                      <td className="px-4 py-2 tabular-nums">{r.rmse_m}</td>
                      <td className="px-4 py-2 tabular-nums">{r.r2}</td>
                      <td className="px-4 py-2 tabular-nums">{r.pi90_coverage_pct}%</td>
                      <td className="px-4 py-2 tabular-nums text-teal-700">+{r.persistence_improvement_pct}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: Requirements #1 & #4 — 10-Year Historical Series & Seasonal Analysis */}
      {subTab === 'historical' && (
        <div className="space-y-5">
          {dsData?.ten_year_archive_available ? (
            <>
              <div className="bg-white border border-slate-200 rounded-lg p-5">
                <h3 className="text-sm font-semibold text-[#111116] mb-1">
                  10-Year Monthly Groundwater Depth & Rainfall Series ({selectedStationCode} · 2016–2026)
                </h3>
                <p className="text-xs text-slate-500 mb-4">
                  Calibrated multi-year depth envelope vs. monthly precipitation across Deccan Basalt / Alluvial cycles.
                </p>
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart data={dsData.ten_year_monthly}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#EFE6EB" />
                      <XAxis dataKey="month" tick={{ fontSize: 10 }} minTickGap={20} />
                      <YAxis yAxisId="depth" reversed domain={['auto', 'auto']} tick={{ fontSize: 11 }} />
                      <YAxis yAxisId="rain" orientation="right" tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend wrapperStyle={{ fontSize: 12 }} />
                      <Bar yAxisId="rain" dataKey="rainfall_mm" name="Monthly Rainfall (mm)" fill="#DDD6FE" />
                      <Line yAxisId="depth" type="monotone" dataKey="mean_depth_m" name="Mean Depth (m_bgl)" stroke="#8B5CF6" strokeWidth={2} dot={false} />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-200 text-xs font-semibold text-[#111116]">
                  Annual Seasonal Groundwater Decomposition (Pre-Monsoon vs Monsoon vs Post-Monsoon Fluctuation)
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="px-4 py-2">Year</th>
                        <th className="px-4 py-2">Winter (Jan–Feb)</th>
                        <th className="px-4 py-2">Pre-Monsoon (Mar–May)</th>
                        <th className="px-4 py-2">Monsoon (Jun–Sep)</th>
                        <th className="px-4 py-2">Post-Monsoon (Oct–Dec)</th>
                        <th className="px-4 py-2">Seasonal Rise (Δh)</th>
                        <th className="px-4 py-2">Annual Rain (mm)</th>
                        <th className="px-4 py-2">Mean ET (mm/day)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 tabular-nums">
                      {(dsData.seasonal_yearly || []).map((s: any) => (
                        <tr key={s.year}>
                          <td className="px-4 py-2 font-semibold text-[#111116]">{s.year}</td>
                          <td className="px-4 py-2">{s.winter_m ?? '—'} m</td>
                          <td className="px-4 py-2">{s.pre_monsoon_m ?? '—'} m</td>
                          <td className="px-4 py-2">{s.monsoon_m ?? '—'} m</td>
                          <td className="px-4 py-2">{s.post_monsoon_m ?? '—'} m</td>
                          <td className="px-4 py-2 font-medium text-teal-700">{s.fluctuation_m ?? '—'} m</td>
                          <td className="px-4 py-2">{s.annual_rainfall_mm} mm</td>
                          <td className="px-4 py-2">{s.mean_et_mm_day}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : (
            <div className="bg-white border border-slate-200 rounded-lg p-5 text-xs text-slate-600">
              10-year archive series not present for live-injected station {selectedStationCode}. Switch to the Raw Readings & QC tab to inspect its persisted DWLR telemetry.
            </div>
          )}
        </div>
      )}

      {/* TAB 3: Requirements #3 & #5 — Hydrometeorology, Soil, Recharge & Extraction */}
      {subTab === 'hydromet' && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-white border border-slate-200 rounded-lg p-4">
              <div className="text-xs text-slate-500">Soil & Lithology (NBSS / CGWB)</div>
              <div className="text-sm font-semibold text-[#111116] mt-1">{stMeta.soil_type || '—'}</div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                {stMeta.aquifer_type} (Sy={stMeta.specific_yield}) · {stMeta.land_use}
              </div>
            </div>
            <div className="bg-white border border-slate-200 rounded-lg p-4">
              <div className="text-xs text-slate-500">Precipitation & Evapotranspiration</div>
              <div className="text-sm font-semibold text-[#111116] mt-1 tabular-nums">
                {hmStats.rainfall_total_mm ?? 0} mm / {hmStats.et_total_mm ?? '—'} mm ET
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                Temp Mean: {hmStats.temp_mean_c ?? '—'}°C (Max {hmStats.temp_max_c ?? '—'}°C)
              </div>
            </div>
            <div className="bg-white border border-slate-200 rounded-lg p-4">
              <div className="text-xs text-slate-500">WTF Recharge Assessment (R = Sy × Δh)</div>
              <div className="text-lg font-semibold text-teal-700 mt-1 tabular-nums">
                {hydroSummary.estimated_wtf_recharge_mm ?? '—'} mm
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                Rise Δh={hydroSummary.measured_water_table_rise_m ?? '—'}m · Rain corr r={hydroSummary.rainfall_correlation_r ?? 'N/A'}
              </div>
            </div>
            <div className="bg-white border border-slate-200 rounded-lg p-4">
              <div className="text-xs text-slate-500">CGWB Stage of Extraction</div>
              <div className="text-lg font-semibold text-[#111116] mt-1 tabular-nums">
                {hydroSummary.stage_of_extraction_pct !== null && hydroSummary.stage_of_extraction_pct !== undefined
                  ? `${hydroSummary.stage_of_extraction_pct}%`
                  : 'UNKNOWN'}{' '}
                <span className="text-[10px] font-medium text-slate-500">({hydroSummary.extraction_data_status})</span>
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                {hydroSummary.extraction_category} · Slope {hydroSummary.water_table_slope_m_per_day ?? '—'} m/d
              </div>
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-lg p-5">
            <h3 className="text-sm font-semibold text-[#111116] mb-1">
              High-Frequency Hydrometeorological Covariates vs. Validated GWL ({selectedStationCode})
            </h3>
            <p className="text-xs text-slate-500 mb-4">
              6-hourly Rainfall (mm), Temperature (°C), Evapotranspiration (mm), and Validated Depth (m_bgl).
            </p>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={dsData?.hydromet_series || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#EFE6EB" />
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} minTickGap={22} />
                  <YAxis yAxisId="left" tick={{ fontSize: 11 }} />
                  <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar yAxisId="right" dataKey="rainfall_mm" name="Rainfall (mm)" fill="#DDD6FE" />
                  <Line yAxisId="left" type="monotone" dataKey="temperature_c" name="Temperature (°C)" stroke="#EC4899" dot={false} />
                  <Line yAxisId="left" type="monotone" dataKey="evapotranspiration_mm" name="ET (mm)" stroke="#F97316" dot={false} />
                  <Line yAxisId="left" type="monotone" dataKey="validated_depth_m" name="Valid Depth (m_bgl)" stroke="#111116" strokeWidth={2} dot={false} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      {/* TAB 4: Requirements #1, #2 & #6 — Raw Readings, Quality Flags & Anomaly Validation */}
      {subTab === 'raw_qc' && (
        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-lg p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="font-semibold text-[#111116] flex items-center gap-1">
                <Database className="h-3.5 w-3.5 text-teal-700" /> Persisted Archive ({qcSummary.total_persisted_readings ?? 0} rows):
              </span>
              {Object.entries(qcSummary.status_counts || {}).map(([st, cnt]) => (
                <span key={st} className="px-2 py-0.5 rounded border border-slate-200 bg-slate-50 tabular-nums">
                  {st}: <strong>{cnt as number}</strong>
                </span>
              ))}
            </div>

            <div className="flex items-center gap-2 text-xs">
              <span className="text-slate-600 font-medium">Filter QC Flag:</span>
              <select
                value={qcFilter}
                onChange={(e) => setQcFilter(e.target.value)}
                className="px-2.5 py-1 border border-slate-300 rounded bg-white text-xs"
              >
                <option value="ALL">ALL FLAGS</option>
                <option value="VALID">VALID</option>
                <option value="SUSPECT">SUSPECT</option>
                <option value="INVALID">INVALID</option>
                <option value="MISSING">MISSING</option>
                <option value="IMPUTED">IMPUTED</option>
              </select>
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between text-xs font-semibold text-[#111116]">
              <span className="flex items-center gap-1.5">
                <FlaskConical className="h-3.5 w-3.5 text-teal-700" /> Raw Sensor Telemetry vs. Causal QC Flags ({selectedStationCode})
              </span>
              <span className="font-normal text-slate-500">
                {dsLoading ? 'Loading...' : `Showing ${dsData?.readings_table?.length || 0} rows`}
              </span>
            </div>
            <div className="overflow-x-auto max-h-96">
              <table className="w-full text-[11px] text-left">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 sticky top-0">
                  <tr>
                    <th className="px-3 py-2">Timestamp (UTC)</th>
                    <th className="px-3 py-2">Raw Orig (Unit)</th>
                    <th className="px-3 py-2">Raw m_bgl</th>
                    <th className="px-3 py-2">Validated m_bgl</th>
                    <th className="px-3 py-2">QC Status</th>
                    <th className="px-3 py-2">Fault Type</th>
                    <th className="px-3 py-2">Scores (F / D)</th>
                    <th className="px-3 py-2">ML Eligible</th>
                    <th className="px-3 py-2">Detection Method & Reason</th>
                    <th className="px-3 py-2">CRUD</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(dsData?.readings_table || []).map((r: any, idx: number) => (
                    <tr key={idx} className={r.qc_status !== 'VALID' ? 'bg-amber-50/40' : ''}>
                      <td className="px-3 py-1.5 tabular-nums whitespace-nowrap">{r.timestamp.slice(0, 19).replace('T', ' ')}</td>
                      <td className="px-3 py-1.5 tabular-nums">
                        {r.original_value ?? 'NULL'} <span className="text-slate-500">({r.original_unit})</span>
                      </td>
                      <td className="px-3 py-1.5 tabular-nums">{r.raw_value_m_bgl ?? 'NULL'}</td>
                      <td className="px-3 py-1.5 tabular-nums font-semibold text-[#111116]">{r.validated_value_m_bgl ?? 'EXCLUDED'}</td>
                      <td className="px-3 py-1.5">
                        <span
                          className={`px-1.5 py-0.5 rounded font-semibold ${
                            r.qc_status === 'VALID'
                              ? 'bg-teal-50 text-teal-800 border border-teal-200'
                              : r.qc_status === 'INVALID'
                              ? 'bg-red-50 text-red-700 border border-red-200'
                              : 'bg-amber-50 text-amber-800 border border-amber-200'
                          }`}
                        >
                          {r.qc_status}
                        </span>
                      </td>
                      <td className="px-3 py-1.5">{r.fault_type}</td>
                      <td className="px-3 py-1.5 tabular-nums">
                        {r.sensor_fault_score} / {r.depletion_score}
                      </td>
                      <td className="px-3 py-1.5">{r.forecast_eligible ? 'YES' : 'NO'}</td>
                      <td className="px-3 py-1.5 text-slate-600 max-w-xs truncate" title={r.reason}>
                        <strong>[{r.detection_method}]</strong> {r.reason}
                      </td>
                      <td className="px-3 py-1.5 whitespace-nowrap">
                        {canWrite && r.id && (
                          <div className="inline-flex gap-1">
                            <button
                              type="button"
                              onClick={() => {
                                const nextVal = window.prompt('Edit validated depth (m_bgl):', String(r.validated_value_m_bgl ?? r.raw_value_m_bgl ?? 10));
                                const nextSt = window.prompt('QC status (VALID / SUSPECT / INVALID):', r.qc_status);
                                if (nextVal !== null && nextSt) {
                                  updateReadingMut.mutate({ id: r.id, val: Number(nextVal), status: nextSt.trim().toUpperCase() });
                                }
                              }}
                              className="px-1.5 py-0.5 rounded border border-slate-300 bg-white text-[10px] hover:bg-slate-50"
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                if (window.confirm('Delete this reading?')) {
                                  deleteReadingMut.mutate(r.id);
                                }
                              }}
                              className="px-1.5 py-0.5 rounded border border-red-200 bg-white text-[10px] text-red-700 hover:bg-red-50"
                            >
                              Del
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 5: Live Station & Telemetry CRUD Input Console */}
      {subTab === 'crud' && (
        <div className="space-y-4">
          {crudMsg && <div className="p-3 rounded-lg bg-teal-50 border border-teal-200 text-xs text-teal-900">{crudMsg}</div>}
          {crudErr && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{crudErr}</div>}

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
            <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-3">
              <div className="font-semibold text-sm text-[#111116]">1. Input Live DWLR Reading ({selectedStationCode})</div>
              <p className="text-[11px] text-slate-500">
                Primary entry point: runs QC → Recharge &amp; Extraction → 7d/1m/6m Forecasts → Crisis Alert → Officer Ticket across all 4 dashboards.
              </p>
              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="block text-slate-600 mb-1">Depth (m bgl)</label>
                  <input value={inputDepthM} onChange={(e) => setInputDepthM(e.target.value)} className="w-full px-2 py-1.5 border border-slate-300 rounded" />
                </div>
                <div>
                  <label className="block text-slate-600 mb-1">Discharge (L/s)</label>
                  <input value={inputDischarge} onChange={(e) => setInputDischarge(e.target.value)} className="w-full px-2 py-1.5 border border-slate-300 rounded" />
                </div>
                <div>
                  <label className="block text-slate-600 mb-1">Rainfall (mm)</label>
                  <input value={inputRainfall} onChange={(e) => setInputRainfall(e.target.value)} className="w-full px-2 py-1.5 border border-slate-300 rounded" />
                </div>
              </div>
              <button
                type="button"
                disabled={!canWrite || ingestLiveReadingMut.isPending}
                onClick={() => ingestLiveReadingMut.mutate()}
                className="w-full py-2 rounded bg-[#0E0E12] text-white font-semibold hover:bg-[#27272F] disabled:opacity-40"
              >
                {ingestLiveReadingMut.isPending ? 'Transmitting...' : 'Ingest Reading & Run Pipeline'}
              </button>
            </div>

            <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-3">
              <div className="font-semibold text-sm text-[#111116]">2. Register New DWLR Station</div>
              <div className="grid grid-cols-2 gap-2">
                <input value={newCode} onChange={(e) => setNewCode(e.target.value)} placeholder="Code (e.g. NGP-NEW-01)" className="px-2 py-1.5 border border-slate-300 rounded" />
                <input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Station Name" className="px-2 py-1.5 border border-slate-300 rounded" />
                <input value={newDistrict} onChange={(e) => setNewDistrict(e.target.value)} placeholder="District" className="px-2 py-1.5 border border-slate-300 rounded" />
                <input value={newTaluka} onChange={(e) => setNewTaluka(e.target.value)} placeholder="Taluka" className="px-2 py-1.5 border border-slate-300 rounded" />
              </div>
              <div>
                <label className="block text-slate-600 mb-1">Critical Threshold (m_bgl)</label>
                <input value={newCriticalM} onChange={(e) => setNewCriticalM(e.target.value)} className="w-full px-2 py-1.5 border border-slate-300 rounded" />
              </div>
              <button
                type="button"
                disabled={!canWrite || !newCode.trim() || !newName.trim() || createStationMut.isPending}
                onClick={() => createStationMut.mutate()}
                className="w-full py-2 rounded bg-teal-700 text-white font-semibold hover:bg-teal-800 disabled:opacity-40"
              >
                Create Station
              </button>
            </div>

            <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-3">
              <div className="font-semibold text-sm text-[#111116]">3. Edit / Delete Station ({selectedStationCode})</div>
              <p className="text-[11px] text-slate-500">
                Modify threshold or remove station record cleanly across GIS Map, Policymaker Queue &amp; Water Manager Desk.
              </p>
              <div>
                <label className="block text-slate-600 mb-1">New Critical Threshold (m_bgl)</label>
                <input
                  value={editCriticalM}
                  onChange={(e) => setEditCriticalM(e.target.value)}
                  placeholder={String(stMeta.thresholds?.critical ?? 18.0)}
                  className="w-full px-2 py-1.5 border border-slate-300 rounded"
                />
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={!canWrite || !editCriticalM || updateStationMut.isPending}
                  onClick={() => updateStationMut.mutate()}
                  className="flex-1 py-2 rounded border border-slate-300 bg-white text-[#111116] font-semibold hover:bg-slate-50 disabled:opacity-40"
                >
                  Update Threshold
                </button>
                <button
                  type="button"
                  disabled={!user || !['policymaker', 'water_manager'].includes(user.role) || deleteStationMut.isPending}
                  onClick={() => {
                    if (window.confirm(`Delete station ${selectedStationCode} and its telemetry?`)) {
                      deleteStationMut.mutate(selectedStationCode);
                    }
                  }}
                  className="px-3 py-2 rounded border border-red-200 bg-red-50 text-red-700 font-semibold hover:bg-red-100 disabled:opacity-40"
                >
                  Delete Station
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
