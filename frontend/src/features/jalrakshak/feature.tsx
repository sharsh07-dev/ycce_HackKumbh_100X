import React, { useEffect, useMemo, useRef } from 'react';
import L from 'leaflet';
import { CheckCircle2, Droplets, Flame, Pause, Play, RotateCcw, Sliders } from 'lucide-react';

/* -------------------------------------------------------------------------- */
/* `feature`: Per-District & Per-WaterBody 30-Day Drought Simulator           */
/* -------------------------------------------------------------------------- */

export type WaterBodyType = 'lake' | 'pond' | 'reservoir' | 'river';

export interface DayPreset {
  id: string;
  label: string;
  day: number;
}

export const FEATURE_DAY_PRESETS: DayPreset[] = [
  { id: 'd0', label: 'Day 0 (Baseline)', day: 0 },
  { id: 'd10', label: 'Day 10 (Early)', day: 10 },
  { id: 'd20', label: 'Day 20 (Mid)', day: 20 },
  { id: 'd30', label: 'Day 30 (Forecast End)', day: 30 },
];

export interface DistrictDroughtModel {
  districtName: string;
  baselineReservePct: number; // Day 0 % (e.g. 60..95)
  predictedDroughtPct: number; // Projected 30d drought severity %
  targetReservePct: number; // Clamp floor at Day 30: max(5, round(100 - predictedDroughtPct))
  onsetDay: number;
  peakDay: number;
}

