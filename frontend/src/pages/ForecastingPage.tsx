import React, { useEffect, useState } from 'react';
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  GWForecastResponse,
  GWStationSummary,
  getGWForecast,
  getGWStationReadings,
  listGWStations,
} from '../api';

interface ForecastingPageProps {
  initialStationId?: string;
}

export const ForecastingPage: React.FC<ForecastingPageProps> = ({ initialStationId }) => {
  const [stations, setStations] = useState<GWStationSummary[]>([]);
  const [stationId, setStationId] = useState<string>(initialStationId || '');
  const [horizonDays, setHorizonDays] = useState<number>(30);
  const [forecast, setForecast] = useState<GWForecastResponse | null>(null);
  const [chartSeries, setChartSeries] = useState<any[]>([]);
  const [loading, setLoading] = useState<boolean>(false);

  useEffect(() => {
    listGWStations().then((res) => {
      setStations(res.items);
      if (!stationId && res.items.length > 0) {
        const katol = res.items.find((s) => s.station_code.includes('KATOL')) || res.items[0];
        setStationId(initialStationId || katol.id);
      }
    }).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (initialStationId) setStationId(initialStationId);
  }, [initialStationId]);

  useEffect(() => {
    if (!stationId) return;
    setLoading(true);
    Promise.all([
      getGWForecast(stationId, horizonDays).catch(() => null),
      getGWStationReadings(stationId, false, 240).catch(() => null),
    ])
      .then(([fcRes, rRes]) => {
        setForecast(fcRes);
        const dailyValid = new Map<string, { sum: number; cnt: number }>();
        const dailySuspect = new Map<string, number>();

        (rRes?.readings || []).forEach((r) => {
          const d = r.timestamp.slice(0, 10);
          if (r.qc_status === 'valid' && r.depth_m_bgl != null) {
            const cur = dailyValid.get(d) || { sum: 0, cnt: 0 };
            cur.sum += r.depth_m_bgl;
            cur.cnt += 1;
            dailyValid.set(d, cur);
          } else if (r.raw_value != null) {
            dailySuspect.set(d, r.raw_value);
          }
        });

        const histPoints = Array.from(dailyValid.entries())
          .sort(([a], [b]) => a.localeCompare(b))
          .slice(-45)
          .map(([d, agg]) => ({
            date: d.slice(5),
            actual: Number((agg.sum / agg.cnt).toFixed(3)),
            suspect: dailySuspect.get(d) ?? null,
            predicted: null as number | null,
            band: null as [number, number] | null,
          }));

        const predPoints = (fcRes?.predictions || []).map((p) => ({
          date: p.target_date.slice(5),
          actual: null as number | null,
          suspect: null as number | null,
          predicted: p.predicted_depth_m_bgl,
          band: [p.lower_bound, p.upper_bound] as [number, number],
        }));

        setChartSeries([...histPoints, ...predPoints]);
      })
      .finally(() => setLoading(false));
  }, [stationId, horizonDays]);

  return (
    <div style={styles.container}>
      <section className="jn-card" style={styles.card}>
        <div style={styles.headerRow}>
          <div>
            <div style={styles.kicker}>PHASE 4 · CHRONOLOGICAL HOLDOUT FORECASTING</div>
            <h2 style={styles.title}>Groundwater Depth Forecasting &amp; Model Evaluation</h2>
            <p style={styles.desc}>
              Trains and benchmarks Persistence Baseline, Ridge Trend, Random Forest, and Gradient Boosting using chronological holdouts. ML is selected only when it beats the baseline.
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
            <div style={styles.horizonGroup}>
              {[7, 30, 90].map((h) => (
                <button
                  key={h}
                  type="button"
                  onClick={() => setHorizonDays(h)}
                  style={horizonDays === h ? styles.horizonBtnActive : styles.horizonBtn}
                >
                  {h}D
                </button>
              ))}
            </div>
          </div>
        </div>

        {loading && <div style={styles.notice}>Evaluating chronological holdout models for {horizonDays}-day horizon...</div>}

        {forecast && forecast.status === 'insufficient_history' ? (
          <div style={styles.warnBox}>
            <strong>Insufficient History ({forecast.horizon_days}D Horizon):</strong> {forecast.limitations}
          </div>
        ) : forecast ? (
          <>
            <div style={styles.kpiGrid}>
              <div style={styles.statBox}>
                <div style={styles.statLabel}>SELECTED MODEL</div>
                <div style={styles.statVal}>{forecast.selected_model}</div>
                <div style={styles.statSub}>Trained: {forecast.trained_from} → {forecast.trained_through} ({forecast.training_days}d)</div>
              </div>
              <div style={styles.statBox}>
                <div style={styles.statLabel}>HOLDOUT MAE / RMSE</div>
                <div className="jn-tabular" style={styles.statVal}>
                  {forecast.metrics?.mae}m / {forecast.metrics?.rmse}m
                </div>
                <div style={styles.statSub}>Baseline: {forecast.metrics?.baseline_mae}m / {forecast.metrics?.baseline_rmse}m</div>
              </div>
              <div style={styles.statBox}>
                <div style={styles.statLabel}>END-OF-HORIZON OUTLOOK</div>
                <div className="jn-tabular" style={styles.statVal}>
                  {forecast.predictions.length > 0
                    ? `${forecast.predictions[forecast.predictions.length - 1].predicted_depth_m_bgl.toFixed(2)} m`
                    : '—'}
                </div>
                <div style={styles.statSub}>
                  {forecast.predictions.length > 0
                    ? `Interval: [${forecast.predictions[forecast.predictions.length - 1].lower_bound}m, ${forecast.predictions[forecast.predictions.length - 1].upper_bound}m]`
                    : ''}
                </div>
              </div>
            </div>

            <div style={styles.chartBox}>
              <div style={styles.chartTitle}>
                Observed Valid Depth vs. Suspect Points vs. {horizonDays}-Day Forecast &amp; Uncertainty Band (m BGL)
              </div>
              <ResponsiveContainer width="100%" height={300}>
                <ComposedChart data={chartSeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={14} />
                  <YAxis reversed tick={{ fontSize: 11 }} unit="m" domain={['auto', 'auto']} />
                  <Tooltip />
                  <Legend />
                  <Area type="monotone" dataKey="band" name="Prediction Interval" fill="#bfdbfe" stroke="none" fillOpacity={0.55} />
                  <Line type="monotone" dataKey="actual" name="Observed Valid (m BGL)" stroke="#070d2d" strokeWidth={2.2} dot={false} />
                  <Line type="monotone" dataKey="suspect" name="Excluded Suspect" stroke="#dc2626" strokeWidth={0} dot={{ r: 4, fill: '#dc2626' }} />
                  <Line type="monotone" dataKey="predicted" name="Forecast (m BGL)" stroke="#0066ff" strokeWidth={2.5} strokeDasharray="5 4" dot={false} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>

            <div style={styles.tableWrap}>
              <table style={styles.table}>
                <thead>
                  <tr>
                    <th style={styles.th}>Candidate Model (Chronological Holdout)</th>
                    <th style={styles.th}>MAE (m)</th>
                    <th style={styles.th}>RMSE (m)</th>
                    <th style={styles.th}>Beats Baseline?</th>
                  </tr>
                </thead>
                <tbody>
                  {forecast.model_comparison.map((m) => (
                    <tr key={m.model_name}>
                      <td style={styles.td}>
                        <strong>{m.model_name}</strong>
                        {m.model_name === forecast.selected_model && (
                          <span style={styles.selectedBadge}>Selected</span>
                        )}
                      </td>
                      <td style={styles.tdMono}>{m.mae.toFixed(4)}</td>
                      <td style={styles.tdMono}>{m.rmse.toFixed(4)}</td>
                      <td style={styles.td}>
                        <span style={m.beats_baseline ? styles.pillOk : styles.pillNeutral}>
                          {m.beats_baseline ? 'Yes' : 'Reference / No'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div style={styles.limitationBox}>
              <strong>Model Limitations ({forecast.model_version}):</strong> {forecast.limitations}
            </div>
          </>
        ) : null}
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
  desc: { fontSize: '0.82rem', color: '#4e5d78', maxWidth: '720px' },
  controls: { display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' },
  select: { padding: '0.45rem 0.85rem', borderRadius: '8px', border: '1px solid #c7d9f3', fontSize: '0.8rem', backgroundColor: '#ffffff', color: '#0b1636' },
  horizonGroup: { display: 'inline-flex', gap: '0.25rem', backgroundColor: '#eff6ff', padding: '0.25rem', borderRadius: '8px' },
  horizonBtn: { padding: '0.35rem 0.8rem', borderRadius: '6px', border: 'none', backgroundColor: 'transparent', fontSize: '0.76rem', fontWeight: 700, cursor: 'pointer', color: '#334155' },
  horizonBtnActive: { padding: '0.35rem 0.8rem', borderRadius: '6px', border: 'none', backgroundColor: '#0066ff', fontSize: '0.76rem', fontWeight: 700, cursor: 'pointer', color: '#ffffff' },
  notice: { padding: '0.65rem 0.9rem', borderRadius: '10px', backgroundColor: '#eff6ff', color: '#0052cc', fontSize: '0.8rem', marginBottom: '0.85rem' },
  warnBox: { padding: '1rem', borderRadius: '12px', backgroundColor: '#fef3c7', border: '1px solid #fde68a', color: '#92400e', fontSize: '0.84rem' },
  kpiGrid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '0.8rem', marginBottom: '1rem' },
  statBox: { backgroundColor: '#f7faff', border: '1px solid #e2ebf8', borderRadius: '12px', padding: '0.85rem' },
  statLabel: { fontSize: '0.68rem', fontWeight: 700, color: '#64748b', marginBottom: '0.2rem' },
  statVal: { fontSize: '1.15rem', fontWeight: 800, color: '#0b1636', marginBottom: '0.2rem' },
  statSub: { fontSize: '0.72rem', color: '#4e5d78' },
  chartBox: { backgroundColor: '#ffffff', border: '1px solid #e2ebf8', borderRadius: '12px', padding: '0.9rem', marginBottom: '1rem' },
  chartTitle: { fontSize: '0.8rem', fontWeight: 700, color: '#0b1636', marginBottom: '0.5rem' },
  tableWrap: { overflowX: 'auto', marginBottom: '0.85rem' },
  table: { width: '100%', borderCollapse: 'collapse', fontSize: '0.8rem' },
  th: { textAlign: 'left', padding: '0.55rem 0.7rem', backgroundColor: '#f7faff', borderBottom: '1px solid #e2ebf8', color: '#4e5d78', fontWeight: 700 },
  td: { padding: '0.55rem 0.7rem', borderBottom: '1px solid #f1f5f9', color: '#0b1636' },
  tdMono: { padding: '0.55rem 0.7rem', borderBottom: '1px solid #f1f5f9', fontFamily: 'var(--font-mono)', fontSize: '0.76rem' },
  selectedBadge: { marginLeft: '0.5rem', padding: '0.15rem 0.5rem', borderRadius: '9999px', backgroundColor: '#0066ff', color: '#ffffff', fontSize: '0.68rem', fontWeight: 800 },
  pillOk: { padding: '0.18rem 0.55rem', borderRadius: '9999px', backgroundColor: '#eff6ff', color: '#0066ff', fontWeight: 700, fontSize: '0.72rem' },
  pillNeutral: { padding: '0.18rem 0.55rem', borderRadius: '9999px', backgroundColor: '#f3f4f6', color: '#4b5563', fontWeight: 600, fontSize: '0.72rem' },
  limitationBox: { padding: '0.75rem 0.95rem', borderRadius: '10px', backgroundColor: '#f9fafb', border: '1px solid #e5e7eb', fontSize: '0.76rem', color: '#4b5563' },
};
