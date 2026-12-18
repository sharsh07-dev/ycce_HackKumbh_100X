import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  GWReadingItem,
  GWStationSummary,
  GWUser,
  clearIoTGWReadings,
  getIoTStatus,
  getNagpur2024Assessment,
  getSimulationScenarios,
  getGWStationReadings,
  ingestIoTGWReading,
  listGWDatasets,
  listGWStations,
  listIoTGWReadings,
  resetSimulation,
  startSimulation,
  uploadGWDataset,
} from '../api';

interface DataSimulationPageProps {
  currentUser: GWUser | null;
  onRequireAuth: () => void;
  onDataChanged: () => void;
}

const DEMO_PRESETS: Array<{
  id: 'normal' | 'spike' | 'genuine_depletion' | 'combined';
  label: string;
  values: number[];
  caption: string;
}> = [
  {
    id: 'normal',
    label: 'Normal Baseline',
    values: [12.0, 12.1, 12.0, 12.2, 12.1, 12.0],
    caption: 'Healthy diurnal variation · 0 QC faults · 0 depletion alerts',
  },
  {
    id: 'spike',
    label: 'Inject Fake Spike',
    values: [12.0, 12.1, 12.2, 28.5, 12.2, 12.1],
    caption: '28.5 m isolated as Suspect: Spike · Station stays Normal',
  },
  {
    id: 'genuine_depletion',
    label: 'Real Depletion',
    values: [12.0, 12.3, 12.6, 12.9, 13.2, 13.6],
    caption: 'Sustained water-table decline across all 6 valid readings',
  },
  {
    id: 'combined',
    label: 'Combined (Drop + Spike)',
    values: [12.0, 12.3, 12.6, 28.5, 13.2, 13.6],
    caption: '28.5 m isolated · Remaining 5 confirm decline · Separate alerts',
  },
];

