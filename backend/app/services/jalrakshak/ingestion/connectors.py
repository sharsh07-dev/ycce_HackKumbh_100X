"""Modular public data ingestion connectors with retry, validation, unit normalization & provenance tracking."""

from __future__ import annotations

import csv
from datetime import date, datetime, timedelta, timezone
import io
import logging
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.domain import Station, ValidatedReading
from app.models.jalrakshak import (
    DataIngestionJob,
    DataSource,
    District,
    ProcessedObservation,
    RawObservation,
)
from app.services.jalrakshak.geography import canonical_vidarbha_district

logger = logging.getLogger("vidarbha_jalrakshak.ingestion")

SENTINEL_MISSING = {-999.0, -9999.0, 9999.0, -99.0}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _is_valid_number(val: Any, min_v: Optional[float] = None, max_v: Optional[float] = None) -> Tuple[bool, str]:
    if val is None:
        return False, "MISSING_SENTINEL"
    try:
        f = float(val)
    except (TypeError, ValueError):
        return False, "MISSING_SENTINEL"
    if pd.isna(f) or f in SENTINEL_MISSING:
        return False, "MISSING_SENTINEL"
    if min_v is not None and f < min_v:
        return False, "OUT_OF_RANGE"
    if max_v is not None and f > max_v:
        return False, "OUT_OF_RANGE"
    return True, "VALID"


def _upsert_observation_pair(
    db: Session,
    *,
    source: DataSource,
    dataset_version: str,
    spatial_id: str,
    district_name: str,
    location_level: str,
    variable: str,
    observation_date: str,
    original_value: Optional[float],
    unit: str,
    data_provenance: str,
    spatial_resolution: str,
    min_v: Optional[float] = None,
    max_v: Optional[float] = None,
    raw_payload: Optional[dict] = None,
) -> Tuple[bool, bool]:
    """Persist immutable RawObservation and normalized ProcessedObservation without fabricating missing values.

    Returns (inserted_or_updated_valid, rejected_or_missing).
    """
    is_valid, qflag = _is_valid_number(original_value, min_v=min_v, max_v=max_v)
    num_val = float(original_value) if is_valid else None

    raw_row = db.execute(
        select(RawObservation).where(
            RawObservation.source_key == source.source_key,
            RawObservation.spatial_id == spatial_id,
            RawObservation.variable == variable,
            RawObservation.observation_date == observation_date,
        )
    ).scalar_one_or_none()
    if raw_row is None:
        raw_row = RawObservation(
            source_id=source.id,
            source_key=source.source_key,
            dataset_version=dataset_version,
            spatial_id=spatial_id,
            location_level=location_level,
            variable=variable,
            observation_date=observation_date,
            original_value=float(original_value) if (original_value is not None and not pd.isna(original_value)) else None,
            unit=unit,
            quality_flag=qflag,
            raw_payload=raw_payload or {},
        )
        db.add(raw_row)
        db.flush()

    proc_row = db.execute(
        select(ProcessedObservation).where(
            ProcessedObservation.source_key == source.source_key,
            ProcessedObservation.spatial_id == spatial_id,
            ProcessedObservation.variable == variable,
            ProcessedObservation.observation_date == observation_date,
        )
    ).scalar_one_or_none()
    if proc_row is None:
        proc_row = ProcessedObservation(
            raw_observation_id=raw_row.id,
            source_key=source.source_key,
            dataset_version=dataset_version,
            spatial_id=spatial_id,
            district_name=district_name,
            observation_date=observation_date,
            variable=variable,
            normalized_value=num_val,
            unit=unit,
            data_provenance=data_provenance,
            spatial_resolution=spatial_resolution,
            quality_flag=qflag if is_valid else "MISSING",
            processing_version="jalrakshak-prep-v1",
        )
        db.add(proc_row)
    else:
        proc_row.normalized_value = num_val
        proc_row.quality_flag = qflag if is_valid else "MISSING"
        proc_row.processed_at = _utcnow()

    return (is_valid, not is_valid)


def _fetch_with_retries(url: str, params: dict, timeout: float = 25.0, max_attempts: int = 3) -> Tuple[dict, int]:
    last_err: Optional[Exception] = None
    for attempt in range(1, max_attempts + 1):
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                resp = client.get(url, params=params)
                resp.raise_for_status()
                return resp.json(), attempt
        except Exception as exc:
            last_err = exc
            if attempt < max_attempts:
                time.sleep(0.4 * attempt)
    raise RuntimeError(f"HTTP fetch failed after {max_attempts} attempts: {last_err}")


