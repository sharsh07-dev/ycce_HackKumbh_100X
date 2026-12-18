import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Database,
  Play,
  RefreshCw,
  ShieldAlert,
  Upload,
} from 'lucide-react';
import { apiFetch } from '../../services/api';
import { riskStyleFor } from './jalrakshakTheme';

/* -------------------------------------------------------------------------- */
/* Page 5: Data Sources & Chronological Model Management                      */
/* -------------------------------------------------------------------------- */

export const VidarbhaDataModelsPage: React.FC = () => {
  const qc = useQueryClient();
  const [targetFilter, setTargetFilter] = useState<string>('agricultural');
  const [horizonFilter, setHorizonFilter] = useState<number>(30);
  const [uploadStatus, setUploadStatus] = useState<string>('');

  const { data: sourcesData } = useQuery({
    queryKey: ['jalrakshak-sources'],
    queryFn: () => apiFetch<any>('/data-sources'),
  });
  const { data: dqData } = useQuery({
    queryKey: ['jalrakshak-data-quality'],
    queryFn: () => apiFetch<any>('/data-quality'),
  });
  const { data: perfData } = useQuery({
    queryKey: ['jalrakshak-model-perf', targetFilter, horizonFilter],
    queryFn: () =>
      apiFetch<any>(
        `/models/performance?target_type=${targetFilter}&horizon_days=${horizonFilter}&district_name=ALL`
      ),
  });

  const syncMutation = useMutation({
    mutationFn: ({ sourceKey, simulateFailure }: { sourceKey: string; simulateFailure: boolean }) =>
      apiFetch<any>(`/data-sources/${sourceKey}/sync`, {
        method: 'POST',
        body: JSON.stringify({ simulate_failure: simulateFailure, district_filter: 'Nagpur' }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['jalrakshak-sources'] });
      qc.invalidateQueries({ queryKey: ['jalrakshak-data-quality'] });
      qc.invalidateQueries({ queryKey: ['jalrakshak-overview'] });
    },
  });

  const trainMutation = useMutation({
    mutationFn: () =>
      apiFetch<any>('/models/train', {
        method: 'POST',
        body: JSON.stringify({ horizons: [30, 60, 90, 120, 180], rebuild_features: true }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['jalrakshak-model-perf'] });
    },
  });

  const handleCsvUpload = async (sourceKey: string, file: File) => {
    setUploadStatus(`Uploading ${file.name} to ${sourceKey}...`);
    const fd = new FormData();
    fd.append('file', file);
    try {
      const token = localStorage.getItem('aqua_token');
      const res = await fetch(`/api/v1/data-sources/${sourceKey}/upload`, {
        method: 'POST',
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: fd,
      });
      const data = await res.json();
      setUploadStatus(`Uploaded to ${sourceKey}: ${data.records_cleaned ?? 0} valid rows imported.`);
      qc.invalidateQueries({ queryKey: ['jalrakshak-sources'] });
      qc.invalidateQueries({ queryKey: ['jalrakshak-data-quality'] });
    } catch (e: any) {
      setUploadStatus(`Upload error: ${e.message}`);
    }
  };

  return (
    <div className="space-y-6">
      <div className="livo-card p-6 bg-gradient-to-br from-white via-[#FFF7FA] to-[#FDF2F5] flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-[#0E0E12] flex items-center gap-2">
            <Database className="w-6 h-6 text-[#8B5CF6]" />
            Public Data Ingestion Engine &amp; Chronological Model Registry
          </h1>
          <p className="text-xs text-[#52525B] mt-1">
            Monitor live API sync health, upload GSDA / India-WRIS station datasets, inspect failed sources without fake fallback values, and verify out-of-sample rolling backtest metrics.
          </p>
        </div>
        <button
          onClick={() => trainMutation.mutate()}
          disabled={trainMutation.isPending}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-2xl bg-gradient-to-r from-[#8B5CF6] via-[#EC4899] to-[#F97316] text-white text-xs font-bold shadow-sm hover:opacity-95 disabled:opacity-60"
        >
          <Cpu className={`w-4 h-4 ${trainMutation.isPending ? 'animate-spin' : ''}`} />
          {trainMutation.isPending ? 'Backtesting 5 Horizons...' : 'Retrain All Horizons (30–180d)'}
        </button>
      </div>

      {/* Data Quality Warnings Banner */}
      {dqData?.warnings?.length > 0 && (
        <div className="livo-card p-4 bg-[#FFF7ED] border border-[#FED7AA] text-xs text-[#9A3412]">
          <div className="font-bold flex items-center gap-1.5 mb-1">
            <ShieldAlert className="w-4 h-4 text-[#F97316]" /> Honest Data Quality &amp; Configuration Alerts
          </div>
          <ul className="list-disc pl-5 space-y-0.5">
            {dqData.warnings.slice(0, 6).map((w: string, i: number) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Data Sources Table */}
      <div className="livo-card p-5">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-base font-bold text-[#0E0E12]">Configured Public Sources &amp; Manual Ingestion Pipelines</h2>
          {uploadStatus && <span className="text-xs font-semibold text-[#047857]">{uploadStatus}</span>}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-[#FCE7F3] text-[#71717A]">
                <th className="py-2 pr-3">Source</th>
                <th className="py-2 px-3">Status</th>
                <th className="py-2 px-3">Latest Obs</th>
                <th className="py-2 px-3">Coverage</th>
                <th className="py-2 px-3">Imported</th>
                <th className="py-2 px-3">Quality</th>
                <th className="py-2 pl-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#FCE7F3]/60">
              {(sourcesData?.sources || []).map((s: any) => (
                <tr key={s.id} className="hover:bg-[#FFFCFD]">
                  <td className="py-2.5 pr-3">
                    <div className="font-bold text-[#0E0E12]">{s.name}</div>
                    <div className="text-[11px] text-[#71717A]">{s.spatial_resolution}</div>
                    {s.error_details && <div className="text-[10px] text-[#BE123C] mt-0.5">{s.error_details}</div>}
                  </td>
                  <td className="py-2.5 px-3">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        s.status === 'SYNCED'
                          ? 'bg-[#ECFDF5] text-[#047857]'
                          : s.status === 'AUTH_REQUIRED'
                          ? 'bg-[#FFF7ED] text-[#C2410C]'
                          : s.status === 'FAILED'
                          ? 'bg-[#FFF1F2] text-[#BE123C]'
                          : 'bg-[#F4F4F5] text-[#52525B]'
                      }`}
                    >
                      {s.status}
                    </span>
                  </td>
                  <td className="py-2.5 px-3">{s.latest_observation_date || 'None'}</td>
                  <td className="py-2.5 px-3">{s.historical_coverage}</td>
                  <td className="py-2.5 px-3 font-bold">{s.records_imported}</td>
                  <td className="py-2.5 px-3">{s.data_quality_score}%</td>
                  <td className="py-2.5 pl-3">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        onClick={() => syncMutation.mutate({ sourceKey: s.source_key, simulateFailure: false })}
                        className="px-2.5 py-1 rounded-lg bg-[#0E0E12] text-white text-[10px] font-semibold hover:opacity-90"
                      >
                        Sync
                      </button>
                      <button
                        onClick={() => syncMutation.mutate({ sourceKey: s.source_key, simulateFailure: true })}
                        className="px-2.5 py-1 rounded-lg bg-[#FFF1F2] text-[#BE123C] text-[10px] font-semibold border border-[#FECDD3]"
                      >
                        Test Fail
                      </button>
                      <label className="px-2.5 py-1 rounded-lg bg-[#FDF2F5] text-[#9D174D] text-[10px] font-semibold border border-[#FBCFE8] cursor-pointer inline-flex items-center gap-1">
                        <Upload className="w-3 h-3" /> CSV
                        <input
                          type="file"
                          accept=".csv"
                          className="hidden"
                          onChange={(e) => {
                            const f = e.target.files?.[0];
                            if (f) handleCsvUpload(s.source_key, f);
                          }}
                        />
                      </label>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Model Backtesting Performance Matrix */}
      <div className="livo-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-base font-bold text-[#0E0E12]">Chronological Rolling-Origin Backtest Metrics</h2>
            <p className="text-xs text-[#71717A]">Strict temporal expanding-window splits comparing ML models against Climatology &amp; Persistence baselines</p>
          </div>
          <div className="flex items-center gap-2">
            {['meteorological', 'agricultural'].map((t) => (
              <button
                key={t}
                onClick={() => setTargetFilter(t)}
                className={`px-3 py-1.5 rounded-xl text-xs font-bold capitalize ${
                  targetFilter === t ? 'bg-[#0E0E12] text-white' : 'bg-[#FDF2F5] text-[#52525B]'
                }`}
              >
                {t}
              </button>
            ))}
            <select
              value={horizonFilter}
              onChange={(e) => setHorizonFilter(Number(e.target.value))}
              className="px-3 py-1.5 rounded-xl bg-white border border-[#FCE7F3] text-xs font-bold"
            >
              {[30, 60, 90, 120, 180].map((h) => (
                <option key={h} value={h}>
                  {h}d Horizon
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-[#FCE7F3] text-[#71717A]">
                <th className="py-2 pr-3">Model / Algorithm</th>
                <th className="py-2 px-3">F1-Score</th>
                <th className="py-2 px-3">ROC-AUC</th>
                <th className="py-2 px-3">PR-AUC</th>
                <th className="py-2 px-3">Precision</th>
                <th className="py-2 px-3">Recall</th>
                <th className="py-2 px-3">Brier Score</th>
                <th className="py-2 px-3">MAE</th>
                <th className="py-2 px-3">RMSE</th>
                <th className="py-2 pl-3">R²</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#FCE7F3]/60">
              {(perfData?.evaluations || []).map((ev: any) => (
                <tr key={ev.id} className={ev.is_champion ? 'bg-[#ECFDF5]/50 font-semibold' : ''}>
                  <td className="py-2.5 pr-3">
                    <span className="text-[#0E0E12]">{ev.algorithm.replace('_', ' ').toUpperCase()}</span>
                    {ev.is_champion && (
                      <span className="ml-2 px-2 py-0.5 rounded-full bg-[#10B981] text-white text-[10px]">CHAMPION</span>
                    )}
                  </td>
                  <td className="py-2.5 px-3">{ev.f1_score ?? '—'}</td>
                  <td className="py-2.5 px-3">{ev.roc_auc ?? '—'}</td>
                  <td className="py-2.5 px-3">{ev.pr_auc ?? '—'}</td>
                  <td className="py-2.5 px-3">{ev.precision ?? '—'}</td>
                  <td className="py-2.5 px-3">{ev.recall ?? '—'}</td>
                  <td className="py-2.5 px-3">{ev.brier_score ?? '—'}</td>
                  <td className="py-2.5 px-3">{ev.mae ?? '—'}</td>
                  <td className="py-2.5 px-3">{ev.rmse ?? '—'}</td>
                  <td className="py-2.5 pl-3">{ev.r2 ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* Page 6: Early Warning Alerts & Hydrogeology-Checked Preventive Planning    */
/* -------------------------------------------------------------------------- */

export const VidarbhaPlanningPage: React.FC = () => {
  const qc = useQueryClient();
  const [remarksById, setRemarksById] = useState<Record<string, string>>({});
  const [errorMsg, setErrorMsg] = useState<string>('');

  const { data: alertsData } = useQuery({
    queryKey: ['jalrakshak-alerts'],
    queryFn: () => apiFetch<any>('/alerts'),
  });
  const { data: interventionsData } = useQuery({
    queryKey: ['jalrakshak-interventions'],
    queryFn: () => apiFetch<any>('/interventions'),
  });

  const alertMutation = useMutation({
    mutationFn: ({ id, status, feedback }: { id: string; status: string; feedback: string }) =>
      apiFetch<any>(`/alerts/${id}/acknowledge`, {
        method: 'POST',
        body: JSON.stringify({ status, feedback_notes: feedback }),
      }),
    onSuccess: () => {
      setErrorMsg('');
      qc.invalidateQueries({ queryKey: ['jalrakshak-alerts'] });
    },
    onError: (e: any) => setErrorMsg(e.message || 'Action blocked'),
  });

  const interventionMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiFetch<any>(`/interventions/${id}`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['jalrakshak-interventions'] }),
  });

  return (
    <div className="space-y-6">
      <div className="livo-card p-6 bg-gradient-to-br from-white via-[#FFF7FA] to-[#FDF2F5]">
        <h1 className="text-2xl font-extrabold text-[#0E0E12] flex items-center gap-2">
          <AlertTriangle className="w-6 h-6 text-[#EC4899]" />
          Early Warning Desk &amp; Hydrogeology-Checked Preventive Planning
        </h1>
        <p className="text-xs text-[#52525B] mt-1">
          Alerts are strictly triggered when calibrated ML forecasts cross High/Severe thresholds. Closing an alert requires field verification remarks stored in the audit log.
        </p>
        {errorMsg && (
          <div className="mt-3 p-3 rounded-xl bg-[#FFF1F2] border border-[#FECDD3] text-xs font-semibold text-[#BE123C]">
            {errorMsg}
          </div>
        )}
      </div>

      {/* Early Warning Alerts */}
      <div className="livo-card p-5 space-y-4">
        <h2 className="text-base font-bold text-[#0E0E12]">
          Evidence-Triggered Drought Alerts ({alertsData?.count ?? 0})
        </h2>
        {(alertsData?.alerts || []).length === 0 ? (
          <div className="text-xs text-[#71717A] py-8 text-center bg-[#FDF2F5]/50 rounded-2xl">
            No High/Severe Vidarbha drought threshold crossings active right now. Forecasts under &lt;58% probability do not emit false alarms.
          </div>
        ) : (
          <div className="space-y-3">
            {(alertsData?.alerts || []).map((a: any) => {
              const st = riskStyleFor(a.risk_category);
              return (
                <div key={a.id} className="rounded-2xl border border-[#FCE7F3] bg-white p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="text-[11px] font-mono text-[#71717A]">{a.alert_code}</span>
                      <h3 className="text-sm font-extrabold text-[#0E0E12]">{a.title}</h3>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${st.bg} ${st.text} ${st.border}`}>
                        {Math.round(a.probability * 100)}% Probability
                      </span>
                      <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-[#0E0E12] text-white">
                        {a.status}
                      </span>
                    </div>
                  </div>
                  <p className="text-xs text-[#3F3F46]">{a.explanation}</p>
                  <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[#FCE7F3]">
                    <input
                      type="text"
                      placeholder="Field verification remarks (required to Resolve)..."
                      value={remarksById[a.id] ?? a.feedback_notes ?? ''}
                      onChange={(e) => setRemarksById((prev) => ({ ...prev, [a.id]: e.target.value }))}
                      className="flex-1 min-w-[220px] px-3 py-1.5 rounded-xl bg-[#FDF2F5]/60 border border-[#FCE7F3] text-xs"
                    />
                    <button
                      onClick={() =>
                        alertMutation.mutate({
                          id: a.id,
                          status: 'ACKNOWLEDGED',
                          feedback: remarksById[a.id] || '',
                        })
                      }
                      className="px-3 py-1.5 rounded-xl bg-[#8B5CF6] text-white text-xs font-semibold"
                    >
                      Acknowledge
                    </button>
                    <button
                      onClick={() =>
                        alertMutation.mutate({
                          id: a.id,
                          status: 'ACTION_IN_PROGRESS',
                          feedback: remarksById[a.id] || '',
                        })
                      }
                      className="px-3 py-1.5 rounded-xl bg-[#F97316] text-white text-xs font-semibold"
                    >
                      Start Action
                    </button>
                    <button
                      onClick={() =>
                        alertMutation.mutate({
                          id: a.id,
                          status: 'RESOLVED',
                          feedback: remarksById[a.id] || '',
                        })
                      }
                      className="px-3 py-1.5 rounded-xl bg-[#10B981] text-white text-xs font-semibold"
                    >
                      Resolve w/ Audit
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Preventive Interventions Tracker */}
      <div className="livo-card p-5">
        <h2 className="text-base font-bold text-[#0E0E12] mb-3">
          Preventive Actions &amp; Field Interventions ({interventionsData?.count ?? 0})
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-[#FCE7F3] text-[#71717A]">
                <th className="py-2 pr-3">District</th>
                <th className="py-2 px-3">Intervention &amp; Hydrogeology Suitability Check</th>
                <th className="py-2 px-3">Responsible Authority</th>
                <th className="py-2 px-3">Status</th>
                <th className="py-2 pl-3">Update Stage</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#FCE7F3]/60">
              {(interventionsData?.interventions || []).map((iv: any) => (
                <tr key={iv.id}>
                  <td className="py-2.5 pr-3 font-bold text-[#0E0E12]">{iv.district_name}</td>
                  <td className="py-2.5 px-3">
                    <div className="font-bold text-[#0E0E12]">{iv.title}</div>
                    <div className="text-[11px] text-[#047857] mt-0.5">{iv.hydrogeology_check}</div>
                    <div className="text-[11px] text-[#71717A] mt-0.5">{iv.expected_benefit}</div>
                  </td>
                  <td className="py-2.5 px-3 text-[#52525B]">{iv.stakeholder}</td>
                  <td className="py-2.5 px-3">
                    <span className="px-2 py-0.5 rounded-full bg-[#FDF2F5] border border-[#FBCFE8] text-[#9D174D] font-bold text-[10px]">
                      {iv.status}
                    </span>
                  </td>
                  <td className="py-2.5 pl-3">
                    <select
                      value={iv.status}
                      onChange={(e) => interventionMutation.mutate({ id: iv.id, status: e.target.value })}
                      className="px-2.5 py-1 rounded-lg bg-white border border-[#FCE7F3] text-[11px] font-semibold"
                    >
                      {['PROPOSED', 'APPROVED', 'IN_PROGRESS', 'COMPLETED', 'VERIFIED'].map((st) => (
                        <option key={st} value={st}>
                          {st}
                        </option>
                      ))}
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
