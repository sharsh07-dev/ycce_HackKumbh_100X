import React, { useEffect, useMemo, useRef, useState } from 'react';
import L from 'leaflet';
import { useMutation, useQuery } from '@tanstack/react-query';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  CloudRain,
  ExternalLink,
  Flame,
  MapPin,
  Sliders,
  Sparkles,
  Sprout,
  ThermometerSun,
} from 'lucide-react';
import { AnimatedNumber } from '../../components/AnimatedNumber';
import { apiFetch } from '../../services/api';

/* Exact color palette from maharashtra-drought-prediction/dashboard/app.py */
const CLASS_STYLE: Record<
  string,
  { bg: string; text: string; border: string; hex: string; short: string }
> = {
  'No Drought': {
    bg: 'bg-[#34D399]/18',
    text: 'text-[#34D399]',
    border: 'border-[#34D399]/40',
    hex: '#34D399',
    short: 'NONE',
  },
  Moderate: {
    bg: 'bg-[#FBBF24]/18',
    text: 'text-[#FBBF24]',
    border: 'border-[#FBBF24]/40',
    hex: '#FBBF24',
    short: 'MOD',
  },
  Severe: {
    bg: 'bg-[#FB923C]/20',
    text: 'text-[#FB923C]',
    border: 'border-[#FB923C]/45',
    hex: '#FB923C',
    short: 'SEV',
  },
  Extreme: {
    bg: 'bg-[#EF4444]/25',
    text: 'text-[#FCA5A5]',
    border: 'border-[#EF4444]/55',
    hex: '#EF4444',
    short: 'EXT',
  },
  'No Data': {
    bg: 'bg-[#1E293B]/60',
    text: 'text-[#64748B]',
    border: 'border-white/10',
    hex: '#475569',
    short: '—',
  },
};

