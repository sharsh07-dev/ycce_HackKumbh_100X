import React, { useEffect, useState } from 'react';
import {
  Bar,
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
  GWStationSummary,
  getDepletionResults,
  getGWRainfall,
  getGWStationReadings,
  getNagpur2024Assessment,
  listGWStations,
} from '../api';

interface DepletionPageProps {
  initialStationId?: string;
}

export const DepletionPage: React.FC<DepletionPageProps> = ({ initialStationId }) => {
  const [stations, setStations] = useState<GWStationSummary[]>([]);
  const [stationId, setStationId] = useState<string>(initialStationId || '');
  const [windowDays, setWindowDays] = useState<number>(30);
  const [depItems, setDepItems] = useState<any[]>([]);
  const [seriesData, setSeriesData] = useState<any[]>([]);
  const [assessmentBlocks, setAssessmentBlocks] = useState<any[]>([]);

  useEffect(() => {
    Promise.all([
      listGWStations().catch(() => null),
      getNagpur2024Assessment().catch(() => null),
    ]).then(([stRes, assRes]) => {
      if (stRes) {
        setStations(stRes.items);
        if (!stationId && stRes.items.length > 0) {
          const katol = stRes.items.find((s) => s.station_code.includes('KATOL')) || stRes.items[0];
          setStationId(initialStationId || katol.id);
        }
      }
      if (assRes) setAssessmentBlocks(assRes.blocks || []);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (initialStationId) setStationId(initialStationId);
  }, [initialStationId]);

  useEffect(() => {
    getDepletionResults(undefined, windowDays)
      .then((res) => setDepItems(res.items || []))
      .catch(() => {});
  }, [windowDays]);

  useEffect(() => {
    if (!stationId) return;
    Promise.all([
      getGWStationReadings(stationId, false, 380).catch(() => null),
      getGWRainfall(stationId, 100).catch(() => null),
    ]).then(([rRes, rainRes]) => {
      const rainByDate = new Map<string, number>();
      (rainRes?.items || []).forEach((item) => rainByDate.set(item.date, item.rainfall_mm));

      const dailyMap = new Map<string, { sum: number; cnt: number }>();
      (rRes?.readings || []).forEach((r) => {
        if (r.qc_status !== 'valid' || r.depth_m_bgl == null) return;
        const d = r.timestamp.slice(0, 10);
        const cur = dailyMap.get(d) || { sum: 0, cnt: 0 };
        cur.sum += r.depth_m_bgl;
        cur.cnt += 1;
        dailyMap.set(d, cur);
      });

      const merged = Array.from(dailyMap.entries())
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([d, agg]) => ({
          date: d.slice(5),
          depth_m_bgl: Number((agg.sum / agg.cnt).toFixed(3)),
          rainfall_mm: rainByDate.get(d) ?? 0,
        }));
      setSeriesData(merged);
    });
  }, [stationId]);

  const activeDep = depItems.find((d) => d.station_id === stationId);

  return (
    <div style={styles.container}>
      <section className="jn-card" style={styles.card}>
        <div style={styles.headerRow}>
          <div>
            <div style={styles.kicker}>PHASE 3 · HYDROGEOLOGICAL DEPLETION ENGINE</div>
            <h2 style={styles.title}>Genuine Depletion Analytics &amp; Rainfall Context</h2>
            <p style={styles.desc}>
              Evaluates only QC-approved observations (spikes isolated). Increasing depth in m BGL indicates a falling water table.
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
            <select value={windowDays} onChange={(e) => setWindowDays(Number(e.target.value))} style={styles.select}>
              <option value={7}>7-Day Window</option>
              <option value={30}>30-Day Window</option>
              <option value={90}>90-Day Window</option>
            </select>
          </div>
        </div>

        {activeDep && (
          <div style={styles.summaryGrid}>
            <div style={styles.metricBox}>
              <div style={styles.mLabel}>DEPLETION STATUS</div>
              <div style={styles.mVal}>{String(activeDep.depletion_status).toUpperCase()}</div>
              <div style={styles.mSub}>Trend: {activeDep.trend} · Confidence: {Math.round((activeDep.confidence || 0) * 100)}%</div>
            </div>
            <div style={styles.metricBox}>
              <div style={styles.mLabel}>PROTOTYPE RISK SCORE</div>
              <div className="jn-tabular" style={styles.mVal}>{activeDep.risk_score ?? 'N/A'} / 100</div>
              <div style={styles.mSub}>Weights: 35% Depth / 25% Season / 20% Nearby / 20% Rain</div>
            </div>
            <div style={styles.metricBox}>
              <div style={styles.mLabel}>7D / 30D / 90D DELTA</div>
              <div className="jn-tabular" style={styles.mVal}>
                {activeDep.window_changes_m?.['7d'] ?? '—'}m / {activeDep.window_changes_m?.['30d'] ?? '—'}m / {activeDep.window_changes_m?.['90d'] ?? '—'}m
              </div>
              <div style={styles.mSub}>30d Rainfall: {activeDep.rainfall_30d_mm ?? 'N/A'} mm</div>
            </div>
          </div>
        )}

        <div style={styles.chartBox}>
          <div style={styles.chartTitle}>
            QC-Approved Groundwater Depth (m BGL) vs. Daily Rainfall (mm)
          </div>
          <ResponsiveContainer width="100%" height={300}>
            <ComposedChart data={seriesData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={16} />
              <YAxis yAxisId="left" reversed tick={{ fontSize: 11 }} unit="m" domain={['auto', 'auto']} />
              <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11 }} unit="mm" />
              <Tooltip />
              <Legend />
              <Bar yAxisId="right" dataKey="rainfall_mm" name="Observed Rainfall (mm)" fill="#60a5fa" opacity={0.55} />
              <Line yAxisId="left" type="monotone" dataKey="depth_m_bgl" name="Valid Depth (m BGL)" stroke="#0066ff" strokeWidth={2.4} dot={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>

        {activeDep?.evidence && (
          <div style={styles.evidenceBox}>
            <div style={styles.evidenceTitle}>Contributing Evidence ({activeDep.rule_version})</div>
            <ul style={styles.evidenceList}>
              {activeDep.evidence.map((ev: string, i: number) => (
                <li key={i}>{ev}</li>
              ))}
            </ul>
            <div style={styles.limitationText}>{activeDep.limitations}</div>
          </div>
        )}
      </section>

      {/* Maharashtra 2024 Official Assessment Reference (All 14 Nagpur Units) */}
      <section className="jn-card" style={styles.card}>
        <div style={styles.headerRow}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.25rem' }}>
              <span style={{ padding: '0.22rem 0.65rem', borderRadius: '9999px', backgroundColor: '#070d2d', color: '#93c5fd', fontSize: '0.68rem', fontWeight: 800 }}>
                Official 2024 Assessment
              </span>
              <span style={styles.kicker}>GSDA / CGWB NAGPUR DISTRICT ({assessmentBlocks.length || 14} ASSESSED UNITS)</span>
            </div>
            <h3 style={styles.subTitle}>Nagpur District Block Assessment Units (Never Blended into Live Station Alerts)</h3>
          </div>
        </div>
        <div style={styles.tableWrap}>
          <table style={styles.table}>
            <thead>
              <tr>
                <th style={styles.th}>#</th>
                <th style={styles.th}>Assessment Unit</th>
                <th style={styles.th}>Provenance</th>
                <th style={styles.th}>Category (2024)</th>
                <th style={styles.th}>Stage of Extraction</th>
                <th style={styles.th}>Annual Extractable (MCM)</th>
                <th style={styles.th}>Annual Extraction (MCM)</th>
              </tr>
            </thead>
            <tbody>
              {assessmentBlocks.map((b, idx) => (
                <tr key={b.assessment_unit}>
                  <td style={styles.tdMono}>{b.unit_no || idx + 1}</td>
                  <td style={styles.td}><strong>{b.assessment_unit}</strong></td>
                  <td style={styles.td}>
                    <span style={{ padding: '0.14rem 0.48rem', borderRadius: '9999px', backgroundColor: '#f3f4f6', color: '#374151', fontSize: '0.66rem', fontWeight: 700 }}>
                      {b.badge || 'Official 2024 Assessment'}
                    </span>
                  </td>
                  <td style={styles.td}>
                    <span
                      style={
                        b.category === 'Critical'
                          ? styles.pillCrit
                          : b.category === 'Semi-Critical'
                          ? styles.pillWarn
                          : styles.pillOk
                      }
                    >
                      {b.category}
                    </span>
                  </td>
                  <td style={styles.tdMono}>{b.stage_of_extraction_pct}%</td>
                  <td style={styles.tdMono}>{b.annual_extractable_mcm}</td>
                  <td style={styles.tdMono}>{b.annual_extraction_mcm}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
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
  subTitle: { fontSize: '0.96rem', fontWeight: 800, color: '#0b1636', margin: 0 },
  desc: { fontSize: '0.82rem', color: '#4e5d78', maxWidth: '720px' },
  controls: { display: 'flex', gap: '0.5rem', flexWrap: 'wrap' },
  select: { padding: '0.45rem 0.85rem', borderRadius: '8px', border: '1px solid #c7d9f3', fontSize: '0.8rem', backgroundColor: '#ffffff', color: '#0b1636' },
  summaryGrid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '0.8rem', marginBottom: '1rem' },
  metricBox: { backgroundColor: '#f7faff', border: '1px solid #e2ebf8', borderRadius: '12px', padding: '0.85rem' },
  mLabel: { fontSize: '0.68rem', fontWeight: 700, color: '#64748b', marginBottom: '0.2rem' },
  mVal: { fontSize: '1.2rem', fontWeight: 800, color: '#0b1636', marginBottom: '0.2rem' },
  mSub: { fontSize: '0.72rem', color: '#4e5d78' },
  chartBox: { backgroundColor: '#ffffff', border: '1px solid #e2ebf8', borderRadius: '12px', padding: '0.9rem', marginBottom: '1rem' },
  chartTitle: { fontSize: '0.8rem', fontWeight: 700, color: '#0b1636', marginBottom: '0.5rem' },
  evidenceBox: { backgroundColor: '#f7faff', border: '1px solid #bfdbfe', borderRadius: '12px', padding: '0.9rem' },
  evidenceTitle: { fontSize: '0.76rem', fontWeight: 800, color: '#0066ff', marginBottom: '0.35rem' },
  evidenceList: { margin: '0 0 0.45rem 1.2rem', fontSize: '0.8rem', color: '#0b1636', lineHeight: 1.5 },
  limitationText: { fontSize: '0.72rem', color: '#4e5d78' },
  tableWrap: { overflowX: 'auto' },
  table: { width: '100%', borderCollapse: 'collapse', fontSize: '0.8rem' },
  th: { textAlign: 'left', padding: '0.55rem 0.7rem', backgroundColor: '#f7faff', borderBottom: '1px solid #e2ebf8', color: '#4e5d78', fontWeight: 700 },
  td: { padding: '0.55rem 0.7rem', borderBottom: '1px solid #f1f5f9', color: '#0b1636' },
  tdMono: { padding: '0.55rem 0.7rem', borderBottom: '1px solid #f1f5f9', fontFamily: 'var(--font-mono)', fontSize: '0.76rem' },
  pillOk: { padding: '0.18rem 0.55rem', borderRadius: '9999px', backgroundColor: '#eff6ff', color: '#0066ff', fontWeight: 700, fontSize: '0.72rem' },
  pillWarn: { padding: '0.18rem 0.55rem', borderRadius: '9999px', backgroundColor: '#fef3c7', color: '#92400e', fontWeight: 700, fontSize: '0.72rem' },
  pillCrit: { padding: '0.18rem 0.55rem', borderRadius: '9999px', backgroundColor: '#fee2e2', color: '#991b1b', fontWeight: 700, fontSize: '0.72rem' },
};
