"""Hydrology, Recharge (Water-Table Fluctuation Method), and Extraction Analytics."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.domain import (
    AssessmentUnit,
    ExtractionAssessment,
    HydrometObservation,
    RechargeAssessment,
    RiskAssessment,
    Station,
    ValidatedReading,
)


@lru_cache(maxsize=1)
def _load_archive_rainfall_map() -> Dict[str, Dict[str, float]]:
    """Cache station -> {YYYY-MM-DD: rainfall_mm} from shipped daily hydromet archive."""
    csv_path = Path(get_settings().DATA_DIR) / "processed" / "nagpur_10yr_daily.csv"
    if not csv_path.exists():
        return {}
    try:
        df = pd.read_csv(csv_path, usecols=["station_id", "date", "rainfall_mm"])
    except Exception:
        return {}
    out: Dict[str, Dict[str, float]] = {}
    for st_id, grp in df.groupby("station_id"):
        out[str(st_id).strip()] = {
            str(d)[:10]: float(r or 0.0) for d, r in zip(grp["date"], grp["rainfall_mm"])
        }
    return out


def classify_extraction_stage(stage_pct: Optional[float]) -> str:
    """CGWB statutory categorization based on Stage of Groundwater Extraction (%)."""
    if stage_pct is None:
        return "UNKNOWN"
    if stage_pct <= 70.0:
        return "Safe"
    if stage_pct <= 90.0:
        return "Semi-Critical"
    if stage_pct <= 100.0:
        return "Critical"
    return "Over-Exploited"


def _ols_slope_per_day(times: List[datetime], depths: List[float]) -> float:
    if len(times) < 2:
        return 0.0
    t0 = times[0]
    x = np.array([(t - t0).total_seconds() / 86400.0 for t in times], dtype=np.float64)
    y = np.array(depths, dtype=np.float64)
    if np.ptp(x) < 1e-6:
        return 0.0
    slope, _ = np.polyfit(x, y, 1)
    return float(slope)


def _best_lag_rainfall_correlation(
    daily_depths: Dict[str, float],
    daily_rain: Dict[str, float],
    max_lag_days: int = 14,
) -> tuple[Optional[float], Optional[int]]:
    """Compute Pearson correlation between rainfall and negative depth change (water-table rise)."""
    dates = sorted(set(daily_depths.keys()) & set(daily_rain.keys()))
    if len(dates) < 20:
        return None, None
    depths = np.array([daily_depths[d] for d in dates], dtype=np.float64)
    rains = np.array([daily_rain[d] for d in dates], dtype=np.float64)
    # Rise = depth_{t-1} - depth_t (positive = aquifer recovery)
    rise = np.diff(depths) * -1.0
    if np.std(rise) < 1e-6 or np.std(rains[1:]) < 1e-6:
        return 0.0, 0

    best_r = -2.0
    best_lag = 0
    for lag in range(0, min(max_lag_days + 1, len(rise) - 5)):
        r_slice = rains[1 : len(rains) - lag] if lag > 0 else rains[1:]
        y_slice = rise[lag:] if lag > 0 else rise
        if len(r_slice) < 10 or np.std(r_slice) < 1e-6 or np.std(y_slice) < 1e-6:
            continue
        corr = float(np.corrcoef(r_slice, y_slice)[0, 1])
        if np.isfinite(corr) and corr > best_r:
            best_r = corr
            best_lag = lag
    return (round(best_r, 3), best_lag) if best_r > -1.5 else (None, None)


def compute_station_hydrology(
    db: Session,
    station: Station,
    *,
    persist: bool = True,
) -> Dict[str, Any]:
    """Compute trends, pre/post-monsoon fluctuations, WTF recharge, and extraction stage for a station."""
    rows = db.execute(
        select(ValidatedReading)
        .where(ValidatedReading.station_id == station.id, ValidatedReading.qc_status == "VALID")
        .order_by(ValidatedReading.timestamp.asc())
    ).scalars().all()

    hm_rows = db.execute(
        select(HydrometObservation)
        .where(HydrometObservation.station_id == station.id)
        .order_by(HydrometObservation.timestamp.asc())
    ).scalars().all()

    valid_pts = [
        (r.timestamp if r.timestamp.tzinfo else r.timestamp.replace(tzinfo=timezone.utc), float(r.validated_value_m_bgl))
        for r in rows
        if r.validated_value_m_bgl is not None
    ]

    if len(valid_pts) < 2:
        return {
            "station_code": station.station_code,
            "data_status": "INSUFFICIENT_VALID_DATA",
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "qc_only": True,
            "valid_points": len(valid_pts),
            "trends": {},
            "recharge": {"status": "INSUFFICIENT_DATA", "specific_yield": station.specific_yield},
            "extraction": _build_extraction_block(db, station, persist=persist),
            "aquifer_risk": {
                "risk_level": "UNKNOWN",
                "risk_score": 0.0,
                "extraction_category": "UNKNOWN",
                "water_table_direction": "Unknown",
                "depth_margin_to_critical_m": None,
                "thresholds_m": {
                    "watch": station.watch_threshold_m,
                    "warning": station.warning_threshold_m,
                    "critical": station.critical_threshold_m,
                    "emergency": station.emergency_threshold_m,
                },
                "drivers": ["Awaiting at least 2 validated DWLR readings"],
            },
            "recent_series": [],
        }

    latest_ts, latest_depth = valid_pts[-1]

    # Daily averages for clean WTF and seasonal metrics
    daily_map: Dict[str, List[float]] = {}
    for ts, d in valid_pts:
        daily_map.setdefault(ts.strftime("%Y-%m-%d"), []).append(d)
    daily_depth = {k: float(np.mean(v)) for k, v in sorted(daily_map.items())}
    daily_dates = sorted(daily_depth.keys())

    # Merge archive hydromet rainfall for dates without live HydrometObservation rows
    archive_rain = _load_archive_rainfall_map().get(station.station_code, {})
    daily_rain_map: Dict[str, float] = {d: archive_rain[d] for d in daily_dates if d in archive_rain}
    for h in hm_rows:
        hts = h.timestamp if h.timestamp.tzinfo else h.timestamp.replace(tzinfo=timezone.utc)
        dkey = hts.strftime("%Y-%m-%d")
        # Live HydrometObservation overrides archive rainfall for that date
        if dkey not in daily_rain_map or float(h.rainfall_mm or 0.0) > 0:
            daily_rain_map[dkey] = float(h.rainfall_mm or 0.0)

    def _window_slope(days: int) -> float:
        cutoff = latest_ts - timedelta(days=days)
        sub = [(t, d) for t, d in valid_pts if t >= cutoff]
        if len(sub) < 2:
            sub = valid_pts[-min(len(valid_pts), 8) :]
        return round(_ols_slope_per_day([x[0] for x in sub], [x[1] for x in sub]), 4)

    daily_slope = _window_slope(2)
    weekly_slope = _window_slope(7)
    monthly_slope = _window_slope(30)
    seasonal_slope = _window_slope(120)

    # Pre-monsoon (Mar-May) vs Post-monsoon (Oct-Dec) comparison
    pre_vals = [d for t, d in valid_pts if t.month in (3, 4, 5)]
    post_vals = [d for t, d in valid_pts if t.month in (10, 11, 12)]
    pre_mean = round(float(np.mean(pre_vals)), 3) if pre_vals else None
    post_mean = round(float(np.mean(post_vals)), 3) if post_vals else None
    fluctuation_m = round(pre_mean - post_mean, 3) if (pre_mean is not None and post_mean is not None) else None

    # Seasonal groundwater anomaly vs same-month historical median (valid points only)
    same_month_vals = [d for t, d in valid_pts if t.month == latest_ts.month]
    seasonal_med = float(np.median(same_month_vals)) if len(same_month_vals) >= 4 else latest_depth
    seasonal_anomaly_m = round(latest_depth - seasonal_med, 3)

    # Water-Table Fluctuation (WTF) Recharge Estimation
    # Recharge (mm) = Specific Yield (Sy) * Water-Table Rise (m) * 1000
    # Decreasing mbgl means water rising toward the surface (dh_rise = prev_depth - curr_depth > 0)
    sy = station.specific_yield if station.specific_yield is not None else 0.02
    all_daily_rises: Dict[str, float] = {}
    all_daily_wtf_mm: Dict[str, float] = {}
    for i in range(1, len(daily_dates)):
        d_cur = daily_dates[i]
        dh = daily_depth[daily_dates[i - 1]] - daily_depth[d_cur]
        rise = dh if dh > 0.008 else 0.0
        all_daily_rises[d_cur] = round(rise, 4)
        all_daily_wtf_mm[d_cur] = round(rise * sy * 1000.0, 3)

    pos_wtf_vals = [v for v in all_daily_wtf_mm.values() if v > 0.0]
    if pos_wtf_vals:
        hist_p95_mm = max(0.5, float(np.percentile(pos_wtf_vals, 95)))
    else:
        hist_p95_mm = None

    recent_90_dates = daily_dates[-min(len(daily_dates), 90) :]
    measured_rise_m = 0.0
    decline_m = 0.0
    for i in range(1, len(recent_90_dates)):
        prev_d = daily_depth[recent_90_dates[i - 1]]
        curr_d = daily_depth[recent_90_dates[i]]
        dh_rise = prev_d - curr_d  # positive when water table rises (smaller m_bgl)
        if dh_rise > 0.008:
            measured_rise_m += dh_rise
        elif dh_rise < -0.008:
            decline_m += abs(dh_rise)

    measured_rise_m = round(measured_rise_m, 3)
    estimated_wtf_mm = round(sy * measured_rise_m * 1000.0, 2)

    # Daily & seasonal recharge index (0-100) from real historical distribution & seasonal rainfall ratio
    rain_90_mm = round(sum(daily_rain_map.get(d, 0.0) for d in recent_90_dates), 1)
    corr_r, lag_days = _best_lag_rainfall_correlation(daily_depth, daily_rain_map)

    if rain_90_mm > 0.0:
        seasonal_recharge_index = round(min(100.0, max(0.0, (estimated_wtf_mm / rain_90_mm) * 100.0)), 1)
    else:
        seasonal_recharge_index = 0.0

    latest_daily_wtf_mm = all_daily_wtf_mm.get(daily_dates[-1], 0.0) if daily_dates else 0.0
    daily_recharge_index = (
        round(min(100.0, max(0.0, (latest_daily_wtf_mm / hist_p95_mm) * 100.0)), 1)
        if (hist_p95_mm is not None and latest_daily_wtf_mm > 0.0)
        else 0.0
    )

    # Decline & recovery rates (m/day)
    rate_of_decline = round(decline_m / max(1, len(recent_90_dates) - 1), 4)
    recovery_rate = round(measured_rise_m / max(1, len(recent_90_dates) - 1), 4)

    extraction_block = _build_extraction_block(db, station, persist=persist)

    # Real-time Aquifer Risk Classification (CGWB extraction thresholds + rapid depletion trend)
    stage_pct = extraction_block.get("stage_of_extraction_pct")
    ext_cat = extraction_block.get("extraction_category", "UNKNOWN")
    rapid_depletion_trend = bool(weekly_slope >= 0.08)

    if latest_depth >= station.emergency_threshold_m:
        depth_risk = "EMERGENCY"
    elif latest_depth >= station.critical_threshold_m:
        depth_risk = "CRITICAL"
    elif latest_depth >= station.warning_threshold_m:
        depth_risk = "WARNING"
    elif latest_depth >= station.watch_threshold_m:
        depth_risk = "WATCH"
    else:
        depth_risk = "NORMAL"

    risk_order = {"NORMAL": 0, "WATCH": 1, "WARNING": 2, "CRITICAL": 3, "EMERGENCY": 4}
    effective_risk = depth_risk
    if stage_pct is not None:
        if stage_pct > 100.0 and risk_order[effective_risk] < 2:
            effective_risk = "WARNING"
        elif stage_pct > 90.0 and risk_order[effective_risk] < 1:
            effective_risk = "WATCH"
    if rapid_depletion_trend and risk_order[effective_risk] < 2:
        effective_risk = "WARNING"

    latest_assessed = (
        db.execute(
            select(RiskAssessment)
            .where(RiskAssessment.station_id == station.id)
            .order_by(RiskAssessment.assessed_at.desc())
            .limit(1)
        ).scalar_one_or_none()
    )
    if latest_assessed and risk_order.get(latest_assessed.depletion_risk_level, 0) > risk_order[effective_risk]:
        effective_risk = latest_assessed.depletion_risk_level

    depth_ratio = min(1.0, latest_depth / max(1.0, station.emergency_threshold_m))
    stage_ratio = min(1.0, float(stage_pct) / 110.0) if stage_pct is not None else 0.0
    slope_ratio = min(1.0, max(0.0, weekly_slope) / 0.4)
    risk_score = round((0.45 * depth_ratio + 0.30 * slope_ratio + 0.25 * stage_ratio) * 100.0, 1)

    if weekly_slope > 0.015:
        direction = "Declining"
    elif weekly_slope < -0.015:
        direction = "Recovering"
    else:
        direction = "Stable"

    drivers: List[str] = [
        f"Latest valid depth {latest_depth:.2f} m_bgl vs Critical {station.critical_threshold_m:.1f} m_bgl ({depth_risk})",
        f"7-day slope {weekly_slope:+.4f} m/day ({direction}{'; RAPID DEPLETION' if rapid_depletion_trend else ''})",
        f"30-day slope {monthly_slope:+.4f} m/day",
    ]
    if stage_pct is not None:
        drivers.append(f"Stage of extraction {stage_pct}% ({ext_cat}, {extraction_block.get('data_status', 'UNKNOWN')})")
    else:
        drivers.append("Stage of extraction unavailable (missing official annual extraction/recharge record)")
    if corr_r is not None:
        drivers.append(f"Rainfall correlation r = {corr_r} at {lag_days}d optimal lag")
    else:
        drivers.append(f"Seasonal recharge index {seasonal_recharge_index}/100 ({rain_90_mm} mm 90d rainfall)")

    aquifer_risk_block = {
        "risk_level": effective_risk,
        "risk_score": risk_score,
        "cgwb_category": ext_cat,
        "aquifer_class": f"{station.aquifer_type} · {ext_cat}",
        "extraction_category": ext_cat,
        "rapid_depletion_trend": rapid_depletion_trend,
        "water_table_direction": direction,
        "depth_margin_to_critical_m": round(station.critical_threshold_m - latest_depth, 3),
        "thresholds_m": {
            "watch": station.watch_threshold_m,
            "warning": station.warning_threshold_m,
            "critical": station.critical_threshold_m,
            "emergency": station.emergency_threshold_m,
        },
        "drivers": drivers,
    }

    daily_series = [
        {
            "date": d,
            "depth_m": round(daily_depth[d], 3),
            "water_table_rise_m": all_daily_rises.get(d, 0.0),
            "daily_recharge_mm": all_daily_wtf_mm.get(d, 0.0),
            "daily_recharge_index": (
                round(min(100.0, max(0.0, (all_daily_wtf_mm.get(d, 0.0) / hist_p95_mm) * 100.0)), 1)
                if (hist_p95_mm is not None and all_daily_wtf_mm.get(d, 0.0) > 0.0)
                else 0.0
            ),
            "rainfall_mm": round(daily_rain_map.get(d, 0.0), 2),
        }
        for d in recent_90_dates
    ]
    recent_series = daily_series[-30:]

    if persist:
        p_start = datetime.strptime(recent_90_dates[0], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        p_end = latest_ts
        db.add(
            RechargeAssessment(
                station_id=station.id,
                period_start=p_start,
                period_end=p_end,
                granularity="seasonal",
                measured_water_table_rise_m=measured_rise_m,
                specific_yield_used=sy,
                estimated_wtf_recharge_mm=estimated_wtf_mm,
                modelled_recharge_mm=round(rain_90_mm * (0.14 if "alluv" in station.aquifer_type.lower() else 0.08), 2),
                officially_assessed_recharge_mcm=(
                    station.assessment_unit.annual_extractable_resource_mcm
                    if station.assessment_unit
                    else None
                ),
                daily_recharge_index=daily_recharge_index,
                rainfall_total_mm=rain_90_mm,
                rainfall_correlation_r=corr_r,
                rainfall_lag_days=lag_days,
                water_table_slope_m_per_day=monthly_slope,
                assumptions_json={
                    "method": "Water-Table Fluctuation (WTF): R = Sy * sum(dh_rise) * 1000 for dh > 0.008 m",
                    "aquifer_type": station.aquifer_type,
                    "specific_yield": sy,
                    "hist_p95_daily_recharge_mm": round(hist_p95_mm, 3) if hist_p95_mm is not None else None,
                    "note": "Computed strictly on QC-validated readings (qc_status == VALID).",
                },
            )
        )
        db.flush()

    return {
        "station_code": station.station_code,
        "data_status": "OK",
        "qc_only": True,
        "valid_points": len(valid_pts),
        "aquifer_type": station.aquifer_type,
        "specific_yield": sy,
        "latest_valid_depth_m": round(latest_depth, 3),
        "latest_timestamp": latest_ts.isoformat(),
        "last_updated": datetime.now(timezone.utc).isoformat(),
        "trends": {
            "daily_slope_m_per_day": daily_slope,
            "weekly_slope_m_per_day": weekly_slope,
            "monthly_slope_m_per_day": monthly_slope,
            "seasonal_slope_m_per_day": seasonal_slope,
            "rate_of_decline_m_per_day": rate_of_decline,
            "recovery_rate_m_per_day": recovery_rate,
            "pre_monsoon_mean_m": pre_mean,
            "post_monsoon_mean_m": post_mean,
            "water_table_fluctuation_m": fluctuation_m,
            "seasonal_groundwater_anomaly_m": seasonal_anomaly_m,
            "rapid_depletion_trend": rapid_depletion_trend,
        },
        "recharge": {
            "measured_water_table_rise_m_90d": measured_rise_m,
            "specific_yield_used": sy,
            "estimated_wtf_recharge_mm_90d": estimated_wtf_mm,
            "modelled_rainfall_recharge_mm_90d": round(rain_90_mm * (0.14 if "alluv" in station.aquifer_type.lower() else 0.08), 2),
            "daily_recharge_index": daily_recharge_index,
            "seasonal_recharge_index": seasonal_recharge_index,
            "rainfall_total_mm_90d": rain_90_mm,
            "rainfall_correlation_r": corr_r,
            "rainfall_lag_days": lag_days,
            "hist_p95_daily_recharge_mm": round(hist_p95_mm, 3) if hist_p95_mm is not None else None,
            "formula": "Recharge (mm) = Specific Yield (Sy) x Measured Water-Table Rise (m) x 1000",
            "assumptions": f"Uses aquifer-specific yield Sy={sy} ({station.aquifer_type}); ignores sub-8mm barometric fluctuations. Seasonal index = (cumulative WTF recharge / cumulative rainfall) x 100.",
        },
        "extraction": extraction_block,
        "aquifer_risk": aquifer_risk_block,
        "daily_series": daily_series,
        "recent_series": recent_series,
    }


def _build_extraction_block(
    db: Session,
    station: Station,
    *,
    persist: bool = True,
) -> Dict[str, Any]:
    au: Optional[AssessmentUnit] = station.assessment_unit
    if au and au.annual_extraction_mcm is not None and au.annual_extractable_resource_mcm is not None and au.annual_extractable_resource_mcm > 0:
        stage_pct = round((au.annual_extraction_mcm / au.annual_extractable_resource_mcm) * 100.0, 1)
        cat = classify_extraction_stage(stage_pct)
        if persist:
            db.add(
                ExtractionAssessment(
                    station_id=station.id,
                    assessment_unit_id=au.id,
                    annual_extraction_mcm=au.annual_extraction_mcm,
                    annual_extractable_resource_mcm=au.annual_extractable_resource_mcm,
                    stage_of_extraction_pct=stage_pct,
                    extraction_category=cat,
                    data_status="OFFICIAL",
                    source_year=au.assessment_year,
                    source_reference=au.source_name,
                )
            )
        return {
            "stage_of_extraction_pct": stage_pct,
            "extraction_category": cat,
            "annual_extraction_mcm": au.annual_extraction_mcm,
            "annual_extractable_resource_mcm": au.annual_extractable_resource_mcm,
            "data_status": "OFFICIAL",
            "source_year": au.assessment_year,
            "source_reference": au.source_name,
            "taluka": au.taluka,
        }

    if au and au.stage_of_extraction_pct is not None:
        cat = classify_extraction_stage(au.stage_of_extraction_pct)
        if persist:
            db.add(
                ExtractionAssessment(
                    station_id=station.id,
                    assessment_unit_id=au.id,
                    annual_extraction_mcm=au.annual_extraction_mcm,
                    annual_extractable_resource_mcm=au.annual_extractable_resource_mcm,
                    stage_of_extraction_pct=au.stage_of_extraction_pct,
                    extraction_category=cat,
                    data_status="OFFICIAL",
                    source_year=au.assessment_year,
                    source_reference=au.source_name,
                )
            )
        return {
            "stage_of_extraction_pct": au.stage_of_extraction_pct,
            "extraction_category": cat,
            "annual_extraction_mcm": au.annual_extraction_mcm,
            "annual_extractable_resource_mcm": au.annual_extractable_resource_mcm,
            "data_status": "OFFICIAL",
            "source_year": au.assessment_year,
            "source_reference": au.source_name,
            "taluka": au.taluka,
        }

    # Official extraction/recharge inputs absent -> honestly flag missing inputs instead of synthesizing fake numbers
    return {
        "stage_of_extraction_pct": None,
        "extraction_category": "UNKNOWN",
        "annual_extraction_mcm": au.annual_extraction_mcm if au else None,
        "annual_extractable_resource_mcm": au.annual_extractable_resource_mcm if au else None,
        "data_status": "INSUFFICIENT_DATA",
        "source_year": au.assessment_year if au else None,
        "source_reference": "Missing official CGWB annual extraction/extractable recharge records for this block.",
        "taluka": station.taluka,
    }
