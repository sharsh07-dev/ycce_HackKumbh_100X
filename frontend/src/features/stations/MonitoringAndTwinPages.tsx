import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { UploadCloud } from 'lucide-react';
import { formatFaultType, formatSensorHealth, formatTrend } from '../../utils/labels';
import { tr } from '../../utils/i18n';
import { apiFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import type { StationSummary } from '../../types';

export const StationSelectorBar: React.FC = () => {
  const { selectedStationCode, setSelectedStationCode } = useAppStore();
  const { data } = useQuery({ queryKey: ['stations'], queryFn: () => apiFetch('/stations') });
  const stations: StationSummary[] = data?.stations || [];

  return (
    <div className="flex items-center gap-2 text-xs">
      <span className="font-medium text-slate-600">Station:</span>
      <select
        value={selectedStationCode}
        onChange={(e) => setSelectedStationCode(e.target.value)}
        className="px-3 py-1.5 border border-slate-300 rounded bg-white font-medium text-[#111116]"
      >
        {stations.map((s) => (
          <option key={s.station_code} value={s.station_code}>
            {s.station_code} — {s.name} ({s.taluka})
          </option>
        ))}
      </select>
    </div>
  );
};

export const DwlrMonitoringPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { selectedStationCode, setSelectedStationCode, user, uiLang } = useAppStore();
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [ingestResult, setIngestResult] = useState<any>(null);
  const [ingestErr, setIngestErr] = useState<string | null>(null);
  const [tableFilter, setTableFilter] = useState<'all' | 'faults'>('all');

  const { data: readings } = useQuery({
    queryKey: ['validated-readings', selectedStationCode],
    queryFn: () => apiFetch(`/telemetry/validated-readings?station_code=${selectedStationCode}&limit=120`),
  });

  const allReadings = readings || [];
  const faultReadings = allReadings.filter((r: any) => r.qc_status !== 'VALID');
  const displayedReadings = tableFilter === 'faults' ? faultReadings : allReadings;

  const csvMutation = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData();
      fd.append('file', file);
      return apiFetch('/telemetry/ingest-csv?source=ui_csv_upload&run_downstream=true', {
        method: 'POST',
        body: fd,
      });
    },
    onSuccess: (res) => {
      setIngestResult(res);
      setIngestErr(null);
      const targetStation = res?.stations_processed?.[0] || res?.csv_stations?.[0];
      if (targetStation) {
        setSelectedStationCode(targetStation);
      }
      queryClient.invalidateQueries();
    },
    onError: (e: any) => setIngestErr(e.message),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-[#111116]">{tr('monitoringTitle', uiLang)}</h1>
          <p className="text-xs text-slate-600">{tr('monitoringSub', uiLang)}</p>
        </div>
        <StationSelectorBar />
      </div>

      {/* CSV Ingestion Card */}
      <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-[#111116]">Upload Station CSV</h2>
            <p className="text-xs text-slate-500">
              Upload a 6-hourly sensor CSV to filter faults, update forecasts, and check risk.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <input
              type="file"
              accept=".csv"
              onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
              className="text-xs text-slate-600"
            />
            <button
              disabled={!csvFile || csvMutation.isPending || !user}
              onClick={() => csvFile && csvMutation.mutate(csvFile)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#0E0E12] text-white text-xs font-medium disabled:opacity-50"
            >
              <UploadCloud className="h-3.5 w-3.5" />
              {csvMutation.isPending ? 'Processing...' : 'Ingest & Evaluate'}
            </button>
          </div>
        </div>
        {!user && <div className="text-xs text-amber-700">Switch to Researcher or Water Manager above to upload files.</div>}
        {ingestErr && <div className="text-xs text-red-700 bg-red-50 border border-red-200 p-2 rounded">{ingestErr}</div>}
        {ingestResult && (
          <div className="text-xs bg-teal-50 border border-teal-200 p-3 rounded text-teal-900 space-y-1">
            {ingestResult.stations_processed?.length > 0 ? (
              <div>
                Stations: <strong>{ingestResult.stations_processed.join(', ')}</strong> | Raw Inserted:{' '}
                {ingestResult.raw_inserted} | Valid: {ingestResult.valid_readings} | Faults Filtered:{' '}
                <strong>{ingestResult.faults_filtered}</strong> | Missing Gaps: {ingestResult.missing_gaps_detected ?? 0} | Latency:{' '}
                {ingestResult.total_latency_ms ?? '—'} ms
              </div>
            ) : (
              <div>
                Station: <strong>{(ingestResult.csv_stations || []).join(', ') || selectedStationCode}</strong>{' '}
                (already ingested — idempotent dedup skipped {ingestResult.duplicates_skipped_idempotently ?? 0} duplicate rows)
                {ingestResult.persisted_summary && (
                  <>
                    {' '}· Existing QC: <strong>{ingestResult.persisted_summary.valid_readings}</strong> Valid,{' '}
                    <strong className="text-red-700">{ingestResult.persisted_summary.faults_filtered} Quarantined Faults</strong>{' '}
                    ({(ingestResult.persisted_summary.fault_types || []).join(', ') || 'none'})
                  </>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Readings Table */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-4 py-2.5 border-b border-slate-200 bg-slate-50/70 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="font-semibold text-[#111116]">
            {selectedStationCode} Telemetry ({allReadings.length} shown ·{' '}
            <span className={faultReadings.length > 0 ? 'text-red-700' : 'text-teal-700'}>
              {faultReadings.length} Quarantined Faults
            </span>
            )
          </div>
          <div className="inline-flex rounded border border-slate-300 bg-white p-0.5 text-[11px]">
            <button
              onClick={() => setTableFilter('all')}
              className={`px-2.5 py-0.5 rounded font-medium ${tableFilter === 'all' ? 'bg-[#0E0E12] text-white' : 'text-slate-600'}`}
            >
              All Readings ({allReadings.length})
            </button>
            <button
              onClick={() => setTableFilter('faults')}
              className={`px-2.5 py-0.5 rounded font-medium ${tableFilter === 'faults' ? 'bg-red-600 text-white' : 'text-slate-600'}`}
            >
              Faults Quarantined Only ({faultReadings.length})
            </button>
          </div>
        </div>
        <div className="overflow-x-auto max-h-[500px]">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 sticky top-0">
              <tr>
                <th className="px-4 py-2 font-semibold">Timestamp (UTC)</th>
                <th className="px-4 py-2 font-semibold">Raw Depth (m)</th>
                <th className="px-4 py-2 font-semibold">Clean Depth (m)</th>
                <th className="px-4 py-2 font-semibold">Status</th>
                <th className="px-4 py-2 font-semibold">Issue</th>
                <th className="px-4 py-2 font-semibold">Fault Score</th>
                <th className="px-4 py-2 font-semibold">Drop Score</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {displayedReadings.map((r: any) => (
                <tr key={r.id} className={r.qc_status !== 'VALID' ? 'bg-red-50/70' : ''}>
                  <td className="px-4 py-2 tabular-nums">{r.timestamp.slice(0, 19).replace('T', ' ')}</td>
                  <td className="px-4 py-2 tabular-nums">{r.raw_value_m_bgl ?? '—'}</td>
                  <td className="px-4 py-2 tabular-nums font-medium">{r.validated_value_m_bgl ?? 'Removed'}</td>
                  <td className="px-4 py-2">
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                        r.qc_status === 'VALID' ? 'bg-teal-50 text-teal-700' : 'bg-red-100 text-red-800'
                      }`}
                    >
                      {r.qc_status}
                    </span>
                  </td>
                  <td className="px-4 py-2 font-medium">{formatFaultType(r.fault_type)}</td>
                  <td className="px-4 py-2 tabular-nums">{r.sensor_fault_score}</td>
                  <td className="px-4 py-2 tabular-nums">{r.depletion_score}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export const AquiferDigitalTwinPage: React.FC = () => {
  const { selectedStationCode, uiLang } = useAppStore();
  const { data: twin, isLoading } = useQuery({
    queryKey: ['digital-twin', selectedStationCode],
    queryFn: () => apiFetch(`/stations/${selectedStationCode}/profile?limit=240`),
  });

  const series = twin?.series || [];
  const [sliderIdx, setSliderIdx] = useState<number | null>(null);
  const effectiveIdx = sliderIdx !== null ? Math.min(sliderIdx, Math.max(0, series.length - 1)) : Math.max(0, series.length - 1);

  const slicedSeries = useMemo(() => {
    return series.slice(0, effectiveIdx + 1).map((s: any) => ({
      time: s.timestamp.slice(5, 16).replace('T', ' '),
      raw: s.raw_value_m_bgl,
      validated: s.validated_value_m_bgl,
      rain: s.rainfall_mm,
      qc_status: s.qc_status,
      fault_type: s.fault_type,
      depletion_score: s.depletion_score,
    }));
  }, [series, effectiveIdx]);

  const currentPoint = series[effectiveIdx];
  const st = twin?.station;
  const risk = twin?.risk_assessment;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-[#111116]">{tr('twinTitle', uiLang)}</h1>
          <p className="text-xs text-slate-600">
            {tr('twinSub', uiLang)}
          </p>
        </div>
        <StationSelectorBar />
      </div>

      {isLoading || !twin ? (
        <div className="p-8 text-sm text-slate-500 bg-white border border-slate-200 rounded-lg">Loading digital twin...</div>
      ) : (
        <>
          {/* Summary Strip */}
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
            <div className="bg-white border border-slate-200 rounded-lg p-3.5">
              <div className="text-[11px] text-slate-500">Aquifer Lithology</div>
              <div className="text-sm font-semibold text-[#111116] mt-0.5">{st.aquifer_type}</div>
              <div className="text-[11px] text-slate-500">Sy = {st.specific_yield} · Well {st.well_depth_m}m</div>
            </div>
            <div className="bg-white border border-slate-200 rounded-lg p-3.5">
              <div className="text-[11px] text-slate-500">Replay Snapshot Depth</div>
              <div className="text-sm font-semibold text-[#111116] mt-0.5 tabular-nums">
                {currentPoint?.validated_value_m_bgl ?? currentPoint?.raw_value_m_bgl ?? '—'} m_bgl
              </div>
              <div className="text-[11px] text-slate-500">{currentPoint?.timestamp?.slice(0, 16).replace('T', ' ')}</div>
            </div>
            <div className="bg-white border border-slate-200 rounded-lg p-3.5">
              <div className="text-[11px] text-slate-500">Sensor Status</div>
              <div className="text-sm font-semibold text-teal-700 mt-0.5">{formatSensorHealth(risk.sensor_health_status)}</div>
              <div className="text-[11px] text-slate-500">Confidence: {risk.data_confidence}</div>
            </div>
            <div className="bg-white border border-slate-200 rounded-lg p-3.5">
              <div className="text-[11px] text-slate-500">Trend &amp; Risk</div>
              <div className="text-sm font-semibold text-[#111116] mt-0.5">{risk.depletion_risk_level}</div>
              <div className="text-[11px] text-slate-500">{formatTrend(risk.groundwater_trend)}</div>
            </div>
            <div className="bg-white border border-slate-200 rounded-lg p-3.5">
              <div className="text-[11px] text-slate-500">7d / 1m / 6m Forecast</div>
              <div className="text-xs font-semibold text-[#111116] mt-1 tabular-nums">
                {twin.forecasts?.['7d']?.predicted_end_depth_m ?? '—'}m / {twin.forecasts?.['1m']?.predicted_end_depth_m ?? '—'}m /{' '}
                {twin.forecasts?.['6m']?.predicted_end_depth_m ?? '—'}m
              </div>
            </div>
          </div>

          {/* Historical Time Slider */}
          {series.length > 0 && (
            <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-[#111116]">Historical Time Slider</span>
                <span className="text-slate-600 tabular-nums">
                  Step {effectiveIdx + 1} / {series.length} · {currentPoint?.timestamp?.slice(0, 19).replace('T', ' ')} · Status:{' '}
                  <strong>{currentPoint?.qc_status}</strong>
                </span>
              </div>
              <input
                type="range"
                min={0}
                max={Math.max(0, series.length - 1)}
                value={effectiveIdx}
                onChange={(e) => setSliderIdx(Number(e.target.value))}
                className="w-full accent-[#EC4899]"
              />
            </div>
          )}

          {/* Hydrograph (Inverted Depth Axis: shallower at top, deeper crisis at bottom!) */}
          <div className="bg-white border border-slate-200 rounded-lg p-5">
            <h2 className="text-sm font-semibold text-[#111116] mb-1">
              Raw vs. Clean Water Table Depth
            </h2>
            <p className="text-xs text-slate-500 mb-4">
              Deeper levels appear lower; dashed lines mark Warning and Critical limits.
            </p>
            <div className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={slicedSeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#EFE6EB" />
                  <XAxis dataKey="time" tick={{ fontSize: 10 }} minTickGap={25} />
                  <YAxis reversed domain={['auto', 'auto']} tick={{ fontSize: 11 }} label={{ value: 'Depth (m bgl)', angle: -90, position: 'insideLeft', fontSize: 11 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <ReferenceLine y={st.thresholds.warning} stroke="#F97316" strokeDasharray="4 4" label={{ value: `Warning ${st.thresholds.warning}m`, fontSize: 10, fill: '#EA580C' }} />
                  <ReferenceLine y={st.thresholds.critical} stroke="#E11D48" strokeDasharray="4 4" label={{ value: `Critical ${st.thresholds.critical}m`, fontSize: 10, fill: '#BE123C' }} />
                  <Line type="monotone" dataKey="raw" name="Raw Telemetry" stroke="#8C858E" strokeDasharray="2 2" dot={false} />
                  <Line type="monotone" dataKey="validated" name="QC-Validated Aquifer Level" stroke="#8B5CF6" strokeWidth={2} dot={false} connectNulls={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