def _sync_integrated_archive(db: Session, source: DataSource) -> Tuple[int, int, int, Optional[str]]:
    settings = get_settings()
    csv_path = settings.DATA_DIR / "drought_prediction" / "Drought_Prediction.csv"
    if not csv_path.exists():
        alt = Path("/Users/harshshinde/Downloads/maharashtra-drought-prediction-main/data/Drought_Prediction.csv")
        csv_path = alt if alt.exists() else csv_path
    if not csv_path.exists():
        raise FileNotFoundError(f"Integrated archive not found at {csv_path}")

    df = pd.read_csv(csv_path)
    var_specs = [
        ("rainfall_mm", "rainfall_mm", "mm", "SATELLITE", 0.0, 2500.0),
        ("SoilMoi_0_10", "soil_moisture_l1", "m3/m3", "REANALYSIS", 0.0, 0.8),
        ("SoilMoi_10_40", "soil_moisture_l2", "m3/m3", "REANALYSIS", 0.0, 0.8),
        ("et_mean_mm", "et_mm", "mm", "SATELLITE", 0.0, 120.0),
        ("ndvi", "ndvi", "index", "SATELLITE", -0.2, 1.0),
        ("ndvi_anomaly", "ndvi_anomaly", "zscore", "SATELLITE", -6.0, 6.0),
        ("mean_temp_c", "tmean_c", "degC", "REANALYSIS", -5.0, 55.0),
    ]

    fetched = cleaned = rejected = 0
    latest_dt: Optional[str] = source.latest_observation_date

    # Incremental check: only process rows not yet stored or newer than latest stored date
    existing_cnt = db.execute(
        select(func.count(ProcessedObservation.id)).where(ProcessedObservation.source_key == source.source_key)
    ).scalar_one()

    for _, row in df.iterrows():
        canon = canonical_vidarbha_district(str(row["district"]))
        if not canon:
            continue
        obs_dt = f"{int(row['year']):04d}-{int(row['month']):02d}-01"
        if existing_cnt > 0 and source.latest_observation_date and obs_dt <= source.latest_observation_date:
            continue
        for csv_col, var_name, unit, prov, mn, mx in var_specs:
            val = row.get(csv_col)
            fetched += 1
            ok, bad = _upsert_observation_pair(
                db,
                source=source,
                dataset_version="chirps-modis-gldas-2015-2024",
                spatial_id=canon,
                district_name=canon,
                location_level="district",
                variable=var_name,
                observation_date=obs_dt,
                original_value=val,
                unit=unit,
                data_provenance=prov,
                spatial_resolution="District-aggregated CHIRPS/MODIS/GLDAS",
                min_v=mn,
                max_v=mx,
                raw_payload={"district": str(row["district"]), "spei_class": str(row.get("future_drought_class", ""))},
            )
            cleaned += int(ok)
            rejected += int(bad)
        if latest_dt is None or obs_dt > latest_dt:
            latest_dt = obs_dt

    return fetched, cleaned, rejected, latest_dt