export interface SimulatedWaterState {
  model: DistrictDroughtModel;
  waterType: WaterBodyType;
  currentDay: number;
  progressRatio: number; // 0..1 eased progression toward cap
  capReached: boolean;
  isDraining: boolean;
  currentReservePct: number;
  currentDrawdownPct: number;
  projectedStatus: 'Full Lake (Low)' | 'Moderate' | 'High / Shrinking' | 'Extreme / Dried Up';
  tierKey: 'low' | 'moderate' | 'high' | 'extreme';
  shrinkScale: number; // 0.45..1.0 inward shoreline scale for polygons
  riverWeight: number; // 1.2..4.0 stroke weight for river polylines
  fillColor: string;
  borderColor: string;
  fillOpacity: number;
  strokeOpacity: number;
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

function hexToRgb(hex: string): [number, number, number] {
  const clean = hex.replace('#', '');
  return [
    parseInt(clean.slice(0, 2), 16),
    parseInt(clean.slice(2, 4), 16),
    parseInt(clean.slice(4, 6), 16),
  ];
}

function lerpHex(hexA: string, hexB: string, t: number): string {
  const f = clamp(t, 0, 1);
  const [r1, g1, b1] = hexToRgb(hexA);
  const [r2, g2, b2] = hexToRgb(hexB);
  const r = Math.round(r1 + (r2 - r1) * f);
  const g = Math.round(g1 + (g2 - g1) * f);
  const b = Math.round(b1 + (b2 - b1) * f);
  return `#${r.toString(16).padStart(2, '0')}${g.toString(16).padStart(2, '0')}${b.toString(16).padStart(2, '0')}`;
}

function lerpNum(a: number, b: number, t: number): number {
  return a + (b - a) * clamp(t, 0, 1);
}

/**
 * Contracts a polygon's outer & inner rings smoothly inward around its centroid.
 */
export function shrinkLatLngPolygon(
  rings: L.LatLngExpression[][],
  centroid: [number, number],
  scale: number
): L.LatLngExpression[][] {
  if (scale >= 0.995) return rings;
  const [cLat, cLon] = centroid;
  return rings.map((ring) =>
    ring.map((pt) => {
      const ll = L.latLng(pt);
      return [cLat + (ll.lat - cLat) * scale, cLon + (ll.lng - cLon) * scale] as L.LatLngTuple;
    })
  );
}

/**
 * Derives a data-backed 30-day drying schedule for a single Vidarbha district
 * from its observed soil/rain headroom (Day 0) and ML forecast probability (Day 30 target).
 */
export function deriveDistrictDroughtModel(district: any): DistrictDroughtModel {
  const prob = clamp(district?.forecast?.probability ?? 0.45, 0.08, 0.95);
  const predictedDroughtPct = Math.round(prob * 100);
  const targetReservePct = Math.max(5, Math.round(100 - predictedDroughtPct));

  const smRank = district?.soil_moisture_pct_rank != null ? Number(district.soil_moisture_pct_rank) : 45;
  const rain30 = district?.rain_30d_mm != null ? Number(district.rain_30d_mm) : 1.0;
  const rawBaseline = 60 + smRank * 0.28 + Math.min(18, rain30 * 2.5) * 0.35;
  const baselineReservePct = Math.round(clamp(Math.max(targetReservePct + 12, rawBaseline), 60, 95));

  const onsetDay = predictedDroughtPct >= 82 ? 0 : predictedDroughtPct >= 65 ? 2 : 5;
  const peakDay = predictedDroughtPct >= 82 ? 23 : predictedDroughtPct >= 65 ? 26 : 30;

  return {
    districtName: String(district?.name || 'District'),
    baselineReservePct,
    predictedDroughtPct,
    targetReservePct,
    onsetDay,
    peakDay,
  };
}

/**
 * Computes smoothly interpolated visual & hydrological state for a real water body
 * (lake, pond, reservoir, or river) tied to its parent district's 30-day forecast.
 */
export function computeDistrictDayState(
  district: any,
  currentDay: number,
  waterType: WaterBodyType = 'lake'
): SimulatedWaterState {
  const baseModel = deriveDistrictDroughtModel(district);
  const day = clamp(currentDay, 0, 30);

  // Subtle realistic timing offset by water body capacity while clamping strictly to district target
  let onset = baseModel.onsetDay;
  let peak = baseModel.peakDay;
  if (waterType === 'pond') {
    onset = clamp(baseModel.onsetDay - 1, 0, 15);
    peak = clamp(baseModel.peakDay - 3, onset + 8, 30);
  } else if (waterType === 'reservoir') {
    onset = clamp(baseModel.onsetDay + 2, 0, 15);
    peak = clamp(baseModel.peakDay + 2, onset + 8, 30);
  } else if (waterType === 'river') {
    onset = clamp(baseModel.onsetDay + 1, 0, 15);
    peak = clamp(baseModel.peakDay + 2, onset + 8, 30);
  }

  const rawT = clamp((day - onset) / Math.max(1, peak - onset), 0, 1);
  const easedT = rawT * rawT * (3 - 2 * rawT);

  const exactReserve = lerpNum(baseModel.baselineReservePct, baseModel.targetReservePct, easedT);
  const currentReservePct = Math.round(
    clamp(exactReserve, baseModel.targetReservePct, baseModel.baselineReservePct)
  );
  const currentDrawdownPct = Math.round(100 - currentReservePct);
  const capReached = rawT >= 1;
  const isDraining = day > onset && !capReached;

  // Color & opacity interpolation:
  // Vibrant blue (#1d4ed8 / #2563eb) -> Muted blue (#60a5fa) -> Grayish blue (#93b4c9) -> Parched sand (#b8a38a)
  let fillColor: string;
  let borderColor: string;
  let fillOpacity: number;
  let strokeOpacity: number;
  let projectedStatus: SimulatedWaterState['projectedStatus'];
  let tierKey: SimulatedWaterState['tierKey'];

  if (currentReservePct >= 62) {
    const t = clamp((95 - currentReservePct) / (95 - 62), 0, 1);
    fillColor = lerpHex('#1d4ed8', '#2563eb', t);
    borderColor = lerpHex('#1e40af', '#1d4ed8', t);
    fillOpacity = lerpNum(0.84, 0.75, t);
    strokeOpacity = lerpNum(0.95, 0.88, t);
    projectedStatus = 'Full Lake (Low)';
    tierKey = 'low';
  } else if (currentReservePct >= 42) {
    const t = clamp((62 - currentReservePct) / (62 - 42), 0, 1);
    fillColor = lerpHex('#2563eb', '#60a5fa', t);
    borderColor = lerpHex('#1d4ed8', '#3b82f6', t);
    fillOpacity = lerpNum(0.75, 0.58, t);
    strokeOpacity = lerpNum(0.88, 0.72, t);
    projectedStatus = 'Moderate';
    tierKey = 'moderate';
  } else if (currentReservePct >= 22) {
    const t = clamp((42 - currentReservePct) / (42 - 22), 0, 1);
    fillColor = lerpHex('#60a5fa', '#93b4c9', t);
    borderColor = lerpHex('#3b82f6', '#64748b', t);
    fillOpacity = lerpNum(0.58, 0.42, t);
    strokeOpacity = lerpNum(0.72, 0.54, t);
    projectedStatus = 'High / Shrinking';
    tierKey = 'high';
  } else {
    const t = clamp((22 - currentReservePct) / (22 - 5), 0, 1);
    fillColor = lerpHex('#93b4c9', '#b8a38a', t);
    borderColor = lerpHex('#64748b', '#8c7355', t);
    fillOpacity = lerpNum(0.42, 0.28, t);
    strokeOpacity = lerpNum(0.54, 0.36, t);
    projectedStatus = 'Extreme / Dried Up';
    tierKey = 'extreme';
  }

  // Polygon inward shoreline contraction & river stroke width thinning
  const relToBase = currentReservePct / Math.max(1, baseModel.baselineReservePct);
  const shrinkScale = Number(clamp(0.45 + 0.55 * relToBase, 0.45, 1.0).toFixed(3));
  const riverWeight = Number(clamp(1.2 + (currentReservePct / 100) * 2.8, 1.2, 4.0).toFixed(2));

  return {
    model: { ...baseModel, onsetDay: onset, peakDay: peak },
    waterType,
    currentDay: day,
    progressRatio: easedT,
    capReached,
    isDraining,
    currentReservePct,
    currentDrawdownPct,
    projectedStatus,
    tierKey,
    shrinkScale,
    riverWeight,
    fillColor,
    borderColor,
    fillOpacity: Number(fillOpacity.toFixed(2)),
    strokeOpacity: Number(strokeOpacity.toFixed(2)),
  };
}

const TYPE_DISPLAY: Record<WaterBodyType, string> = {
  lake: 'Lake',
  pond: 'Pond',
  reservoir: 'Reservoir',
  river: 'River',
};

export function buildWaterBodyTooltipHtml(
  waterName: string,
  waterType: WaterBodyType,
  districtName: string,
  st: SimulatedWaterState
): string {
  const capBadge = st.capReached
    ? `<span style="color:#047857;font-weight:700">· Predicted cap reached</span>`
    : st.isDraining
    ? `<span style="color:#C2410C">· Draining → ${st.model.targetReservePct}%</span>`
    : `<span style="color:#1D4ED8">· Baseline (${st.model.baselineReservePct}%)</span>`;
  return `<b>${waterName} · ${TYPE_DISPLAY[waterType]}</b> (${districtName})<br/>Reserve ${st.currentReservePct}% ${capBadge}`;
}

export function buildWaterBodyPopupHtml(
  waterName: string,
  waterType: WaterBodyType,
  districtName: string,
  st: SimulatedWaterState,
  metaLabel?: string
): string {
  const progressPct = Math.round(st.progressRatio * 100);
  const statusPill = st.capReached
    ? `<span style="display:inline-block;padding:2px 6px;border-radius:999px;background:#ECFDF5;color:#047857;font-weight:700;font-size:10px">Predicted cap reached (${st.model.targetReservePct}% floor)</span>`
    : st.isDraining
    ? `<span style="display:inline-block;padding:2px 6px;border-radius:999px;background:#FFF7ED;color:#C2410C;font-weight:700;font-size:10px">Draining toward ${st.model.targetReservePct}% cap</span>`
    : `<span style="display:inline-block;padding:2px 6px;border-radius:999px;background:#EFF6FF;color:#1D4ED8;font-weight:700;font-size:10px">Day 0 Baseline Healthy</span>`;

  return `<div style="font-family:Inter,sans-serif;min-width:235px">
    <div style="font-weight:700;font-size:13px;color:#0E0E12">${waterName} · ${TYPE_DISPLAY[waterType]}</div>
    <div style="font-size:11px;color:#52525B">District: <b>${districtName}</b>${metaLabel ? ` · ${metaLabel}` : ''}</div>
    <div style="margin-top:5px;display:flex;align-items:center;justify-content:space-between;gap:6px">
      <span style="font-size:11px;font-weight:700;color:${st.borderColor}">${st.projectedStatus}</span>
      ${statusPill}
    </div>
    <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:5px;margin-top:6px;padding:6px;border-radius:8px;background:#F8FAFC;font-size:10px">
      <div><span style="color:#64748B">Reserve</span><br/><b style="color:#0E0E12;font-size:12px">${st.currentReservePct}%</b></div>
      <div><span style="color:#64748B">Baseline</span><br/><b style="color:#1D4ED8;font-size:12px">${st.model.baselineReservePct}%</b></div>
      <div><span style="color:#64748B">30d Drought</span><br/><b style="color:#BE123C;font-size:12px">${st.model.predictedDroughtPct}%</b></div>
    </div>
    <div style="margin-top:7px">
      <div style="display:flex;justify-content:space-between;font-size:10px;color:#64748B;margin-bottom:2px">
        <span>Trajectory Progress to Predicted Cap</span>
        <b>${progressPct}%</b>
      </div>
      <div style="width:100%;height:6px;background:#E2E8F0;border-radius:999px;overflow:hidden">
        <div style="width:${progressPct}%;height:100%;background:${st.capReached ? '#10B981' : st.borderColor};border-radius:999px"></div>
      </div>
    </div>
    <div style="font-size:10px;color:#52525B;margin-top:6px">
      Day ${Math.round(st.currentDay)} / 30 · Onset Day ${st.model.onsetDay} &rarr; Cap Day ${st.model.peakDay}
    </div>
  </div>`;
}

/* -------------------------------------------------------------------------- */
/* Modular `feature` UI Control Panel                                         */
/* -------------------------------------------------------------------------- */

interface FeatureSimulatorProps {
  currentDay: number;
  onDayChange: (day: number) => void;
  isPlaying: boolean;
  onTogglePlay: () => void;
  onReset: () => void;
  districts: any[];
  focusedDistrict: string;
  onFocusChange: (name: string) => void;
  waterStats?: { total: number; rivers: number; polygons: number };
}

export const feature: React.FC<FeatureSimulatorProps> = ({
  currentDay,
  onDayChange,
  isPlaying,
  onTogglePlay,
  onReset,
  districts,
  focusedDistrict,
  onFocusChange,
  waterStats,
}) => {
  const rafRef = useRef<number | null>(null);
  const lastTsRef = useRef<number | null>(null);
  const dayRef = useRef<number>(currentDay);
  dayRef.current = currentDay;

  useEffect(() => {
    if (!isPlaying) {
      if (rafRef.current != null) cancelAnimationFrame(rafRef.current);
      lastTsRef.current = null;
      return;
    }

    const step = (ts: number) => {
      if (lastTsRef.current == null) {
        lastTsRef.current = ts;
      }
      const dtSec = (ts - lastTsRef.current) / 1000;
      lastTsRef.current = ts;
      const next = dayRef.current + dtSec * 3.0;
      if (next >= 30) {
        onDayChange(30);
        onTogglePlay();
        return;
      }
      onDayChange(Number(next.toFixed(2)));
      rafRef.current = requestAnimationFrame(step);
    };

    rafRef.current = requestAnimationFrame(step);
    return () => {
      if (rafRef.current != null) cancelAnimationFrame(rafRef.current);
    };
  }, [isPlaying, onDayChange, onTogglePlay]);

  const readout = useMemo(() => {
    if (!districts.length) {
      return {
        label: 'All 11 Districts (Avg)',
        reservePct: 74,
        baselinePct: 74,
        predictedDroughtPct: 68,
        targetReservePct: 32,
        progressPct: 0,
        cappedCount: 0,
        capReached: false,
        tierLabel: 'Full Lake (Low)',
        tierKey: 'low' as const,
      };
    }

    const targetDistrict =
      focusedDistrict !== 'ALL' ? districts.find((d) => d.name === focusedDistrict) : null;

    if (targetDistrict) {
      const st = computeDistrictDayState(targetDistrict, currentDay, 'lake');
      return {
        label: `${targetDistrict.name} District`,
        reservePct: st.currentReservePct,
        baselinePct: st.model.baselineReservePct,
        predictedDroughtPct: st.model.predictedDroughtPct,
        targetReservePct: st.model.targetReservePct,
        progressPct: Math.round(st.progressRatio * 100),
        cappedCount: st.capReached ? 1 : 0,
        capReached: st.capReached,
        tierLabel: st.projectedStatus,
        tierKey: st.tierKey,
      };
    }

    const states = districts.map((d) => computeDistrictDayState(d, currentDay, 'lake'));
    const reservePct = Math.round(states.reduce((s, x) => s + x.currentReservePct, 0) / states.length);
    const baselinePct = Math.round(states.reduce((s, x) => s + x.model.baselineReservePct, 0) / states.length);
    const predictedDroughtPct = Math.round(
      states.reduce((s, x) => s + x.model.predictedDroughtPct, 0) / states.length
    );
    const targetReservePct = Math.round(
      states.reduce((s, x) => s + x.model.targetReservePct, 0) / states.length
    );
    const progressPct = Math.round((states.reduce((s, x) => s + x.progressRatio, 0) / states.length) * 100);
    const cappedCount = states.filter((x) => x.capReached).length;

    let tierLabel = 'Full Lake (Low)';
    let tierKey: 'low' | 'moderate' | 'high' | 'extreme' = 'low';
    if (reservePct < 22) {
      tierLabel = 'Extreme / Dried Up';
      tierKey = 'extreme';
    } else if (reservePct < 42) {
      tierLabel = 'High / Shrinking';
      tierKey = 'high';
    } else if (reservePct < 62) {
      tierLabel = 'Moderate';
      tierKey = 'moderate';
    }

    return {
      label: 'All 11 Districts (Avg)',
      reservePct,
      baselinePct,
      predictedDroughtPct,
      targetReservePct,
      progressPct,
      cappedCount,
      capReached: cappedCount === states.length,
      tierLabel,
      tierKey,
    };
  }, [districts, currentDay, focusedDistrict]);

  return (
    <div
      data-component="feature"
      className="rounded-2xl border border-[#FCE7F3] bg-gradient-to-r from-[#FFFCFD] via-[#FDF2F5]/70 to-[#F0F9FF]/70 p-3.5 mb-3 space-y-2.5"
    >
      {/* Header Row: Identifier, Focus Selector & Live Water-Reserve Readout */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-[#0E0E12] text-white text-[11px] font-bold tracking-tight">
            <Sliders className="w-3 h-3 text-[#38BDF8]" />
            feature · Hydro Water Simulator
          </span>

          <select
            value={focusedDistrict}
            onChange={(e) => onFocusChange(e.target.value)}
            aria-label="Focus district in simulator"
            className="px-2.5 py-1 rounded-xl bg-white border border-[#FCE7F3] text-[11px] font-bold text-[#0E0E12]"
          >
            <option value="ALL">All 11 Districts (Avg)</option>
            {districts.map((d) => (
              <option key={d.id} value={d.name}>
                {d.name} (Target {Math.max(5, Math.round(100 - (d.forecast?.probability ?? 0.45) * 100))}% res.)
              </option>
            ))}
          </select>

          <span className="text-xs font-semibold text-[#52525B]">
            Day <b className="text-[#0E0E12]">{Math.round(currentDay)}</b> / 30
          </span>
        </div>

        {/* Live Readout Badges */}
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          {waterStats && waterStats.total > 0 && (
            <span className="px-2 py-1 rounded-xl bg-white border border-[#E0F2FE] text-[10px] font-semibold text-[#0369A1]">
              {waterStats.polygons.toLocaleString()} Lakes/Res · {waterStats.rivers.toLocaleString()} Rivers
            </span>
          )}
          <span className="px-2.5 py-1 rounded-xl bg-white border border-[#E0F2FE] font-semibold text-[#0369A1]">
            <Droplets className="w-3 h-3 inline mr-1 -mt-0.5 text-[#2563eb]" />
            Reserve: <b>{readout.reservePct}%</b>
            <span className="text-[#71717A] ml-1">(Base {readout.baselinePct}%)</span>
          </span>

          <span className="px-2.5 py-1 rounded-xl bg-white border border-[#FCE7F3] font-semibold text-[#9D174D]">
            30d Drought: <b>{readout.predictedDroughtPct}%</b> ({readout.targetReservePct}% cap)
          </span>

          {readout.capReached ? (
            <span className="px-2.5 py-1 rounded-xl bg-[#ECFDF5] border border-[#A7F3D0] font-bold text-[#047857]">
              <CheckCircle2 className="w-3 h-3 inline mr-1 -mt-0.5" />
              Predicted cap reached
            </span>
          ) : (
            <span
              className={`px-2.5 py-1 rounded-xl border font-bold ${
                readout.tierKey === 'extreme'
                  ? 'bg-[#FEF3C7] text-[#92400E] border-[#FDE68A]'
                  : readout.tierKey === 'high'
                  ? 'bg-[#FFF1F2] text-[#BE123C] border-[#FECDD3]'
                  : readout.tierKey === 'moderate'
                  ? 'bg-[#FFF7ED] text-[#C2410C] border-[#FED7AA]'
                  : 'bg-[#EFF6FF] text-[#1D4ED8] border-[#BFDBFE]'
              }`}
            >
              <Flame className="w-3 h-3 inline mr-1 -mt-0.5" />
              {readout.tierLabel}
            </span>
          )}
        </div>
      </div>

      {/* Controls Row */}
      <div className="flex flex-wrap items-center gap-2.5">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => {
              if (!isPlaying && currentDay >= 29.8) onDayChange(0);
              onTogglePlay();
            }}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-gradient-to-r from-[#2563eb] via-[#0284c7] to-[#8B5CF6] text-white text-xs font-bold shadow-sm hover:opacity-95"
          >
            {isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
            {isPlaying ? 'Pause' : 'Play'}
          </button>
          <button
            type="button"
            onClick={onReset}
            title="Reset simulator to Day 0 baseline"
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-white border border-[#FCE7F3] text-xs font-semibold text-[#52525B] hover:bg-[#FDF2F5]"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Reset
          </button>
        </div>

        <div className="flex-1 min-w-[170px] flex items-center gap-2">
          <span className="text-[10px] font-bold text-[#1D4ED8] shrink-0">Day 0</span>
          <input
            type="range"
            min={0}
            max={30}
            step={0.25}
            value={currentDay}
            aria-label="Days Ahead Simulation Slider"
            onChange={(e) => onDayChange(Number(e.target.value))}
            className="w-full h-2 rounded-full appearance-none cursor-pointer accent-[#2563eb]"
            style={{
              background:
                'linear-gradient(90deg, #1d4ed8 0%, #60a5fa 35%, #93b4c9 68%, #b8a38a 100%)',
            }}
          />
          <span className="text-[10px] font-bold text-[#8c7355] shrink-0">Day 30</span>
        </div>

        <div className="flex flex-wrap items-center gap-1">
          {FEATURE_DAY_PRESETS.map((p) => {
            const active = Math.abs(currentDay - p.day) < 0.8;
            return (
              <button
                key={p.id}
                type="button"
                onClick={() => {
                  if (isPlaying) onTogglePlay();
                  onDayChange(p.day);
                }}
                className={`px-2 py-1 rounded-xl text-[10px] font-semibold border transition-all ${
                  active
                    ? 'bg-[#0E0E12] text-white border-[#0E0E12] shadow-sm'
                    : 'bg-white text-[#52525B] border-[#FCE7F3] hover:bg-[#FDF2F5]'
                }`}
              >
                {p.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Trajectory Progress Strip */}
      <div className="flex items-center gap-2 text-[10px] text-[#71717A]">
        <span className="font-semibold shrink-0">
          {focusedDistrict === 'ALL' ? readout.label : `${readout.label} (Isolated · others at Day 0)`}:
        </span>
        <div className="flex-1 h-1.5 rounded-full bg-[#E2E8F0] overflow-hidden">
          <div
            className="h-full rounded-full transition-all duration-150"
            style={{
              width: `${readout.progressPct}%`,
              background: readout.capReached ? '#10B981' : 'linear-gradient(90deg, #2563eb, #EC4899)',
            }}
          />
        </div>
        <span className="font-bold text-[#0E0E12] shrink-0">{readout.progressPct}% to cap</span>
      </div>
    </div>
  );
};

export const FeatureDroughtSimulator = feature;
