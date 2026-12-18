import React, { useEffect, useMemo, useRef, useState } from 'react';
import L from 'leaflet';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertCircle,
  CalendarClock,
  CloudRain,
  Compass,
  Droplets,
  Languages,
  Layers,
  MapPin,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Sprout,
} from 'lucide-react';
import { AnimatedNumber } from '../../components/AnimatedNumber';
import { apiFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import { riskStyleFor, VIDARBHA_HORIZONS } from './jalrakshakTheme';
import {
  feature as FeatureDroughtControl,
  buildWaterBodyPopupHtml,
  buildWaterBodyTooltipHtml,
  computeDistrictDayState,
  shrinkLatLngPolygon,
  type WaterBodyType,
} from './feature';

interface WaterLayerEntry {
  layer: L.Polygon | L.Polyline;
  isPoly: boolean;
  origRings?: L.LatLngExpression[][];
  centroid?: [number, number];
  name: string;
  waterType: WaterBodyType;
  districtName: string;
  metaLabel: string;
  minZoom: number;
  shouldShrink: boolean;
}

/* -------------------------------------------------------------------------- */
/* Page 1: Regional Overview (11 Vidarbha Districts Map & Intelligence Desk)  */
/* -------------------------------------------------------------------------- */

export const VidarbhaOverviewPage: React.FC = () => {
  const { setActivePage } = useAppStore();
  const [horizonDays, setHorizonDays] = useState<number>(30);
  const [selectedDistrict, setSelectedDistrict] = useState<string>('Yavatmal');
  const [focusedDistrict, setFocusedDistrict] = useState<string>('ALL');
  const [currentDay, setCurrentDay] = useState<number>(0);
  const [isSimPlaying, setIsSimPlaying] = useState<boolean>(false);
  const [mapZoom, setMapZoom] = useState<number>(7.4);
  const mapRef = useRef<HTMLDivElement>(null);
  const leafletMapRef = useRef<L.Map | null>(null);
  const canvasRendererRef = useRef<L.Canvas | null>(null);
  const districtBorderGroupRef = useRef<L.LayerGroup | null>(null);
  const waterGroupRef = useRef<L.LayerGroup | null>(null);
  const districtBorderLayersRef = useRef<Map<string, L.GeoJSON>>(new Map());
  const waterLayersRef = useRef<WaterLayerEntry[]>([]);

  const { data: overview, isLoading } = useQuery({
    queryKey: ['jalrakshak-overview', horizonDays],
    queryFn: () => apiFetch<any>(`/jalrakshak/overview?horizon_days=${horizonDays}`),
  });

  const { data: districtsGeoJson } = useQuery({
    queryKey: ['vidarbha-districts-geojson'],
    queryFn: async () => {
      const r = await fetch('/data/vidarbha_districts.geojson');
      if (!r.ok) throw new Error('Failed to load districts geojson');
      return r.json();
    },
    staleTime: Infinity,
  });

  const { data: waterGeoJson } = useQuery({
    queryKey: ['vidarbha-water-geojson'],
    queryFn: async () => {
      const r = await fetch('/data/vidarbha_water_bodies.geojson');
      if (!r.ok) throw new Error('Failed to load water bodies geojson');
      return r.json();
    },
    staleTime: Infinity,
  });

  const districts: any[] = overview?.districts || [];
  const districtByName = useMemo(() => {
    const m = new Map<string, any>();
    districts.forEach((d) => m.set(d.name, d));
    return m;
  }, [districts]);

  const waterStats = useMemo(() => {
    const feats: any[] = waterGeoJson?.features || [];
    const rivers = feats.filter((f) => f.properties?.waterType === 'river').length;
    return { total: feats.length, rivers, polygons: feats.length - rivers };
  }, [waterGeoJson]);

  const activeDist = districts.find((d) => d.name === selectedDistrict) || districts[0];

  const stats = useMemo(() => {
    const withFc = districts.filter((d) => d.forecast && d.forecast.data_sufficiency_status === 'SUFFICIENT');
    const meanProb = withFc.length
      ? Math.round((withFc.reduce((acc, d) => acc + d.forecast.probability * 100, 0) / withFc.length) * 10) / 10
      : 0;
    const rainVals = districts.map((d) => d.rain_30d_mm).filter((v) => v != null);
    const meanRain = rainVals.length ? Math.round((rainVals.reduce((a, b) => a + b, 0) / rainVals.length) * 10) / 10 : null;
    const totalStations = districts.reduce((acc, d) => acc + (d.station_count || 0), 0);
    const highCount = districts.filter((d) => ['High Risk', 'Severe Risk'].includes(d.forecast?.risk_category)).length;
    const syncedSrc = (overview?.sources || []).filter((s: any) => s.status === 'SYNCED').length;
    return { meanProb, meanRain, totalStations, highCount, syncedSrc };
  }, [districts, overview]);

  useEffect(() => {
    const el = mapRef.current;
    if (!el || leafletMapRef.current) return;
    const map = L.map(el, { zoomControl: true, preferCanvas: true }).setView([20.62, 78.35], 7.4);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
    }).addTo(map);

    canvasRendererRef.current = L.canvas({ padding: 0.4 });
    districtBorderGroupRef.current = L.layerGroup().addTo(map);
    waterGroupRef.current = L.layerGroup().addTo(map);
    leafletMapRef.current = map;

    const onZoom = () => setMapZoom(map.getZoom());
    map.on('zoomend', onZoom);

    return () => {
      map.off('zoomend', onZoom);
      map.remove();
      leafletMapRef.current = null;
      canvasRendererRef.current = null;
    };
  }, []);

  // 1. Render transparent 11 Vidarbha district outlines (no land tinting)
  useEffect(() => {
    const borderGrp = districtBorderGroupRef.current;
    if (!borderGrp || !districtsGeoJson?.features) return;
    borderGrp.clearLayers();
    districtBorderLayersRef.current.clear();

    districtsGeoJson.features.forEach((feat: any) => {
      const distName = feat.properties?.district;
      const isFocused = focusedDistrict === distName || selectedDistrict === distName;
      const layer = L.geoJSON(feat, {
        style: {
          color: isFocused ? '#0F172A' : '#64748b',
          weight: isFocused ? 2.4 : 1.2,
          dashArray: isFocused ? undefined : '4 4',
          opacity: isFocused ? 0.9 : 0.6,
          fill: false,
          fillOpacity: 0,
        },
        onEachFeature: (_f, lyr) => {
          lyr.on('click', () => {
            if (distName) {
              setSelectedDistrict(distName);
              setFocusedDistrict(distName);
            }
          });
        },
      });
      layer.addTo(borderGrp);
      if (distName) districtBorderLayersRef.current.set(distName, layer);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [districtsGeoJson]);

  // Update transparent district border highlight cleanly without recreating geometry
  useEffect(() => {
    districtBorderLayersRef.current.forEach((lyr, distName) => {
      const isFocused = focusedDistrict === distName || selectedDistrict === distName;
      lyr.setStyle({
        color: isFocused ? '#0F172A' : '#64748b',
        weight: isFocused ? 2.4 : 1.2,
        dashArray: isFocused ? undefined : '4 4',
        opacity: isFocused ? 0.9 : 0.6,
        fill: false,
        fillOpacity: 0,
      });
    });
  }, [focusedDistrict, selectedDistrict]);

  // 2. Render real OSM lakes, ponds, reservoirs & rivers onto Canvas once GeoJSON + overview load
  useEffect(() => {
    const waterGrp = waterGroupRef.current;
    const renderer = canvasRendererRef.current;
    if (!waterGrp || !renderer || !waterGeoJson?.features || !districts.length) return;

    waterGrp.clearLayers();
    waterLayersRef.current = [];

    const toLatLngRing = (ring: number[][]): L.LatLngTuple[] =>
      ring.map(([lon, lat]) => [lat, lon] as L.LatLngTuple);

    waterGeoJson.features.forEach((feat: any) => {
      const props = feat.properties || {};
      const geom = feat.geometry;
      if (!geom) return;

      const distName = String(props.district || 'Nagpur');
      const distObj = districtByName.get(distName);
      if (!distObj) return;

      const waterType = (props.waterType || 'lake') as WaterBodyType;
      const waterName = String(props.name || 'Unnamed Water Body');
      const areaSqKm = props.areaSqKm != null ? Number(props.areaSqKm) : undefined;
      const lengthKm = props.lengthKm != null ? Number(props.lengthKm) : undefined;
      const metaLabel =
        areaSqKm != null ? `${areaSqKm} km²` : lengthKm != null ? `${lengthKm} km` : '';
      const minZoom = Number(props.minZoom || 7);

      const effDay = focusedDistrict === 'ALL' || focusedDistrict === distName ? currentDay : 0;
      const initVis = computeDistrictDayState(distObj, effDay, waterType);

      if (geom.type === 'Polygon' || geom.type === 'MultiPolygon') {
        const ringsList: L.LatLngExpression[][] =
          geom.type === 'Polygon'
            ? geom.coordinates.map(toLatLngRing)
            : geom.coordinates[0].map(toLatLngRing);
        if (!ringsList.length || !ringsList[0].length) return;

        // Compute centroid of outer ring for smooth inward shoreline contraction
        const outer = ringsList[0] as L.LatLngTuple[];
        const cLat = outer.reduce((s, p) => s + p[0], 0) / outer.length;
        const cLon = outer.reduce((s, p) => s + p[1], 0) / outer.length;

        // Dashed full-capacity reference shoreline for significant reservoirs/lakes
        if (areaSqKm != null && areaSqKm >= 0.35) {
          L.polygon(ringsList, {
            renderer,
            color: '#38BDF8',
            weight: 1.0,
            dashArray: '3 3',
            fill: false,
            fillOpacity: 0,
            interactive: false,
          }).addTo(waterGrp);
        }

        const shouldShrink = (areaSqKm ?? 0) >= 0.12;
        const initRings = shouldShrink
          ? shrinkLatLngPolygon(ringsList, [cLat, cLon], initVis.shrinkScale)
          : ringsList;
        const hiddenByZoom = minZoom >= 9 && mapZoom < 8.4;

        const poly = L.polygon(initRings, {
          renderer,
          color: initVis.borderColor,
          weight: 1.2,
          opacity: hiddenByZoom ? 0 : initVis.strokeOpacity,
          fillColor: initVis.fillColor,
          fillOpacity: hiddenByZoom ? 0 : initVis.fillOpacity,
          interactive: !hiddenByZoom,
        });

        poly.bindTooltip(buildWaterBodyTooltipHtml(waterName, waterType, distName, initVis), {
          direction: 'top',
          sticky: true,
          opacity: 0.96,
        });
        poly.bindPopup(
          buildWaterBodyPopupHtml(waterName, waterType, distName, initVis, metaLabel)
        );
        poly.on('click', () => {
          setSelectedDistrict(distName);
          setFocusedDistrict(distName);
        });
        poly.addTo(waterGrp);

        waterLayersRef.current.push({
          layer: poly,
          isPoly: true,
          origRings: ringsList,
          centroid: [cLat, cLon],
          name: waterName,
          waterType,
          districtName: distName,
          metaLabel,
          minZoom,
          shouldShrink,
        });
      } else if (geom.type === 'LineString' || geom.type === 'MultiLineString') {
        const lines: L.LatLngExpression[][] =
          geom.type === 'LineString'
            ? [toLatLngRing(geom.coordinates)]
            : geom.coordinates.map(toLatLngRing);

        const river = L.polyline(lines.length === 1 ? lines[0] : (lines as any), {
          renderer,
          color: initVis.fillColor,
          weight: initVis.riverWeight,
          opacity: initVis.strokeOpacity,
          lineCap: 'round',
          lineJoin: 'round',
        });

        river.bindTooltip(buildWaterBodyTooltipHtml(waterName, 'river', distName, initVis), {
          direction: 'top',
          sticky: true,
          opacity: 0.96,
        });
        river.bindPopup(
          buildWaterBodyPopupHtml(waterName, 'river', distName, initVis, metaLabel)
        );
        river.on('click', () => {
          setSelectedDistrict(distName);
          setFocusedDistrict(distName);
        });
        river.addTo(waterGrp);

        waterLayersRef.current.push({
          layer: river,
          isPoly: false,
          name: waterName,
          waterType: 'river',
          districtName: distName,
          metaLabel,
          minZoom,
          shouldShrink: false,
        });
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [waterGeoJson, districts, horizonDays]);

  // 3. Smoothly update all real water bodies in place via Canvas refs on Day/Focus/Zoom change
  useEffect(() => {
    waterLayersRef.current.forEach((entry) => {
      const distObj = districtByName.get(entry.districtName);
      if (!distObj) return;

      const isIsolatedOther =
        focusedDistrict !== 'ALL' && focusedDistrict !== entry.districtName;
      const effDay = isIsolatedOther ? 0 : currentDay;
      const vis = computeDistrictDayState(distObj, effDay, entry.waterType);
      const hiddenByZoom = entry.minZoom >= 9 && mapZoom < 8.4;

      if (entry.isPoly && entry.origRings && entry.centroid) {
        const poly = entry.layer as L.Polygon;
        if (!hiddenByZoom && (entry.shouldShrink || focusedDistrict === entry.districtName)) {
          poly.setLatLngs(shrinkLatLngPolygon(entry.origRings, entry.centroid, vis.shrinkScale));
        }
        poly.setStyle({
          color: vis.borderColor,
          weight: focusedDistrict === entry.districtName ? 1.5 : 1.0,
          opacity: hiddenByZoom ? 0 : isIsolatedOther ? 0.35 : vis.strokeOpacity,
          fillColor: vis.fillColor,
          fillOpacity: hiddenByZoom ? 0 : isIsolatedOther ? 0.25 : vis.fillOpacity,
        });
      } else {
        const river = entry.layer as L.Polyline;
        river.setStyle({
          color: vis.fillColor,
          weight: vis.riverWeight,
          opacity: hiddenByZoom ? 0 : isIsolatedOther ? 0.32 : vis.strokeOpacity,
        });
      }

      entry.layer.setTooltipContent(
        buildWaterBodyTooltipHtml(entry.name, entry.waterType, entry.districtName, vis)
      );
      entry.layer.setPopupContent(
        buildWaterBodyPopupHtml(entry.name, entry.waterType, entry.districtName, vis, entry.metaLabel)
      );
    });
  }, [currentDay, focusedDistrict, districtByName, mapZoom]);

  const activeSimTier = useMemo(() => {
    if (!districts.length) return 'low';
    if (focusedDistrict !== 'ALL') {
      const d = districts.find((x) => x.name === focusedDistrict);
      if (d) return computeDistrictDayState(d, currentDay, 'lake').tierKey;
    }
    const avgRes =
      districts.reduce(
        (acc, d) => acc + computeDistrictDayState(d, currentDay, 'lake').currentReservePct,
        0
      ) / districts.length;
    if (avgRes < 22) return 'extreme';
    if (avgRes < 42) return 'high';
    if (avgRes < 62) return 'moderate';
    return 'low';
  }, [districts, currentDay, focusedDistrict]);

  return (
    <div className="space-y-6">
      {/* Hero Banner */}
      <div className="livo-card p-6 md:p-7 bg-gradient-to-br from-white via-[#FFF7FA] to-[#FDF2F5]">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#FDF2F5] border border-[#FBCFE8] text-[11px] font-semibold text-[#9D174D] mb-2">
              <Sparkles className="w-3.5 h-3.5 text-[#EC4899]" />
              VIDARBHA JALRAKSHAK · 11-DISTRICT DROUGHT EARLY WARNING
            </div>
            <h1 className="text-2xl md:text-3xl font-extrabold tracking-tight text-[#0E0E12]">
              Vidarbha Regional Drought Overview
            </h1>
            <p className="text-sm text-[#52525B] mt-1 max-w-2xl">
              Live calibrated meteorological, agricultural & groundwater forecasts across Amravati and Nagpur Divisions with real spatial-resolution transparency.
            </p>
          </div>
          <div className="flex items-center gap-2 bg-white border border-[#FCE7F3] rounded-2xl p-1.5 shadow-sm">
            {[30, 60, 90].map((h) => (
              <button
                key={h}
                onClick={() => setHorizonDays(h)}
                className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
                  horizonDays === h
                    ? 'bg-gradient-to-r from-[#8B5CF6] via-[#EC4899] to-[#F97316] text-white shadow-sm'
                    : 'text-[#52525B] hover:bg-[#FDF2F5]'
                }`}
              >
                {h}-Day Outlook
              </button>
            ))}
          </div>
        </div>

        {/* KPI Cards */}
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-4 mt-6">
          <div className="rounded-2xl bg-white border border-[#FCE7F3] p-4">
            <p className="text-xs font-medium text-[#71717A]">Mean {horizonDays}d Risk</p>
            <p className="text-2xl font-extrabold text-[#0E0E12] mt-1">
              <AnimatedNumber value={stats.meanProb} decimals={1} suffix="%" />
            </p>
            <p className="text-[11px] text-[#52525B] mt-1">Composite ML probability</p>
          </div>
          <div className="rounded-2xl bg-white border border-[#FCE7F3] p-4">
            <p className="text-xs font-medium text-[#71717A]">High / Severe Districts</p>
            <p className="text-2xl font-extrabold text-[#BE123C] mt-1">{stats.highCount} / 11</p>
            <p className="text-[11px] text-[#52525B] mt-1">Active early warnings: {overview?.active_alert_count ?? 0}</p>
          </div>
          <div className="rounded-2xl bg-white border border-[#FCE7F3] p-4">
            <p className="text-xs font-medium text-[#71717A]">Regional 30d Rain Avg</p>
            <p className="text-2xl font-extrabold text-[#0E0E12] mt-1">
              {stats.meanRain != null ? `${stats.meanRain} mm` : '—'}
            </p>
            <p className="text-[11px] text-[#52525B] mt-1">CHIRPS / NASA POWER / ERA5</p>
          </div>
          <div className="rounded-2xl bg-white border border-[#FCE7F3] p-4">
            <p className="text-xs font-medium text-[#71717A]">DWLR Stations Verified</p>
            <p className="text-2xl font-extrabold text-[#0E0E12] mt-1">{stats.totalStations}</p>
            <p className="text-[11px] text-[#52525B] mt-1">Nagpur, Wardha & Amravati</p>
          </div>
          <div className="rounded-2xl bg-white border border-[#FCE7F3] p-4">
            <p className="text-xs font-medium text-[#71717A]">Connected Data Sources</p>
            <p className="text-2xl font-extrabold text-[#047857] mt-1">
              {stats.syncedSrc} / {(overview?.sources || []).length}
            </p>
            <button
              onClick={() => setActivePage('jalrakshak-models')}
              className="text-[11px] font-semibold text-[#EC4899] hover:underline mt-1"
            >
              Manage sources &rarr;
            </button>
          </div>
        </div>
      </div>

      {/* Interactive Vidarbha Map + Active District Brief */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 livo-card p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <div>
              <h2 className="text-base font-bold text-[#0E0E12] flex items-center gap-2">
                <MapPin className="w-4 h-4 text-[#EC4899]" />
                Vidarbha 11-District Drought Risk Map ({horizonDays}-Day Window)
              </h2>
              <p className="text-xs text-[#71717A]">
                Real OpenStreetMap lakes, reservoirs, ponds &amp; rivers rendered blue inside transparent district borders
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-semibold">
              <span
                className={`px-2 py-0.5 rounded-full transition-all ${
                  activeSimTier === 'low'
                    ? 'bg-[#2563eb] text-white ring-2 ring-[#BFDBFE]'
                    : 'bg-[#EFF6FF] text-[#1D4ED8]'
                }`}
              >
                Full Lake (Low)
              </span>
              <span
                className={`px-2 py-0.5 rounded-full transition-all ${
                  activeSimTier === 'moderate'
                    ? 'bg-[#60a5fa] text-white ring-2 ring-[#DBEAFE]'
                    : 'bg-[#E0F2FE] text-[#0284C7]'
                }`}
              >
                Moderate
              </span>
              <span
                className={`px-2 py-0.5 rounded-full border border-dashed transition-all ${
                  activeSimTier === 'high'
                    ? 'bg-[#93b4c9] text-white border-[#64748b] ring-2 ring-[#CBD5E1]'
                    : 'bg-[#F1F5F9] text-[#475569] border-[#94A3B8]'
                }`}
              >
                Shrunken (High)
              </span>
              <span
                className={`px-2 py-0.5 rounded-full border transition-all ${
                  activeSimTier === 'extreme'
                    ? 'bg-[#c2a878] text-white border-[#927956] ring-2 ring-[#FDE68A]'
                    : 'bg-[#FEF3C7] text-[#92400E] border-[#FDE68A]'
                }`}
              >
                Parched (Dry)
              </span>
            </div>
          </div>

          <FeatureDroughtControl
            currentDay={currentDay}
            onDayChange={setCurrentDay}
            isPlaying={isSimPlaying}
            onTogglePlay={() => setIsSimPlaying((p) => !p)}
            onReset={() => {
              setIsSimPlaying(false);
              setCurrentDay(0);
              setFocusedDistrict('ALL');
            }}
            districts={districts}
            focusedDistrict={focusedDistrict}
            onFocusChange={(val) => {
              setFocusedDistrict(val);
              if (val !== 'ALL') setSelectedDistrict(val);
            }}
            waterStats={waterStats}
          />

          <div ref={mapRef} className="w-full h-[380px] rounded-2xl border border-[#FCE7F3] overflow-hidden z-0" />
        </div>

        <div className="lg:col-span-5 livo-card p-5 flex flex-col justify-between">
          {activeDist ? (
            <>
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-wider text-[#9D174D]">
                      {activeDist.division}
                    </p>
                    <h3 className="text-xl font-extrabold text-[#0E0E12]">{activeDist.name} District</h3>
                    <p className="text-xs text-[#71717A]">
                      Aquifer: {activeDist.aquifer_type} · Soil: {activeDist.soil_type}
                    </p>
                  </div>
                  <span
                    className={`px-3 py-1 rounded-full border text-xs font-bold ${
                      riskStyleFor(activeDist.forecast?.risk_category).bg
                    } ${riskStyleFor(activeDist.forecast?.risk_category).text} ${
                      riskStyleFor(activeDist.forecast?.risk_category).border
                    }`}
                  >
                    {activeDist.forecast?.risk_category || 'Pending'}
                  </span>
                </div>

                {/* 30/60/90 Horizon Chips */}
                <div className="grid grid-cols-3 gap-2.5 mt-4">
                  {[30, 60, 90].map((h) => {
                    const hs = activeDist.horizon_summary?.[String(h)];
                    const st = riskStyleFor(hs?.risk_category);
                    return (
                      <div key={h} className="rounded-2xl border border-[#FCE7F3] bg-[#FFFCFD] p-3">
                        <p className="text-[11px] font-semibold text-[#71717A]">{h}d Outlook</p>
                        <p className="text-lg font-extrabold text-[#0E0E12] mt-0.5">
                          {hs ? `${(hs.probability * 100).toFixed(1)}%` : '—'}
                        </p>
                        <p className={`text-[10px] font-bold ${st.text}`}>{hs?.risk_category || 'No model'}</p>
                      </div>
                    );
                  })}
                </div>

                {/* Latest Environmental Measurements */}
                <div className="grid grid-cols-2 gap-2.5 mt-4 text-xs">
                  <div className="rounded-xl bg-[#FDF2F5]/60 p-2.5">
                    <span className="text-[#71717A]">30d Rainfall</span>
                    <div className="font-bold text-[#0E0E12] mt-0.5">
                      {activeDist.rain_30d_mm ?? 'N/A'} mm ({activeDist.rainfall_departure_pct ?? '0'}% dep)
                    </div>
                  </div>
                  <div className="rounded-xl bg-[#FDF2F5]/60 p-2.5">
                    <span className="text-[#71717A]">NDVI & Season</span>
                    <div className="font-bold text-[#0E0E12] mt-0.5">
                      {activeDist.ndvi ?? 'N/A'} · {activeDist.agricultural_season}
                    </div>
                  </div>
                  <div className="rounded-xl bg-[#FDF2F5]/60 p-2.5">
                    <span className="text-[#71717A]">Soil Moisture Rank</span>
                    <div className="font-bold text-[#0E0E12] mt-0.5">
                      {activeDist.soil_moisture_pct_rank != null ? `${activeDist.soil_moisture_pct_rank.toFixed(1)}th pct` : 'Unavailable'}
                    </div>
                  </div>
                  <div className="rounded-xl bg-[#FDF2F5]/60 p-2.5">
                    <span className="text-[#71717A]">Groundwater (m bgl)</span>
                    <div className="font-bold text-[#0E0E12] mt-0.5">
                      {activeDist.latest_gwl_m_bgl != null
                        ? `${activeDist.latest_gwl_m_bgl} m (${activeDist.station_count} stns)`
                        : activeDist.station_count > 0
                        ? `No telemetry (${activeDist.station_count} stns)`
                        : '0 stations in district'}
                    </div>
                  </div>
                </div>

                {activeDist.forecast?.explanation_en && (
                  <p className="text-xs text-[#3F3F46] bg-white border border-[#FCE7F3] rounded-2xl p-3 mt-4 leading-relaxed">
                    {activeDist.forecast.explanation_en}
                  </p>
                )}
              </div>

              <div className="flex items-center justify-between gap-2 mt-4 pt-3 border-t border-[#FCE7F3]">
                <span className="text-[11px] text-[#71717A]">
                  Data cutoff: <b>{activeDist.latest_feature_date || 'N/A'}</b> · Completeness {activeDist.data_completeness_pct}%
                </span>
                <button
                  onClick={() => setActivePage('jalrakshak-forecast')}
                  className="px-3.5 py-2 rounded-xl bg-[#0E0E12] text-white text-xs font-semibold hover:opacity-90"
                >
                  Open Forecast Studio &rarr;
                </button>
              </div>
            </>
          ) : (
            <div className="text-sm text-[#71717A] py-12 text-center">
              {isLoading ? 'Loading Vidarbha regional telemetry...' : 'No districts loaded'}
            </div>
          )}
        </div>
      </div>

      {/* All 11 Districts Comparison Matrix */}
      <div className="livo-card p-5">
        <h2 className="text-base font-bold text-[#0E0E12] mb-3">All 11 Vidarbha Districts — Latest Environmental & Risk Matrix</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-[#FCE7F3] text-[#71717A]">
                <th className="py-2.5 pr-3">District</th>
                <th className="py-2.5 px-3">Division</th>
                <th className="py-2.5 px-3">Rain 30d</th>
                <th className="py-2.5 px-3">SPI-1</th>
                <th className="py-2.5 px-3">Soil Pct</th>
                <th className="py-2.5 px-3">NDVI</th>
                <th className="py-2.5 px-3">GW Stations</th>
                <th className="py-2.5 px-3">{horizonDays}d Prob</th>
                <th className="py-2.5 pl-3">Risk Category</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#FCE7F3]/60">
              {districts.map((d) => {
                const st = riskStyleFor(d.forecast?.risk_category);
                return (
                  <tr
                    key={d.id}
                    onClick={() => setSelectedDistrict(d.name)}
                    className={`cursor-pointer transition-colors ${
                      selectedDistrict === d.name ? 'bg-[#FDF2F5]/80' : 'hover:bg-[#FFFCFD]'
                    }`}
                  >
                    <td className="py-2.5 pr-3 font-bold text-[#0E0E12]">{d.name}</td>
                    <td className="py-2.5 px-3 text-[#52525B]">{d.division.replace(' Division', '')}</td>
                    <td className="py-2.5 px-3">{d.rain_30d_mm != null ? `${d.rain_30d_mm.toFixed(1)} mm` : 'N/A'}</td>
                    <td className="py-2.5 px-3">{d.spi_1 != null ? d.spi_1.toFixed(2) : 'N/A'}</td>
                    <td className="py-2.5 px-3">{d.soil_moisture_pct_rank != null ? `${d.soil_moisture_pct_rank.toFixed(0)}%` : 'N/A'}</td>
                    <td className="py-2.5 px-3">{d.ndvi != null ? d.ndvi.toFixed(3) : 'N/A'}</td>
                    <td className="py-2.5 px-3">{d.station_count}</td>
                    <td className="py-2.5 px-3 font-bold">{d.forecast ? `${(d.forecast.probability * 100).toFixed(1)}%` : '—'}</td>
                    <td className="py-2.5 pl-3">
                      <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${st.bg} ${st.text} ${st.border}`}>
                        {d.forecast?.risk_category || 'Pending'}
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
  );
};

/* -------------------------------------------------------------------------- */
/* Page 2: Drought Forecast Studio (30/60/90/120/180d + SHAP + Provenance)    */
/* -------------------------------------------------------------------------- */

export const VidarbhaForecastPage: React.FC = () => {
  const qc = useQueryClient();
  const [district, setDistrict] = useState<string>('Yavatmal');
  const [taluka, setTaluka] = useState<string>('');
  const [horizonDays, setHorizonDays] = useState<number>(60);
  const [targetType, setTargetType] = useState<string>('composite');
  const [lang, setLang] = useState<'en' | 'hi' | 'mr'>('en');

  const { data: distData } = useQuery({
    queryKey: ['jalrakshak-districts'],
    queryFn: () => apiFetch<any>('/locations/districts'),
  });
  const { data: talukaData } = useQuery({
    queryKey: ['jalrakshak-talukas', district],
    queryFn: () => apiFetch<any>(`/locations/talukas?district=${encodeURIComponent(district)}`),
  });
  const { data: timelineData } = useQuery({
    queryKey: ['jalrakshak-features', district],
    queryFn: () => apiFetch<any>(`/observations/features?district=${encodeURIComponent(district)}&months=24`),
  });
  const { data: compareData, refetch: refetchCompare } = useQuery({
    queryKey: ['jalrakshak-compare', district, targetType],
    queryFn: () => apiFetch<any>(`/forecasts/compare?district=${encodeURIComponent(district)}&target_type=${targetType}`),
  });

  const generateMutation = useMutation({
    mutationFn: () =>
      apiFetch<any>('/forecasts/generate', {
        method: 'POST',
        body: JSON.stringify({
          district_name: district,
          taluka_name: taluka || null,
          horizons: [...VIDARBHA_HORIZONS],
          target_type: targetType,
          auto_create_alerts: true,
        }),
      }),
    onSuccess: () => {
      refetchCompare();
      qc.invalidateQueries({ queryKey: ['jalrakshak-overview'] });
      qc.invalidateQueries({ queryKey: ['jalrakshak-alerts'] });
    },
  });

  const horizonForecasts: any[] = compareData?.horizons || [];
  const activeFc = horizonForecasts.find((h) => h.horizon_days === horizonDays) || horizonForecasts[0];

  // Combine observed history and predicted trajectory distinctly so users visually tell measured vs predicted apart
  const chartData = useMemo(() => {
    const obsRows = (timelineData?.timeline || [])
      .map((row: any) => ({
        date: row.feature_date.slice(0, 7),
        observedMetric:
          targetType === 'meteorological'
            ? row.rainfall_departure_pct
            : targetType === 'agricultural'
            ? row.soil_moisture_pct_rank
            : row.rainfall_departure_pct != null
            ? Math.round(Math.max(5, Math.min(95, 50 - row.rainfall_departure_pct * 0.4)) * 10) / 10
            : null,
        predictedMetric: null,
        bandRange: null,
      }))
      .filter((r: any) => r.observedMetric != null)
      .slice(-14);

    const predRows = (activeFc?.trajectory || []).map((pt: any) => ({
      date: `${pt.window_date.slice(0, 7)} (+${pt.step_day}d)`,
      observedMetric: null,
      predictedMetric: pt.predicted_value,
      bandRange: [pt.lower_bound, pt.upper_bound],
    }));

    return [...obsRows, ...predRows];
  }, [timelineData, activeFc, targetType]);

  const activeNarrative =
    lang === 'hi'
      ? activeFc?.explanation_hi
      : lang === 'mr'
      ? activeFc?.explanation_mr
      : activeFc?.explanation_en;

  return (
    <div className="space-y-6">
      {/* Control Header */}
      <div className="livo-card p-6 bg-gradient-to-br from-white via-[#FFF7FA] to-[#FDF2F5]">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-extrabold text-[#0E0E12]">
              Multi-Horizon Drought Forecast & Explainable AI
            </h1>
            <p className="text-xs text-[#52525B] mt-1">
              Independent ML models trained per lead window (30 / 60 / 90 / 120 / 180 days) with conformal 90% intervals & native XGBoost TreeSHAP explanations.
            </p>
          </div>
          <button
            onClick={() => generateMutation.mutate()}
            disabled={generateMutation.isPending}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-2xl bg-gradient-to-r from-[#8B5CF6] via-[#EC4899] to-[#F97316] text-white text-xs font-bold shadow-sm hover:opacity-95 disabled:opacity-60"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${generateMutation.isPending ? 'animate-spin' : ''}`} />
            {generateMutation.isPending ? 'Running All Horizons...' : `Generate Live Forecasts (${district})`}
          </button>
        </div>

        {/* Selectors */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 mt-5">
          <div>
            <label className="block text-[11px] font-semibold text-[#71717A] mb-1">District (11 Vidarbha)</label>
            <select
              value={district}
              onChange={(e) => {
                setDistrict(e.target.value);
                setTaluka('');
              }}
              className="w-full px-3 py-2 rounded-xl bg-white border border-[#FCE7F3] text-xs font-semibold text-[#0E0E12]"
            >
              {(distData?.districts || []).map((d: any) => (
                <option key={d.id} value={d.name}>
                  {d.name} ({d.division.replace(' Division', '')})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-[#71717A] mb-1">Taluka (Resolution Tagged)</label>
            <select
              value={taluka}
              onChange={(e) => setTaluka(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-white border border-[#FCE7F3] text-xs font-semibold text-[#0E0E12]"
            >
              <option value="">All Talukas (District Aggregate)</option>
              {(talukaData?.talukas || []).map((t: any) => (
                <option key={t.id} value={t.name}>
                  {t.name} Taluka
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-[#71717A] mb-1">Prediction Target</label>
            <select
              value={targetType}
              onChange={(e) => setTargetType(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-white border border-[#FCE7F3] text-xs font-semibold text-[#0E0E12]"
            >
              <option value="composite">Composite Drought Risk</option>
              <option value="meteorological">Model 1: Meteorological (Rain / SPI)</option>
              <option value="agricultural">Model 2: Agricultural (Soil / NDVI)</option>
              <option value="groundwater">Model 3: Groundwater Station Depth</option>
            </select>
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-[#71717A] mb-1">Forecast Horizon Window</label>
            <div className="flex gap-1.5">
              {VIDARBHA_HORIZONS.map((h) => (
                <button
                  key={h}
                  onClick={() => setHorizonDays(h)}
                  className={`flex-1 py-2 rounded-xl text-xs font-bold border transition-all ${
                    horizonDays === h
                      ? 'bg-[#0E0E12] text-white border-[#0E0E12]'
                      : 'bg-white text-[#52525B] border-[#FCE7F3] hover:bg-[#FDF2F5]'
                  }`}
                >
                  {h}d
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Multi-Horizon Independent Cards */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        {VIDARBHA_HORIZONS.map((h) => {
          const fc = horizonForecasts.find((x) => x.horizon_days === h);
          const st = riskStyleFor(fc?.risk_category);
          return (
            <button
              key={h}
              onClick={() => setHorizonDays(h)}
              className={`text-left livo-card p-4 transition-all ${
                horizonDays === h ? 'ring-2 ring-[#EC4899] bg-white' : 'bg-[#FFFCFD] hover:bg-white'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-[#71717A]">{h}-Day Window</span>
                {h >= 90 && (
                  <span className="text-[9px] px-1.5 py-0.5 rounded-full bg-[#F3E8FF] text-[#7E22CE] font-semibold">
                    Seasonal
                  </span>
                )}
              </div>
              <p className="text-2xl font-extrabold text-[#0E0E12] mt-1">
                {fc ? `${(fc.probability * 100).toFixed(1)}%` : '—'}
              </p>
              <p className={`text-[11px] font-bold mt-0.5 ${st.text}`}>{fc?.risk_category || 'Click Generate'}</p>
              {fc && (
                <p className="text-[10px] text-[#71717A] mt-1 truncate">
                  {fc.forecast_window_start} &rarr; {fc.forecast_window_end}
                </p>
              )}
            </button>
          );
        })}
      </div>

      {/* Main Chart + TreeSHAP Explainability */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 livo-card p-5">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-base font-bold text-[#0E0E12]">
                Observed History vs {horizonDays}-Day Predicted Window ({district})
              </h2>
              <p className="text-xs text-[#71717A]">
                Solid violet = historical observations · Dashed pink = ML predicted trajectory with shaded 90% conformal interval
              </p>
            </div>
            {activeFc && (
              <span className="px-2.5 py-1 rounded-full bg-[#FDF2F5] text-[11px] font-semibold text-[#9D174D]">
                Confidence: {activeFc.confidence_level}
              </span>
            )}
          </div>
          <div className="h-[320px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#FCE7F3" />
                <XAxis dataKey="date" tick={{ fontSize: 10, fill: '#71717A' }} />
                <YAxis tick={{ fontSize: 10, fill: '#71717A' }} />
                <Tooltip />
                <Legend />
                <Area
                  type="monotone"
                  dataKey="bandRange"
                  name="90% Prediction Interval"
                  stroke="none"
                  fill="#FBCFE8"
                  fillOpacity={0.45}
                />
                <Line
                  type="monotone"
                  dataKey="observedMetric"
                  name="Observed Measurement / Index"
                  stroke="#8B5CF6"
                  strokeWidth={2.5}
                  dot={{ r: 3 }}
                  connectNulls={false}
                />
                <Line
                  type="monotone"
                  dataKey="predictedMetric"
                  name={`Predicted (${horizonDays}d Model)`}
                  stroke="#EC4899"
                  strokeWidth={2.8}
                  strokeDasharray="6 4"
                  dot={{ r: 4 }}
                  connectNulls={false}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>

          {activeFc && (
            <div className="mt-4 pt-3 border-t border-[#FCE7F3] text-[11px] text-[#52525B] space-y-1">
              <div>
                <b>Resolution & Coverage:</b> {activeFc.spatial_resolution}
              </div>
              <div>
                <b>Model & Cutoff:</b> {activeFc.model_name} ({activeFc.model_version}) · Input Cutoff: {activeFc.input_data_cutoff} ·{' '}
                Sub-risks: Met {Math.round((activeFc.meteorological_risk_prob ?? 0) * 100)}% / Agri{' '}
                {Math.round((activeFc.agricultural_risk_prob ?? 0) * 100)}% / GW{' '}
                {activeFc.groundwater_risk_prob != null ? `${Math.round(activeFc.groundwater_risk_prob * 100)}%` : 'N/A (No station)'}
              </div>
              <div>
                <b>Composite Formula Weights:</b> {JSON.stringify(activeFc.composite_weights)}
              </div>
            </div>
          )}
        </div>

        {/* TreeSHAP Explainability & Multi-Lingual Brief */}
        <div className="lg:col-span-5 livo-card p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-bold text-[#0E0E12]">Top SHAP Contributing Drivers</h2>
              <div className="flex items-center gap-1 bg-[#FDF2F5] rounded-xl p-1">
                {(['en', 'hi', 'mr'] as const).map((l) => (
                  <button
                    key={l}
                    onClick={() => setLang(l)}
                    className={`px-2 py-0.5 rounded-lg text-[10px] font-bold uppercase ${
                      lang === l ? 'bg-[#0E0E12] text-white' : 'text-[#52525B]'
                    }`}
                  >
                    {l}
                  </button>
                ))}
              </div>
            </div>

            {activeFc?.shap_factors?.length ? (
              <div className="h-[220px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={activeFc.shap_factors} layout="vertical" margin={{ left: 10, right: 16 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#FCE7F3" />
                    <XAxis type="number" tick={{ fontSize: 10 }} />
                    <YAxis dataKey="label" type="category" width={135} tick={{ fontSize: 10, fill: '#0E0E12' }} />
                    <Tooltip formatter={(val: any) => [`${val} log-odds`, 'TreeSHAP']} />
                    <ReferenceLine x={0} stroke="#71717A" />
                    <Bar dataKey="shap_contribution" radius={[4, 4, 4, 4]}>
                      {activeFc.shap_factors.map((f: any, idx: number) => (
                        <Cell key={idx} fill={f.shap_contribution >= 0 ? '#EC4899' : '#10B981'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="text-xs text-[#71717A] py-10 text-center">No SHAP attribution vector computed yet.</p>
            )}

            {activeNarrative && (
              <div className="mt-3 rounded-2xl bg-[#FDF2F5]/70 border border-[#FBCFE8] p-3.5 text-xs text-[#0E0E12] leading-relaxed">
                <div className="font-bold text-[#9D174D] mb-1 flex items-center gap-1.5">
                  <Languages className="w-3.5 h-3.5" /> Explainable Risk Narrative ({lang.toUpperCase()})
                </div>
                {activeNarrative}
              </div>
            )}
          </div>

          {activeFc?.preventive_actions?.length > 0 && (
            <div className="mt-4 pt-3 border-t border-[#FCE7F3]">
              <p className="text-[11px] font-bold uppercase tracking-wider text-[#71717A] mb-2">
                Hydrogeology-Checked Actions
              </p>
              <div className="space-y-1.5">
                {activeFc.preventive_actions.slice(0, 2).map((act: any, idx: number) => (
                  <div key={idx} className="text-xs rounded-xl bg-white border border-[#FCE7F3] p-2.5">
                    <div className="font-bold text-[#0E0E12]">{act.title}</div>
                    <div className="text-[11px] text-[#52525B] mt-0.5">{act.hydrogeology_check}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