export const DataSimulationPage: React.FC<DataSimulationPageProps> = ({
  currentUser,
  onRequireAuth,
  onDataChanged,
}) => {
  const [stations, setStations] = useState<GWStationSummary[]>([]);
  const [simStationId, setSimStationId] = useState<string>('');
  const [baselineReadings, setBaselineReadings] = useState<GWReadingItem[]>([]);
  const [activePreset, setActivePreset] = useState<string | null>(null);
  const [runningSim, setRunningSim] = useState<boolean>(false);
  const [simResult, setSimResult] = useState<any>(null);
  const [simError, setSimError] = useState<string | null>(null);
  const [selectedPoint, setSelectedPoint] = useState<GWReadingItem | null>(null);

  // Language switcher for Bhashini advisory preview
  const [advisoryLang, setAdvisoryLang] = useState<'en' | 'mr' | 'hi'>('en');

  // Optional Live IoT Testbed toggle & telemetry
  const [iotMode, setIotMode] = useState<boolean>(false);
  const [iotHardwareStatus, setIotHardwareStatus] = useState<any>(null);
  const [iotReadings, setIotReadings] = useState<any[]>([]);
  const [iotLastResult, setIotLastResult] = useState<any>(null);
  const [iotInputDepth, setIotInputDepth] = useState<string>('28.5');
  const [iotBusy, setIotBusy] = useState<boolean>(false);

  // Official 2024 Assessment (14 Nagpur units)
  const [assessmentMeta, setAssessmentMeta] = useState<any>(null);
  const [showAllAssessmentUnits, setShowAllAssessmentUnits] = useState<boolean>(false);

  // Advanced scenarios + Dataset Registry
  const [showAdvanced, setShowAdvanced] = useState<boolean>(false);
  const [scenarios, setScenarios] = useState<Array<{ id: string; description: string }>>([]);
  const [scenarioType, setScenarioType] = useState<string>('stuck_sensor');
  const [seed, setSeed] = useState<number>(42);
  const [datasets, setDatasets] = useState<any[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [datasetName, setDatasetName] = useState<string>('');
  const [datasetType, setDatasetType] = useState<string>('groundwater');
  const [sourceName, setSourceName] = useState<string>('CGWB / Manual Upload');
  const [uploading, setUploading] = useState<boolean>(false);
  const [uploadResult, setUploadResult] = useState<any>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const loadStationBaseline = useCallback(async (stId: string) => {
    if (!stId) return;
    const res = await getGWStationReadings(stId, false, 60).catch(() => null);
    if (res?.readings) {
      setBaselineReadings(res.readings);
      if (!simResult) {
        const last = res.readings[res.readings.length - 1] || null;
        setSelectedPoint(last);
      }
    }
  }, [simResult]);

  const loadAll = useCallback(async () => {
    const [stRes, dsRes, scRes, assRes, iotSt] = await Promise.all([
      listGWStations().catch(() => null),
      listGWDatasets().catch(() => null),
      getSimulationScenarios().catch(() => null),
      getNagpur2024Assessment().catch(() => null),
      getIoTStatus().catch(() => null),
    ]);
    if (stRes?.items?.length) {
      setStations(stRes.items);
      setSimStationId((prev) => {
        if (prev) return prev;
        const umred = stRes.items.find((s) => s.station_code.includes('UMRED'));
        const ramtek = stRes.items.find((s) => s.station_code.includes('RAMTEK'));
        return (umred || ramtek || stRes.items[0]).id;
      });
    }
    if (dsRes) setDatasets(dsRes.items || []);
    if (scRes) setScenarios(scRes.scenarios || []);
    if (assRes) setAssessmentMeta(assRes);
    if (iotSt) setIotHardwareStatus(iotSt);
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (simStationId) {
      loadStationBaseline(simStationId);
      if (iotMode) {
        listIoTGWReadings(simStationId).then((r) => setIotReadings(r.readings || [])).catch(() => {});
      }
    }
  }, [simStationId, iotMode, loadStationBaseline]);

  const activeStation = useMemo(
    () => stations.find((s) => s.id === simStationId) || null,
    [stations, simStationId],
  );

  const handleRunPreset = async (preset: (typeof DEMO_PRESETS)[number]) => {
    if (!simStationId) return;
    setRunningSim(true);
    setSimError(null);
    setIotMode(false);
    setActivePreset(preset.id);
    try {
      const res = await startSimulation({
        station_id: simStationId,
        scenario_type: preset.id,
        seed,
        intervals: preset.values.length,
        custom_values: preset.values,
        replace_previous: true,
      });
      setSimResult(res);
      const reads: GWReadingItem[] = res.readings || [];
      const firstFault = reads.find((r) => r.qc_status !== 'valid');
      setSelectedPoint(firstFault || reads[reads.length - 1] || null);
      onDataChanged();
    } catch (err: unknown) {
      setSimError(err instanceof Error ? err.message : 'Simulation failed.');
    } finally {
      setRunningSim(false);
    }
  };

  const handleRunAdvanced = async () => {
    if (!simStationId) return;
    setRunningSim(true);
    setSimError(null);
    setActivePreset(scenarioType);
    try {
      const res = await startSimulation({
        station_id: simStationId,
        scenario_type: scenarioType,
        seed,
        intervals: 48,
        replace_previous: true,
      });
      setSimResult(res);
      const reads: GWReadingItem[] = res.readings || [];
      const firstFault = reads.find((r) => r.qc_status !== 'valid');
      setSelectedPoint(firstFault || reads[reads.length - 1] || null);
      onDataChanged();
    } catch (err: unknown) {
      setSimError(err instanceof Error ? err.message : 'Simulation failed.');
    } finally {
      setRunningSim(false);
    }
  };

  const handleResetDemo = async () => {
    setSimError(null);
    if (simResult?.simulation_id) {
      try {
        await resetSimulation(simResult.simulation_id);
      } catch (err: unknown) {
        setSimError(err instanceof Error ? err.message : 'Reset failed.');
        return;
      }
    }
    setSimResult(null);
    setActivePreset(null);
    await loadStationBaseline(simStationId);
    onDataChanged();
  };

  const handlePushIoTReading = async (valOverride?: number) => {
    if (!simStationId) return;
    const val = valOverride ?? Number(iotInputDepth);
    if (Number.isNaN(val)) {
      setSimError('Enter a numeric depth value (m BGL).');
      return;
    }
    setIotBusy(true);
    setSimError(null);
    try {
      const res = await ingestIoTGWReading({
        station_id: simStationId,
        depth_m_bgl: val,
        device_id: 'esp32-gw-testbed',
      });
      setIotLastResult(res);
      setSelectedPoint(res.reading);
      const listRes = await listIoTGWReadings(simStationId).catch(() => null);
      if (listRes) setIotReadings(listRes.readings || []);
      await loadStationBaseline(simStationId);
      onDataChanged();
    } catch (err: unknown) {
      setSimError(err instanceof Error ? err.message : 'IoT ingestion failed.');
    } finally {
      setIotBusy(false);
    }
  };

  const handleClearIoT = async () => {
    if (!simStationId) return;
    setIotBusy(true);
    try {
      await clearIoTGWReadings(simStationId);
      setIotReadings([]);
      setIotLastResult(null);
      await loadStationBaseline(simStationId);
      onDataChanged();
    } finally {
      setIotBusy(false);
    }
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentUser || !['analyst', 'admin'].includes(currentUser.role)) {
      onRequireAuth();
      return;
    }
    if (!file) return;
    setUploading(true);
    setUploadError(null);
    setUploadResult(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('dataset_name', datasetName || file.name);
      fd.append('dataset_type', datasetType);
      fd.append('source', sourceName);
      fd.append('data_origin', 'observed');
      const res = await uploadGWDataset(fd);
      setUploadResult(res);
      setFile(null);
      await loadAll();
      onDataChanged();
    } catch (err: unknown) {
      setUploadError(err instanceof Error ? err.message : 'Dataset upload failed.');
    } finally {
      setUploading(false);
    }
  };

  // Active reading stream displayed in the chart
  const displayedReadings: GWReadingItem[] = useMemo(() => {
    if (simResult?.readings) return simResult.readings;
    return baselineReadings.slice(-24);
  }, [simResult, baselineReadings]);

  const chartData = useMemo(
    () =>
      displayedReadings.map((r, idx) => ({
        idx: idx + 1,
        ts: r.timestamp.slice(5, 16).replace('T', ' '),
        validDepth: r.qc_status === 'valid' ? (r.processed_value ?? r.raw_value) : null,
        suspectDepth: r.qc_status !== 'valid' ? r.raw_value : null,
        iotDepth: r.data_origin === 'iot_testbed' && r.qc_status === 'valid' ? r.raw_value : null,
        reading: r,
      })),
    [displayedReadings],
  );

  // Separate alerts strictly into Sensor Quality vs Groundwater Depletion
  const simAlerts: any[] = simResult?.alerts || [];
  const sensorAlert = simAlerts.find((a) => a.alert_type === 'sensor_fault') || null;
  const depletionAlert = simAlerts.find((a) => a.alert_type === 'depletion') || null;
  const depletionSummary = simResult?.depletion_summary || null;

  const activeAlertForAdvisory = depletionAlert || sensorAlert;
  const advisoryPayload = activeAlertForAdvisory?.multilingual_advisory;
  const advisoryText =
    advisoryPayload?.translations?.[advisoryLang] ||
    advisoryPayload?.translations?.en ||
    null;

  // Custom hollow dot renderer for Suspect: Spike points
  const renderSuspectDot = (props: any) => {
    const { cx, cy, payload } = props;
    if (cx == null || cy == null || payload?.suspectDepth == null) return <g />;
    const isSel = selectedPoint?.id === payload.reading.id;
    return (
      <g
        style={{ cursor: 'pointer' }}
        onClick={() => setSelectedPoint(payload.reading)}
      >
        <circle
          cx={cx}
          cy={cy}
          r={isSel ? 9 : 7}
          fill="#fff7ed"
          stroke="#ea580c"
          strokeWidth={3}
        />
        <text
          x={cx}
          y={cy - 12}
          textAnchor="middle"
          fill="#c2410c"
          fontSize={10}
          fontWeight={800}
        >
          Suspect: {payload.reading.fault_type === 'spike' ? 'Spike' : (payload.reading.fault_type || 'Fault')} ({payload.suspectDepth}m)
        </text>
      </g>
    );
  };

  const renderValidDot = (props: any) => {
    const { cx, cy, payload } = props;
    if (cx == null || cy == null || payload?.validDepth == null) return <g />;
    const isSel = selectedPoint?.id === payload.reading.id;
    const isIoT = payload.reading.data_origin === 'iot_testbed';
    return (
      <circle
        cx={cx}
        cy={cy}
        r={isSel ? 6.5 : 4.5}
        fill={isIoT ? '#0284c7' : isSel ? '#0066ff' : '#070d2d'}
        stroke="#ffffff"
        strokeWidth={1.8}
        style={{ cursor: 'pointer' }}
        onClick={() => setSelectedPoint(payload.reading)}
      />
    );
  };

  const stationAssessment2024 = activeStation?.assessment_2024;
  const all2024Blocks: any[] = assessmentMeta?.blocks || [];

  return (
    <div style={styles.container}>
      {/* 1. One-Click Demo Controls Bar */}
      <section className="jn-card" style={styles.card}>
        <div style={styles.topDemoHeader}>
          <div>
            <div style={styles.badgeRow}>
              <span style={iotMode ? styles.iotModeBadge : styles.syntheticBadge}>
                {iotMode ? 'LIVE IOT TESTBED MODE' : 'SYNTHETIC DEMO MODE'}
              </span>
              <span style={styles.provenanceChip}>
                Raw values immutable · Official 2024 assessment isolated
              </span>
            </div>
            <h2 style={styles.title}>
              Sensor Fault Discrimination vs. Genuine Groundwater Depletion
            </h2>
            <p style={styles.desc}>
              Run canonical scenarios in one click to verify how JalNetra isolates anomalous DWLR spikes using Hampel/MAD while detecting genuine falling water tables on valid readings only.
            </p>
          </div>

          <div style={styles.stationControlBox}>
            <label style={styles.label}>MONITORING STATION (NAGPUR)</label>
            <select
              aria-label="Monitoring Station"
              value={simStationId}
              onChange={(e) => {
                setSimStationId(e.target.value);
                setSimResult(null);
                setActivePreset(null);
              }}
              style={styles.select}
            >
              {stations.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.station_code} — {s.name} ({s.taluka})
                </option>
              ))}
            </select>
            <div style={styles.iotToggleRow}>
              <label style={styles.toggleLabel}>
                <input
                  type="checkbox"
                  checked={iotMode}
                  onChange={(e) => setIotMode(e.target.checked)}
                />
                <span>Live IoT Testbed ({iotHardwareStatus?.connected ? 'ESP32 Online' : 'REST / Sim Fallback'})</span>
              </label>
            </div>
          </div>
        </div>

        {/* One-Click Preset Buttons */}
        <div style={styles.demoBar}>
          <span style={styles.quickLabel}>Live Demo Scenarios:</span>
          {DEMO_PRESETS.map((preset) => {
            const isActive = activePreset === preset.id && Boolean(simResult);
            return (
              <button
                key={preset.id}
                type="button"
                className="jn-btn"
                disabled={runningSim || !simStationId}
                onClick={() => handleRunPreset(preset)}
                style={isActive ? styles.presetBtnActive : styles.presetBtn}
                title={preset.caption}
              >
                {preset.label}
              </button>
            );
          })}
          <button
            type="button"
            className="jn-btn"
            onClick={handleResetDemo}
            disabled={runningSim}
            style={styles.resetBtn}
          >
            Reset
          </button>
        </div>

        {/* Optional Live IoT Testbed Controls */}
        {iotMode && (
          <div style={styles.iotBar}>
            <div>
              <strong>Live IoT Testbed Pipeline (<code>POST /api/v1/iot/readings</code>)</strong>
              <div style={styles.iotSub}>
                ESP32 USB Serial ({iotHardwareStatus?.port || 'COM6'}):{' '}
                {iotHardwareStatus?.connected ? (
                  <span style={{ color: '#15803d', fontWeight: 700 }}>Connected</span>
                ) : (
                  <span style={{ color: '#b45309', fontWeight: 700 }}>
                    Disconnected — ingest manual ESP32 payload below or use software Demo Scenarios above
                  </span>
                )}
              </div>
            </div>
            <div style={styles.iotControls}>
              <input
                type="number"
                step="0.1"
                value={iotInputDepth}
                onChange={(e) => setIotInputDepth(e.target.value)}
                style={styles.iotDepthInput}
                aria-label="IoT Depth (m BGL)"
              />
              <button
                type="button"
                className="jn-btn"
                disabled={iotBusy}
                onClick={() => handlePushIoTReading()}
                style={styles.darkBtnInline}
              >
                {iotBusy ? 'Ingesting...' : 'Send IoT Reading (m BGL)'}
              </button>
              {iotReadings.length > 0 && (
                <button
                  type="button"
                  className="jn-btn"
                  disabled={iotBusy}
                  onClick={handleClearIoT}
                  style={styles.resetBtn}
                >
                  Clear IoT ({iotReadings.length})
                </button>
              )}
            </div>
            {iotLastResult && (
              <div style={styles.iotResultPill}>
                Tagged <code>source: &quot;{iotLastResult.source}&quot;</code> · QC: <strong>{iotLastResult.reading?.qc_status}</strong> · Depletion: <strong>{iotLastResult.depletion_summary?.depletion_status}</strong>
              </div>
            )}
          </div>
        )}

        {simError && <div style={styles.errBox}>{simError}</div>}

        {/* 2. Recharts Time-Series + Click-to-Inspect Traceability Panel */}
        <div style={styles.vizSplitGrid}>
          <div style={styles.chartBox}>
            <div style={styles.chartHeaderRow}>
              <div>
                <div style={styles.chartTitle}>
                  {simResult
                    ? `${activeStation?.name || 'Station'} · Synthetic Stream (${simResult.simulation_id})`
                    : `${activeStation?.name || 'Station'} · Observed Baseline Telemetry`}
                </div>
                <div style={styles.chartHint}>
                  Units: <code>m BGL</code> · <em>Higher depth = lower water table</em> · Click any data point for full provenance &amp; QC explanation
                </div>
              </div>
              {simResult && (
                <span style={styles.qcRatioPill}>
                  Valid: {simResult.qc_summary?.valid_count ?? 0} · Suspect: {simResult.qc_summary?.suspect_count ?? 0}
                </span>
              )}
            </div>

            <ResponsiveContainer width="100%" height={280}>
              <ComposedChart
                data={chartData}
                onClick={(state: any) => {
                  const pt = state?.activePayload?.[0]?.payload?.reading;
                  if (pt) setSelectedPoint(pt);
                }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e2ebf8" />
                <XAxis dataKey="ts" tick={{ fontSize: 11 }} minTickGap={12} />
                <YAxis
                  reversed
                  tick={{ fontSize: 11 }}
                  unit=" m"
                  domain={[(min: number) => Math.floor(min - 1), (max: number) => Math.ceil(max + 1.5)]}
                />
                <Tooltip
                  formatter={(val: any, name: any) => [`${val} m BGL`, name]}
                  labelFormatter={(lbl) => `Timestamp: ${lbl} UTC`}
                />
                <Legend />
                <Line
                  type="monotone"
                  dataKey="validDepth"
                  name="Valid Readings (m BGL)"
                  stroke="#0066ff"
                  strokeWidth={2.5}
                  dot={renderValidDot}
                  activeDot={{ r: 7, fill: '#0066ff', stroke: '#070d2d' }}
                  connectNulls={false}
                  isAnimationActive={false}
                />
                <Scatter
                  dataKey="suspectDepth"
                  name="Suspect: Spike (Raw Preserved)"
                  fill="#fff7ed"
                  shape={renderSuspectDot}
                  isAnimationActive={false}
                />
              </ComposedChart>
            </ResponsiveContainer>

            {/* Quick Clickable Reading Chips for Zero-Miss Inspection */}
            {displayedReadings.length <= 12 && displayedReadings.length > 0 && (
              <div style={styles.pointChipRow}>
                <span style={styles.chipRowLabel}>Inspect Point:</span>
                {displayedReadings.map((r, i) => {
                  const isSuspect = r.qc_status !== 'valid';
                  const isSel = selectedPoint?.id === r.id;
                  return (
                    <button
                      key={r.id || i}
                      type="button"
                      onClick={() => setSelectedPoint(r)}
                      style={{
                        ...styles.pointChip,
                        borderColor: isSel ? '#0066ff' : isSuspect ? '#fb923c' : '#c7d9f3',
                        backgroundColor: isSuspect ? '#fff7ed' : isSel ? '#eff6ff' : '#ffffff',
                        color: isSuspect ? '#c2410c' : isSel ? '#0066ff' : '#0b1636',
                      }}
                    >
                      #{i + 1}: {r.raw_value}m {isSuspect ? '(Suspect)' : r.data_origin === 'iot_testbed' ? '(IoT)' : ''}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {/* Traceability / Explanation Panel */}
          <aside style={styles.tracePanel} aria-label="Point Traceability Panel">
            <div style={styles.traceHeader}>
              <span style={styles.kicker}>POINT TRACEABILITY &amp; PROVENANCE</span>
              {selectedPoint && (
                <span
                  style={
                    selectedPoint.qc_status === 'valid' ? styles.statusValidPill : styles.statusSuspectPill
                  }
                >
                  {selectedPoint.qc_status.toUpperCase()}
                </span>
              )}
            </div>

            {selectedPoint ? (
              <div style={styles.traceGrid}>
                <div style={styles.traceRow}>
                  <span style={styles.traceKey}>station_id</span>
                  <code style={styles.traceVal}>{selectedPoint.station_id || simStationId}</code>
                </div>
                <div style={styles.traceRow}>
                  <span style={styles.traceKey}>timestamp</span>
                  <code style={styles.traceVal}>{selectedPoint.timestamp}</code>
                </div>
                <div style={styles.traceRow}>
                  <span style={styles.traceKey}>raw_value</span>
                  <code style={styles.traceValStrong}>{selectedPoint.raw_value ?? 'null'} m BGL</code>
                </div>
                <div style={styles.traceRow}>
                  <span style={styles.traceKey}>processed_value</span>
                  <code style={styles.traceVal}>
                    {selectedPoint.processed_value !== null && selectedPoint.processed_value !== undefined
                      ? `${selectedPoint.processed_value} m BGL`
                      : 'null (isolated from depletion)'}
                  </code>
                </div>
                <div style={styles.traceRow}>
                  <span style={styles.traceKey}>qc_status</span>
                  <code style={styles.traceVal}>{selectedPoint.qc_status}</code>
                </div>
                <div style={styles.traceRow}>
                  <span style={styles.traceKey}>fault_type</span>
                  <code style={styles.traceVal}>{selectedPoint.fault_type || 'none'}</code>
                </div>
                <div style={styles.traceRow}>
                  <span style={styles.traceKey}>detection_method</span>
                  <code style={styles.traceVal}>{selectedPoint.detection_method || 'range_and_consistency'}</code>
                </div>
                <div style={styles.traceRow}>
                  <span style={styles.traceKey}>data_origin</span>
                  <code style={styles.traceVal}>
                    {selectedPoint.data_origin}
                    {selectedPoint.source === 'iot_testbed' ? ' (source: iot_testbed)' : ''}
                  </code>
                </div>
                <div style={styles.traceReasonBox}>
                  <span style={styles.traceKey}>reason</span>
                  <div style={styles.traceReasonText}>
                    {selectedPoint.reason || 'Passed range, Hampel spike, stuck-sensor, and consistency checks.'}
                  </div>
                </div>
              </div>
            ) : (
              <div style={styles.emptyTrace}>Click any observation point on the chart to inspect raw vs. processed provenance.</div>
            )}
          </aside>
        </div>
      </section>

      {/* 3. Two Strictly Separated Alert Panels Side by Side */}
      <section style={styles.alertsSplitGrid}>
        {/* Left Card: Sensor Quality Alerts (Amber/Orange) */}
        <div
          className="jn-card"
          style={{
            ...styles.alertCard,
            borderColor: sensorAlert ? '#f59e0b' : '#e5e7eb',
            backgroundColor: sensorAlert ? '#fffbeb' : '#ffffff',
          }}
        >
          <div style={styles.alertCardHeader}>
            <div>
              <div style={styles.amberKicker}>SENSOR HEALTH TRACK</div>
              <h3 style={styles.alertCardTitle}>Sensor Quality Alerts</h3>
            </div>
            <span style={sensorAlert ? styles.amberBadge : styles.calmBadge}>
              {sensorAlert ? '1 Active Fault Alert' : '0 Fault Alerts'}
            </span>
          </div>

          {sensorAlert ? (
            <div style={styles.alertBody}>
              <div style={styles.alertSummaryBannerAmber}>{sensorAlert.trigger_reason}</div>
              <div style={styles.metaList}>
                <div>
                  <strong>Fault Types:</strong>{' '}
                  {(sensorAlert.evidence?.fault_types || []).join(', ') || 'spike'}
                </div>
                <div>
                  <strong>Raw Data Policy:</strong>{' '}
                  <code>raw_value</code> preserved immutably; flagged readings excluded from aquifer depletion scoring.
                </div>
              </div>
              {sensorAlert.recommendations?.[0] && (
                <div style={styles.actionBoxAmber}>
                  <strong>Hardware Verification Action:</strong>{' '}
                  {sensorAlert.recommendations[0].action_text}
                </div>
              )}
            </div>
          ) : (
            <div style={styles.calmBox}>
              All evaluated readings passed Hampel/MAD spike, stuck-sensor, drift, and range checks.
            </div>
          )}
        </div>

        {/* Right Card: Groundwater Depletion Alerts (Red/Slate) */}
        <div
          className="jn-card"
          style={{
            ...styles.alertCard,
            borderColor: depletionAlert ? '#dc2626' : '#e5e7eb',
            backgroundColor: depletionAlert ? '#fef2f2' : '#ffffff',
          }}
        >
          <div style={styles.alertCardHeader}>
            <div>
              <div style={styles.redKicker}>AQUIFER STRESS TRACK (QC-VALID ONLY)</div>
              <h3 style={styles.alertCardTitle}>Groundwater Depletion Alerts</h3>
            </div>
            <span style={depletionAlert ? styles.redBadge : styles.calmBadge}>
              {depletionAlert
                ? `${String(depletionAlert.severity).toUpperCase()} · Risk ${depletionAlert.risk_score}/100`
                : 'No active depletion alert'}
            </span>
          </div>

          {depletionAlert ? (
            <div style={styles.alertBody}>
              <div style={styles.alertSummaryBannerRed}>{depletionAlert.trigger_reason}</div>

              {/* Weighted Risk Breakdown 35/25/20/20 */}
              {depletionSummary?.score_breakdown && (
                <div style={styles.weightsGrid}>
                  <div style={styles.weightChip}>
                    <span>Depth Drop (35%)</span>
                    <strong>{depletionSummary.score_breakdown.sustained_deterioration_35}</strong>
                  </div>
                  <div style={styles.weightChip}>
                    <span>Seasonal Dev (25%)</span>
                    <strong>{depletionSummary.score_breakdown.seasonal_deviation_25}</strong>
                  </div>
                  <div style={styles.weightChip}>
                    <span>Nearby Agreement (20%)</span>
                    <strong>{depletionSummary.score_breakdown.nearby_agreement_20}</strong>
                  </div>
                  <div style={styles.weightChip}>
                    <span>Rainfall Deficit (20%)</span>
                    <strong>{depletionSummary.score_breakdown.rainfall_deficit_20}</strong>
                  </div>
                </div>
              )}

              {/* Evidence Bullets */}
              {(depletionSummary?.evidence || []).length > 0 && (
                <ul style={styles.evidenceList}>
                  {depletionSummary.evidence.map((ev: string, i: number) => (
                    <li key={i}>{ev}</li>
                  ))}
                </ul>
              )}

              {/* Recommended Officer Action */}
              {depletionAlert.recommendations?.[0] && (
                <div style={styles.actionBoxRed}>
                  <strong>Recommended Officer Action:</strong>{' '}
                  {depletionAlert.recommendations[0].action_text}
                </div>
              )}
            </div>
          ) : (
            <div style={styles.calmBox}>
              <strong>No active depletion alert</strong> — Station status remains{' '}
              <strong>{depletionSummary ? String(depletionSummary.depletion_status).toUpperCase() : 'NORMAL'}</strong>{' '}
              (Risk Score: {depletionSummary?.risk_score ?? 'Low'}{depletionSummary?.risk_score != null ? '/100' : ''}). Isolated sensor spikes never trigger depletion alerts.
            </div>
          )}
        </div>
      </section>

      {/* 4. Multilingual Advisory Preview (English / Marathi / Hindi via Bhashini + Offline Fallback) */}
      {activeAlertForAdvisory && advisoryText && (
        <section className="jn-card" style={styles.card}>
          <div style={styles.advHeader}>
            <div>
              <div style={styles.kicker}>MULTILINGUAL FIELD ADVISORY · BHASHINI INTEGRATION</div>
              <h3 style={styles.subTitle}>Officer &amp; Gram Panchayat Alert Broadcast Preview</h3>
              <span style={styles.fallbackPill}>
                {advisoryPayload?.provider || 'Bhashini-ready (Offline Fallback Active)'}
              </span>
            </div>
            <div style={styles.langBtnGroup} role="group" aria-label="Advisory Language Switcher">
              {[
                { id: 'en' as const, label: 'English' },
                { id: 'mr' as const, label: 'मराठी' },
                { id: 'hi' as const, label: 'हिन्दी' },
              ].map((lang) => (
                <button
                  key={lang.id}
                  type="button"
                  onClick={() => setAdvisoryLang(lang.id)}
                  style={advisoryLang === lang.id ? styles.langBtnActive : styles.langBtn}
                >
                  {lang.label}
                </button>
              ))}
            </div>
          </div>
          <div style={styles.advisoryQuote}>{advisoryText}</div>
        </section>
      )}

      {/* 5. Official 2024 Nagpur District Assessment Context (14 Assessed Units — Strictly Separate) */}
      <section className="jn-card" style={styles.card}>
        <div style={styles.headerRow}>
          <div>
            <div style={styles.badgeRow}>
              <span style={styles.officialBadge}>Official 2024 Assessment</span>
              <span style={styles.provenanceChip}>
                {assessmentMeta?.assessed_units_count || all2024Blocks.length || 14} Nagpur Assessed Units · Never blended into live station alert status
              </span>
            </div>
            <h3 style={styles.subTitle}>
              2024 Nagpur District Dynamic Groundwater Resource Assessment (GSDA / CGWB)
            </h3>
          </div>
          <button
            type="button"
            className="jn-btn"
            style={styles.presetBtn}
            onClick={() => setShowAllAssessmentUnits((v) => !v)}
          >
            {showAllAssessmentUnits ? 'Show Selected Taluka Only' : `View All ${all2024Blocks.length || 14} Assessed Units`}
          </button>
        </div>

        {stationAssessment2024 && !showAllAssessmentUnits && (
          <div style={styles.assessHighlight}>
            <strong>{stationAssessment2024.assessment_unit}</strong> — Category:{' '}
            <strong>{stationAssessment2024.category}</strong> · Extraction Stage:{' '}
            <strong>{stationAssessment2024.stage_of_extraction_pct}%</strong> · Extractable:{' '}
            {stationAssessment2024.annual_extractable_mcm} MCM / Extraction: {stationAssessment2024.annual_extraction_mcm} MCM.{' '}
            <span style={{ color: '#4b5563' }}>({stationAssessment2024.note})</span>
          </div>
        )}

        {showAllAssessmentUnits && (
          <div style={{ overflowX: 'auto', marginTop: '0.75rem' }}>
            <table style={styles.table}>
              <thead>
                <tr>
                  <th style={styles.th}>#</th>
                  <th style={styles.th}>Assessment Unit</th>
                  <th style={styles.th}>Badge</th>
                  <th style={styles.th}>2024 Category</th>
                  <th style={styles.th}>Stage of Extraction</th>
                  <th style={styles.th}>Extractable / Extraction (MCM)</th>
                </tr>
              </thead>
              <tbody>
                {all2024Blocks.map((b, i) => (
                  <tr key={b.assessment_unit}>
                    <td style={styles.tdMono}>{b.unit_no || i + 1}</td>
                    <td style={styles.td}><strong>{b.assessment_unit}</strong></td>
                    <td style={styles.td}><span style={styles.officialMiniBadge}>{b.badge || 'Official 2024 Assessment'}</span></td>
                    <td style={styles.td}>
                      <span
                        style={
                          b.category === 'Critical'
                            ? styles.redBadge
                            : b.category === 'Semi-Critical'
                            ? styles.amberBadge
                            : styles.calmBadge
                        }
                      >
                        {b.category}
                      </span>
                    </td>
                    <td style={styles.tdMono}>{b.stage_of_extraction_pct}%</td>
                    <td style={styles.tdMono}>{b.annual_extractable_mcm} / {b.annual_extraction_mcm}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* 6. Collapsible Advanced Simulations & Dataset Registry */}
      <section className="jn-card" style={styles.card}>
        <div style={styles.headerRow}>
          <div>
            <div style={styles.kicker}>EXTENDED LAB &amp; CSV/XLSX REGISTRY</div>
            <h3 style={styles.subTitle}>48-Interval Fault Scenarios &amp; Official Dataset Upload</h3>
          </div>
          <button
            type="button"
            className="jn-btn"
            style={styles.presetBtn}
            onClick={() => setShowAdvanced((v) => !v)}
          >
            {showAdvanced ? 'Hide Advanced Lab' : 'Open Advanced Lab & Uploads'}
          </button>
        </div>

        {showAdvanced && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.1rem', marginTop: '0.75rem' }}>
            <div style={styles.formGrid}>
              <div>
                <label style={styles.label}>FULL 48-INTERVAL SCENARIO</label>
                <select value={scenarioType} onChange={(e) => setScenarioType(e.target.value)} style={styles.input}>
                  {scenarios.map((sc) => (
                    <option key={sc.id} value={sc.id}>{sc.id} — {sc.description}</option>
                  ))}
                </select>
              </div>
              <div>
                <label style={styles.label}>SEED</label>
                <input type="number" value={seed} onChange={(e) => setSeed(Number(e.target.value))} style={styles.input} />
              </div>
              <div style={{ display: 'flex', alignItems: 'flex-end' }}>
                <button
                  type="button"
                  className="jn-btn"
                  style={styles.darkBtn}
                  onClick={handleRunAdvanced}
                  disabled={runningSim || !simStationId}
                >
                  {runningSim ? 'Running...' : 'Run 48-Interval Scenario'}
                </button>
              </div>
            </div>

            <form onSubmit={handleUpload} style={styles.formGrid}>
              <div>
                <label style={styles.label}>CSV / XLSX FILE</label>
                <input type="file" accept=".csv,.xlsx,.xls" onChange={(e) => setFile(e.target.files?.[0] || null)} style={styles.input} />
              </div>
              <div>
                <label style={styles.label}>DATASET NAME</label>
                <input type="text" placeholder="e.g. CGWB Nagpur Q4" value={datasetName} onChange={(e) => setDatasetName(e.target.value)} style={styles.input} />
              </div>
              <div>
                <label style={styles.label}>TYPE &amp; SOURCE</label>
                <div style={{ display: 'flex', gap: '0.4rem' }}>
                  <select value={datasetType} onChange={(e) => setDatasetType(e.target.value)} style={styles.input}>
                    <option value="groundwater">Groundwater</option>
                    <option value="rainfall">Rainfall</option>
                  </select>
                  <input type="text" value={sourceName} onChange={(e) => setSourceName(e.target.value)} style={styles.input} />
                </div>
              </div>
              <div style={{ display: 'flex', alignItems: 'flex-end' }}>
                <button type="submit" className="jn-btn" style={styles.darkBtn} disabled={uploading || !file}>
                  {uploading ? 'Validating...' : 'Upload & Validate'}
                </button>
              </div>
            </form>

            {uploadError && <div style={styles.errBox}>{uploadError}</div>}
            {uploadResult && (
              <div style={styles.okBox}>
                Dataset imported: <strong>{uploadResult.name}</strong> — Accepted: {uploadResult.validation_report?.accepted}, Rejected: {uploadResult.validation_report?.rejected}, Duplicates: {uploadResult.validation_report?.duplicates}.
              </div>
            )}

            <div style={{ overflowX: 'auto' }}>
              <table style={styles.table}>
                <thead>
                  <tr>
                    <th style={styles.th}>Dataset Name</th>
                    <th style={styles.th}>Type</th>
                    <th style={styles.th}>Source</th>
                    <th style={styles.th}>Origin</th>
                    <th style={styles.th}>Accepted / Rejected</th>
                    <th style={styles.th}>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {datasets.map((d) => (
                    <tr key={d.id}>
                      <td style={styles.td}><strong>{d.name}</strong><div style={styles.subFile}>{d.file_name}</div></td>
                      <td style={styles.tdMono}>{d.dataset_type}</td>
                      <td style={styles.td}>{d.source}</td>
                      <td style={styles.td}><span style={styles.originPill}>{d.data_origin}</span></td>
                      <td style={styles.tdMono}>{d.accepted_count} / {d.rejected_count}</td>
                      <td style={styles.tdMono}>{d.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>
    </div>
  );
};

const styles: Record<string, React.CSSProperties> = {
  container: { display: 'flex', flexDirection: 'column', gap: '1.1rem' },
  card: { padding: '1.2rem' },
  topDemoHeader: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem', marginBottom: '0.85rem' },
  headerRow: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' },
  badgeRow: { display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.35rem' },
  syntheticBadge: { padding: '0.22rem 0.68rem', borderRadius: '9999px', backgroundColor: '#070d2d', color: '#ffffff', fontSize: '0.68rem', fontWeight: 800, letterSpacing: '0.04em' },
  iotModeBadge: { padding: '0.22rem 0.68rem', borderRadius: '9999px', backgroundColor: '#0066ff', color: '#ffffff', fontSize: '0.68rem', fontWeight: 800, letterSpacing: '0.04em' },
  officialBadge: { padding: '0.22rem 0.68rem', borderRadius: '9999px', backgroundColor: '#070d2d', color: '#93c5fd', fontSize: '0.68rem', fontWeight: 800, letterSpacing: '0.04em' },
  officialMiniBadge: { padding: '0.14rem 0.48rem', borderRadius: '9999px', backgroundColor: '#eff6ff', color: '#0066ff', fontSize: '0.65rem', fontWeight: 700 },
  provenanceChip: { fontSize: '0.72rem', fontWeight: 600, color: '#4e5d78' },
  kicker: { fontSize: '0.66rem', fontWeight: 800, letterSpacing: '0.06em', color: '#0066ff' },
  title: { fontSize: '1.15rem', fontWeight: 800, color: '#0b1636', margin: '0 0 0.2rem' },
  subTitle: { fontSize: '0.98rem', fontWeight: 800, color: '#0b1636', margin: '0.15rem 0 0' },
  desc: { fontSize: '0.8rem', color: '#4e5d78', maxWidth: '720px', margin: 0 },
  stationControlBox: { minWidth: '280px', display: 'flex', flexDirection: 'column', gap: '0.3rem' },
  select: { width: '100%', padding: '0.45rem 0.75rem', borderRadius: '8px', border: '1px solid #c7d9f3', fontSize: '0.8rem', backgroundColor: '#ffffff', fontWeight: 600, color: '#0b1636' },
  iotToggleRow: { display: 'flex', alignItems: 'center', marginTop: '0.15rem' },
  toggleLabel: { display: 'inline-flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.74rem', fontWeight: 700, color: '#334155', cursor: 'pointer' },
  demoBar: { display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', padding: '0.75rem 0.95rem', backgroundColor: '#f7faff', border: '1px solid #bfdbfe', borderRadius: '12px', marginBottom: '0.9rem' },
  quickLabel: { fontSize: '0.76rem', fontWeight: 800, color: '#070d2d', marginRight: '0.2rem' },
  presetBtn: { padding: '0.4rem 0.9rem', borderRadius: '8px', border: '1px solid #c7d9f3', backgroundColor: '#ffffff', color: '#0b1636', fontSize: '0.76rem', fontWeight: 700, cursor: 'pointer' },
  presetBtnActive: { padding: '0.4rem 0.9rem', borderRadius: '8px', border: '1px solid #0066ff', backgroundColor: '#0066ff', color: '#ffffff', fontSize: '0.76rem', fontWeight: 800, cursor: 'pointer', boxShadow: '0 4px 12px rgba(0,102,255,0.28)' },
  resetBtn: { marginLeft: 'auto', padding: '0.4rem 0.92rem', borderRadius: '8px', border: '1px solid #fca5a5', backgroundColor: '#fef2f2', color: '#991b1b', fontSize: '0.76rem', fontWeight: 700, cursor: 'pointer' },
  iotBar: { display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '0.75rem', padding: '0.75rem 0.95rem', backgroundColor: '#f0f9ff', border: '1px solid #bae6fd', borderRadius: '12px', marginBottom: '0.9rem', fontSize: '0.78rem' },
  iotSub: { fontSize: '0.72rem', color: '#334155', marginTop: '0.15rem' },
  iotControls: { display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' },
  iotDepthInput: { width: '90px', padding: '0.36rem 0.55rem', borderRadius: '8px', border: '1px solid #94a3b8', fontSize: '0.8rem', fontFamily: 'var(--font-mono)' },
  darkBtnInline: { padding: '0.38rem 0.85rem', borderRadius: '9999px', border: 'none', backgroundColor: '#0f172a', color: '#ffffff', fontSize: '0.75rem', fontWeight: 700, cursor: 'pointer' },
  iotResultPill: { width: '100%', padding: '0.45rem 0.7rem', borderRadius: '8px', backgroundColor: '#ffffff', border: '1px solid #bae6fd', fontSize: '0.75rem' },
  vizSplitGrid: { display: 'grid', gridTemplateColumns: 'minmax(0, 1.55fr) minmax(290px, 1fr)', gap: '1rem', alignItems: 'stretch' },
  chartBox: { backgroundColor: '#ffffff', border: '1px solid #e5e7eb', borderRadius: '14px', padding: '0.9rem', display: 'flex', flexDirection: 'column', gap: '0.5rem' },
  chartHeaderRow: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '0.5rem' },
  chartTitle: { fontSize: '0.86rem', fontWeight: 800, color: '#111827' },
  chartHint: { fontSize: '0.72rem', color: '#6b7280' },
  qcRatioPill: { padding: '0.2rem 0.6rem', borderRadius: '9999px', backgroundColor: '#eef2ff', color: '#3730a3', fontSize: '0.72rem', fontWeight: 700 },
  pointChipRow: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.35rem', paddingTop: '0.35rem', borderTop: '1px solid #f3f4f6' },
  chipRowLabel: { fontSize: '0.7rem', fontWeight: 700, color: '#6b7280' },
  pointChip: { padding: '0.2rem 0.55rem', borderRadius: '9999px', border: '1.5px solid #d1d5db', fontSize: '0.7rem', fontWeight: 700, cursor: 'pointer', fontFamily: 'var(--font-mono)' },
  tracePanel: { backgroundColor: '#fafafa', border: '1px solid #e5e7eb', borderRadius: '14px', padding: '0.95rem', display: 'flex', flexDirection: 'column', gap: '0.6rem' },
  traceHeader: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem' },
  statusValidPill: { padding: '0.16rem 0.55rem', borderRadius: '9999px', backgroundColor: '#eff6ff', color: '#0066ff', fontSize: '0.68rem', fontWeight: 800 },
  statusSuspectPill: { padding: '0.16rem 0.55rem', borderRadius: '9999px', backgroundColor: '#ffedd5', color: '#c2410c', fontSize: '0.68rem', fontWeight: 800 },
  traceGrid: { display: 'flex', flexDirection: 'column', gap: '0.38rem', fontSize: '0.74rem' },
  traceRow: { display: 'flex', justifyContent: 'space-between', gap: '0.5rem', borderBottom: '1px solid #f3f4f6', paddingBottom: '0.25rem' },
  traceKey: { fontWeight: 700, color: '#6b7280', fontFamily: 'var(--font-mono)', fontSize: '0.71rem' },
  traceVal: { color: '#111827', fontFamily: 'var(--font-mono)', fontSize: '0.71rem', textAlign: 'right', wordBreak: 'break-all' },
  traceValStrong: { color: '#0f172a', fontFamily: 'var(--font-mono)', fontSize: '0.74rem', fontWeight: 800 },
  traceReasonBox: { marginTop: '0.2rem', padding: '0.55rem 0.65rem', borderRadius: '10px', backgroundColor: '#ffffff', border: '1px solid #e5e7eb' },
  traceReasonText: { fontSize: '0.75rem', color: '#1f2937', lineHeight: 1.4, marginTop: '0.15rem' },
  emptyTrace: { flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', textAlign: 'center', color: '#6b7280', fontSize: '0.78rem', padding: '1rem' },
  alertsSplitGrid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '1rem' },
  alertCard: { padding: '1.15rem', borderWidth: '1.5px', borderStyle: 'solid', display: 'flex', flexDirection: 'column', gap: '0.75rem' },
  alertCardHeader: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.5rem' },
  amberKicker: { fontSize: '0.65rem', fontWeight: 800, color: '#b45309', letterSpacing: '0.05em' },
  redKicker: { fontSize: '0.65rem', fontWeight: 800, color: '#b91c1c', letterSpacing: '0.05em' },
  alertCardTitle: { fontSize: '1rem', fontWeight: 800, color: '#111827', margin: '0.15rem 0 0' },
  amberBadge: { padding: '0.2rem 0.65rem', borderRadius: '9999px', backgroundColor: '#fef3c7', color: '#92400e', fontSize: '0.72rem', fontWeight: 800, whiteSpace: 'nowrap' },
  redBadge: { padding: '0.2rem 0.65rem', borderRadius: '9999px', backgroundColor: '#fee2e2', color: '#991b1b', fontSize: '0.72rem', fontWeight: 800, whiteSpace: 'nowrap' },
  calmBadge: { padding: '0.2rem 0.65rem', borderRadius: '9999px', backgroundColor: '#eff6ff', color: '#0066ff', fontSize: '0.72rem', fontWeight: 800, whiteSpace: 'nowrap' },
  calmBox: { padding: '0.85rem', borderRadius: '10px', backgroundColor: '#f8fafc', border: '1px solid #e2e8f0', color: '#334155', fontSize: '0.8rem', lineHeight: 1.45 },
  alertBody: { display: 'flex', flexDirection: 'column', gap: '0.6rem' },
  alertSummaryBannerAmber: { padding: '0.65rem 0.8rem', borderRadius: '10px', backgroundColor: '#fef3c7', color: '#78350f', fontSize: '0.8rem', fontWeight: 700 },
  alertSummaryBannerRed: { padding: '0.65rem 0.8rem', borderRadius: '10px', backgroundColor: '#fee2e2', color: '#7f1d1d', fontSize: '0.8rem', fontWeight: 700 },
  metaList: { fontSize: '0.78rem', color: '#451a03', display: 'flex', flexDirection: 'column', gap: '0.25rem' },
  actionBoxAmber: { padding: '0.65rem 0.8rem', borderRadius: '10px', backgroundColor: '#ffffff', border: '1px solid #fde68a', fontSize: '0.78rem', color: '#78350f' },
  actionBoxRed: { padding: '0.65rem 0.8rem', borderRadius: '10px', backgroundColor: '#ffffff', border: '1px solid #fecaca', fontSize: '0.78rem', color: '#7f1d1d' },
  weightsGrid: { display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '0.4rem' },
  weightChip: { backgroundColor: '#ffffff', border: '1px solid #fecaca', borderRadius: '8px', padding: '0.38rem 0.45rem', display: 'flex', flexDirection: 'column', fontSize: '0.66rem', color: '#6b7280' },
  evidenceList: { margin: '0 0 0 1.15rem', padding: 0, fontSize: '0.77rem', color: '#1f2937', lineHeight: 1.45 },
  advHeader: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '0.65rem' },
  fallbackPill: { display: 'inline-block', marginTop: '0.25rem', padding: '0.16rem 0.55rem', borderRadius: '9999px', backgroundColor: '#f3f4f6', color: '#374151', fontSize: '0.68rem', fontWeight: 700 },
  langBtnGroup: { display: 'inline-flex', gap: '0.3rem', backgroundColor: '#eff6ff', padding: '0.25rem', borderRadius: '8px' },
  langBtn: { padding: '0.3rem 0.78rem', borderRadius: '6px', border: 'none', backgroundColor: 'transparent', color: '#334155', fontSize: '0.75rem', fontWeight: 700, cursor: 'pointer' },
  langBtnActive: { padding: '0.3rem 0.78rem', borderRadius: '6px', border: 'none', backgroundColor: '#0066ff', color: '#ffffff', fontSize: '0.75rem', fontWeight: 800, cursor: 'pointer' },
  advisoryQuote: { padding: '0.88rem 1rem', borderRadius: '10px', backgroundColor: '#f7faff', border: '1px solid #bfdbfe', fontSize: '0.86rem', fontWeight: 600, color: '#0b1636', lineHeight: 1.55 },
  assessHighlight: { marginTop: '0.65rem', padding: '0.75rem 0.9rem', borderRadius: '10px', backgroundColor: '#f7faff', border: '1px solid #e2ebf8', fontSize: '0.8rem', color: '#0b1636' },
  formGrid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '0.75rem' },
  label: { display: 'block', fontSize: '0.66rem', fontWeight: 700, color: '#64748b', marginBottom: '0.2rem' },
  input: { width: '100%', padding: '0.46rem 0.7rem', borderRadius: '8px', border: '1px solid #c7d9f3', fontSize: '0.8rem', backgroundColor: '#ffffff' },
  darkBtn: { width: '100%', padding: '0.5rem 1rem', borderRadius: '8px', border: 'none', backgroundColor: '#0066ff', color: '#ffffff', fontSize: '0.78rem', fontWeight: 700, cursor: 'pointer' },
  errBox: { marginTop: '0.6rem', padding: '0.6rem 0.85rem', borderRadius: '10px', backgroundColor: '#fef2f2', color: '#991b1b', fontSize: '0.8rem', fontWeight: 600 },
  okBox: { padding: '0.6rem 0.85rem', borderRadius: '10px', backgroundColor: '#eff6ff', border: '1px solid #bfdbfe', color: '#0052cc', fontSize: '0.8rem', fontWeight: 600 },
  table: { width: '100%', borderCollapse: 'collapse', fontSize: '0.78rem' },
  th: { textAlign: 'left', padding: '0.5rem 0.65rem', backgroundColor: '#f7faff', borderBottom: '1px solid #e2ebf8', color: '#4e5d78', fontWeight: 700 },
  td: { padding: '0.5rem 0.65rem', borderBottom: '1px solid #f1f5f9' },
  tdMono: { padding: '0.5rem 0.65rem', borderBottom: '1px solid #f1f5f9', fontFamily: 'var(--font-mono)', fontSize: '0.74rem' },
  subFile: { fontSize: '0.7rem', color: '#64748b', fontFamily: 'var(--font-mono)' },
  originPill: { padding: '0.16rem 0.5rem', borderRadius: '9999px', backgroundColor: '#eff6ff', color: '#0066ff', fontSize: '0.7rem', fontWeight: 700 },
};