export const DroughtDetectionPage: React.FC = () => {
  const [district, setDistrict] = useState<string>('All Districts');
  const [startYear, setStartYear] = useState<number>(2015);
  const [endYear, setEndYear] = useState<number>(2024);
  const [trendTab, setTrendTab] = useState<'rain_soil' | 'ndvi_temp'>('rain_soil');

  const [predDistrict, setPredDistrict] = useState<string>('Nagpur');
  const [predRain, setPredRain] = useState<number>(15);
  const [predSoil, setPredSoil] = useState<number>(0.26);
  const [predNdvi, setPredNdvi] = useState<number>(0.52);
  const [predTemp, setPredTemp] = useState<number>(32.0);
  const [predEt, setPredEt] = useState<number>(13.5);
  const [predMonth, setPredMonth] = useState<number>(10);

  const mapContainerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  const { data, isLoading, error } = useQuery({
    queryKey: ['drought-overview', district, startYear, endYear],
    queryFn: () =>
      apiFetch(
        `/analytics/drought/overview?district=${encodeURIComponent(district)}&start_year=${startYear}&end_year=${endYear}`
      ),
  });

  const predictMut = useMutation({
    mutationFn: () =>
      apiFetch('/analytics/drought/predict', {
        method: 'POST',
        body: JSON.stringify({
          district: predDistrict,
          rainfall_mm: predRain,
          soil_moisture_0_10: predSoil,
          ndvi: predNdvi,
          mean_temp_c: predTemp,
          et_mean_mm: predEt,
          month: predMonth,
        }),
      }),
  });

  useEffect(() => {
    predictMut.mutate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const districts: string[] = data?.filters?.districts || ['All Districts', 'Nagpur'];
  const minYear: number = data?.filters?.min_year ?? 2015;
  const maxYear: number = data?.filters?.max_year ?? 2024;
  const yearOptions = useMemo(() => {
    const yrs: number[] = [];
    for (let y = minYear; y <= maxYear; y += 1) yrs.push(y);
    return yrs;
  }, [minYear, maxYear]);

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;
    const map = L.map(mapContainerRef.current, { zoomControl: true }).setView([19.65, 76.25], 6);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 14,
    }).addTo(map);
    layerGroupRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;
    const t = window.setTimeout(() => map.invalidateSize(), 180);
    return () => {
      window.clearTimeout(t);
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const grp = layerGroupRef.current;
    if (!grp || !data?.district_summary) return;
    grp.clearLayers();
    (data.district_summary as any[]).forEach((d) => {
      const style = CLASS_STYLE[d.latest_class] || CLASS_STYLE['No Drought'];
      const isSelected = district === d.district;
      const circle = L.circleMarker([d.latitude, d.longitude], {
        radius: isSelected ? 11 : Math.max(6, Math.min(11, 5 + d.risk_pct / 12)),
        color: isSelected ? '#38BDF8' : '#F8FAFC',
        weight: isSelected ? 3 : 1.2,
        fillColor: style.hex,
        fillOpacity: 0.9,
      });
      circle.bindTooltip(
        `<div style="font-size:12px"><strong>${d.district}</strong><br/>Latest Risk: <b>${d.latest_class}</b> (${d.risk_pct}% Severe/Ext)<br/>Rain: ${d.avg_rainfall_mm} mm · Soil: ${d.avg_soil_moisture} · NDVI: ${d.avg_ndvi}</div>`
      );
      circle.on('click', () => {
        setDistrict(d.district);
        setPredDistrict(d.district);
      });
      circle.addTo(grp);
    });
  }, [data?.district_summary, district]);

  const kpis = data?.kpis || {};
  const prediction = predictMut.data;
  const predStyle = CLASS_STYLE[prediction?.predicted_class || 'No Drought'] || CLASS_STYLE['No Drought'];

  return (
    <div className="space-y-5">
      {/* Main Title & Interactive Filters (mirrors app.py header + sidebar filters) */}
      <div className="glass-container border border-white/10 p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#38BDF8]/15 border border-[#38BDF8]/30 text-[#38BDF8] text-[10px] font-bold uppercase tracking-wider mb-1.5">
            <Flame className="h-3 w-3" /> Machine Learning Drought Prediction
          </div>
          <h1 className="text-2xl font-bold">
            Maharashtra Multi-Source Drought Prediction System
          </h1>
          <p className="text-xs text-[#94A3B8] mt-1">
            A deep-learning and tree-based ensemble approach (CHIRPS · MODIS · GLDAS) across 35 districts.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            value={district}
            onChange={(e) => {
              setDistrict(e.target.value);
              if (e.target.value !== 'All Districts') setPredDistrict(e.target.value);
            }}
            className="px-3 py-1.5 rounded-lg border font-medium"
          >
            {districts.map((d) => (
              <option key={d} value={d}>
                Region: {d}
              </option>
            ))}
          </select>

          <select
            value={startYear}
            onChange={(e) => setStartYear(Number(e.target.value))}
            className="px-2.5 py-1.5 rounded-lg border font-medium"
          >
            {yearOptions.map((y) => (
              <option key={`s-${y}`} value={y}>
                From {y}
              </option>
            ))}
          </select>

          <select
            value={endYear}
            onChange={(e) => setEndYear(Number(e.target.value))}
            className="px-2.5 py-1.5 rounded-lg border font-medium"
          >
            {yearOptions.map((y) => (
              <option key={`e-${y}`} value={y}>
                To {y}
              </option>
            ))}
          </select>

          <a
            href={data?.standalone_dashboard_url || 'http://127.0.0.1:8502'}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-gradient-to-r from-[#38BDF8] to-[#818CF8] text-[#0F172A] font-bold hover:opacity-95 transition-opacity"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            Streamlit Dashboard (:8502)
          </a>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-[#EF4444]/15 border border-[#EF4444]/35 text-xs text-[#FCA5A5]">
          Failed to load drought detection datasets: {(error as Error).message}
        </div>
      )}

      {/* Top Metrics (exact #38BDF8 metric value + #94A3B8 label) */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="aqua-pop-card gsap-pop p-4">
          <div className="flex items-center justify-between text-xs text-[#94A3B8]">
            <span>Avg Rainfall (mm)</span>
            <CloudRain className="h-4 w-4 text-[#38BDF8]" />
          </div>
          <div className="text-2xl font-bold text-[#38BDF8] mt-1.5 tabular-nums">
            <AnimatedNumber value={kpis.avg_rainfall_mm} decimals={1} />
          </div>
          <div className="text-[11px] text-[#94A3B8] mt-1">CHIRPS monthly mean</div>
        </div>

        <div className="aqua-pop-card gsap-pop p-4">
          <div className="flex items-center justify-between text-xs text-[#94A3B8]">
            <span>Avg Soil Moisture (0–10cm)</span>
            <Sprout className="h-4 w-4 text-[#34D399]" />
          </div>
          <div className="text-2xl font-bold text-[#38BDF8] mt-1.5 tabular-nums">
            <AnimatedNumber value={kpis.avg_soil_moisture} decimals={3} />
          </div>
          <div className="text-[11px] text-[#94A3B8] mt-1">GLDAS root-zone predictor</div>
        </div>

        <div className="aqua-pop-card gsap-pop p-4">
          <div className="flex items-center justify-between text-xs text-[#94A3B8]">
            <span>Avg NDVI</span>
            <ThermometerSun className="h-4 w-4 text-[#A78BFA]" />
          </div>
          <div className="text-2xl font-bold text-[#38BDF8] mt-1.5 tabular-nums">
            <AnimatedNumber value={kpis.avg_ndvi} decimals={3} />
          </div>
          <div className="text-[11px] text-[#94A3B8] mt-1">Mean Temp: {kpis.avg_temp_c ?? '—'} °C</div>
        </div>

        <div className="aqua-pop-card gsap-pop p-4">
          <div className="flex items-center justify-between text-xs text-[#94A3B8]">
            <span>Extreme/Severe Instances</span>
            <Flame className="h-4 w-4 text-[#EF4444]" />
          </div>
          <div className="text-2xl font-bold text-[#38BDF8] mt-1.5 tabular-nums">
            <AnimatedNumber value={kpis.severe_extreme_instances} />
          </div>
          <div className="text-[11px] text-[#94A3B8] mt-1">
            {kpis.severe_extreme_pct ?? 0}% of {kpis.total_observations ?? 0} months
          </div>
        </div>
      </div>

      {/* Live Predictor + Environmental Trends */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="glass-container border border-white/10 p-5 space-y-3.5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#F8FAFC] flex items-center gap-2">
              <Sliders className="h-4 w-4 text-[#38BDF8]" /> Live Drought Severity Predictor
            </h2>
            <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded bg-[#34D399]/15 border border-[#34D399]/35 text-[#34D399]">
              Live RF Model
            </span>
          </div>

          <div className="grid grid-cols-2 gap-2.5 text-xs">
            <div>
              <label className="block text-[#94A3B8] mb-1">District</label>
              <select
                value={predDistrict}
                onChange={(e) => setPredDistrict(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border text-xs"
              >
                {districts
                  .filter((d) => d !== 'All Districts')
                  .map((d) => (
                    <option key={`p-${d}`} value={d}>
                      {d}
                    </option>
                  ))}
              </select>
            </div>
            <div>
              <label className="block text-[#94A3B8] mb-1">Month (1–12)</label>
              <input
                type="number"
                min={1}
                max={12}
                value={predMonth}
                onChange={(e) => setPredMonth(Number(e.target.value))}
                className="w-full px-2.5 py-1.5 rounded-lg border text-xs"
              />
            </div>
          </div>

          <div className="space-y-2 text-xs">
            {[
              { label: `Rainfall: ${predRain} mm`, val: predRain, set: setPredRain, min: 0, max: 350, step: 5 },
              { label: `Soil Moisture (0-10cm): ${predSoil}`, val: predSoil, set: setPredSoil, min: 0.08, max: 0.45, step: 0.01 },
              { label: `NDVI Index: ${predNdvi}`, val: predNdvi, set: setPredNdvi, min: 0.1, max: 0.75, step: 0.01 },
              { label: `Mean Temp: ${predTemp} °C`, val: predTemp, set: setPredTemp, min: 20, max: 46, step: 0.5 },
              { label: `ET Mean: ${predEt} mm`, val: predEt, set: setPredEt, min: 1, max: 25, step: 0.5 },
            ].map((s) => (
              <div key={s.label}>
                <div className="font-medium text-[#E2E8F0]">{s.label}</div>
                <input
                  type="range"
                  min={s.min}
                  max={s.max}
                  step={s.step}
                  value={s.val}
                  onChange={(e) => s.set(Number(e.target.value))}
                  className="w-full"
                />
              </div>
            ))}
          </div>

          <button
            onClick={() => predictMut.mutate()}
            disabled={predictMut.isPending}
            className="w-full py-2 rounded-lg bg-gradient-to-r from-[#38BDF8] to-[#818CF8] text-[#0F172A] text-xs font-bold hover:opacity-95 inline-flex items-center justify-center gap-1.5"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {predictMut.isPending ? 'Predicting Drought Class...' : 'Run 1–3 Month Drought Prediction'}
          </button>

          {prediction && (
            <div className={`p-3 rounded-xl border ${predStyle.bg} ${predStyle.border} space-y-1.5 text-xs`}>
              <div className="flex items-center justify-between">
                <span className={`font-extrabold text-sm ${predStyle.text}`}>
                  {prediction.predicted_class}
                </span>
                <span className={`font-bold tabular-nums ${predStyle.text}`}>
                  {prediction.confidence_pct}% confidence
                </span>
              </div>
              <p className="text-[11px] leading-relaxed text-[#E2E8F0]">{prediction.advisory}</p>
            </div>
          )}
        </div>

        {/* Environmental Trends Chart (exact #38BDF8, #34D399, #A78BFA, #F472B6 colors) */}
        <div className="lg:col-span-2 glass-container border border-white/10 p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[#F8FAFC]">Environmental Trends ({district})</h2>
              <p className="text-xs text-[#94A3B8]">
                CHIRPS Rainfall, GLDAS Soil Moisture, MODIS NDVI &amp; Mean Temperature.
              </p>
            </div>
            <div className="inline-flex rounded-lg border border-white/10 bg-[#0F172A]/60 p-0.5 text-xs font-semibold">
              <button
                onClick={() => setTrendTab('rain_soil')}
                className={`px-3 py-1 rounded-md ${
                  trendTab === 'rain_soil' ? 'bg-[#38BDF8] text-[#0F172A]' : 'text-[#94A3B8] hover:text-[#F8FAFC]'
                }`}
              >
                Rainfall &amp; Soil Moisture
              </button>
              <button
                onClick={() => setTrendTab('ndvi_temp')}
                className={`px-3 py-1 rounded-md ${
                  trendTab === 'ndvi_temp' ? 'bg-[#38BDF8] text-[#0F172A]' : 'text-[#94A3B8] hover:text-[#F8FAFC]'
                }`}
              >
                NDVI &amp; Temp
              </button>
            </div>
          </div>

          <div className="h-72">
            {isLoading ? (
              <div className="h-full flex items-center justify-center text-xs text-[#94A3B8]">
                Loading drought telemetry...
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                {trendTab === 'rain_soil' ? (
                  <ComposedChart data={data?.timeseries || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} minTickGap={22} />
                    <YAxis yAxisId="left" tick={{ fontSize: 11 }} />
                    <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar yAxisId="left" dataKey="rainfall_mm" name="Rainfall (mm)" fill="#38BDF8" radius={[2, 2, 0, 0]} />
                    <Line
                      yAxisId="right"
                      type="monotone"
                      dataKey="soil_moisture_pct"
                      name="Soil Moisture x100"
                      stroke="#34D399"
                      strokeWidth={2.5}
                      dot={false}
                    />
                  </ComposedChart>
                ) : (
                  <ComposedChart data={data?.timeseries || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} minTickGap={22} />
                    <YAxis yAxisId="left" tick={{ fontSize: 11 }} />
                    <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Line
                      yAxisId="left"
                      type="monotone"
                      dataKey="ndvi"
                      name="NDVI"
                      stroke="#A78BFA"
                      strokeWidth={2.5}
                      dot={false}
                    />
                    <Line
                      yAxisId="right"
                      type="monotone"
                      dataKey="mean_temp_c"
                      name="Mean Temp (C)"
                      stroke="#F472B6"
                      strokeWidth={2}
                      dot={false}
                    />
                  </ComposedChart>
                )}
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      {/* Drought Severity Matrix + Class Distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 glass-container border border-white/10 p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[#F8FAFC]">
                Drought Severity Matrix ({data?.filters?.matrix_district || district})
              </h2>
              <p className="text-xs text-[#94A3B8]">
                Month × Year SPEI severity progression (`#34D399` · `#FBBF24` · `#FB923C` · `#EF4444`).
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5 text-[10px] font-bold">
              {['No Drought', 'Moderate', 'Severe', 'Extreme'].map((cls) => (
                <span key={cls} className={`px-2 py-0.5 rounded border ${CLASS_STYLE[cls].bg} ${CLASS_STYLE[cls].text} ${CLASS_STYLE[cls].border}`}>
                  {cls}
                </span>
              ))}
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-[11px] border-separate border-spacing-1">
              <thead>
                <tr>
                  <th className="text-left px-2 py-1 text-[#94A3B8]">Month</th>
                  {(data?.severity_matrix_years || []).map((yr: number) => (
                    <th key={yr} className="text-center px-1.5 py-1 font-bold text-[#F8FAFC]">
                      {yr}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(data?.severity_matrix || []).map((row: any) => (
                  <tr key={row.month}>
                    <td className="font-semibold text-[#E2E8F0] px-2 py-1">{row.month_label}</td>
                    {row.cells.map((cell: any) => {
                      const st = CLASS_STYLE[cell.drought_class] || CLASS_STYLE['No Data'];
                      return (
                        <td
                          key={`${row.month}-${cell.year}`}
                          title={`${row.month_label} ${cell.year}: ${cell.drought_class}`}
                          className={`text-center py-1 px-1 rounded font-bold border ${st.bg} ${st.text} ${st.border}`}
                        >
                          {st.short}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="glass-container border border-white/10 p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[#F8FAFC]">Drought Class Distribution</h2>
          <p className="text-xs text-[#94A3B8]">SPEI class frequencies across selected slice.</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.class_distribution || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                <XAxis dataKey="drought_class" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" name="Months" radius={[4, 4, 0, 0]}>
                  {(data?.class_distribution || []).map((entry: any) => (
                    <Cell
                      key={entry.drought_class}
                      fill={CLASS_STYLE[entry.drought_class]?.hex || '#38BDF8'}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Geographical Maharashtra District Map + District Leaderboard */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="glass-container border border-white/10 p-5 space-y-3">
          <div>
            <h2 className="text-sm font-semibold text-[#F8FAFC] flex items-center gap-1.5">
              <MapPin className="h-4 w-4 text-[#38BDF8]" /> Geographical Drought Risk Map (35 Districts)
            </h2>
            <p className="text-xs text-[#94A3B8]">Click any district marker to filter telemetry &amp; severity matrix.</p>
          </div>
          <div
            ref={mapContainerRef}
            className="w-full h-80 rounded-xl border border-white/10 overflow-hidden"
          />
        </div>

        <div className="glass-container border border-white/10 overflow-hidden">
          <div className="px-4 py-3 border-b border-white/10 bg-[#0F172A]/60 flex items-center justify-between">
            <span className="text-sm font-semibold text-[#F8FAFC]">District Drought Risk Ranking</span>
            {district !== 'All Districts' && (
              <button
                onClick={() => setDistrict('All Districts')}
                className="text-xs font-semibold text-[#38BDF8] hover:underline"
              >
                Show All Districts
              </button>
            )}
          </div>
          <div className="overflow-x-auto max-h-80">
            <table className="w-full text-xs text-left">
              <thead className="bg-[#0F172A]/80 border-b border-white/10 text-[#94A3B8] sticky top-0">
                <tr>
                  <th className="px-3 py-2 font-semibold">District</th>
                  <th className="px-3 py-2 font-semibold">Severe/Ext %</th>
                  <th className="px-3 py-2 font-semibold">Rain (mm)</th>
                  <th className="px-3 py-2 font-semibold">NDVI</th>
                  <th className="px-3 py-2 font-semibold">Latest Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.06]">
                {(data?.district_summary || []).map((d: any) => {
                  const st = CLASS_STYLE[d.latest_class] || CLASS_STYLE['No Drought'];
                  return (
                    <tr
                      key={d.district}
                      onClick={() => {
                        setDistrict(d.district);
                        setPredDistrict(d.district);
                      }}
                      className={`cursor-pointer hover:bg-white/[0.05] ${
                        district === d.district ? 'bg-[#38BDF8]/12' : ''
                      }`}
                    >
                      <td className="px-3 py-2 font-semibold text-[#F8FAFC]">{d.district}</td>
                      <td className="px-3 py-2 tabular-nums font-semibold text-[#FB923C]">{d.risk_pct}%</td>
                      <td className="px-3 py-2 tabular-nums text-[#CBD5E1]">{d.avg_rainfall_mm}</td>
                      <td className="px-3 py-2 tabular-nums text-[#CBD5E1]">{d.avg_ndvi}</td>
                      <td className="px-3 py-2">
                        <span className={`px-2 py-0.5 rounded border text-[10px] font-bold ${st.bg} ${st.text} ${st.border}`}>
                          {d.latest_class}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Model Comparison & Feature Importance (exact #38BDF8 & #A78BFA palette) */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="glass-container border border-white/10 p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[#F8FAFC]">Model Performance Comparison</h2>
          <p className="text-xs text-[#94A3B8]">
            XGBoost (96%), Random Forest SMOTE (94%), &amp; LSTM Time-Series (89%).
          </p>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.model_benchmarks || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                <XAxis dataKey="model" tick={{ fontSize: 11 }} />
                <YAxis domain={[0.75, 1.0]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="accuracy" name="Accuracy" fill="#38BDF8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="f1_score" name="F1-Score" fill="#A78BFA" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="glass-container border border-white/10 p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[#F8FAFC]">Feature Importance (XGBoost)</h2>
          <p className="text-xs text-[#94A3B8]">
            Soil Moisture (0-10cm) and NDVI Anomalies lead 1–3 month prediction.
          </p>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={[...(data?.feature_importance || [])].reverse()} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                <XAxis type="number" tick={{ fontSize: 10 }} />
                <YAxis dataKey="feature" type="category" width={150} tick={{ fontSize: 10 }} />
                <Tooltip />
                <Bar dataKey="importance" name="Importance" fill="#38BDF8" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Holdout Time-Series Agreement Audit Table */}
      {(data?.comparison_sample || []).length > 0 && (
        <div className="glass-container border border-white/10 overflow-hidden">
          <div className="px-4 py-3 border-b border-white/10 bg-[#0F172A]/60 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-semibold text-[#F8FAFC] text-sm">
              Model Ensemble Holdout Comparison (Time-Series Audit)
            </span>
            <div className="flex flex-wrap gap-2 font-semibold text-[#38BDF8]">
              <span>XGBoost Agree: {data.comparison_stats?.xgb_agreement_pct ?? '—'}%</span>
              <span>· RF Agree: {data.comparison_stats?.rf_agreement_pct ?? '—'}%</span>
              <span>· LSTM Full Acc: {data.comparison_stats?.lstm_full_accuracy_pct ?? '—'}%</span>
            </div>
          </div>
          <div className="overflow-x-auto max-h-64">
            <table className="w-full text-xs text-left">
              <thead className="bg-[#0F172A]/80 border-b border-white/10 text-[#94A3B8] sticky top-0">
                <tr>
                  <th className="px-4 py-2">Date</th>
                  <th className="px-4 py-2">True SPEI Class</th>
                  <th className="px-4 py-2">XGBoost</th>
                  <th className="px-4 py-2">Random Forest</th>
                  <th className="px-4 py-2">LSTM</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.06]">
                {(data.comparison_sample as any[]).map((r, idx) => (
                  <tr key={`${r.date}-${idx}`} className="hover:bg-white/[0.04]">
                    <td className="px-4 py-2 tabular-nums font-medium">{r.date}</td>
                    <td className="px-4 py-2 font-bold text-[#38BDF8]">{r.true_label}</td>
                    <td className="px-4 py-2">{r.xgb_pred}</td>
                    <td className="px-4 py-2">{r.rf_pred}</td>
                    <td className="px-4 py-2">{r.lstm_pred}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