def _sync_nasa_power(
    db: Session,
    source: DataSource,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    district_filter: Optional[str] = None,
) -> Tuple[int, int, int, Optional[str], int]:
    """Fetch genuine daily meteorological observations from NASA POWER for Vidarbha districts."""
    end_d = end_date or date.today()
    if start_date is None:
        start_d = end_d - timedelta(days=120)
    else:
        start_d = start_date

    if start_d > end_d:
        return 0, 0, 0, source.latest_observation_date, 1

    districts = db.execute(select(District).order_by(District.name.asc())).scalars().all()
    if district_filter:
        districts = [d for d in districts if d.name.lower() == district_filter.lower()]

    var_map = {
        "PRECTOTCORR": ("rainfall_mm", "mm", 0.0, 600.0),
        "T2M_MAX": ("tmax_c", "degC", -5.0, 55.0),
        "T2M_MIN": ("tmin_c", "degC", -5.0, 48.0),
        "T2M": ("tmean_c", "degC", -5.0, 52.0),
        "RH2M": ("rh_pct", "%", 0.0, 100.0),
        "ALLSKY_SFC_SW_DWN": ("solar_rad_mj", "MJ/m2/day", 0.0, 45.0),
        "WS2M": ("wind_2m_ms", "m/s", 0.0, 40.0),
    }

    fetched = cleaned = rejected = 0
    max_attempts = 1
    latest_dt = source.latest_observation_date

    for dist in districts:
        payload, attempts = _fetch_with_retries(
            "https://power.larc.nasa.gov/api/temporal/daily/point",
            params={
                "parameters": ",".join(var_map.keys()),
                "community": "AG",
                "longitude": round(dist.longitude, 4),
                "latitude": round(dist.latitude, 4),
                "start": start_d.strftime("%Y%m%d"),
                "end": end_d.strftime("%Y%m%d"),
                "format": "JSON",
            },
        )
        max_attempts = max(max_attempts, attempts)
        params_block = payload.get("properties", {}).get("parameter", {})
        for api_var, (norm_var, unit, mn, mx) in var_map.items():
            series = params_block.get(api_var, {})
            for yyyymmdd, val in series.items():
                obs_dt = f"{yyyymmdd[:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:8]}"
                fetched += 1
                ok, bad = _upsert_observation_pair(
                    db,
                    source=source,
                    dataset_version="power-daily-v9.1",
                    spatial_id=dist.name,
                    district_name=dist.name,
                    location_level="district",
                    variable=norm_var,
                    observation_date=obs_dt,
                    original_value=val,
                    unit=unit,
                    data_provenance="REANALYSIS",
                    spatial_resolution="0.5°x0.625° MERRA-2 Grid (NASA POWER)",
                    min_v=mn,
                    max_v=mx,
                )
                cleaned += int(ok)
                rejected += int(bad)
                if ok and (latest_dt is None or obs_dt > latest_dt):
                    latest_dt = obs_dt

    return fetched, cleaned, rejected, latest_dt, max_attempts


def _sync_era5_open_meteo(
    db: Session,
    source: DataSource,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    district_filter: Optional[str] = None,
) -> Tuple[int, int, int, Optional[str], int]:
    """Fetch genuine ERA5-Land daily soil moisture, ET0, precipitation & temperature via Archive API."""
    end_d = end_date or date.today()
    if start_date is None:
        start_d = end_d - timedelta(days=120)
    else:
        start_d = start_date

    if start_d > end_d:
        return 0, 0, 0, source.latest_observation_date, 1

    districts = db.execute(select(District).order_by(District.name.asc())).scalars().all()
    if district_filter:
        districts = [d for d in districts if d.name.lower() == district_filter.lower()]

    var_map = {
        "precipitation_sum": ("rainfall_mm", "mm", 0.0, 600.0),
        "temperature_2m_max": ("tmax_c", "degC", -5.0, 55.0),
        "temperature_2m_min": ("tmin_c", "degC", -5.0, 48.0),
        "et0_fao_evapotranspiration": ("pet_mm", "mm", 0.0, 25.0),
        "soil_moisture_0_to_7cm_mean": ("soil_moisture_l1", "m3/m3", 0.0, 0.8),
        "soil_moisture_7_to_28cm_mean": ("soil_moisture_l2", "m3/m3", 0.0, 0.8),
    }

    fetched = cleaned = rejected = 0
    max_attempts = 1
    latest_dt = source.latest_observation_date

    for dist in districts:
        payload, attempts = _fetch_with_retries(
            "https://archive-api.open-meteo.com/v1/archive",
            params={
                "latitude": round(dist.latitude, 4),
                "longitude": round(dist.longitude, 4),
                "start_date": start_d.isoformat(),
                "end_date": end_d.isoformat(),
                "daily": ",".join(var_map.keys()),
                "timezone": "Asia/Kolkata",
            },
        )
        max_attempts = max(max_attempts, attempts)
        daily = payload.get("daily", {})
        dates = daily.get("time", [])
        for api_var, (norm_var, unit, mn, mx) in var_map.items():
            vals = daily.get(api_var, [])
            for idx, obs_dt in enumerate(dates):
                val = vals[idx] if idx < len(vals) else None
                fetched += 1
                ok, bad = _upsert_observation_pair(
                    db,
                    source=source,
                    dataset_version="era5-land-reanalysis",
                    spatial_id=dist.name,
                    district_name=dist.name,
                    location_level="district",
                    variable=norm_var,
                    observation_date=obs_dt,
                    original_value=val,
                    unit=unit,
                    data_provenance="REANALYSIS",
                    spatial_resolution="0.1°x0.1° ERA5-Land (~9 km)",
                    min_v=mn,
                    max_v=mx,
                )
                cleaned += int(ok)
                rejected += int(bad)
                if ok and (latest_dt is None or obs_dt > latest_dt):
                    latest_dt = obs_dt

    return fetched, cleaned, rejected, latest_dt, max_attempts


