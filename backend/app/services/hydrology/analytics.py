"""Hydrology, Recharge (Water-Table Fluctuation Method), and Extraction Analytics."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import (
    AssessmentUnit,
    ExtractionAssessment,
    HydrometObservation,
    RechargeAssessment,
    Station,
    ValidatedReading,
)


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
            "valid_points": len(valid_pts),
            "trends": {},
            "recharge": {"status": "INSUFFICIENT_DATA", "specific_yield": station.specific_yield},
            "extraction": _build_extraction_block(db, station, None),
        }

    latest_ts, latest_depth = valid_pts[-1]

    # Daily averages for clean WTF and seasonal metrics
    daily_map: Dict[str, List[float]] = {}
    for ts, d in valid_pts:
        daily_map.setdefault(ts.strftime("%Y-%m-%d"), []).append(d)
    daily_depth = {k: float(np.mean(v)) for k, v in sorted(daily_map.items())}
    daily_dates = sorted(daily_depth.keys())

    daily_rain_map: Dict[str, float] = {}
    for h in hm_rows:
        hts = h.timestamp if h.timestamp.tzinfo else h.timestamp.replace(tzinfo=timezone.utc)
        dkey = hts.strftime("%Y-%m-%d")
        daily_rain_map[dkey] = daily_rain_map.get(dkey, 0.0) + float(h.rainfall_mm or 0.0)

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
    # Filter micro-noise (< 0.008 m) consistent with CGWB / AquaIndex WTF convention
    sy = station.specific_yield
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
    estimated_wtf_mm = round(sy * measured_rise_m * 1000.0, 2) if sy is not None else None

    # Daily & seasonal recharge index (0..100 normalized against regional basalt/alluvium expectation)
    rain_90_mm = round(sum(daily_rain_map.get(d, 0.0) for d in recent_90_dates), 1)
    corr_r, lag_days = _best_lag_rainfall_correlation(daily_depth, daily_rain_map)

    expected_seasonal_recharge_mm = max(25.0, rain_90_mm * 0.12) if rain_90_mm > 10.0 else 40.0
    seasonal_recharge_index = round(min(100.0, (estimated_wtf_mm or 0.0) / expected_seasonal_recharge_mm * 100.0), 1)
    latest_daily_rise = max(0.0, (daily_depth[recent_90_dates[-2]] - daily_depth[recent_90_dates[-1]])) if len(recent_90_dates) >= 2 else 0.0
    daily_recharge_index = round(min(100.0, (latest_daily_rise * (sy or 0.02) * 1000.0) / 3.0 * 100.0), 1)

    # Decline & recovery rates (m/day)
    rate_of_decline = round(decline_m / max(1, len(recent_90_dates) - 1), 4)
    recovery_rate = round(measured_rise_m / max(1, len(recent_90_dates) - 1), 4)

    extraction_block = _build_extraction_block(db, station, decline_m - measured_rise_m)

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
                    "note": "Measured water-table rise, WTF estimated recharge, rainfall-modelled recharge, and official CGWB MCM resource are kept strictly separate.",
                },
            )
        )
        db.flush()

    return {
        "station_code": station.station_code,
        "aquifer_type": station.aquifer_type,
        "specific_yield": sy,
        "latest_valid_depth_m": round(latest_depth, 3),
        "latest_timestamp": latest_ts.isoformat(),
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
            "formula": "Recharge (mm) = Specific Yield (Sy) x Measured Water-Table Rise (m) x 1000",
            "assumptions": f"Uses aquifer-specific yield Sy={sy} ({station.aquifer_type}); ignores sub-8mm barometric fluctuations.",
        },
        "extraction": extraction_block,
    }


def _build_extraction_block(
    db: Session,
    station: Station,
    net_90d_drawdown_m: Optional[float],
) -> Dict[str, Any]:
    au: Optional[AssessmentUnit] = station.assessment_unit
    if au and au.stage_of_extraction_pct is not None:
        cat = classify_extraction_stage(au.stage_of_extraction_pct)
        ex_rec = ExtractionAssessment(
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
        db.add(ex_rec)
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

    # Official data absent -> mark UNKNOWN or ESTIMATED explicitly, never fabricate official MCM!
    if net_90d_drawdown_m is not None:
        # Telemetry-proxy stage estimate clearly tagged as ESTIMATED
        est_stage = round(max(45.0, min(125.0, 68.0 + net_90d_drawdown_m * 10.0)), 1)
        cat = classify_extraction_stage(est_stage)
        db.add(
            ExtractionAssessment(
                station_id=station.id,
                assessment_unit_id=au.id if au else None,
                annual_extraction_mcm=None,
                annual_extractable_resource_mcm=None,
                stage_of_extraction_pct=est_stage,
                extraction_category=cat,
                data_status="ESTIMATED",
                source_year=None,
                source_reference="Telemetry drawdown proxy (official CGWB/IN-GRES block data unavailable)",
            )
        )
        return {
            "stage_of_extraction_pct": est_stage,
            "extraction_category": cat,
            "annual_extraction_mcm": None,
            "annual_extractable_resource_mcm": None,
            "data_status": "ESTIMATED",
            "source_year": None,
            "source_reference": "Estimated from validated DWLR drawdown proxy; official CGWB block MCM unavailable.",
            "taluka": station.taluka,
        }

    return {
        "stage_of_extraction_pct": None,
        "extraction_category": "UNKNOWN",
        "annual_extraction_mcm": None,
        "annual_extractable_resource_mcm": None,
        "data_status": "UNKNOWN",
        "source_year": None,
        "source_reference": "Official assessment unavailable",
        "taluka": station.taluka,
    }
