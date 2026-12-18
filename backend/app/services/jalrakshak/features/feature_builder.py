"""Preprocessing and domain-specific environmental feature engineering for Vidarbha Jalrakshak."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import logging
import math
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import Station, ValidatedReading
from app.models.jalrakshak import (
    District,
    EnvironmentalFeature,
    ProcessedObservation,
)

logger = logging.getLogger("vidarbha_jalrakshak.features")

SOURCE_PRIORITY = {
    "gsda_wris_groundwater": 0,
    "era5_land_open_meteo": 1,
    "nasa_power": 2,
    "integrated_chirps_modis_gldas": 3,
}


def _agricultural_season(month: int) -> str:
    if month in (6, 7, 8, 9, 10):
        return "Kharif"
    if month in (11, 12, 1, 2):
        return "Rabi"
    return "Zaid"


def _compute_gamma_like_spi(series: pd.Series, window: int) -> pd.Series:
    """Compute Standardized Precipitation Index using calendar-month standardized log-precip transform."""
    roll = series.rolling(window=window, min_periods=max(1, window)).sum()
    log_roll = np.log1p(roll.clip(lower=0.0))
    months = series.index.month if isinstance(series.index, pd.DatetimeIndex) else pd.Series(1, index=series.index)
    spi = pd.Series(index=series.index, dtype=float)
    for m in range(1, 13):
        mask = months == m
        vals = log_roll[mask].dropna()
        if len(vals) >= 3 and vals.std(ddof=1) > 1e-6:
            z = (log_roll[mask] - vals.mean()) / vals.std(ddof=1)
            spi.loc[mask] = z.clip(-3.5, 3.5)
        elif len(vals) >= 1 and log_roll.dropna().std(ddof=1) > 1e-6:
            z = (log_roll[mask] - log_roll.dropna().mean()) / log_roll.dropna().std(ddof=1)
            spi.loc[mask] = z.clip(-3.5, 3.5)
        else:
            spi.loc[mask] = np.nan
    return spi


def _station_groundwater_stats(db: Session, district_name: str) -> Dict[str, Any]:
    """Compute strictly factual groundwater statistics from validated station telemetry.

    Convention (inverse depth): larger m_bgl indicates a deeper water table and higher stress.
    Positive gwl_trend_* values therefore mean water table depletion (drop).
    """
    stations = db.execute(
        select(Station).where(Station.district == district_name)
    ).scalars().all()
    if not stations:
        return {
            "station_count": 0,
            "latest_gwl_m_bgl": None,
            "gwl_trend_7d_m": None,
            "gwl_trend_30d_m": None,
            "gwl_trend_90d_m": None,
            "gwl_completeness_pct": 0.0,
        }

    station_ids = [s.id for s in stations]
    readings = db.execute(
        select(ValidatedReading)
        .where(
            ValidatedReading.station_id.in_(station_ids),
            ValidatedReading.validated_value_m_bgl.isnot(None),
            ValidatedReading.qc_status == "VALID",
        )
        .order_by(ValidatedReading.timestamp.asc())
    ).scalars().all()

    if not readings:
        return {
            "station_count": len(stations),
            "latest_gwl_m_bgl": None,
            "gwl_trend_7d_m": None,
            "gwl_trend_30d_m": None,
            "gwl_trend_90d_m": None,
            "gwl_completeness_pct": 0.0,
        }

    df = pd.DataFrame(
        [
            {"ts": pd.to_datetime(r.timestamp, utc=True), "station_id": r.station_id, "m_bgl": float(r.validated_value_m_bgl)}
            for r in readings
        ]
    )
    df = df.sort_values("ts")
    latest_ts = df["ts"].max()
    latest_per_station = df.groupby("station_id").last()["m_bgl"]
    latest_gwl = float(latest_per_station.mean()) if not latest_per_station.empty else None

    def _trend(days: int) -> Optional[float]:
        cutoff = latest_ts - timedelta(days=days)
        prior = df[df["ts"] <= cutoff]
        if prior.empty or latest_gwl is None:
            # Fallback to earliest reading if series spans at least half the window
            span_days = (latest_ts - df["ts"].min()).total_seconds() / 86400.0
            if span_days >= max(1.0, days * 0.25):
                earliest_mean = float(df.groupby("station_id").first()["m_bgl"].mean())
                return round(latest_gwl - earliest_mean, 4)
            return None
        prior_mean = float(prior.groupby("station_id").last()["m_bgl"].mean())
        return round(latest_gwl - prior_mean, 4)

    span_days = max(1.0, (latest_ts - df["ts"].min()).total_seconds() / 86400.0)
    unique_days = int(df["ts"].dt.date.nunique())
    completeness = min(100.0, round((unique_days / max(1.0, min(90.0, span_days))) * 100.0, 1))

    return {
        "station_count": len(stations),
        "latest_gwl_m_bgl": round(latest_gwl, 3) if latest_gwl is not None else None,
        "gwl_trend_7d_m": _trend(7),
        "gwl_trend_30d_m": _trend(30),
        "gwl_trend_90d_m": _trend(90),
        "gwl_completeness_pct": completeness,
    }


def _collect_district_observations(db: Session, district_name: str) -> pd.DataFrame:
    rows = db.execute(
        select(ProcessedObservation).where(
            ProcessedObservation.district_name == district_name,
            ProcessedObservation.quality_flag == "VALID",
            ProcessedObservation.normalized_value.isnot(None),
        )
    ).scalars().all()
    if not rows:
        return pd.DataFrame()

    recs = []
    for r in rows:
        recs.append(
            {
                "obs_date": r.observation_date[:10],
                "variable": r.variable,
                "value": float(r.normalized_value),
                "source_key": r.source_key,
                "priority": SOURCE_PRIORITY.get(r.source_key, 9),
            }
        )
    raw_df = pd.DataFrame(recs)
    # Prefer higher-priority source when duplicate source/date exists
    raw_df = raw_df.sort_values(["obs_date", "variable", "priority"])
    dedup = raw_df.drop_duplicates(subset=["obs_date", "variable"], keep="first")
    wide = dedup.pivot(index="obs_date", columns="variable", values="value")
    wide.index = pd.to_datetime(wide.index)
    return wide.sort_index()


def build_district_features(db: Session, district_filter: Optional[str] = None) -> Dict[str, Any]:
    """Compute time-indexed EnvironmentalFeature rows for all supported Vidarbha districts.

    Preserves missingness (NaN/None) instead of converting missing observations to zero.
    """
    districts = db.execute(select(District).order_by(District.name.asc())).scalars().all()
    if district_filter:
        districts = [d for d in districts if d.name.lower() == district_filter.lower()]

    rows_written = 0
    latest_dates: Dict[str, str] = {}

    for dist in districts:
        wide = _collect_district_observations(db, dist.name)
        if wide.empty:
            continue

        # Identify monthly archive dates (day == 1 in archive) vs daily recent observations
        # Aggregate everything cleanly into monthly feature steps + latest daily snapshot
        gwl_stats = _station_groundwater_stats(db, dist.name)

        # Build monthly table for multi-year climatology & SPI
        monthly_agg = pd.DataFrame(index=wide.resample("MS").mean().index)
        for col in wide.columns:
            if col in ("rainfall_mm", "et_mm", "pet_mm"):
                # Archive rows live on the 1st of month; daily rows span many days in a month
                counts = wide[col].resample("MS").count()
                sums = wide[col].resample("MS").sum(min_count=1)
                monthly_agg[col] = sums
                monthly_agg.loc[counts == 0, col] = np.nan
            else:
                monthly_agg[col] = wide[col].resample("MS").mean()

        # Drop empty resampled calendar months that contain zero real observations
        monthly_agg = monthly_agg.dropna(how="all")
        if monthly_agg.empty:
            continue

        if "rainfall_mm" in monthly_agg.columns:
            monthly_agg["spi_1"] = _compute_gamma_like_spi(monthly_agg["rainfall_mm"].fillna(np.nan), 1)
            monthly_agg["spi_3"] = _compute_gamma_like_spi(monthly_agg["rainfall_mm"].fillna(np.nan), 3)
            monthly_agg["spi_6"] = _compute_gamma_like_spi(monthly_agg["rainfall_mm"].fillna(np.nan), 6)
        else:
            monthly_agg["spi_1"] = np.nan
            monthly_agg["spi_3"] = np.nan
            monthly_agg["spi_6"] = np.nan

        # Climatological normal per calendar month (only from valid historical months)
        rain_climo = monthly_agg.groupby(monthly_agg.index.month)["rainfall_mm"].mean().to_dict() if "rainfall_mm" in monthly_agg else {}
        temp_climo = monthly_agg.groupby(monthly_agg.index.month)["tmean_c"].mean().to_dict() if "tmean_c" in monthly_agg else {}

        # Soil moisture percentile rank across observed history
        sm_pct_rank = None
        if "soil_moisture_l1" in monthly_agg and monthly_agg["soil_moisture_l1"].dropna().shape[0] > 0:
            monthly_agg["soil_moisture_pct_rank"] = monthly_agg["soil_moisture_l1"].rank(pct=True) * 100.0
        else:
            monthly_agg["soil_moisture_pct_rank"] = np.nan

        # Vegetation Condition Index (VCI) from NDVI historical min/max
        if "ndvi" in monthly_agg and monthly_agg["ndvi"].dropna().shape[0] >= 3:
            ndvi_min = float(monthly_agg["ndvi"].min())
            ndvi_max = float(monthly_agg["ndvi"].max())
            denom = max(1e-4, ndvi_max - ndvi_min)
            monthly_agg["vci_pct"] = ((monthly_agg["ndvi"] - ndvi_min) / denom * 100.0).clip(0.0, 100.0)
        else:
            monthly_agg["vci_pct"] = np.nan

        # Also evaluate genuine daily window metrics where daily observations exist
        daily_slice = wide[wide.index >= (wide.index.max() - timedelta(days=120))]
        daily_rain = daily_slice["rainfall_mm"].dropna() if "rainfall_mm" in daily_slice else pd.Series(dtype=float)

        def _num(v: Any) -> Optional[float]:
            if v is None or pd.isna(v):
                return None
            return round(float(v), 4)

        existing_features = {
            ef.feature_date: ef
            for ef in db.execute(
                select(EnvironmentalFeature).where(EnvironmentalFeature.spatial_id == dist.name)
            ).scalars().all()
        }

        last_month_idx = monthly_agg.index.max()
        max_obs_str = wide.index.max().strftime("%Y-%m-%d")

        for dt_idx, row in monthly_agg.iterrows():
            is_latest_period = dt_idx == last_month_idx
            f_date = max_obs_str if (is_latest_period and max_obs_str[:7] == dt_idx.strftime("%Y-%m")) else dt_idx.strftime("%Y-%m-%d")
            month_num = int(dt_idx.month)
            missing_flags: List[str] = []

            rain_30 = _num(row.get("rainfall_mm"))
            rain_60 = _num(monthly_agg.loc[:dt_idx, "rainfall_mm"].tail(2).sum(min_count=1)) if "rainfall_mm" in monthly_agg else None
            rain_90 = _num(monthly_agg.loc[:dt_idx, "rainfall_mm"].tail(3).sum(min_count=1)) if "rainfall_mm" in monthly_agg else None
            rain_120 = _num(monthly_agg.loc[:dt_idx, "rainfall_mm"].tail(4).sum(min_count=1)) if "rainfall_mm" in monthly_agg else None

            # Use true 7d/15d daily metrics when we are on the latest period and daily data exists
            rain_7 = None
            rain_15 = None
            cdd = None
            rain_days_30 = None
            heavy_days_30 = None
            heat_days = None

            if is_latest_period and len(daily_rain) >= 7:
                latest_obs_dt = daily_rain.index.max()
                d7 = daily_rain[daily_rain.index > (latest_obs_dt - timedelta(days=7))]
                d15 = daily_rain[daily_rain.index > (latest_obs_dt - timedelta(days=15))]
                d30 = daily_rain[daily_rain.index > (latest_obs_dt - timedelta(days=30))]
                rain_7 = _num(d7.sum()) if len(d7) > 0 else None
                rain_15 = _num(d15.sum()) if len(d15) > 0 else None
                if len(d30) > 0:
                    rain_30 = _num(d30.sum())
                    rain_days_30 = int((d30 >= 2.5).sum())
                    heavy_days_30 = int((d30 >= 64.5).sum())
                    # Count consecutive dry days (<2.5mm) backwards from latest_obs_dt
                    streak = 0
                    for v in reversed(d30.tolist()):
                        if v < 2.5:
                            streak += 1
                        else:
                            break
                    cdd = streak

            if "tmax_c" in daily_slice and is_latest_period:
                tmax_d30 = daily_slice["tmax_c"].dropna().tail(30)
                if len(tmax_d30) > 0:
                    heat_days = int((tmax_d30 >= 40.0).sum())

            normal_rain = rain_climo.get(month_num)
            rain_dep = None
            if rain_30 is not None and normal_rain is not None and normal_rain > 1.0:
                rain_dep = round(((rain_30 - normal_rain) / normal_rain) * 100.0, 2)

            tmean = _num(row.get("tmean_c"))
            tmax = _num(row.get("tmax_c"))
            tmin = _num(row.get("tmin_c"))
            if tmean is None and tmax is not None and tmin is not None:
                tmean = round((tmax + tmin) / 2.0, 3)

            normal_t = temp_climo.get(month_num)
            temp_anom = round(tmean - float(normal_t), 3) if (tmean is not None and normal_t is not None) else None

            sm1 = _num(row.get("soil_moisture_l1"))
            sm2 = _num(row.get("soil_moisture_l2"))
            sm_rank = _num(row.get("soil_moisture_pct_rank"))
            ndvi = _num(row.get("ndvi"))
            ndvi_anom = _num(row.get("ndvi_anomaly"))
            evi = _num(row.get("evi"))
            vci = _num(row.get("vci_pct"))
            et_mm = _num(row.get("et_mm"))
            pet_mm = _num(row.get("pet_mm"))
            rh_pct = _num(row.get("rh_pct"))
            spi1 = _num(row.get("spi_1"))
            spi3 = _num(row.get("spi_3"))
            spi6 = _num(row.get("spi_6"))

            # Seasonal monsoon cumulative rainfall (Jun..Sep or up to month)
            season = _agricultural_season(month_num)
            season_months = [6, 7, 8, 9, 10] if season == "Kharif" else ([11, 12, 1, 2] if season == "Rabi" else [3, 4, 5])
            yr_start = dt_idx - timedelta(days=150)
            seas_slice = monthly_agg.loc[yr_start:dt_idx]
            if "rainfall_mm" in seas_slice:
                seas_vals = seas_slice[seas_slice.index.month.isin(season_months)]["rainfall_mm"].dropna()
                seas_rain = _num(seas_vals.sum()) if not seas_vals.empty else None
            else:
                seas_rain = None

            if rain_30 is None:
                missing_flags.append("RAINFALL_UNAVAILABLE")
            if sm1 is None:
                missing_flags.append("SOIL_MOISTURE_UNAVAILABLE")
            if ndvi is None:
                missing_flags.append("NDVI_UNAVAILABLE")
            if gwl_stats["latest_gwl_m_bgl"] is None:
                missing_flags.append("GWL_NO_STATION_IN_DISTRICT")

            core_fields = [rain_30, rain_60, rain_90, spi1, spi3, tmean, sm1, ndvi, et_mm if et_mm is not None else pet_mm]
            present = sum(1 for f in core_fields if f is not None)
            completeness = round((present / len(core_fields)) * 100.0, 1)

            gwl_val = gwl_stats["latest_gwl_m_bgl"] if is_latest_period else None
            gwl_t7 = gwl_stats["gwl_trend_7d_m"] if is_latest_period else None
            gwl_t30 = gwl_stats["gwl_trend_30d_m"] if is_latest_period else None
            gwl_t90 = gwl_stats["gwl_trend_90d_m"] if is_latest_period else None
            gwl_comp = gwl_stats["gwl_completeness_pct"] if is_latest_period else None

            ef = existing_features.get(f_date)
            if ef is None:
                ef = EnvironmentalFeature(
                    district_name=dist.name,
                    spatial_id=dist.name,
                    feature_date=f_date,
                )
                db.add(ef)

            ef.rain_7d = rain_7
            ef.rain_15d = rain_15
            ef.rain_30d = rain_30
            ef.rain_60d = rain_60
            ef.rain_90d = rain_90
            ef.rain_120d = rain_120
            ef.seasonal_rain_mm = seas_rain
            ef.rainfall_departure_pct = rain_dep
            ef.consecutive_dry_days = cdd
            ef.rain_days_30d = rain_days_30
            ef.heavy_rain_days_30d = heavy_days_30
            ef.spi_1 = spi1
            ef.spi_3 = spi3
            ef.spi_6 = spi6
            ef.tmax_c = tmax
            ef.tmin_c = tmin
            ef.tmean_c = tmean
            ef.temp_anomaly_c = temp_anom
            ef.rh_pct = rh_pct
            ef.et_mm = et_mm
            ef.pet_mm = pet_mm
            ef.heatwave_days = heat_days
            ef.soil_moisture_l1 = sm1
            ef.soil_moisture_l2 = sm2
            ef.soil_moisture_pct_rank = sm_rank
            ef.ndvi = ndvi
            ef.ndvi_anomaly = ndvi_anom
            ef.evi = evi
            ef.vci_pct = vci
            ef.agricultural_season = season
            ef.latest_gwl_m_bgl = gwl_val
            ef.gwl_trend_7d_m = gwl_t7
            ef.gwl_trend_30d_m = gwl_t30
            ef.gwl_trend_90d_m = gwl_t90
            ef.gwl_completeness_pct = gwl_comp
            ef.station_count = gwl_stats["station_count"]
            ef.data_completeness_pct = completeness
            ef.missing_flags = missing_flags
            rows_written += 1
            latest_dates[dist.name] = f_date

    db.commit()
    return {
        "districts_processed": len(latest_dates),
        "feature_rows_upserted": rows_written,
        "latest_feature_dates": latest_dates,
    }


def load_district_feature_dataframe(db: Session, district_name: Optional[str] = None) -> pd.DataFrame:
    stmt = select(EnvironmentalFeature).order_by(EnvironmentalFeature.feature_date.asc())
    if district_name:
        stmt = stmt.where(EnvironmentalFeature.district_name == district_name)
    rows = db.execute(stmt).scalars().all()
    if not rows:
        return pd.DataFrame()
    records = []
    for r in rows:
        records.append(
            {
                "district_name": r.district_name,
                "spatial_id": r.spatial_id,
                "feature_date": r.feature_date,
                "rain_7d": r.rain_7d,
                "rain_15d": r.rain_15d,
                "rain_30d": r.rain_30d,
                "rain_60d": r.rain_60d,
                "rain_90d": r.rain_90d,
                "rain_120d": r.rain_120d,
                "seasonal_rain_mm": r.seasonal_rain_mm,
                "rainfall_departure_pct": r.rainfall_departure_pct,
                "consecutive_dry_days": r.consecutive_dry_days,
                "spi_1": r.spi_1,
                "spi_3": r.spi_3,
                "spi_6": r.spi_6,
                "tmax_c": r.tmax_c,
                "tmin_c": r.tmin_c,
                "tmean_c": r.tmean_c,
                "temp_anomaly_c": r.temp_anomaly_c,
                "rh_pct": r.rh_pct,
                "et_mm": r.et_mm,
                "pet_mm": r.pet_mm,
                "soil_moisture_l1": r.soil_moisture_l1,
                "soil_moisture_l2": r.soil_moisture_l2,
                "soil_moisture_pct_rank": r.soil_moisture_pct_rank,
                "ndvi": r.ndvi,
                "ndvi_anomaly": r.ndvi_anomaly,
                "vci_pct": r.vci_pct,
                "agricultural_season": r.agricultural_season,
                "latest_gwl_m_bgl": r.latest_gwl_m_bgl,
                "gwl_trend_30d_m": r.gwl_trend_30d_m,
                "station_count": r.station_count,
                "data_completeness_pct": r.data_completeness_pct,
                "missing_flags": r.missing_flags,
            }
        )
    df = pd.DataFrame(records)
    df["feature_dt"] = pd.to_datetime(df["feature_date"])
    return df.sort_values(["district_name", "feature_dt"]).reset_index(drop=True)
