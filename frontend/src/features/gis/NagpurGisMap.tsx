import React, { useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import L from 'leaflet';
import { useQuery } from '@tanstack/react-query';
import { prefersReducedMotion } from '../../hooks/useGsapAnimations';
import { apiFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import { tr } from '../../utils/i18n';
import type { StationSummary } from '../../types';

const RISK_COLOR: Record<string, string> = {
  NORMAL: '#0D9488',
  WATCH: '#2563EB',
  WARNING: '#D97706',
  CRITICAL: '#DC2626',
  EMERGENCY: '#7F1D1D',
};

type BasemapId = 'esri_street' | 'esri_topo' | 'osm' | 'offline';

const BASEMAPS: Record<BasemapId, { label: string; url: string; attribution: string }> = {
  esri_street: {
    label: 'Esri Street (No Key)',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri &mdash; Source: Esri, HERE, Garmin, OpenStreetMap contributors',
  },
  esri_topo: {
    label: 'Esri Topographic (No Key)',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri &mdash; Hydrography & Elevation Topo',
  },
  osm: {
    label: 'OpenStreetMap Standard',
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: '&copy; OpenStreetMap contributors',
  },
  offline: {
    label: 'Offline Vector Grid',
    url: '',
    attribution: 'AquaSentinel Offline GIS Vector Layer',
  },
};

// Reference regional context lines (Kanhan & Pench river corridors + Vidarbha grid)
const RIVER_CORRIDORS: L.LatLngExpression[][] = [
  [
    [21.48, 79.16],
    [21.38, 79.18],
    [21.25, 79.20],
    [21.18, 79.26],
    [21.05, 79.35],
  ],
  [
    [21.45, 78.88],
    [21.39, 78.92],
    [21.29, 79.05],
    [21.22, 79.20],
  ],
];

export const NagpurGisMap: React.FC<{ defaultDistrict?: string; compact?: boolean }> = ({
  defaultDistrict = 'ALL',
  compact = false,
}) => {
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileLayerRef = useRef<L.TileLayer | null>(null);
  const layersRef = useRef<L.LayerGroup | null>(null);
  const { user, setSelectedStationCode, setActivePage, uiLang } = useAppStore();

  const [districtFilter, setDistrictFilter] = useState<string>(defaultDistrict);
  const [basemap, setBasemap] = useState<BasemapId>('esri_street');

  useEffect(() => {
    setDistrictFilter(defaultDistrict);
  }, [defaultDistrict]);
  const [riskFilter, setRiskFilter] = useState<string>('ALL');
  const [aquiferFilter, setAquiferFilter] = useState<string>('ALL');
  const [showWaterBodies, setShowWaterBodies] = useState<boolean>(true);
  const [showTickets, setShowTickets] = useState<boolean>(true);
  const [drawerStation, setDrawerStation] = useState<StationSummary | null>(null);
  const drawerCardRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!drawerStation || prefersReducedMotion() || !drawerCardRef.current) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        drawerCardRef.current,
        { y: 10, scale: 0.96, opacity: 0 },
        { y: 0, scale: 1, opacity: 1, duration: 0.36, ease: 'back.out(1.55)', clearProps: 'transform,opacity' }
      );
    }, drawerCardRef);
    return () => ctx.revert();
  }, [drawerStation?.station_code]);

  const { data, isLoading } = useQuery({
    queryKey: ['gis-layers'],
    queryFn: () => apiFetch('/stations/gis/layers'),
  });

  const stations: StationSummary[] = data?.stations || [];
  const filteredStations = stations.filter((s) => {
    if (districtFilter !== 'ALL' && s.district !== districtFilter) return false;
    if (riskFilter !== 'ALL' && s.risk_level !== riskFilter) return false;
    if (aquiferFilter !== 'ALL' && !s.aquifer_type.toLowerCase().includes(aquiferFilter.toLowerCase())) return false;
    return true;
  });

  // Always initialize Leaflet once map container mounts (zero dependency race with isLoading!)
  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;
    const map = L.map(mapContainerRef.current, { zoomControl: true }).setView([21.1458, 79.02], 9);
    layersRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;
    const tid = window.setTimeout(() => map.invalidateSize(), 150);

    return () => {
      window.clearTimeout(tid);
      map.remove();
      mapRef.current = null;
      tileLayerRef.current = null;
      layersRef.current = null;
    };
  }, []);

  // Swap keyless basemap layer cleanly with automatic fallback if tiles fail
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (tileLayerRef.current) {
      map.removeLayer(tileLayerRef.current);
      tileLayerRef.current = null;
    }
    const cfg = BASEMAPS[basemap];
    if (!cfg.url) return;

    let errorCount = 0;
    const tl = L.tileLayer(cfg.url, {
      attribution: cfg.attribution,
      maxZoom: 18,
      crossOrigin: true,
    });
    tl.on('tileerror', () => {
      errorCount += 1;
      if (errorCount >= 4) {
        if (basemap === 'esri_street') setBasemap('osm');
        else if (basemap === 'osm') setBasemap('offline');
      }
    });
    tl.addTo(map);
    tileLayerRef.current = tl;
  }, [basemap]);

  useEffect(() => {
    if (!mapRef.current || !layersRef.current || !data) return;
    const grp = layersRef.current;
    grp.clearLayers();

    // Subtle regional river corridors so basin hydrography stays visible online & offline
    RIVER_CORRIDORS.forEach((lineCoords) => {
      L.polyline(lineCoords, {
        color: '#0284C7',
        weight: 2,
        opacity: 0.55,
        dashArray: '5 4',
      }).addTo(grp);
    });

    if (showWaterBodies && data.nagpur_water_bodies?.features?.length) {
      L.geoJSON(data.nagpur_water_bodies, {
        style: {
          color: '#0284C7',
          weight: 1.5,
          fillColor: '#38BDF8',
          fillOpacity: 0.25,
        },
        onEachFeature: (feature, layer) => {
          const p = feature.properties || {};
          layer.bindTooltip(`${p.name || 'Water Body'} (${p.kind || 'surface'})`, { sticky: true });
        },
      }).addTo(grp);
    }

    filteredStations.forEach((st) => {
      const color = RISK_COLOR[st.risk_level] || '#475569';
      const hasFault = st.sensor_health !== 'HEALTHY';
      const marker = L.circleMarker([st.latitude, st.longitude], {
        radius: st.risk_level === 'CRITICAL' || st.risk_level === 'EMERGENCY' ? 9 : 7,
        color: hasFault ? '#F59E0B' : '#0F2942',
        weight: hasFault ? 2.5 : 1.5,
        fillColor: color,
        fillOpacity: 0.9,
      });
      marker.bindTooltip(
        `<div style="font-size:12px"><strong>${st.station_code}</strong> · ${st.name}<br/>Depth: ${st.latest_valid_depth_m ?? 'N/A'} m_bgl · Risk: <b>${st.risk_level}</b></div>`
      );
      marker.on('click', () => {
        setDrawerStation(st);
        setSelectedStationCode(st.station_code);
      });
      marker.addTo(grp);
    });

    if (showTickets && data.active_tickets?.length) {
      data.active_tickets.forEach((t: any) => {
        const pin = L.circleMarker([t.latitude + 0.004, t.longitude + 0.004], {
          radius: 4.5,
          color: '#7F1D1D',
          weight: 1.5,
          fillColor: '#EF4444',
          fillOpacity: 1,
        });
        pin.bindTooltip(`Active Field Ticket: ${t.ticket_code} (${t.status})`);
        pin.addTo(grp);
      });
    }
  }, [data, filteredStations, showWaterBodies, showTickets, setSelectedStationCode]);

  const districts = ['ALL', ...Array.from(new Set(stations.map((s) => s.district)))];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-[#0F2942]">{tr('gisTitle', uiLang)}</h1>
          <p className="text-xs text-slate-600">
            {tr('gisSub', uiLang)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            value={districtFilter}
            onChange={(e) => setDistrictFilter(e.target.value)}
            className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
          >
            {districts.map((d) => (
              <option key={d} value={d}>
                District: {d}
              </option>
            ))}
          </select>
          <select
            value={riskFilter}
            onChange={(e) => setRiskFilter(e.target.value)}
            className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
          >
            <option value="ALL">Risk: All</option>
            <option value="NORMAL">NORMAL</option>
            <option value="WATCH">WATCH</option>
            <option value="WARNING">WARNING</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="EMERGENCY">EMERGENCY</option>
          </select>
          <select
            value={aquiferFilter}
            onChange={(e) => setAquiferFilter(e.target.value)}
            className="px-2.5 py-1.5 border border-slate-300 rounded bg-white"
          >
            <option value="ALL">Aquifer: All</option>
            <option value="Basalt">Deccan Basalt</option>
            <option value="Alluvium">Kanhan/Pench Alluvium</option>
            <option value="Sandstone">Gondwana Fringe</option>
          </select>
          <label className="inline-flex items-center gap-1.5 px-2.5 py-1.5 border border-slate-300 rounded bg-white cursor-pointer">
            <input type="checkbox" checked={showWaterBodies} onChange={(e) => setShowWaterBodies(e.target.checked)} />
            Surface Reservoirs
          </label>
          <label className="inline-flex items-center gap-1.5 px-2.5 py-1.5 border border-slate-300 rounded bg-white cursor-pointer">
            <input type="checkbox" checked={showTickets} onChange={(e) => setShowTickets(e.target.checked)} />
            Officer Tickets
          </label>
          <select
            aria-label="Basemap Layer"
            value={basemap}
            onChange={(e) => setBasemap(e.target.value as BasemapId)}
            className="px-2.5 py-1.5 border border-slate-300 rounded bg-white font-medium text-[#0F2942]"
          >
            {Object.entries(BASEMAPS).map(([id, cfg]) => (
              <option key={id} value={id}>
                Map: {cfg.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-lg overflow-hidden relative">
          <div
            ref={mapContainerRef}
            className={`${compact ? 'h-[360px]' : 'h-[520px]'} w-full bg-slate-100`}
          />
          {isLoading && (
            <div className="absolute inset-0 bg-white/75 flex items-center justify-center text-sm text-slate-600 pointer-events-none">
              Loading GIS layers...
            </div>
          )}
          <div className="px-4 py-2 border-t border-slate-200 bg-slate-50 flex flex-wrap gap-4 text-[11px] text-slate-600">
            {Object.entries(RISK_COLOR).map(([lvl, col]) => (
              <span key={lvl} className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: col }} />
                {lvl}
              </span>
            ))}
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full border-2 border-amber-500 bg-white" />
              Sensor Fault Filtered
            </span>
          </div>
        </div>

        <div className={`bg-white border border-slate-200 rounded-lg p-4 space-y-4 overflow-y-auto ${compact ? 'max-h-[400px]' : 'max-h-[560px]'}`}>
          {drawerStation ? (
            <div ref={drawerCardRef} className="space-y-3">
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-xs font-semibold text-teal-700">{drawerStation.station_code}</div>
                  <h2 className="text-base font-semibold text-[#0F2942]">{drawerStation.name}</h2>
                  <div className="text-xs text-slate-500">
                    {drawerStation.taluka}, {drawerStation.district}
                  </div>
                </div>
                <span
                  className="px-2 py-0.5 rounded text-[11px] font-semibold text-white"
                  style={{ backgroundColor: RISK_COLOR[drawerStation.risk_level] || '#475569' }}
                >
                  {drawerStation.risk_level}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="p-2.5 bg-slate-50 border border-slate-200 rounded">
                  <div className="text-slate-500">Valid Depth</div>
                  <div className="font-semibold text-slate-900 tabular-nums">
                    {drawerStation.latest_valid_depth_m ?? 'N/A'} m_bgl
                  </div>
                </div>
                <div className="p-2.5 bg-slate-50 border border-slate-200 rounded">
                  <div className="text-slate-500">Extraction Stage</div>
                  <div className="font-semibold text-slate-900 tabular-nums">
                    {drawerStation.stage_of_extraction_pct !== null ? `${drawerStation.stage_of_extraction_pct}%` : 'UNKNOWN'}
                    <span className="ml-1 text-[10px] text-slate-500">({drawerStation.extraction_data_status})</span>
                  </div>
                </div>
                <div className="p-2.5 bg-slate-50 border border-slate-200 rounded">
                  <div className="text-slate-500">Aquifer (Sy)</div>
                  <div className="font-medium text-slate-900">
                    {drawerStation.aquifer_type} ({drawerStation.specific_yield})
                  </div>
                </div>
                <div className="p-2.5 bg-slate-50 border border-slate-200 rounded">
                  <div className="text-slate-500">Sensor Health</div>
                  <div className="font-medium text-slate-900">
                    {drawerStation.sensor_health} ({drawerStation.health_score ?? '—'}/100)
                  </div>
                </div>
              </div>

              <div className="text-xs text-slate-600 p-2.5 bg-slate-50 border border-slate-200 rounded">
                <div className="font-medium text-slate-800 mb-1">Crisis Status</div>
                {drawerStation.crisis_status}
              </div>

              <button
                onClick={() => setActivePage(user?.role === 'field_officer' ? 'field-operations' : 'digital-twin')}
                className="w-full py-2 rounded bg-[#0F2942] text-white text-xs font-medium hover:bg-[#163A5F]"
              >
                {user?.role === 'field_officer' ? 'Open Assigned Field Inspections' : 'Open Full Station Digital Twin'}
              </button>
            </div>
          ) : (
            <div className="text-xs text-slate-500">Click any DWLR station marker on the map to inspect its full hydrogeological profile.</div>
          )}

          <div className="pt-3 border-t border-slate-200">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
              CGWB Taluka Assessment Units ({data?.assessment_units?.length || 0})
            </h3>
            <div className="space-y-1.5">
              {(data?.assessment_units || []).map((u: any) => (
                <div key={u.unit_code} className="flex items-center justify-between text-xs py-1 border-b border-slate-100">
                  <div>
                    <div className="font-medium text-slate-800">{u.taluka}</div>
                    <div className="text-[10px] text-slate-500">{u.district}</div>
                  </div>
                  <div className="text-right tabular-nums">
                    <div className="font-semibold text-slate-900">
                      {u.stage_of_extraction_pct !== null ? `${u.stage_of_extraction_pct}%` : 'UNKNOWN'}
                    </div>
                    <div className="text-[10px] text-slate-500">{u.official_category}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