def _sync_gsda_wris_groundwater(db: Session, source: DataSource) -> Tuple[int, int, int, Optional[str]]:
    """Aggregate QC-verified local CGWB/GSDA DWLR station telemetry into station-level groundwater observations."""
    stations = db.execute(select(Station)).scalars().all()
    fetched = cleaned = rejected = 0
    latest_dt = source.latest_observation_date

    for st in stations:
        rows = db.execute(
            select(ValidatedReading)
            .where(ValidatedReading.station_id == st.id)
            .order_by(ValidatedReading.timestamp.desc())
            .limit(360)
        ).scalars().all()
        if not rows:
            continue
        # Daily mean per station (strictly keeping QC VALID values, marking non-valid as MISSING)
        by_day: Dict[str, List[Optional[float]]] = {}
        for r in rows:
            day_str = r.timestamp.date().isoformat()
            by_day.setdefault(day_str, []).append(r.validated_value_m_bgl if r.qc_status == "VALID" else None)

        for day_str, vals in by_day.items():
            valid_vals = [v for v in vals if v is not None]
            day_val = round(sum(valid_vals) / len(valid_vals), 3) if valid_vals else None
            fetched += 1
            ok, bad = _upsert_observation_pair(
                db,
                source=source,
                dataset_version="cgwb-gsda-dwlr-verified",
                spatial_id=st.station_code,
                district_name=st.district,
                location_level="station",
                variable="groundwater_depth_m_bgl",
                observation_date=day_str,
                original_value=day_val,
                unit="m_bgl",
                data_provenance="MEASURED",
                spatial_resolution=f"Station {st.station_code} ({st.aquifer_type})",
                min_v=0.1,
                max_v=200.0,
            )
            cleaned += int(ok)
            rejected += int(bad)
            if ok and (latest_dt is None or day_str > latest_dt):
                latest_dt = day_str

    return fetched, cleaned, rejected, latest_dt


def sync_data_source(
    db: Session,
    source_key: str,
    *,
    trigger_type: str = "manual",
    simulate_failure: bool = False,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    district_filter: Optional[str] = None,
) -> Dict[str, Any]:
    """Run an observable ingestion job for any configured DataSource. Never fabricates data on failure."""
    source = db.execute(select(DataSource).where(DataSource.source_key == source_key)).scalar_one_or_none()
    if source is None:
        raise ValueError(f"Unknown data source '{source_key}'")

    # Prevent duplicate simultaneous RUNNING jobs for the same source
    active_job = db.execute(
        select(DataIngestionJob).where(DataIngestionJob.source_id == source.id, DataIngestionJob.status == "RUNNING")
    ).scalar_one_or_none()
    if active_job is not None:
        raise RuntimeError(f"Ingestion job '{active_job.id}' already RUNNING for source '{source_key}'")

    job = DataIngestionJob(
        source_id=source.id,
        source_key=source.source_key,
        status="RUNNING",
        trigger_type=trigger_type,
        date_from=start_date.isoformat() if start_date else None,
        date_to=end_date.isoformat() if end_date else None,
    )
    db.add(job)
    db.flush()

    try:
        if simulate_failure:
            raise ConnectionError(f"Simulated upstream API timeout/error for source '{source_key}' (no fallback data fabricated)")

        if source.auth_required and not source.is_configured:
            raise PermissionError(
                source.error_details or f"Missing API credentials for '{source.name}'. Configure env variable before sync."
            )

        attempts = 1
        if source_key == "integrated_chirps_modis_gldas":
            fetched, cleaned, rejected, latest_dt = _sync_integrated_archive(db, source)
        elif source_key == "nasa_power":
            fetched, cleaned, rejected, latest_dt, attempts = _sync_nasa_power(
                db, source, start_date=start_date, end_date=end_date, district_filter=district_filter
            )
        elif source_key == "era5_land_open_meteo":
            fetched, cleaned, rejected, latest_dt, attempts = _sync_era5_open_meteo(
                db, source, start_date=start_date, end_date=end_date, district_filter=district_filter
            )
        elif source_key == "gsda_wris_groundwater":
            fetched, cleaned, rejected, latest_dt = _sync_gsda_wris_groundwater(db, source)
        else:
            # Keyed optional connector (IMD / CHIRPS v3 GEE / MODIS LAADS) if key was provided
            raise RuntimeError(
                f"Direct automated endpoint for '{source.name}' requires agency whitelisted URL/adapter configuration."
            )

        total_valid = db.execute(
            select(func.count(ProcessedObservation.id)).where(
                ProcessedObservation.source_key == source.source_key,
                ProcessedObservation.quality_flag == "VALID",
            )
        ).scalar_one()
        total_all = db.execute(
            select(func.count(ProcessedObservation.id)).where(ProcessedObservation.source_key == source.source_key)
        ).scalar_one()

        source.records_imported = int(total_all)
        source.latest_observation_date = latest_dt
        source.last_synced_at = _utcnow()
        source.next_scheduled_sync = _utcnow() + timedelta(hours=24)
        source.data_quality_score = round((total_valid / total_all) * 100.0, 1) if total_all > 0 else 100.0
        source.status = "SYNCED"
        source.error_details = ""

        job.status = "SUCCEEDED"
        job.records_fetched = fetched
        job.records_cleaned = cleaned
        job.records_rejected = rejected
        job.attempt_count = attempts
        job.finished_at = _utcnow()
        db.commit()

    except Exception as exc:
        err_msg = str(exc)
        logger.warning("Ingestion failed for %s: %s", source_key, err_msg)
        job.status = "FAILED"
        job.error_message = err_msg
        job.finished_at = _utcnow()
        source.status = "AUTH_REQUIRED" if isinstance(exc, PermissionError) else "FAILED"
        source.error_details = err_msg
        db.commit()

    return {
        "job_id": job.id,
        "source_key": source.source_key,
        "status": job.status,
        "records_fetched": job.records_fetched,
        "records_cleaned": job.records_cleaned,
        "records_rejected": job.records_rejected,
        "latest_observation_date": source.latest_observation_date,
        "error_message": job.error_message,
    }


