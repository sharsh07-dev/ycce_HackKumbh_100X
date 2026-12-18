import React, { useEffect, useMemo, useRef, useState } from 'react';
import L from 'leaflet';
import { useQuery } from '@tanstack/react-query';
import {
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
import { Activity, AlertTriangle, CloudRain, Droplets, Info, Sprout } from 'lucide-react';
import { apiFetch } from '../../services/api';

/* -------------------------------------------------------------------------- */
/* Page 3: Groundwater Intelligence (Station-First & Coverage Transparent)     */
/* -------------------------------------------------------------------------- */

export const VidarbhaGroundwaterPage: React.FC = () => {
  const [selectedStation, setSelectedStation] = useState<string>('');
  const mapRef = useRef<HTMLDivElement>(null);
  const leafletRef = useRef<L.Map | null>(null);
  const grpRef = useRef<L.LayerGroup | null>(null);

  const { data: stationsData } = useQuery({
    queryKey: ['jalrakshak-stations'],
    queryFn: () => apiFetch<any>('/locations/monitoring-stations'),
  });
  const { data: gwObs } = useQuery({
    queryKey: ['jalrakshak-gw-obs', selectedStation],
    queryFn: () =>
      apiFetch<any>(
        selectedStation
          ? `/observations/groundwater?station_code=${encodeURIComponent(selectedStation)}&limit=180`
          : '/observations/groundwater?limit=1500'
      ),
  });
  const { data: distData } = useQuery({
    queryKey: ['jalrakshak-districts'],
    queryFn: () => apiFetch<any>('/locations/districts'),
  });

  const stations: any[] = stationsData?.stations || [];
  const uncoveredDistricts = (distData?.districts || []).filter((d: any) => d.station_count === 0);

  const chartSeries = useMemo(() => {
    const raw: any[] = gwObs?.observations || [];
    if (selectedStation) {
      return raw.map((r) => ({
        date: String(r.timestamp).slice(0, 10),
        depth_m_bgl: r.depth_m_bgl,
      }));
    }
    const byDate = new Map<string, number[]>();
    for (const r of raw) {
      const dt = String(r.timestamp).slice(0, 10);
      if (r.depth_m_bgl == null) continue;
      if (!byDate.has(dt)) byDate.set(dt, []);
      byDate.get(dt)!.push(Number(r.depth_m_bgl));
    }
    return Array.from(byDate.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([dt, vals]) => ({
        date: dt,
        depth_m_bgl: Math.round((vals.reduce((s, v) => s + v, 0) / vals.length) * 1000) / 1000,
      }));
  }, [gwObs, selectedStation]);

  useEffect(() => {
    const el = mapRef.current;
    if (!el || leafletRef.current) return;
    const map = L.map(el, { zoomControl: true }).setView([21.05, 78.6], 8);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
    }).addTo(map);
    leafletRef.current = map;
    grpRef.current = L.layerGroup().addTo(map);
    return () => {
      map.remove();
      leafletRef.current = null;
    };
  }, []);

  useEffect(() => {
    const grp = grpRef.current;
    if (!grp) return;
    grp.clearLayers();
    stations.forEach((s) => {
      const hasVal = s.latest_gwl_m_bgl != null;
      const reserveRatio = hasVal && s.well_depth_m ? Math.max(0.25, Math.min(1.0, (s.well_depth_m - s.latest_gwl_m_bgl) / s.well_depth_m)) : 0.55;
      const color = !hasVal ? '#0EA5E9' : s.latest_gwl_m_bgl >= s.critical_threshold_m ? '#38BDF8' : '#0284C7';
      const baseR = 5 + reserveRatio * 8;
      const mk = L.circleMarker([s.latitude, s.longitude], {
        radius: s.station_code === selectedStation ? baseR + 3 : baseR,
        color: s.station_code === selectedStation ? '#0F172A' : '#0369A1',
        weight: 2,
        fillColor: color,
        fillOpacity: 0.78,
      });
      mk.bindPopup(
        `<b>${s.station_code} · ${s.name}</b><br/>${s.district} (${s.aquifer_type})<br/>Latest Depth: ${
          hasVal ? `${s.latest_gwl_m_bgl} m bgl` : 'No telemetry ingested yet'
        }`
      );
      mk.on('click', () => setSelectedStation(s.station_code));
      mk.addTo(grp);
    });
  }, [stations, selectedStation]);

  return (
    <div className="space-y-6">
      <div className="livo-card p-6 bg-gradient-to-br from-white via-[#FFF7FA] to-[#FDF2F5]">
        <h1 className="text-2xl font-extrabold text-[#0E0E12] flex items-center gap-2">
          <Droplets className="w-6 h-6 text-[#8B5CF6]" />
          Vidarbha Groundwater Intelligence (Station Telemetry & Aquifer Risk)
        </h1>
        <p className="text-xs text-[#52525B] mt-1">
          {stationsData?.depth_convention ||
            'Inverse depth convention (m bgl): larger depth values signify a deeper water table and higher depletion stress.'}
        </p>

        {uncoveredDistricts.length > 0 && (
          <div className="mt-4 rounded-2xl bg-[#FFF7ED] border border-[#FED7AA] p-3.5 text-xs text-[#9A3412] flex items-start gap-2.5">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-[#F97316]" />
            <div>
              <b>Spatial Coverage Limitation (Strict Anti-Fabrication Policy):</b> Station-level DWLR piezometer telemetry is currently verified inside{' '}
              <b>Nagpur, Wardha &amp; Amravati</b> ({stations.length} stations).{' '}
              <b>{uncoveredDistricts.length} districts</b> ({uncoveredDistricts.map((d: any) => d.name).join(', ')}) have <b>0 verified DWLR stations</b> in this workspace — no synthetic district or village groundwater values are interpolated. Upload GSDA/India-WRIS CSV records in the Data Sources tab to unlock them.
            </div>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-6 livo-card p-5">
          <h2 className="text-base font-bold text-[#0E0E12] mb-2">Verified Piezometer &amp; DWLR Station Network</h2>
          <div ref={mapRef} className="w-full h-[330px] rounded-2xl border border-[#FCE7F3] overflow-hidden z-0" />
        </div>

        <div className="lg:col-span-6 livo-card p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
            <div>
              <h2 className="text-base font-bold text-[#0E0E12]">Measured Depth Time Series (m bgl)</h2>
              <p className="text-xs text-[#71717A]">
                {selectedStation ? `Station ${selectedStation}` : `All ${stations.length} verified stations (daily network mean)`} · Higher m bgl = Deeper water level
              </p>
            </div>
            <select
              value={selectedStation}
              onChange={(e) => setSelectedStation(e.target.value)}
              className="px-3 py-1.5 rounded-xl bg-white border border-[#FCE7F3] text-xs font-semibold text-[#0E0E12]"
            >
              <option value="">All {stations.length} Stations (Mean)</option>
              {stations.map((s) => (
                <option key={s.id} value={s.station_code}>
                  {s.station_code} ({s.district})
                </option>
              ))}
            </select>
          </div>
          {chartSeries.length > 0 ? (
            <div className="h-[300px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartSeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#FCE7F3" />
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                  <YAxis reversed domain={['auto', 'auto']} tick={{ fontSize: 10 }} label={{ value: 'Depth m bgl (deeper ↓)', angle: -90, position: 'insideLeft', style: { fontSize: 10 } }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="depth_m_bgl" name="Measured Depth (m bgl)" stroke="#0284C7" strokeWidth={2.5} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-[300px] flex flex-col items-center justify-center text-center px-6 bg-[#FDF2F5]/50 rounded-2xl border border-dashed border-[#FBCFE8]">
              <Info className="w-7 h-7 text-[#EC4899] mb-2" />
              <p className="text-sm font-bold text-[#0E0E12]">No Validated DWLR Readings Stored Yet</p>
              <p className="text-xs text-[#52525B] mt-1 max-w-md">
                {stations.length} physical station registrations exist in PostgreSQL/SQLite. Ingest a CSV in Sensor Data or upload a GSDA / India-WRIS file in Data Sources to display measured piezometer curves.
              </p>
            </div>
          )}
        </div>
      </div>

      {/* Station Registry Table */}
      <div className="livo-card p-5">
        <h2 className="text-base font-bold text-[#0E0E12] mb-3">Monitoring Station Metadata &amp; Critical Thresholds</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-[#FCE7F3] text-[#71717A]">
                <th className="py-2 pr-3">Code</th>
                <th className="py-2 px-3">Station Name</th>
                <th className="py-2 px-3">District / Taluka</th>
                <th className="py-2 px-3">Aquifer</th>
                <th className="py-2 px-3">Well Depth</th>
                <th className="py-2 px-3">Critical Thresh</th>
                <th className="py-2 pl-3">Latest GWL (m bgl)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#FCE7F3]/60">
              {stations.map((s) => (
                <tr
                  key={s.id}
                  onClick={() => setSelectedStation(s.station_code)}
                  className="cursor-pointer hover:bg-[#FDF2F5]/60"
                >
                  <td className="py-2.5 pr-3 font-bold text-[#8B5CF6]">{s.station_code}</td>
                  <td className="py-2.5 px-3 font-semibold text-[#0E0E12]">{s.name}</td>
                  <td className="py-2.5 px-3 text-[#52525B]">
                    {s.district} · {s.taluka}
                  </td>
                  <td className="py-2.5 px-3">{s.aquifer_type}</td>
                  <td className="py-2.5 px-3">{s.well_depth_m} m</td>
                  <td className="py-2.5 px-3">{s.critical_threshold_m} m</td>
                  <td className="py-2.5 pl-3 font-bold">
                    {s.latest_gwl_m_bgl != null ? `${s.latest_gwl_m_bgl} m` : 'Unavailable'}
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

/* -------------------------------------------------------------------------- */
/* Page 4: Agricultural Drought Intelligence (NDVI, Soil Moisture & VCI)      */
/* -------------------------------------------------------------------------- */

export const VidarbhaAgriPage: React.FC = () => {
  const [district, setDistrict] = useState<string>('Yavatmal');

  const { data: distData } = useQuery({
    queryKey: ['jalrakshak-districts'],
    queryFn: () => apiFetch<any>('/locations/districts'),
  });
  const { data: featuresData } = useQuery({
    queryKey: ['jalrakshak-features-agri', district],
    queryFn: () => apiFetch<any>(`/observations/features?district=${encodeURIComponent(district)}&months=36`),
  });
  const { data: overviewData } = useQuery({
    queryKey: ['jalrakshak-overview', 30],
    queryFn: () => apiFetch<any>('/jalrakshak/overview?horizon_days=30'),
  });

  const timeline = useMemo(
    () =>
      (featuresData?.timeline || []).map((r: any) => ({
        date: r.feature_date.slice(0, 7),
        ndvi: r.ndvi,
        vci: r.vci_pct,
        soilPct: r.soil_moisture_pct_rank,
        rainMm: r.rain_30d,
        season: r.agricultural_season,
      })),
    [featuresData]
  );

  return (
    <div className="space-y-6">
      <div className="livo-card p-6 bg-gradient-to-br from-white via-[#FFF7FA] to-[#FDF2F5] flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-[#0E0E12] flex items-center gap-2">
            <Sprout className="w-6 h-6 text-[#EC4899]" />
            Agricultural Drought Intelligence (MODIS NDVI · GLDAS/ERA5 Soil Moisture · VCI)
          </h1>
          <p className="text-xs text-[#52525B] mt-1">
            Season-aware crop stress evaluation across Kharif (Cotton/Soybean), Rabi (Gram/Wheat), and Zaid calendars — never flagging dry harvest windows falsely as drought.
          </p>
        </div>
        <select
          value={district}
          onChange={(e) => setDistrict(e.target.value)}
          className="px-4 py-2 rounded-2xl bg-white border border-[#FCE7F3] text-xs font-bold text-[#0E0E12]"
        >
          {(distData?.districts || []).map((d: any) => (
            <option key={d.id} value={d.name}>
              {d.name} ({d.land_use})
            </option>
          ))}
        </select>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="livo-card p-5">
          <h2 className="text-base font-bold text-[#0E0E12] mb-1">Satellite Vegetation Health: NDVI &amp; VCI% ({district})</h2>
          <p className="text-xs text-[#71717A] mb-3">36-month historical trajectory of MODIS NDVI and normalized Vegetation Condition Index</p>
          <div className="h-[290px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={timeline}>
                <CartesianGrid strokeDasharray="3 3" stroke="#FCE7F3" />
                <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                <YAxis yAxisId="left" domain={[0, 1]} tick={{ fontSize: 10 }} />
                <YAxis yAxisId="right" orientation="right" domain={[0, 100]} tick={{ fontSize: 10 }} />
                <Tooltip />
                <Legend />
                <Line yAxisId="left" type="monotone" dataKey="ndvi" name="NDVI (0–1)" stroke="#10B981" strokeWidth={2.4} dot={false} />
                <Line yAxisId="right" type="monotone" dataKey="vci" name="VCI (%)" stroke="#EC4899" strokeWidth={2.2} dot={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="livo-card p-5">
          <h2 className="text-base font-bold text-[#0E0E12] mb-1">Root-Zone Soil Moisture Percentile vs Rainfall ({district})</h2>
          <p className="text-xs text-[#71717A] mb-3">Topsoil percentile rank (&lt;35% signals agricultural moisture deficit)</p>
          <div className="h-[290px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={timeline}>
                <CartesianGrid strokeDasharray="3 3" stroke="#FCE7F3" />
                <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                <YAxis yAxisId="left" domain={[0, 100]} tick={{ fontSize: 10 }} />
                <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 10 }} />
                <Tooltip />
                <Legend />
                <Line yAxisId="left" type="monotone" dataKey="soilPct" name="Soil Moisture Percentile (%)" stroke="#8B5CF6" strokeWidth={2.5} dot={false} />
                <Line yAxisId="right" type="monotone" dataKey="rainMm" name="Monthly Rainfall (mm)" stroke="#F97316" strokeWidth={2} dot={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Regional Agricultural Stress Summary Table */}
      <div className="livo-card p-5">
        <h2 className="text-base font-bold text-[#0E0E12] mb-3">11-District Agricultural Stress Snapshot</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-[#FCE7F3] text-[#71717A]">
                <th className="py-2 pr-3">District</th>
                <th className="py-2 px-3">Soil Classification</th>
                <th className="py-2 px-3">Season</th>
                <th className="py-2 px-3">Latest NDVI</th>
                <th className="py-2 px-3">VCI %</th>
                <th className="py-2 px-3">Soil Moisture L1</th>
                <th className="py-2 px-3">Soil Percentile</th>
                <th className="py-2 pl-3">Agri Model Prob (30d)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#FCE7F3]/60">
              {(overviewData?.districts || []).map((d: any) => (
                <tr key={d.id} onClick={() => setDistrict(d.name)} className="cursor-pointer hover:bg-[#FDF2F5]/60">
                  <td className="py-2.5 pr-3 font-bold text-[#0E0E12]">{d.name}</td>
                  <td className="py-2.5 px-3 text-[#52525B]">{d.soil_type}</td>
                  <td className="py-2.5 px-3">{d.agricultural_season}</td>
                  <td className="py-2.5 px-3">{d.ndvi != null ? d.ndvi.toFixed(3) : 'N/A'}</td>
                  <td className="py-2.5 px-3">{d.vci_pct != null ? `${d.vci_pct.toFixed(1)}%` : 'N/A'}</td>
                  <td className="py-2.5 px-3">{d.soil_moisture_l1 != null ? `${d.soil_moisture_l1.toFixed(3)} m³/m³` : 'N/A'}</td>
                  <td className="py-2.5 px-3">{d.soil_moisture_pct_rank != null ? `${d.soil_moisture_pct_rank.toFixed(1)}%` : 'N/A'}</td>
                  <td className="py-2.5 pl-3 font-bold text-[#EC4899]">
                    {d.forecast?.agricultural_risk_prob != null
                      ? `${(d.forecast.agricultural_risk_prob * 100).toFixed(1)}%`
                      : '—'}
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
