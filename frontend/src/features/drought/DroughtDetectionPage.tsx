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

const CLASS_STYLE: Record<
  string,
  { bg: string; text: string; border: string; hex: string; short: string }
> = {
  'No Drought': {
    bg: 'bg-[#ECFDF5]',
    text: 'text-[#047857]',
    border: 'border-[#A7F3D0]',
    hex: '#10B981',
    short: 'NONE',
  },
  Moderate: {
    bg: 'bg-[#FFF7ED]',
    text: 'text-[#C2410C]',
    border: 'border-[#FED7AA]',
    hex: '#F59E0B',
    short: 'MOD',
  },
  Severe: {
    bg: 'bg-[#FDF2F8]',
    text: 'text-[#BE185D]',
    border: 'border-[#FBCFE8]',
    hex: '#EC4899',
    short: 'SEV',
  },
  Extreme: {
    bg: 'bg-[#FFF1F2]',
    text: 'text-[#BE123C]',
    border: 'border-[#FECDD3]',
    hex: '#EF4444',
    short: 'EXT',
  },
  'No Data': {
    bg: 'bg-[#FDF7F9]',
    text: 'text-[#8C858E]',
    border: 'border-[#ECE2E7]',
    hex: '#D1D5DB',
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
        color: isSelected ? '#8B5CF6' : '#111116',
        weight: isSelected ? 3 : 1.5,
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
      {/* Header Card */}
      <div className="bg-white border border-[#ECE2E7] rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 px-3 py-0.5 rounded-full bg-[#0E0E12] text-white text-[10px] font-bold uppercase tracking-wider mb-1.5">
            <Sparkles className="h-3 w-3 text-[#F472B6]" /> Multi-Source Drought ML
          </div>
          <h1 className="text-xl font-extrabold text-[#111116]">
            <span className="livo-gradient-text">Maharashtra</span> Drought Prediction System
          </h1>
          <p className="text-xs text-[#6B6670] mt-0.5">
            CHIRPS Rainfall, MODIS NDVI/ET &amp; GLDAS Soil Moisture across 35 districts (Chronological XGBoost · RF · LSTM).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            value={district}
            onChange={(e) => {
              setDistrict(e.target.value);
              if (e.target.value !== 'All Districts') setPredDistrict(e.target.value);
            }}
            className="px-3 py-2 rounded-full border border-[#ECE2E7] font-semibold"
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
            className="px-3 py-2 rounded-full border border-[#ECE2E7] font-medium"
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
            className="px-3 py-2 rounded-full border border-[#ECE2E7] font-medium"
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
            className="livo-gradient-btn inline-flex items-center gap-1.5 px-4 py-2 rounded-full font-semibold"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            Streamlit App (:8502)
          </a>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-2xl bg-[#FFF1F2] border border-[#FECDD3] text-xs text-[#BE123C]">
          Failed to load drought detection datasets: {(error as Error).message}
        </div>
      )}

      {/* 4 Livo KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="aqua-pop-card gsap-pop p-4 border-t-2 border-t-[#8B5CF6]">
          <div className="flex items-center justify-between text-xs text-[#6B6670]">
            <span>Avg Rainfall (mm)</span>
            <CloudRain className="h-4 w-4 text-[#8B5CF6]" />
          </div>
          <div className="text-2xl font-extrabold text-[#111116] mt-1.5 tabular-nums">
            <AnimatedNumber value={kpis.avg_rainfall_mm} decimals={1} />
          </div>
          <div className="text-[11px] text-[#8C858E] mt-1">CHIRPS monthly mean</div>
        </div>

        <div className="aqua-pop-card gsap-pop p-4 border-t-2 border-t-[#10B981]">
          <div className="flex items-center justify-between text-xs text-[#6B6670]">
            <span>Avg Soil Moisture (0–10cm)</span>
            <Sprout className="h-4 w-4 text-[#10B981]" />
          </div>
          <div className="text-2xl font-extrabold text-[#047857] mt-1.5 tabular-nums">
            <AnimatedNumber value={kpis.avg_soil_moisture} decimals={3} />
          </div>
          <div className="text-[11px] text-[#8C858E] mt-1">GLDAS root-zone predictor</div>
        </div>

        <div className="aqua-pop-card gsap-pop p-4 border-t-2 border-t-[#EC4899]">
          <div className="flex items-center justify-between text-xs text-[#6B6670]">
            <span>Avg NDVI (MODIS)</span>
            <ThermometerSun className="h-4 w-4 text-[#EC4899]" />
          </div>
          <div className="text-2xl font-extrabold text-[#111116] mt-1.5 tabular-nums">
            <AnimatedNumber value={kpis.avg_ndvi} decimals={3} />
          </div>
          <div className="text-[11px] text-[#8C858E] mt-1">Mean Temp: {kpis.avg_temp_c ?? '—'} °C</div>
        </div>

        <div className="aqua-pop-card gsap-pop p-4 border-t-2 border-t-[#F97316]">
          <div className="flex items-center justify-between text-xs text-[#6B6670]">
            <span>Extreme / Severe Events</span>
            <Flame className="h-4 w-4 text-[#F97316]" />
          </div>
          <div className="text-2xl font-extrabold livo-gradient-text mt-1.5 tabular-nums">
            <AnimatedNumber value={kpis.severe_extreme_instances} />
          </div>
          <div className="text-[11px] text-[#8C858E] mt-1">
            {kpis.severe_extreme_pct ?? 0}% of {kpis.total_observations ?? 0} months
          </div>
        </div>
      </div>

      {/* Live Predictor + Environmental Trends */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="bg-white border border-[#ECE2E7] rounded-2xl p-5 space-y-3.5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-[#111116] flex items-center gap-2">
              <Sliders className="h-4 w-4 text-[#EC4899]" /> Live Drought Severity Predictor
            </h2>
            <span className="text-[10px] font-bold uppercase px-2.5 py-0.5 rounded-full bg-[#0E0E12] text-white">
              Live RF
            </span>
          </div>

          <div className="grid grid-cols-2 gap-2.5 text-xs">
            <div>
              <label className="block text-[#6B6670] font-medium mb-1">District</label>
              <select
                value={predDistrict}
                onChange={(e) => setPredDistrict(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-xl border text-xs"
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
              <label className="block text-[#6B6670] font-medium mb-1">Month (1–12)</label>
              <input
                type="number"
                min={1}
                max={12}
                value={predMonth}
                onChange={(e) => setPredMonth(Number(e.target.value))}
                className="w-full px-2.5 py-1.5 rounded-xl border text-xs"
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
                <div className="font-medium text-[#322F37]">{s.label}</div>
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
            className="w-full py-2.5 rounded-2xl livo-gradient-btn text-xs font-semibold inline-flex items-center justify-center gap-1.5"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {predictMut.isPending ? 'Predicting Drought Class...' : 'Run 1–3 Month Drought Prediction'}
          </button>

          {prediction && (
            <div className={`p-3 rounded-2xl border ${predStyle.bg} ${predStyle.border} space-y-1.5 text-xs`}>
              <div className="flex items-center justify-between">
                <span className={`font-extrabold text-sm ${predStyle.text}`}>
                  {prediction.predicted_class}
                </span>
                <span className={`font-bold tabular-nums ${predStyle.text}`}>
                  {prediction.confidence_pct}% confidence
                </span>
              </div>
              <p className="text-[11px] leading-relaxed text-[#322F37]">{prediction.advisory}</p>
            </div>
          )}
        </div>

        {/* Environmental Trends */}
        <div className="lg:col-span-2 bg-white border border-[#ECE2E7] rounded-2xl p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-[#111116]">Environmental Trends ({district})</h2>
              <p className="text-xs text-[#6B6670]">
                CHIRPS Rainfall, GLDAS Soil Moisture, MODIS NDVI &amp; Mean Temperature.
              </p>
            </div>
            <div className="inline-flex rounded-full border border-[#ECE2E7] bg-[#FDF7F9] p-1 text-xs font-semibold">
              <button
                onClick={() => setTrendTab('rain_soil')}
                className={`px-3 py-1 rounded-full transition-colors ${
                  trendTab === 'rain_soil' ? 'bg-[#0E0E12] text-white' : 'text-[#6B6670] hover:text-[#111116]'
                }`}
              >
                Rainfall &amp; Soil Moisture
              </button>
              <button
                onClick={() => setTrendTab('ndvi_temp')}
                className={`px-3 py-1 rounded-full transition-colors ${
                  trendTab === 'ndvi_temp' ? 'bg-[#0E0E12] text-white' : 'text-[#6B6670] hover:text-[#111116]'
                }`}
              >
                NDVI &amp; Temp
              </button>
            </div>
          </div>

          <div className="h-72">
            {isLoading ? (
              <div className="h-full flex items-center justify-center text-xs text-[#6B6670]">
                Loading drought telemetry...
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                {trendTab === 'rain_soil' ? (
                  <ComposedChart data={data?.timeseries || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#EFE6EB" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} minTickGap={22} />
                    <YAxis yAxisId="left" tick={{ fontSize: 11 }} />
                    <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar yAxisId="left" dataKey="rainfall_mm" name="Rainfall (mm)" fill="#8B5CF6" radius={[4, 4, 0, 0]} />
                    <Line
                      yAxisId="right"
                      type="monotone"
                      dataKey="soil_moisture_pct"
                      name="Soil Moisture x100"
                      stroke="#10B981"
                      strokeWidth={2.5}
                      dot={false}
                    />
                  </ComposedChart>
                ) : (
                  <ComposedChart data={data?.timeseries || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#EFE6EB" />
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
                      stroke="#EC4899"
                      strokeWidth={2.5}
                      dot={false}
                    />
                    <Line
                      yAxisId="right"
                      type="monotone"
                      dataKey="mean_temp_c"
                      name="Mean Temp (C)"
                      stroke="#F97316"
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

      {/* Severity Matrix + Class Distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 bg-white border border-[#ECE2E7] rounded-2xl p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-[#111116]">
                Drought Severity Matrix ({data?.filters?.matrix_district || district})
              </h2>
              <p className="text-xs text-[#6B6670]">Month × Year SPEI drought progression.</p>
            </div>
            <div className="flex flex-wrap gap-1.5 text-[10px] font-bold">
              {['No Drought', 'Moderate', 'Severe', 'Extreme'].map((cls) => (
                <span key={cls} className={`px-2.5 py-0.5 rounded-full border ${CLASS_STYLE[cls].bg} ${CLASS_STYLE[cls].text} ${CLASS_STYLE[cls].border}`}>
                  {cls}
                </span>
              ))}
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-[11px] border-separate border-spacing-1">
              <thead>
                <tr>
                  <th className="text-left px-2 py-1 text-[#6B6670]">Month</th>
                  {(data?.severity_matrix_years || []).map((yr: number) => (
                    <th key={yr} className="text-center px-1.5 py-1 font-bold text-[#111116]">
                      {yr}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(data?.severity_matrix || []).map((row: any) => (
                  <tr key={row.month}>
                    <td className="font-semibold text-[#111116] px-2 py-1">{row.month_label}</td>
                    {row.cells.map((cell: any) => {
                      const st = CLASS_STYLE[cell.drought_class] || CLASS_STYLE['No Data'];
                      return (
                        <td
                          key={`${row.month}-${cell.year}`}
                          title={`${row.month_label} ${cell.year}: ${cell.drought_class}`}
                          className={`text-center py-1 px-1 rounded-md font-bold border ${st.bg} ${st.text} ${st.border}`}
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

        <div className="bg-white border border-[#ECE2E7] rounded-2xl p-5 space-y-3">
          <h2 className="text-sm font-bold text-[#111116]">Drought Class Distribution</h2>
          <p className="text-xs text-[#6B6670]">SPEI class frequencies across selected slice.</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.class_distribution || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#EFE6EB" />
                <XAxis dataKey="drought_class" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" name="Months" radius={[6, 6, 0, 0]}>
                  {(data?.class_distribution || []).map((entry: any) => (
                    <Cell
                      key={entry.drought_class}
                      fill={CLASS_STYLE[entry.drought_class]?.hex || '#8B5CF6'}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Geographical Map + District Leaderboard */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white border border-[#ECE2E7] rounded-2xl p-5 space-y-3">
          <div>
            <h2 className="text-sm font-bold text-[#111116] flex items-center gap-1.5">
              <MapPin className="h-4 w-4 text-[#EC4899]" /> Geographical Drought Risk Map (35 Districts)
            </h2>
            <p className="text-xs text-[#6B6670]">Click any district marker to filter telemetry &amp; severity matrix.</p>
          </div>
          <div
            ref={mapContainerRef}
            className="w-full h-80 rounded-2xl border border-[#ECE2E7] overflow-hidden"
          />
        </div>

        <div className="bg-white border border-[#ECE2E7] rounded-2xl overflow-hidden">
          <div className="px-4 py-3 border-b border-[#ECE2E7] bg-[#FDF7F9] flex items-center justify-between">
            <span className="text-sm font-bold text-[#111116]">District Drought Risk Ranking</span>
            {district !== 'All Districts' && (
              <button
                onClick={() => setDistrict('All Districts')}
                className="text-xs font-semibold livo-gradient-text hover:underline"
              >
                Show All Districts
              </button>
            )}
          </div>
          <div className="overflow-x-auto max-h-80">
            <table className="w-full text-xs text-left">
              <thead className="bg-[#FDF7F9] border-b border-[#ECE2E7] text-[#6B6670] sticky top-0">
                <tr>
                  <th className="px-3 py-2 font-semibold">District</th>
                  <th className="px-3 py-2 font-semibold">Severe/Ext %</th>
                  <th className="px-3 py-2 font-semibold">Rain (mm)</th>
                  <th className="px-3 py-2 font-semibold">NDVI</th>
                  <th className="px-3 py-2 font-semibold">Latest Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F3EAEE]">
                {(data?.district_summary || []).map((d: any) => {
                  const st = CLASS_STYLE[d.latest_class] || CLASS_STYLE['No Drought'];
                  return (
                    <tr
                      key={d.district}
                      onClick={() => {
                        setDistrict(d.district);
                        setPredDistrict(d.district);
                      }}
                      className={`cursor-pointer hover:bg-[#FDF7F9] ${
                        district === d.district ? 'bg-[#F5F3FF]' : ''
                      }`}
                    >
                      <td className="px-3 py-2 font-bold text-[#111116]">{d.district}</td>
                      <td className="px-3 py-2 tabular-nums font-semibold text-[#C2410C]">{d.risk_pct}%</td>
                      <td className="px-3 py-2 tabular-nums text-[#524E57]">{d.avg_rainfall_mm}</td>
                      <td className="px-3 py-2 tabular-nums text-[#524E57]">{d.avg_ndvi}</td>
                      <td className="px-3 py-2">
                        <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${st.bg} ${st.text} ${st.border}`}>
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

      {/* Model Performance & Feature Importance */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white border border-[#ECE2E7] rounded-2xl p-5 space-y-3">
          <h2 className="text-sm font-bold text-[#111116]">Model Performance Comparison</h2>
          <p className="text-xs text-[#6B6670]">
            XGBoost (96%), Random Forest SMOTE (94%), &amp; LSTM Time-Series (89%).
          </p>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.model_benchmarks || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#EFE6EB" />
                <XAxis dataKey="model" tick={{ fontSize: 11 }} />
                <YAxis domain={[0.75, 1.0]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="accuracy" name="Accuracy" fill="#8B5CF6" radius={[6, 6, 0, 0]} />
                <Bar dataKey="f1_score" name="F1-Score" fill="#EC4899" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white border border-[#ECE2E7] rounded-2xl p-5 space-y-3">
          <h2 className="text-sm font-bold text-[#111116]">Feature Importance (XGBoost)</h2>
          <p className="text-xs text-[#6B6670]">
            Soil Moisture (0-10cm) and NDVI Anomalies lead 1–3 month prediction.
          </p>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={[...(data?.feature_importance || [])].reverse()} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#EFE6EB" />
                <XAxis type="number" tick={{ fontSize: 10 }} />
                <YAxis dataKey="feature" type="category" width={150} tick={{ fontSize: 10 }} />
                <Tooltip />
                <Bar dataKey="importance" name="Importance" fill="#F97316" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Holdout Comparison Table */}
      {(data?.comparison_sample || []).length > 0 && (
        <div className="bg-white border border-[#ECE2E7] rounded-2xl overflow-hidden">
          <div className="px-4 py-3 border-b border-[#ECE2E7] bg-[#FDF7F9] flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-bold text-[#111116] text-sm">
              Model Ensemble Holdout Comparison (Time-Series Audit)
            </span>
            <div className="flex flex-wrap gap-2 font-semibold livo-gradient-text">
              <span>XGBoost Agree: {data.comparison_stats?.xgb_agreement_pct ?? '—'}%</span>
              <span>· RF Agree: {data.comparison_stats?.rf_agreement_pct ?? '—'}%</span>
              <span>· LSTM Full Acc: {data.comparison_stats?.lstm_full_accuracy_pct ?? '—'}%</span>
            </div>
          </div>
          <div className="overflow-x-auto max-h-64">
            <table className="w-full text-xs text-left">
              <thead className="bg-[#FDF7F9] border-b border-[#ECE2E7] text-[#6B6670] sticky top-0">
                <tr>
                  <th className="px-4 py-2">Date</th>
                  <th className="px-4 py-2">True SPEI Class</th>
                  <th className="px-4 py-2">XGBoost</th>
                  <th className="px-4 py-2">Random Forest</th>
                  <th className="px-4 py-2">LSTM</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F3EAEE]">
                {(data.comparison_sample as any[]).map((r, idx) => (
                  <tr key={`${r.date}-${idx}`} className="hover:bg-[#FDF7F9]">
                    <td className="px-4 py-2 tabular-nums font-medium">{r.date}</td>
                    <td className="px-4 py-2 font-bold text-[#8B5CF6]">{r.true_label}</td>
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
