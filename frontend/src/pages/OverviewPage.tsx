import React, { useEffect, useState, useCallback } from 'react';
import {
  GWDashboardSummary,
  GWStationSummary,
  GWAlertItem,
  getGWDashboardSummary,
  listGWStations,
  listGWAlerts,
} from '../api';

interface OverviewPageProps {
  backendStatus: 'connected' | 'offline' | 'checking';
  onRefreshAll: () => void;
  onNavigateTab: (tab: string) => void;
  onSelectStationForScreen?: (stationId: string, tab: string) => void;
}

const WATCHLIST_LS_KEY = 'jalnetra_gw_watchlist_ids';

function loadWatchlistIds(): string[] {
  try {
    const raw = localStorage.getItem(WATCHLIST_LS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

const FAQ_ITEMS = [
  {
    q: 'How does JalNetra separate fake sensor spikes from real groundwater depletion?',
    a: 'Every DWLR reading is evaluated by our Hampel/MAD spike, stuck-sensor, drift, and range QC engine first. Flagged anomalies preserve raw_value immutably with processed_value=null and are excluded before the 35/25/20/20 Depletion Engine runs.',
  },
  {
    q: 'How is Live IoT Testbed telemetry kept distinct from official CGWB/IMD data?',
    a: 'Physical ESP32 readings ingested via POST /api/v1/iot/readings carry source: "iot_testbed" and data_origin: "iot_testbed", while synthetic demo runs carry is_synthetic: true and simulation_id—never overwriting official datasets.',
  },
  {
    q: 'Why is the 2024 Nagpur District Resource Assessment shown separately?',
    a: 'The 14 Nagpur District GSDA/CGWB 2024 block assessment units (including Nagpur City Urban) represent official regional balance baselines and are never blended into live station alert status.',
  },
  {
    q: 'How do Marathi and Hindi advisories work during depletion alerts?',
    a: 'Recommendations include Bhashini ULCA translation payloads (English, Marathi, Hindi) with automatic offline template fallback so field officers and Gram Panchayats receive immediate advisories.',
  },
];

export const OverviewPage: React.FC<OverviewPageProps> = ({
  backendStatus,
  onRefreshAll,
  onNavigateTab,
  onSelectStationForScreen,
}) => {
  const [summary, setSummary] = useState<GWDashboardSummary | null>(null);
  const [stations, setStations] = useState<GWStationSummary[]>([]);
  const [alerts, setAlerts] = useState<GWAlertItem[]>([]);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [watchlistIds, setWatchlistIds] = useState<string[]>(() => loadWatchlistIds());
  const [openFaqIdx, setOpenFaqIdx] = useState<number>(0);

  const loadData = useCallback(async () => {
    if (backendStatus === 'offline') return;
    setIsRefreshing(true);
    try {
      const [sumRes, stRes, alRes] = await Promise.all([
        getGWDashboardSummary(false).catch(() => null),
        listGWStations().catch(() => null),
        listGWAlerts({ include_synthetic: false }).catch(() => null),
      ]);
      if (sumRes) setSummary(sumRes);
      if (stRes) setStations(stRes.items);
      if (alRes) setAlerts(alRes.items);
    } finally {
      setIsRefreshing(false);
    }
  }, [backendStatus]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const toggleWatchlist = (stationId: string) => {
    setWatchlistIds((prev) => {
      const next = prev.includes(stationId) ? prev.filter((id) => id !== stationId) : [...prev, stationId];
      try {
        localStorage.setItem(WATCHLIST_LS_KEY, JSON.stringify(next));
      } catch {
        // ignore
      }
      return next;
    });
  };

  const kpis = summary?.kpis || {
    monitoring_stations: stations.length,
    reporting_stations: 0,
    data_coverage_percent: 0,
    data_coverage_ratio: '0/0',
    valid_readings_30d: 0,
    suspect_readings_30d: 0,
    active_depletion_alerts: 0,
    active_sensor_alerts: 0,
    critical_locations: 0,
    average_depth_m_bgl: null,
    average_depth_station_count: 0,
  };

  const riskDist = summary?.risk_distribution || {
    normal: 0,
    watch: 0,
    warning: 0,
    critical: 0,
    insufficient_data: 0,
  };

  const totalRiskCount = Math.max(
    1,
    (riskDist.normal || 0) + (riskDist.watch || 0) + (riskDist.warning || 0) + (riskDist.critical || 0),
  );
  const normalPct = Math.max(8, Math.round(((riskDist.normal || 0) / totalRiskCount) * 100));
  const warnPct = Math.min(100 - normalPct, Math.round((((riskDist.watch || 0) + (riskDist.warning || 0)) / totalRiskCount) * 100));
  const critPct = Math.max(0, 100 - normalPct - warnPct);

  const lastUpdatedText = summary?.last_updated
    ? new Date(summary.last_updated).toLocaleString(undefined, {
        day: '2-digit',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
    : 'Awaiting sync';

  // Single authoritative set of 4 Cobalt Summary Cards (no duplicate KPI rows)
  const cobaltHighlights = [
    {
      big: `${kpis.monitoring_stations}`,
      label: 'Monitoring Stations',
      sub: `${kpis.data_coverage_ratio} reporting (${kpis.data_coverage_percent}%)`,
      tab: 'map',
    },
    {
      big: kpis.average_depth_m_bgl != null ? `${kpis.average_depth_m_bgl.toFixed(2)} m` : 'N/A',
      label: 'Mean Depth (m BGL)',
      sub: `${kpis.average_depth_station_count} valid stations · Higher = deeper`,
      tab: 'depletion',
    },
    {
      big: `${kpis.valid_readings_30d}`,
      label: 'QC-Valid Readings (30d)',
      sub: `${kpis.suspect_readings_30d} suspect/fault points isolated`,
      tab: 'qc',
    },
    {
      big: `${kpis.active_depletion_alerts} / ${kpis.active_sensor_alerts}`,
      label: 'Depletion / Fault Alerts',
      sub: `${kpis.critical_locations} critical · Sensor faults isolated`,
      tab: 'alerts',
    },
  ];

  const watchlistedStations = stations.filter((s) => watchlistIds.includes(s.id));
  const openAlerts = alerts.filter((a) => !['resolved', 'false_alarm'].includes(a.status));

  return (
    <div style={styles.container}>
      {/* Live District Telemetry Summary */}
      <section className="jn-card" style={styles.showcaseBandCard}>
        <div style={styles.showcaseBandTop}>
          <div>
            <div style={styles.centerKicker}>LIVE DISTRICT TELEMETRY · HACKKUMBH SDG-04</div>
            <h2 style={styles.showcaseBandTitle}>Nagpur District Groundwater &amp; Sensor Status</h2>
            <p style={styles.showcaseBandSub}>
              Scope: {summary?.scope || 'Nagpur District, Maharashtra'} · Latest Obs: {lastUpdatedText} · Origin: Observed Reference (Synthetic isolated)
            </p>
          </div>
          <button
            type="button"
            className="jn-btn"
            style={styles.refreshBtn}
            onClick={() => {
              onRefreshAll();
              loadData();
            }}
            disabled={isRefreshing}
          >
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <polyline points="23 4 23 10 17 10" />
              <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
            </svg>
            <span>{isRefreshing ? 'Refreshing...' : 'Refresh Data'}</span>
          </button>
        </div>

        <div style={styles.cobaltStatGrid}>
          {cobaltHighlights.map((item) => (
            <button
              key={item.label}
              type="button"
              className="jn-btn"
              onClick={() => onNavigateTab(item.tab)}
              style={styles.cobaltStatTile}
            >
              <div style={styles.cobaltStatLabel}>{item.label}</div>
              <div className="jn-tabular" style={styles.cobaltStatBig}>{item.big}</div>
              <div style={styles.cobaltStatSub}>{item.sub}</div>
            </button>
          ))}
        </div>

        <div style={styles.trustEcosystemBar}>
          <span style={styles.trustTitle}>DATA PROVENANCE:</span>
          <div style={styles.trustBadges}>
            {[
              'CGWB DWLR Network',
              'GSDA 2024 Assessment (14 Units)',
              'IMD Gridded Rain',
              'Sentinel-2 STAC',
              'Open-Meteo ET0',
              'Bhashini EN/MR/HI',
            ].map((src) => (
              <span key={src} style={styles.ecosystemChip}>{src}</span>
            ))}
          </div>
        </div>
      </section>

      {/* Basin Risk Distribution + Station Watchlist */}
      <div style={styles.middleRow}>
        <div className="jn-card" style={styles.breadthCard}>
          <div style={styles.breadthHeader}>
            <div style={styles.breadthTitleRow}>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#0066ff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
              </svg>
              <h3 style={styles.cardTitle}>Nagpur Station Risk Distribution</h3>
            </div>
            <span style={styles.ratioPill}>Coverage: {kpis.data_coverage_ratio}</span>
          </div>

          <div style={styles.progressTrack} aria-label="Station risk distribution bar">
            <div style={{ ...styles.progressCobalt, width: `${normalPct}%` }} title={`Normal: ${riskDist.normal || 0}`} />
            <div style={{ ...styles.progressNavy, width: `${warnPct}%` }} title={`Watch/Warning: ${(riskDist.watch || 0) + (riskDist.warning || 0)}`} />
            {critPct > 0 && <div style={{ ...styles.progressCrit, width: `${critPct}%` }} title={`Critical: ${riskDist.critical || 0}`} />}
          </div>

          <div style={styles.breadthSubGrid}>
            <div style={styles.subMetricBox}>
              <div style={styles.subMetricLabel}>Normal</div>
              <div className="jn-tabular" style={{ ...styles.subMetricVal, color: '#0066ff' }}>
                {riskDist.normal || 0}
              </div>
            </div>
            <div style={styles.subMetricBox}>
              <div style={styles.subMetricLabel}>Watch / Warning</div>
              <div className="jn-tabular" style={{ ...styles.subMetricVal, color: '#d97706' }}>
                {(riskDist.watch || 0) + (riskDist.warning || 0)}
              </div>
            </div>
            <div style={styles.subMetricBox}>
              <div style={styles.subMetricLabel}>Critical</div>
              <div className="jn-tabular" style={{ ...styles.subMetricVal, color: '#dc2626' }}>
                {riskDist.critical || 0}
              </div>
            </div>
            <div style={styles.subMetricBox}>
              <div style={styles.subMetricLabel}>Isolated Suspect (30d)</div>
              <div className="jn-tabular" style={{ ...styles.subMetricVal, color: '#070d2d' }}>
                {kpis.suspect_readings_30d}
              </div>
            </div>
          </div>
        </div>

        <div className="jn-card" style={styles.watchlistCard}>
          <div style={styles.breadthHeader}>
            <h3 style={styles.cardTitle}>Station Watchlist</h3>
            {watchlistedStations.length > 0 && (
              <span style={styles.ratioPill}>{watchlistedStations.length} pinned</span>
            )}
          </div>

          {watchlistedStations.length === 0 ? (
            <div style={styles.watchlistEmpty}>
              Pin any monitoring station below to track its live depth, QC state, and forecast here.
            </div>
          ) : (
            <div style={styles.watchlistList}>
              {watchlistedStations.map((st) => (
                <div key={st.id} style={styles.watchlistRow}>
                  <div>
                    <div style={styles.rowTitle}>{st.name}</div>
                    <div style={styles.rowSub}>
                      {st.taluka} · {st.latest_reading?.depth_m_bgl != null ? `${st.latest_reading.depth_m_bgl.toFixed(2)} m BGL` : 'No data'}
                    </div>
                  </div>
                  <div style={styles.rowActions}>
                    <button
                      type="button"
                      className="jn-btn"
                      style={styles.miniActionBtnBlue}
                      onClick={() => onSelectStationForScreen?.(st.id, 'forecast')}
                    >
                      Forecast
                    </button>
                    <button
                      type="button"
                      style={styles.pinBtnActive}
                      onClick={() => toggleWatchlist(st.id)}
                      title="Unpin station"
                    >
                      Pinned
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Bottom 2-Column Split: Monitored Stations vs Active Alerts */}
      <div style={styles.bottomRow}>
        <div className="jn-card" style={styles.listCard}>
          <div style={styles.listHeader}>
            <h3 style={{ ...styles.listTitle, color: '#0b1636' }}>
              Verified Nagpur Monitoring Stations
            </h3>
            <button type="button" style={styles.linkBtn} onClick={() => onNavigateTab('map')}>
              Open GIS Map →
            </button>
          </div>

          <div style={styles.listItems}>
            {stations.map((st) => {
              const isStarred = watchlistIds.includes(st.id);
              const isWarn = st.depletion_status === 'warning' || st.depletion_status === 'critical';
              return (
                <div key={st.id} style={styles.listItemRow}>
                  <div style={{ minWidth: 0 }}>
                    <div style={styles.itemPrimary}>
                      <span style={styles.rowTitle}>{st.name}</span>
                      <span style={styles.rowMuted}>{st.taluka}</span>
                    </div>
                    <div style={styles.rowSub}>
                      {st.aquifer_name || 'Basalt'} · QC: {st.latest_reading?.qc_status || 'N/A'} · Trend: {st.trend}
                    </div>
                  </div>

                  <div style={styles.itemRight}>
                    <span className="jn-tabular" style={styles.areaText}>
                      {st.latest_reading?.depth_m_bgl != null
                        ? `${st.latest_reading.depth_m_bgl.toFixed(2)} m`
                        : '--'}
                    </span>
                    <span style={isWarn ? styles.pillNegative : styles.pillPositive}>
                      {st.depletion_status}
                    </span>
                    <button
                      type="button"
                      style={isStarred ? styles.pinBtnActive : styles.pinBtn}
                      onClick={() => toggleWatchlist(st.id)}
                      title="Pin to Watchlist"
                    >
                      {isStarred ? 'Pinned' : 'Pin'}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="jn-card" style={styles.listCard}>
          <div style={styles.listHeader}>
            <h3 style={{ ...styles.listTitle, color: '#0b1636' }}>
              Active Sensor Fault &amp; Depletion Alerts
            </h3>
            <button type="button" style={styles.linkBtn} onClick={() => onNavigateTab('alerts')}>
              Alert Center →
            </button>
          </div>

          {openAlerts.length === 0 ? (
            <div style={styles.allGoodBox}>
              No unresolved sensor-fault or depletion alerts across Nagpur stations.
            </div>
          ) : (
            <div style={styles.listItems}>
              {openAlerts.slice(0, 6).map((al) => (
                <div key={al.id} style={styles.listItemRow}>
                  <div style={{ minWidth: 0 }}>
                    <div style={styles.itemPrimary}>
                      <span style={styles.rowTitle}>{al.station_name}</span>
                      <span style={al.alert_type === 'sensor_fault' ? styles.amberMini : styles.redMini}>
                        {al.alert_type === 'sensor_fault' ? 'Sensor QC' : 'Depletion'}
                      </span>
                    </div>
                    <div style={styles.rowSub}>{al.trigger_reason}</div>
                  </div>
                  <div style={styles.itemRight}>
                    <span style={styles.pillNegative}>{al.severity}</span>
                    <button
                      type="button"
                      className="jn-btn"
                      style={styles.miniActionBtnBlue}
                      onClick={() => onNavigateTab('alerts')}
                    >
                      Review
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* System Reference FAQ + Quick Navigation */}
      <section style={styles.faqSplitGrid}>
        <div>
          <div style={styles.faqSectionKicker}>METHODOLOGY &amp; DATA POLICY</div>
          <h2 style={styles.faqHeading}>How JalNetra Decision OS Operates</h2>
          <div style={styles.faqList}>
            {FAQ_ITEMS.map((item, idx) => {
              const isOpen = openFaqIdx === idx;
              return (
                <div
                  key={item.q}
                  style={{
                    ...styles.faqCard,
                    border: isOpen ? '1.5px solid #0066ff' : '1px solid #dce6f5',
                  }}
                >
                  <button
                    type="button"
                    onClick={() => setOpenFaqIdx(isOpen ? -1 : idx)}
                    style={styles.faqQuestionBtn}
                  >
                    <span style={{ color: isOpen ? '#0066ff' : '#0b1636', fontWeight: 700, textAlign: 'left' }}>
                      {item.q}
                    </span>
                    <span style={isOpen ? styles.chevronCircleActive : styles.chevronCircle}>
                      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                        {isOpen ? <polyline points="18 15 12 9 6 15" /> : <polyline points="6 9 12 15 18 9" />}
                      </svg>
                    </span>
                  </button>
                  {isOpen && <div style={styles.faqAnswer}>{item.a}</div>}
                </div>
              );
            })}
          </div>
        </div>

        <div className="jn-card" style={styles.supportCard}>
          <div style={styles.supportKicker}>DEMO &amp; FIELD WORKFLOW</div>
          <h3 style={styles.supportTitle}>Verification &amp; Fault Sandbox</h3>
          <p style={styles.supportDesc}>
            Run reproducible fault-injection vs. genuine depletion scenarios with full raw_value traceability and Marathi/Hindi advisories.
          </p>
          <div style={styles.supportFeatureList}>
            {[
              'Instant scenario presets & one-click database reset',
              'Point-level QC inspection (method, MAD threshold, reason)',
              'Strict separation of 2024 assessment units & live alerts',
            ].map((txt, i) => (
              <div key={txt} style={styles.supportFeatureRow}>
                <span style={styles.supportIndex}>{i + 1}</span>
                <span>{txt}</span>
              </div>
            ))}
          </div>
          <div style={styles.supportBtnRow}>
            <button
              type="button"
              className="jn-btn"
              style={styles.heroPrimaryBtn}
              onClick={() => onNavigateTab('data')}
            >
              Open Live Sim Lab
            </button>
            <button
              type="button"
              className="jn-btn"
              style={styles.heroSecondaryBtn}
              onClick={() => onNavigateTab('alerts')}
            >
              Inspect Alerts
            </button>
          </div>
        </div>
      </section>
    </div>
  );
};

const styles: Record<string, React.CSSProperties> = {
  container: { display: 'flex', flexDirection: 'column', gap: '1.15rem' },
  showcaseBandCard: { padding: '1.25rem 1.35rem', display: 'flex', flexDirection: 'column', gap: '1rem', borderRadius: '12px' },
  showcaseBandTop: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '0.85rem' },
  centerKicker: { fontSize: '0.66rem', fontWeight: 800, letterSpacing: '0.07em', color: '#0066ff', marginBottom: '0.18rem' },
  showcaseBandTitle: { fontSize: '1.25rem', fontWeight: 800, color: '#0b1636', margin: '0 0 0.18rem', letterSpacing: '-0.02em' },
  showcaseBandSub: { fontSize: '0.76rem', color: '#4e5d78', margin: 0 },
  refreshBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '0.4rem',
    padding: '0.45rem 0.9rem',
    borderRadius: '7px',
    border: '1px solid #cbd9ee',
    backgroundColor: '#ffffff',
    color: '#0b1636',
    fontSize: '0.76rem',
    fontWeight: 700,
    cursor: 'pointer',
  },
  cobaltStatGrid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '0.85rem' },
  cobaltStatTile: {
    backgroundColor: '#0066ff',
    color: '#ffffff',
    borderRadius: '10px',
    border: 'none',
    padding: '1rem 1.05rem',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'flex-start',
    textAlign: 'left',
    gap: '0.22rem',
    cursor: 'pointer',
  },
  cobaltStatLabel: { fontSize: '0.68rem', fontWeight: 700, letterSpacing: '0.04em', textTransform: 'uppercase', color: '#bfdbfe' },
  cobaltStatBig: { fontSize: '1.75rem', fontWeight: 800, lineHeight: 1.12, letterSpacing: '-0.02em' },
  cobaltStatSub: { fontSize: '0.72rem', color: '#dbeafe', fontWeight: 500 },
  trustEcosystemBar: {
    borderTop: '1px solid #e2ebf8',
    paddingTop: '0.75rem',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: '0.55rem',
  },
  trustTitle: { fontSize: '0.66rem', fontWeight: 800, letterSpacing: '0.07em', color: '#64748b' },
  trustBadges: { display: 'flex', flexWrap: 'wrap', gap: '0.45rem' },
  ecosystemChip: {
    padding: '0.22rem 0.6rem',
    borderRadius: '6px',
    backgroundColor: '#f7faff',
    border: '1px solid #dce6f5',
    fontSize: '0.71rem',
    fontWeight: 600,
    color: '#334155',
  },
  pillPositive: { backgroundColor: '#eff6ff', color: '#0066ff', fontSize: '0.71rem', fontWeight: 700, padding: '0.18rem 0.55rem', borderRadius: '6px', whiteSpace: 'nowrap', textTransform: 'capitalize' },
  pillNegative: { backgroundColor: '#fee2e2', color: '#b91c1c', fontSize: '0.71rem', fontWeight: 700, padding: '0.18rem 0.55rem', borderRadius: '6px', whiteSpace: 'nowrap', textTransform: 'capitalize' },
  middleRow: { display: 'grid', gridTemplateColumns: 'minmax(0, 1.8fr) minmax(280px, 1fr)', gap: '0.95rem' },
  breadthCard: { padding: '1.1rem 1.2rem', display: 'flex', flexDirection: 'column', gap: '0.8rem', borderRadius: '12px' },
  breadthHeader: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' },
  breadthTitleRow: { display: 'flex', alignItems: 'center', gap: '0.45rem' },
  cardTitle: { fontSize: '0.92rem', fontWeight: 800, color: '#0b1636', margin: 0 },
  ratioPill: { fontSize: '0.71rem', fontWeight: 700, padding: '0.2rem 0.6rem', borderRadius: '6px', backgroundColor: '#eff6ff', color: '#0066ff' },
  progressTrack: { height: '10px', borderRadius: '9999px', backgroundColor: '#e2ebf8', overflow: 'hidden', display: 'flex' },
  progressCobalt: { backgroundColor: '#0066ff', height: '100%' },
  progressNavy: { backgroundColor: '#070d2d', height: '100%' },
  progressCrit: { backgroundColor: '#dc2626', height: '100%' },
  breadthSubGrid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(120px, 1fr))', gap: '0.65rem' },
  subMetricBox: { border: '1px solid #e2ebf8', backgroundColor: '#f7faff', borderRadius: '8px', padding: '0.65rem 0.8rem' },
  subMetricLabel: { fontSize: '0.71rem', color: '#64748b', fontWeight: 600, marginBottom: '0.2rem' },
  subMetricVal: { fontSize: '1.15rem', fontWeight: 800 },
  watchlistCard: { padding: '1.1rem 1.2rem', display: 'flex', flexDirection: 'column', gap: '0.75rem', borderRadius: '12px' },
  watchlistEmpty: { flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', textAlign: 'center', padding: '1.1rem', borderRadius: '8px', border: '1px dashed #cbd9ee', backgroundColor: '#f7faff', color: '#4e5d78', fontSize: '0.76rem', lineHeight: 1.5 },
  watchlistList: { display: 'flex', flexDirection: 'column', gap: '0.5rem' },
  watchlistRow: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', padding: '0.55rem 0.7rem', borderRadius: '8px', border: '1px solid #e2ebf8', backgroundColor: '#f7faff' },
  bottomRow: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '0.95rem' },
  listCard: { padding: '1.1rem 1.2rem', borderRadius: '12px' },
  listHeader: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.8rem' },
  listTitle: { fontSize: '0.94rem', fontWeight: 800, margin: 0 },
  linkBtn: { background: 'none', border: 'none', fontSize: '0.75rem', fontWeight: 700, color: '#0066ff', cursor: 'pointer' },
  listItems: { display: 'flex', flexDirection: 'column', gap: '0.55rem' },
  listItemRow: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.75rem', padding: '0.58rem 0.75rem', borderRadius: '8px', border: '1px solid #e2ebf8', backgroundColor: '#fbfdff' },
  itemPrimary: { display: 'flex', alignItems: 'baseline', gap: '0.45rem', flexWrap: 'wrap' },
  rowTitle: { fontSize: '0.82rem', fontWeight: 700, color: '#0b1636' },
  rowMuted: { fontSize: '0.71rem', color: '#64748b', fontWeight: 600 },
  amberMini: { fontSize: '0.67rem', fontWeight: 800, color: '#b45309', backgroundColor: '#fef3c7', padding: '0.1rem 0.45rem', borderRadius: '5px' },
  redMini: { fontSize: '0.67rem', fontWeight: 800, color: '#b91c1c', backgroundColor: '#fee2e2', padding: '0.1rem 0.45rem', borderRadius: '5px' },
  rowSub: { fontSize: '0.72rem', color: '#4e5d78' },
  itemRight: { display: 'flex', alignItems: 'center', gap: '0.45rem', flexShrink: 0 },
  areaText: { fontSize: '0.8rem', fontWeight: 700, color: '#0b1636' },
  rowActions: { display: 'flex', alignItems: 'center', gap: '0.35rem' },
  miniActionBtnBlue: { padding: '0.28rem 0.68rem', borderRadius: '6px', border: 'none', backgroundColor: '#0066ff', color: '#ffffff', fontSize: '0.71rem', fontWeight: 700, cursor: 'pointer' },
  pinBtn: { padding: '0.22rem 0.5rem', borderRadius: '6px', border: '1px solid #cbd9ee', backgroundColor: '#ffffff', color: '#4e5d78', fontSize: '0.69rem', fontWeight: 600, cursor: 'pointer' },
  pinBtnActive: { padding: '0.22rem 0.5rem', borderRadius: '6px', border: '1px solid #bfdbfe', backgroundColor: '#eff6ff', color: '#0066ff', fontSize: '0.69rem', fontWeight: 700, cursor: 'pointer' },
  allGoodBox: { padding: '1.15rem', borderRadius: '8px', backgroundColor: '#eff6ff', border: '1px solid #bfdbfe', color: '#0052cc', fontSize: '0.8rem', fontWeight: 600 },
  faqSplitGrid: { display: 'grid', gridTemplateColumns: 'minmax(0, 1.3fr) minmax(300px, 0.9fr)', gap: '1.1rem', alignItems: 'start' },
  faqSectionKicker: { fontSize: '0.68rem', fontWeight: 800, letterSpacing: '0.07em', color: '#0066ff', marginBottom: '0.2rem' },
  faqHeading: { fontSize: '1.22rem', fontWeight: 800, color: '#0b1636', margin: '0 0 0.8rem' },
  faqList: { display: 'flex', flexDirection: 'column', gap: '0.55rem' },
  faqCard: { backgroundColor: '#ffffff', borderRadius: '10px', overflow: 'hidden' },
  faqQuestionBtn: {
    width: '100%',
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: '0.75rem',
    padding: '0.85rem 1rem',
    background: 'none',
    border: 'none',
    cursor: 'pointer',
    fontSize: '0.83rem',
  },
  chevronCircle: {
    width: '24px',
    height: '24px',
    borderRadius: '50%',
    backgroundColor: '#eff6ff',
    color: '#0066ff',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
  },
  chevronCircleActive: {
    width: '24px',
    height: '24px',
    borderRadius: '50%',
    backgroundColor: '#0066ff',
    color: '#ffffff',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
  },
  faqAnswer: { padding: '0 1rem 0.9rem', fontSize: '0.78rem', color: '#4e5d78', lineHeight: 1.55 },
  supportCard: { padding: '1.3rem 1.35rem', display: 'flex', flexDirection: 'column', gap: '0.75rem', borderRadius: '12px' },
  supportKicker: { fontSize: '0.66rem', fontWeight: 800, letterSpacing: '0.07em', color: '#0066ff' },
  supportTitle: { fontSize: '1.05rem', fontWeight: 800, color: '#0b1636', margin: 0 },
  supportDesc: { fontSize: '0.78rem', color: '#4e5d78', margin: 0, lineHeight: 1.5 },
  supportFeatureList: { display: 'flex', flexDirection: 'column', gap: '0.45rem', margin: '0.15rem 0' },
  supportFeatureRow: { display: 'flex', alignItems: 'center', gap: '0.55rem', fontSize: '0.78rem', fontWeight: 600, color: '#0b1636' },
  supportIndex: {
    fontFamily: 'var(--font-mono)',
    width: '20px',
    height: '20px',
    borderRadius: '5px',
    backgroundColor: '#eff6ff',
    color: '#0066ff',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: '0.7rem',
    fontWeight: 800,
    flexShrink: 0,
  },
  supportBtnRow: { display: 'flex', gap: '0.55rem', flexWrap: 'wrap', marginTop: '0.2rem' },
  heroPrimaryBtn: {
    padding: '0.5rem 1.05rem',
    borderRadius: '7px',
    border: 'none',
    backgroundColor: '#0066ff',
    color: '#ffffff',
    fontSize: '0.78rem',
    fontWeight: 700,
    cursor: 'pointer',
  },
  heroSecondaryBtn: {
    padding: '0.5rem 1.05rem',
    borderRadius: '7px',
    border: '1px solid #cbd9ee',
    backgroundColor: '#ffffff',
    color: '#0b1636',
    fontSize: '0.78rem',
    fontWeight: 700,
    cursor: 'pointer',
  },
};
