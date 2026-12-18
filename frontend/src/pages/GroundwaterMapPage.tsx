import React, { useEffect, useState } from 'react';
import {
  MapContainer,
  TileLayer,
  GeoJSON,
  CircleMarker,
  Popup,
} from 'react-leaflet';
import {
  GWStationSummary,
  getNagpurAquifersGeoJson,
  getNagpurBoundariesGeoJson,
  listGWStations,
} from '../api';
import { MapPage } from './MapPage';

interface GroundwaterMapPageProps {
  onSelectStationForScreen: (stationId: string, tab: string) => void;
  onNavigateToAnalysis: (waterBodyId?: string) => void;
}

const RISK_COLOR: Record<string, string> = {
  normal: '#0066ff',
  watch: '#d97706',
  warning: '#ea580c',
  critical: '#dc2626',
  insufficient_data: '#6b7280',
};

export const GroundwaterMapPage: React.FC<GroundwaterMapPageProps> = ({
  onSelectStationForScreen,
  onNavigateToAnalysis,
}) => {
  const [mapMode, setMapMode] = useState<'groundwater' | 'surface'>('groundwater');
  const [stations, setStations] = useState<GWStationSummary[]>([]);
  const [boundaries, setBoundaries] = useState<any>(null);
  const [aquifers, setAquifers] = useState<any>(null);
  const [showBoundaries, setShowBoundaries] = useState<boolean>(true);
  const [showAquifers, setShowAquifers] = useState<boolean>(true);
  const [talukaFilter, setTalukaFilter] = useState<string>('');
  const [riskFilter, setRiskFilter] = useState<string>('');
  const [selectedStation, setSelectedStation] = useState<GWStationSummary | null>(null);

  useEffect(() => {
    Promise.all([
      listGWStations({ taluka: talukaFilter || undefined, risk: riskFilter || undefined }).catch(() => null),
      getNagpurBoundariesGeoJson().catch(() => null),
      getNagpurAquifersGeoJson().catch(() => null),
    ]).then(([stRes, bRes, aRes]) => {
      if (stRes) {
        setStations(stRes.items);
        if (!selectedStation && stRes.items.length > 0) {
          setSelectedStation(stRes.items[0]);
        }
      }
      if (bRes) setBoundaries(bRes);
      if (aRes) setAquifers(aRes);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [talukaFilter, riskFilter]);

  if (mapMode === 'surface') {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
        <div style={styles.modeBar}>
          <button type="button" style={styles.modeBtn} onClick={() => setMapMode('groundwater')}>
            Nagpur Groundwater GIS
          </button>
          <button type="button" style={styles.modeBtnActive} onClick={() => setMapMode('surface')}>
            Surface-Water Satellite Map (Legacy)
          </button>
        </div>
        <div style={{ flex: 1, minHeight: 0 }}>
          <MapPage onNavigateToAnalysis={onNavigateToAnalysis} />
        </div>
      </div>
    );
  }

  const plottedStations = stations.filter((s) => s.has_coordinates && s.latitude != null && s.longitude != null);

  return (
    <div style={styles.wrapper}>
      {/* Top Toolbar */}
      <div style={styles.toolbar}>
        <div style={styles.modeGroup}>
          <button type="button" style={styles.modeBtnActive} onClick={() => setMapMode('groundwater')}>
            Nagpur Groundwater GIS
          </button>
          <button type="button" style={styles.modeBtn} onClick={() => setMapMode('surface')}>
            Surface-Water Satellite Map
          </button>
        </div>

        <div style={styles.filterGroup}>
          <select value={talukaFilter} onChange={(e) => setTalukaFilter(e.target.value)} style={styles.select}>
            <option value="">All Talukas (Nagpur)</option>
            {['Katol', 'Saoner', 'Kalmeshwar', 'Hingna', 'Nagpur Urban', 'Kamptee', 'Ramtek', 'Umred'].map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>

          <select value={riskFilter} onChange={(e) => setRiskFilter(e.target.value)} style={styles.select}>
            <option value="">All Risk Levels</option>
            <option value="normal">Normal</option>
            <option value="watch">Watch</option>
            <option value="warning">Warning</option>
            <option value="critical">Critical</option>
          </select>

          <label style={styles.toggleLabel}>
            <input type="checkbox" checked={showBoundaries} onChange={(e) => setShowBoundaries(e.target.checked)} />
            <span>Taluka Boundaries</span>
          </label>
          <label style={styles.toggleLabel}>
            <input type="checkbox" checked={showAquifers} onChange={(e) => setShowAquifers(e.target.checked)} />
            <span>Aquifer Zones</span>
          </label>
        </div>
      </div>

      {/* Main Split: Leaflet Map + Station Inspector Drawer */}
      <div style={styles.mapGrid}>
        <div style={styles.mapBox}>
          <MapContainer center={[21.18, 79.02]} zoom={9.5} style={{ height: '100%', width: '100%' }}>
            <TileLayer
              attribution='&copy; OpenStreetMap contributors'
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            {showAquifers && aquifers && (
              <GeoJSON
                key="aquifers"
                data={aquifers}
                style={(feature: any) => ({
                  color: feature?.properties?.color || '#0284c7',
                  weight: 1.5,
                  fillOpacity: 0.14,
                })}
                onEachFeature={(feature, layer) => {
                  const p = feature.properties || {};
                  layer.bindTooltip(`${p.aquifer_name} (${p.specific_yield || ''})`);
                }}
              />
            )}
            {showBoundaries && boundaries && (
              <GeoJSON
                key="boundaries"
                data={boundaries}
                style={{
                  color: '#070d2d',
                  weight: 1.5,
                  dashArray: '4 4',
                  fillOpacity: 0.03,
                }}
                onEachFeature={(feature, layer) => {
                  const p = feature.properties || {};
                  layer.bindTooltip(`${p.name} Taluka (2024: ${p.assessment_2024 || 'N/A'})`);
                }}
              />
            )}
            {plottedStations.map((st) => {
              const color = RISK_COLOR[st.depletion_status] || '#6b7280';
              return (
                <CircleMarker
                  key={st.id}
                  center={[st.latitude!, st.longitude!]}
                  radius={selectedStation?.id === st.id ? 11 : 8}
                  pathOptions={{
                    color: '#070d2d',
                    weight: selectedStation?.id === st.id ? 3 : 1.5,
                    fillColor: color,
                    fillOpacity: 0.9,
                  }}
                  eventHandlers={{
                    click: () => setSelectedStation(st),
                  }}
                >
                  <Popup>
                    <div style={{ fontSize: '0.8rem', minWidth: '180px' }}>
                      <strong>{st.name}</strong>
                      <div>Code: {st.station_code}</div>
                      <div>Taluka: {st.taluka}</div>
                      <div>Depth: {st.latest_reading?.depth_m_bgl?.toFixed(2) ?? 'N/A'} m BGL</div>
                      <div>QC: {st.latest_reading?.qc_status || 'N/A'} | Risk: {st.depletion_status}</div>
                    </div>
                  </Popup>
                </CircleMarker>
              );
            })}
          </MapContainer>
        </div>

        {/* Station Detail Panel */}
        <aside style={styles.inspector}>
          <div style={styles.inspectorTitle}>Station Spatial Inspector</div>
          <div style={styles.inspectorMeta}>
            Plotted: {plottedStations.length}/{stations.length} verified Nagpur stations (EPSG:4326)
          </div>

          {selectedStation ? (
            <div style={styles.detailCard}>
              <div style={styles.detailHeader}>
                <div>
                  <div style={styles.codeBadge}>{selectedStation.station_code}</div>
                  <h3 style={styles.stName}>{selectedStation.name}</h3>
                </div>
                <span
                  style={{
                    ...styles.riskPill,
                    backgroundColor: `${RISK_COLOR[selectedStation.depletion_status] || '#6b7280'}18`,
                    color: RISK_COLOR[selectedStation.depletion_status] || '#374151',
                  }}
                >
                  {selectedStation.depletion_status}
                </span>
              </div>

              <div style={styles.kvGrid}>
                <div><span style={styles.kLabel}>Taluka / District</span><div style={styles.kVal}>{selectedStation.taluka}, {selectedStation.district}</div></div>
                <div><span style={styles.kLabel}>Coordinates</span><div style={styles.kVal}>{selectedStation.latitude?.toFixed(4)}, {selectedStation.longitude?.toFixed(4)}</div></div>
                <div><span style={styles.kLabel}>Aquifer Unit</span><div style={styles.kVal}>{selectedStation.aquifer_name || 'Unknown'}</div></div>
                <div><span style={styles.kLabel}>Well Type</span><div style={styles.kVal}>{selectedStation.well_type || 'Piezometer'}</div></div>
                <div><span style={styles.kLabel}>Latest Depth</span><div style={styles.kVal}>{selectedStation.latest_reading?.depth_m_bgl != null ? `${selectedStation.latest_reading.depth_m_bgl.toFixed(2)} m BGL` : 'Unavailable'}</div></div>
                <div><span style={styles.kLabel}>Latest QC / Trend</span><div style={styles.kVal}>{selectedStation.latest_reading?.qc_status || 'N/A'} · {selectedStation.trend}</div></div>
              </div>

              {selectedStation.assessment_2024 && (
                <div style={styles.assessBox}>
                  <div style={styles.assessTitle}>Maharashtra 2024 Assessment Context</div>
                  <div style={styles.assessBody}>
                    Unit: <strong>{selectedStation.assessment_2024.assessment_unit}</strong> · Category: <strong>{selectedStation.assessment_2024.category}</strong> · Extraction Stage: {selectedStation.assessment_2024.stage_of_extraction_pct}%
                  </div>
                </div>
              )}

              <div style={styles.actionRow}>
                <button
                  type="button"
                  className="jn-btn"
                  style={styles.darkBtn}
                  onClick={() => onSelectStationForScreen(selectedStation.id, 'qc')}
                >
                  Inspect Sensor QC
                </button>
                <button
                  type="button"
                  className="jn-btn"
                  style={styles.limeBtn}
                  onClick={() => onSelectStationForScreen(selectedStation.id, 'forecast')}
                >
                  Open Forecast →
                </button>
              </div>
            </div>
          ) : (
            <div style={{ color: '#6b7280', fontSize: '0.82rem' }}>Select a Nagpur monitoring station marker on the map.</div>
          )}

          {/* Legend */}
          <div style={styles.legend}>
            <div style={styles.kLabel}>RISK LEGEND</div>
            <div style={styles.legendRow}>
              {Object.entries(RISK_COLOR).map(([k, col]) => (
                <span key={k} style={styles.legendItem}>
                  <span style={{ ...styles.legendDot, backgroundColor: col }} />
                  <span>{k.replace('_', ' ')}</span>
                </span>
              ))}
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
};

const styles: Record<string, React.CSSProperties> = {
  wrapper: { display: 'flex', flexDirection: 'column', height: '100%', backgroundColor: '#f1f6fc' },
  modeBar: { display: 'flex', gap: '0.5rem', padding: '0.6rem 1.25rem', backgroundColor: '#ffffff', borderBottom: '1px solid #e2ebf8' },
  toolbar: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', padding: '0.65rem 1.25rem', backgroundColor: '#ffffff', borderBottom: '1px solid #e2ebf8' },
  modeGroup: { display: 'flex', gap: '0.4rem' },
  modeBtnActive: { padding: '0.4rem 0.9rem', borderRadius: '8px', border: 'none', backgroundColor: '#0066ff', color: '#ffffff', fontSize: '0.76rem', fontWeight: 700, cursor: 'pointer' },
  modeBtn: { padding: '0.4rem 0.9rem', borderRadius: '8px', border: '1px solid #c7d9f3', backgroundColor: '#ffffff', color: '#0b1636', fontSize: '0.76rem', fontWeight: 600, cursor: 'pointer' },
  filterGroup: { display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' },
  select: { padding: '0.38rem 0.75rem', borderRadius: '8px', border: '1px solid #c7d9f3', fontSize: '0.76rem', backgroundColor: '#ffffff', color: '#0b1636' },
  toggleLabel: { display: 'inline-flex', alignItems: 'center', gap: '0.35rem', fontSize: '0.76rem', fontWeight: 600, color: '#334155', cursor: 'pointer' },
  mapGrid: { flex: 1, display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 360px', minHeight: 0 },
  mapBox: { height: '100%', minHeight: '520px' },
  inspector: { backgroundColor: '#ffffff', borderLeft: '1px solid #e2ebf8', padding: '1.1rem', overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '0.85rem' },
  inspectorTitle: { fontSize: '0.95rem', fontWeight: 800, color: '#0b1636' },
  inspectorMeta: { fontSize: '0.74rem', color: '#64748b' },
  detailCard: { border: '1px solid #e2ebf8', borderRadius: '14px', padding: '0.95rem', display: 'flex', flexDirection: 'column', gap: '0.85rem', backgroundColor: '#f7faff' },
  detailHeader: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.5rem' },
  codeBadge: { fontSize: '0.68rem', fontFamily: 'var(--font-mono)', fontWeight: 700, color: '#0066ff' },
  stName: { fontSize: '0.92rem', fontWeight: 800, color: '#0b1636', margin: '0.15rem 0 0' },
  riskPill: { padding: '0.2rem 0.6rem', borderRadius: '9999px', fontSize: '0.72rem', fontWeight: 700, textTransform: 'capitalize' },
  kvGrid: { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.6rem' },
  kLabel: { fontSize: '0.66rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' },
  kVal: { fontSize: '0.78rem', fontWeight: 600, color: '#0b1636' },
  assessBox: { backgroundColor: '#eff6ff', border: '1px solid #bfdbfe', borderRadius: '10px', padding: '0.65rem' },
  assessTitle: { fontSize: '0.7rem', fontWeight: 800, color: '#0066ff', marginBottom: '0.2rem' },
  assessBody: { fontSize: '0.74rem', color: '#0b1636', lineHeight: 1.4 },
  actionRow: { display: 'flex', gap: '0.5rem', flexWrap: 'wrap' },
  darkBtn: { flex: 1, padding: '0.45rem 0.75rem', borderRadius: '8px', border: 'none', backgroundColor: '#070d2d', color: '#ffffff', fontSize: '0.74rem', fontWeight: 700, cursor: 'pointer' },
  limeBtn: { flex: 1, padding: '0.45rem 0.75rem', borderRadius: '8px', border: 'none', backgroundColor: '#0066ff', color: '#ffffff', fontSize: '0.74rem', fontWeight: 700, cursor: 'pointer' },
  legend: { marginTop: 'auto', paddingTop: '0.75rem', borderTop: '1px solid #e5e7eb' },
  legendRow: { display: 'flex', flexWrap: 'wrap', gap: '0.55rem', marginTop: '0.35rem' },
  legendItem: { display: 'inline-flex', alignItems: 'center', gap: '0.3rem', fontSize: '0.72rem', textTransform: 'capitalize', color: '#374151' },
  legendDot: { width: '9px', height: '9px', borderRadius: '50%', display: 'inline-block' },
};
