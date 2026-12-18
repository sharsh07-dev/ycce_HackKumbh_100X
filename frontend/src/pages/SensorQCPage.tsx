import React, { useEffect, useState } from 'react';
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
import {
  GWReadingItem,
  GWStationSummary,
  GWUser,
  getGWStationReadings,
  getQCResults,
  listGWStations,
  overrideQCStatus,
  runQCAnalysis,
} from '../api';

interface SensorQCPageProps {
  initialStationId?: string;
  currentUser: GWUser | null;
  onRequireAuth: () => void;
}

export const SensorQCPage: React.FC<SensorQCPageProps> = ({
  initialStationId,
  currentUser,
  onRequireAuth,
}) => {
  const [stations, setStations] = useState<GWStationSummary[]>([]);
  const [stationId, setStationId] = useState<string>(initialStationId || '');
  const [readings, setReadings] = useState<GWReadingItem[]>([]);
  const [qcFlags, setQcFlags] = useState<any[]>([]);
  const [running, setRunning] = useState<boolean>(false);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    listGWStations().then((res) => {
      setStations(res.items);
      if (!stationId && res.items.length > 0) {
        // Default to Saoner (spike) or Kalmeshwar (stuck) if present so QC flags show immediately
        const interesting = res.items.find((s) => s.station_code.includes('SAONER')) || res.items[0];
        setStationId(initialStationId || interesting.id);
      }
    }).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (initialStationId) setStationId(initialStationId);
  }, [initialStationId]);

  const loadStationQC = async (targetId: string) => {
    if (!targetId) return;
    const [rRes, qRes] = await Promise.all([
      getGWStationReadings(targetId, false, 300).catch(() => null),
      getQCResults(targetId).catch(() => null),
    ]);
    if (rRes) setReadings(rRes.readings);
    if (qRes) setQcFlags(qRes.items);
  };

  useEffect(() => {
    if (stationId) loadStationQC(stationId);
  }, [stationId]);

  const handleRunQC = async () => {
    if (!currentUser || !['analyst', 'admin'].includes(currentUser.role)) {
      onRequireAuth();
      return;
    }
    setRunning(true);
    setMsg(null);
    try {
      const res = await runQCAnalysis(stationId);
      const first = res.results?.[0];
      setMsg(
        first
          ? `QC completed: ${first.valid_count} valid, ${first.suspect_count} suspect, ${first.invalid_count} invalid.`
          : 'QC run complete.',
      );
      await loadStationQC(stationId);
    } catch (err: unknown) {
      setMsg(err instanceof Error ? err.message : 'QC run failed.');
    } finally {
      setRunning(false);
    }
  };

  const handleOverride = async (readingId: string, newStatus: 'valid' | 'suspect' | 'invalid') => {
    if (!currentUser || !['analyst', 'admin'].includes(currentUser.role)) {
      onRequireAuth();
      return;
    }
    try {
      await overrideQCStatus(readingId, newStatus, `Manual ${currentUser.role} review in Sensor Intelligence`);
      setMsg(`Reading updated to '${newStatus}' and logged to audit trail.`);
      await loadStationQC(stationId);
    } catch (err: unknown) {
      setMsg(err instanceof Error ? err.message : 'Override failed.');
    }
  };

  const chartData = readings.slice(-160).map((r) => ({
    date: r.timestamp.slice(5, 16).replace('T', ' '),
    raw: r.raw_value,
    processed: r.processed_value,
    suspect: r.qc_status !== 'valid' ? r.raw_value : null,
  }));

  const validTotal = readings.filter((r) => r.qc_status === 'valid').length;
  const suspectTotal = readings.filter((r) => r.qc_status !== 'valid').length;

  return (
    <div style={styles.container}>
      <section className="jn-card" style={styles.card}>
        <div style={styles.headerRow}>
          <div>
            <div style={styles.kicker}>PHASE 2 · SENSOR QUALITY CONTROL ENGINE</div>
            <h2 style={styles.title}>Sensor Intelligence &amp; Fault Discrimination</h2>
            <p style={styles.desc}>
              Detects isolated Hampel/MAD spikes, stuck sensors, CUSUM drift, noise, range bounds, and missing intervals while preserving raw observations immutably.
            </p>
          </div>
          <div style={styles.controls}>
            <select value={stationId} onChange={(e) => setStationId(e.target.value)} style={styles.select}>
              {stations.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.station_code} — {s.name}
                </option>
              ))}
            </select>
            <button type="button" className="jn-btn" style={styles.darkBtn} onClick={handleRunQC} disabled={running}>
              {running ? 'Running QC...' : 'Re-Run Sensor QC'}
            </button>
          </div>
        </div>

        {msg && <div style={styles.notice}>{msg}</div>}

        <div style={styles.kpiRow}>
          <div style={styles.statBox}>
            <div style={styles.statLabel}>OBSERVATIONS LOADED</div>
            <div className="jn-tabular" style={styles.statVal}>{readings.length}</div>
          </div>
          <div style={styles.statBox}>
            <div style={styles.statLabel}>QC-APPROVED (VALID)</div>
            <div className="jn-tabular" style={{ ...styles.statVal, color: '#0066ff' }}>{validTotal}</div>
          </div>
          <div style={styles.statBox}>
            <div style={styles.statLabel}>FLAGGED (SUSPECT / FAULT)</div>
            <div className="jn-tabular" style={{ ...styles.statVal, color: '#dc2626' }}>{suspectTotal}</div>
          </div>
        </div>

        <div style={styles.chartBox}>
          <div style={styles.chartTitle}>
            Raw Source Depth vs. QC-Approved Series (m BGL · Inverted Depth Axis)
          </div>
          <ResponsiveContainer width="100%" height={290}>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={24} />
              <YAxis reversed tick={{ fontSize: 11 }} unit="m" domain={['auto', 'auto']} />
              <Tooltip />
              <Legend />
              <Line type="monotone" dataKey="raw" name="Raw Value (m BGL)" stroke="#94a3b8" dot={false} strokeDasharray="4 4" />
              <Line type="monotone" dataKey="processed" name="QC-Valid Depth (m BGL)" stroke="#0066ff" strokeWidth={2.2} dot={false} connectNulls={false} />
              <Line type="monotone" dataKey="suspect" name="Flagged Fault/Suspect" stroke="#dc2626" strokeWidth={0} dot={{ r: 5, fill: '#dc2626' }} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="jn-card" style={styles.card}>
        <h3 style={styles.subTitle}>Flagged Sensor Readings &amp; Explainability ({qcFlags.length})</h3>
        {qcFlags.length === 0 ? (
          <div style={styles.emptyBox}>No suspect or invalid readings flagged for this station.</div>
        ) : (
          <div style={styles.tableWrap}>
            <table style={styles.table}>
              <thead>
                <tr>
                  <th style={styles.th}>Timestamp</th>
                  <th style={styles.th}>Raw (m BGL)</th>
                  <th style={styles.th}>Fault Type</th>
                  <th style={styles.th}>Method &amp; Confidence</th>
                  <th style={styles.th}>Explanation</th>
                  <th style={styles.th}>Analyst Override</th>
                </tr>
              </thead>
              <tbody>
                {qcFlags.slice(0, 30).map((f) => (
                  <tr key={f.qc_id}>
                    <td style={styles.tdMono}>{f.timestamp.slice(0, 19).replace('T', ' ')}</td>
                    <td style={styles.tdMono}>{f.raw_value?.toFixed(3)}</td>
                    <td style={styles.td}>
                      <span style={styles.faultPill}>{f.fault_type || f.status}</span>
                    </td>
                    <td style={styles.tdMono}>{f.method} ({Math.round(f.confidence * 100)}%)</td>
                    <td style={styles.td}>{f.reason}</td>
                    <td style={styles.td}>
                      <div style={{ display: 'flex', gap: '0.35rem' }}>
                        <button type="button" style={styles.miniBtn} onClick={() => handleOverride(f.reading_id, 'valid')}>
                          Mark Valid
                        </button>
                        <button type="button" style={styles.miniBtnDanger} onClick={() => handleOverride(f.reading_id, 'invalid')}>
                          Invalid
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
};

const styles: Record<string, React.CSSProperties> = {
  container: { display: 'flex', flexDirection: 'column', gap: '1.25rem' },
  card: { padding: '1.25rem' },
  headerRow: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem', marginBottom: '1rem' },
  kicker: { fontSize: '0.68rem', fontWeight: 800, letterSpacing: '0.06em', color: '#0066ff', marginBottom: '0.2rem' },
  title: { fontSize: '1.15rem', fontWeight: 800, color: '#0b1636', margin: '0 0 0.25rem' },
  subTitle: { fontSize: '0.96rem', fontWeight: 800, color: '#0b1636', marginBottom: '0.85rem' },
  desc: { fontSize: '0.82rem', color: '#4e5d78', maxWidth: '700px' },
  controls: { display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' },
  select: { padding: '0.45rem 0.85rem', borderRadius: '8px', border: '1px solid #c7d9f3', fontSize: '0.8rem', backgroundColor: '#ffffff', color: '#0b1636' },
  darkBtn: { padding: '0.48rem 1.05rem', borderRadius: '8px', border: 'none', backgroundColor: '#0066ff', color: '#ffffff', fontSize: '0.78rem', fontWeight: 700, cursor: 'pointer' },
  notice: { padding: '0.6rem 0.9rem', borderRadius: '10px', backgroundColor: '#eff6ff', border: '1px solid #bfdbfe', color: '#0052cc', fontSize: '0.8rem', fontWeight: 600, marginBottom: '0.85rem' },
  kpiRow: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '0.75rem', marginBottom: '1rem' },
  statBox: { backgroundColor: '#f7faff', border: '1px solid #e2ebf8', borderRadius: '12px', padding: '0.8rem' },
  statLabel: { fontSize: '0.68rem', fontWeight: 700, color: '#64748b', marginBottom: '0.2rem' },
  statVal: { fontSize: '1.35rem', fontWeight: 800, color: '#0b1636' },
  chartBox: { backgroundColor: '#ffffff', border: '1px solid #e2ebf8', borderRadius: '12px', padding: '0.9rem' },
  chartTitle: { fontSize: '0.8rem', fontWeight: 700, color: '#0b1636', marginBottom: '0.5rem' },
  tableWrap: { overflowX: 'auto' },
  table: { width: '100%', borderCollapse: 'collapse', fontSize: '0.78rem' },
  th: { textAlign: 'left', padding: '0.55rem 0.7rem', backgroundColor: '#f7faff', borderBottom: '1px solid #e2ebf8', color: '#4e5d78', fontWeight: 700 },
  td: { padding: '0.55rem 0.7rem', borderBottom: '1px solid #f1f5f9', color: '#0b1636' },
  tdMono: { padding: '0.55rem 0.7rem', borderBottom: '1px solid #f1f5f9', fontFamily: 'var(--font-mono)', fontSize: '0.74rem' },
  faultPill: { padding: '0.16rem 0.5rem', borderRadius: '9999px', backgroundColor: '#fee2e2', color: '#991b1b', fontWeight: 700, fontSize: '0.7rem', textTransform: 'uppercase' },
  miniBtn: { padding: '0.22rem 0.55rem', borderRadius: '6px', border: '1px solid #c7d9f3', backgroundColor: '#ffffff', color: '#0066ff', fontSize: '0.7rem', fontWeight: 700, cursor: 'pointer' },
  miniBtnDanger: { padding: '0.22rem 0.55rem', borderRadius: '6px', border: 'none', backgroundColor: '#fee2e2', color: '#991b1b', fontSize: '0.7rem', fontWeight: 700, cursor: 'pointer' },
  emptyBox: { padding: '1.25rem', textAlign: 'center', borderRadius: '12px', backgroundColor: '#eff6ff', border: '1px solid #bfdbfe', color: '#0052cc', fontSize: '0.82rem', fontWeight: 600 },
};