def upload_source_csv(db: Session, source_key: str, csv_bytes: bytes, filename: str) -> Dict[str, Any]:
    """Manual CSV ingestion & validation workflow (GSDA / India-WRIS / CHIRPS / MODIS tabular extracts)."""
    source = db.execute(select(DataSource).where(DataSource.source_key == source_key)).scalar_one_or_none()
    if source is None:
        raise ValueError(f"Unknown data source '{source_key}'")

    job = DataIngestionJob(
        source_id=source.id,
        source_key=source.source_key,
        status="RUNNING",
        trigger_type=f"manual_csv:{filename}",
    )
    db.add(job)
    db.flush()

    text = csv_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    fetched = cleaned = rejected = 0
    latest_dt = source.latest_observation_date

    for row in reader:
        raw_dist = row.get("district") or row.get("district_name") or "Nagpur"
        canon = canonical_vidarbha_district(raw_dist) or raw_dist.strip()
        obs_dt = (row.get("date") or row.get("observation_date") or row.get("timestamp") or "")[:10]
        if not obs_dt:
            rejected += 1
            continue
        var = (row.get("variable") or "rainfall_mm").strip()
        val = row.get("value") or row.get("normalized_value") or row.get("original_value")
        unit = (row.get("unit") or "mm").strip()
        spatial_id = (row.get("station_code") or row.get("spatial_id") or canon).strip()
        loc_level = "station" if row.get("station_code") else "district"
        fetched += 1
        ok, bad = _upsert_observation_pair(
            db,
            source=source,
            dataset_version=f"manual-csv-{filename}",
            spatial_id=spatial_id,
            district_name=canon,
            location_level=loc_level,
            variable=var,
            observation_date=obs_dt,
            original_value=val,
            unit=unit,
            data_provenance="MEASURED" if loc_level == "station" else "REANALYSIS",
            spatial_resolution=f"Manual CSV Upload ({filename})",
        )
        cleaned += int(ok)
        rejected += int(bad)
        if ok and (latest_dt is None or obs_dt > latest_dt):
            latest_dt = obs_dt

    total_all = db.execute(
        select(func.count(ProcessedObservation.id)).where(ProcessedObservation.source_key == source.source_key)
    ).scalar_one()
    source.records_imported = int(total_all)
    source.latest_observation_date = latest_dt
    source.last_synced_at = _utcnow()
    source.status = "SYNCED"
    source.error_details = ""

    job.status = "SUCCEEDED"
    job.records_fetched = fetched
    job.records_cleaned = cleaned
    job.records_rejected = rejected
    job.finished_at = _utcnow()
    db.commit()

    return {
        "job_id": job.id,
        "source_key": source_key,
        "status": "SUCCEEDED",
        "records_fetched": fetched,
        "records_cleaned": cleaned,
        "records_rejected": rejected,
        "latest_observation_date": latest_dt,
    }
