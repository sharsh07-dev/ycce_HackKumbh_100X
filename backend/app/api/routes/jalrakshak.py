"""VIDARBHA JALRAKSHAK — Production Data Ingestion, Multi-Horizon Drought ML & Early Warning APIs."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.security import RoleName, get_current_user, require_roles
from app.db.session import get_db, session_scope
from app.models.domain import AuditLog, Station, User, ValidatedReading
from app.models.jalrakshak import (
    DataIngestionJob,
    DataSource,
    District,
    DroughtAlert,
    DroughtForecast,
    EnvironmentalFeature,
    JalrakshakIntervention,
    JalrakshakModel,
    ModelEvaluation,
    ModelTrainingRun,
    ProcessedObservation,
    Taluka,
    Village,
)
from app.services.jalrakshak.features import build_district_features
from app.services.jalrakshak.ingestion import sync_data_source, upload_source_csv
from app.services.jalrakshak.ml import (
    SUPPORTED_HORIZONS,
    generate_forecast_for_district,
    generate_vidarbha_forecasts,
    train_jalrakshak_models,
)
from app.services.jalrakshak.planning import acknowledge_drought_alert

router = APIRouter(tags=["Vidarbha Jalrakshak"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _bg_sync_source(source_key: str, simulate_failure: bool, district_filter: Optional[str]) -> None:
    with session_scope() as db:
        res = sync_data_source(
            db,
            source_key,
            trigger_type="api_background",
            simulate_failure=simulate_failure,
            district_filter=district_filter,
        )
        if res.get("status") == "SUCCEEDED" and res.get("records_cleaned", 0) > 0:
            build_district_features(db, district_filter=district_filter)


def _bg_train_models(horizons: List[int]) -> None:
    with session_scope() as db:
        train_jalrakshak_models(db, horizons=horizons, rebuild_features=True)


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------


class SyncRequest(BaseModel):
    background: bool = False
    simulate_failure: bool = False
    district_filter: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None


class ForecastGenerateRequest(BaseModel):
    district_name: Optional[str] = None  # None -> generate for all 11 Vidarbha districts
    taluka_name: Optional[str] = None
    horizon_days: int = Field(default=30)
    horizons: Optional[List[int]] = None
    target_type: str = Field(default="composite")
    auto_create_alerts: bool = True


class TrainRequest(BaseModel):
    horizons: List[int] = Field(default_factory=lambda: [30, 60, 90])
    background: bool = False
    rebuild_features: bool = True


class AcknowledgeAlertRequest(BaseModel):
    status: str = Field(default="ACKNOWLEDGED")  # ACKNOWLEDGED | ACTION_IN_PROGRESS | RESOLVED
    feedback_notes: str = Field(default="")
    post_intervention_outcome: str = Field(default="")


class InterventionCreateRequest(BaseModel):
    alert_id: Optional[str] = None
    district_name: str
    taluka_name: Optional[str] = None
    intervention_type: str = "farm_pond_rainwater_harvesting"
    title: str
    reason: str
    hydrogeology_check: str = "Verified against district aquifer & soil profile"
    expected_benefit: str = ""
    stakeholder: str = "District Water Management Officer"
    priority: str = "HIGH"


class InterventionPatchRequest(BaseModel):
    status: str  # PROPOSED | APPROVED | IN_PROGRESS | COMPLETED | VERIFIED
    expected_benefit: Optional[str] = None


# ---------------------------------------------------------------------------
# 1. Data Sources & Data Quality
# ---------------------------------------------------------------------------


def _serialize_source(s: DataSource) -> Dict[str, Any]:
    return {
        "id": s.id,
        "source_key": s.source_key,
        "name": s.name,
        "category": s.category,
        "provider_url": s.provider_url,
        "access_mode": s.access_mode,
        "spatial_resolution": s.spatial_resolution,
        "spatial_coverage": s.spatial_coverage,
        "update_cadence": s.update_cadence,
        "auth_required": s.auth_required,
        "is_configured": s.is_configured,
        "status": s.status,
        "latest_observation_date": s.latest_observation_date,
        "last_synced_at": s.last_synced_at.isoformat() if s.last_synced_at else None,
        "next_scheduled_sync": s.next_scheduled_sync.isoformat() if s.next_scheduled_sync else None,
        "historical_coverage": s.historical_coverage,
        "records_imported": s.records_imported,
        "data_quality_score": s.data_quality_score,
        "error_details": s.error_details,
        "license_notes": s.license_notes,
    }


@router.get("/data-sources")
def list_data_sources(db: Session = Depends(get_db)) -> Dict[str, Any]:
    sources = db.execute(select(DataSource).order_by(DataSource.category.asc(), DataSource.name.asc())).scalars().all()
    jobs = db.execute(select(DataIngestionJob).order_by(desc(DataIngestionJob.started_at)).limit(25)).scalars().all()
    return {
        "count": len(sources),
        "sources": [_serialize_source(s) for s in sources],
        "recent_jobs": [
            {
                "id": j.id,
                "source_key": j.source_key,
                "status": j.status,
                "trigger_type": j.trigger_type,
                "records_fetched": j.records_fetched,
                "records_cleaned": j.records_cleaned,
                "records_rejected": j.records_rejected,
                "attempt_count": j.attempt_count,
                "error_message": j.error_message,
                "started_at": j.started_at.isoformat() if j.started_at else None,
                "finished_at": j.finished_at.isoformat() if j.finished_at else None,
            }
            for j in jobs
        ],
    }


@router.get("/data-sources/status")
def get_data_sources_status(db: Session = Depends(get_db)) -> Dict[str, Any]:
    sources = db.execute(select(DataSource)).scalars().all()
    failed = [s.source_key for s in sources if s.status == "FAILED"]
    auth_req = [s.source_key for s in sources if s.status == "AUTH_REQUIRED"]
    synced = [s.source_key for s in sources if s.status == "SYNCED"]
    total_records = sum(s.records_imported for s in sources)
    return {
        "synced_count": len(synced),
        "failed_count": len(failed),
        "auth_required_count": len(auth_req),
        "total_imported_records": total_records,
        "failed_sources": failed,
        "auth_required_sources": auth_req,
        "sources": [_serialize_source(s) for s in sources],
    }


@router.post("/data-sources/{source_id}/sync")
def trigger_data_source_sync(
    source_id: str,
    payload: SyncRequest = SyncRequest(),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: Session = Depends(get_db),
    _user: User = Depends(
        require_roles(RoleName.POLICYMAKER, RoleName.RESEARCHER, RoleName.WATER_MANAGER, RoleName.DROUGHT_DETECTION)
    ),
) -> Dict[str, Any]:
    src = db.execute(
        select(DataSource).where((DataSource.id == source_id) | (DataSource.source_key == source_id))
    ).scalar_one_or_none()
    if src is None:
        raise HTTPException(status_code=404, detail=f"Data source '{source_id}' not found")

    if payload.background:
        background_tasks.add_task(_bg_sync_source, src.source_key, payload.simulate_failure, payload.district_filter)
        return {"status": "QUEUED", "source_key": src.source_key, "message": "Ingestion queued in background"}

    sd = date.fromisoformat(payload.start_date) if payload.start_date else None
    ed = date.fromisoformat(payload.end_date) if payload.end_date else None
    try:
        res = sync_data_source(
            db,
            src.source_key,
            trigger_type="api_sync",
            simulate_failure=payload.simulate_failure,
            start_date=sd,
            end_date=ed,
            district_filter=payload.district_filter,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    if res.get("status") == "SUCCEEDED" and res.get("records_cleaned", 0) > 0:
        build_district_features(db, district_filter=payload.district_filter)
    return res


@router.post("/data-sources/{source_id}/upload")
async def upload_manual_source_csv(
    source_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _user: User = Depends(
        require_roles(RoleName.POLICYMAKER, RoleName.RESEARCHER, RoleName.WATER_MANAGER, RoleName.DROUGHT_DETECTION)
    ),
) -> Dict[str, Any]:
    src = db.execute(
        select(DataSource).where((DataSource.id == source_id) | (DataSource.source_key == source_id))
    ).scalar_one_or_none()
    if src is None:
        raise HTTPException(status_code=404, detail=f"Data source '{source_id}' not found")

    raw_bytes = await file.read()
    res = upload_source_csv(db, src.source_key, raw_bytes, file.filename or "upload.csv")
    if res.get("records_cleaned", 0) > 0:
        build_district_features(db)
    return res


@router.get("/data-quality")
def get_data_quality_report(db: Session = Depends(get_db)) -> Dict[str, Any]:
    sources = db.execute(select(DataSource)).scalars().all()
    districts = db.execute(select(District).order_by(District.name.asc())).scalars().all()
    dist_rows = []
    warnings = []

    for s in sources:
        if s.status == "FAILED":
            warnings.append(f"Source '{s.name}' failed: {s.error_details}")
        elif s.status == "AUTH_REQUIRED":
            warnings.append(f"Source '{s.name}' requires credentials ({s.error_details})")

    for d in districts:
        ef = db.execute(
            select(EnvironmentalFeature)
            .where(EnvironmentalFeature.district_name == d.name)
            .order_by(desc(EnvironmentalFeature.feature_date))
        ).scalars().first()
        st_count = db.execute(select(func.count(Station.id)).where(Station.district == d.name)).scalar_one()
        flags = ef.missing_flags if ef else ["NO_FEATURES"]
        comp = ef.data_completeness_pct if ef else 0.0
        if comp < 65.0:
            warnings.append(f"{d.name} completeness is {comp}% ({', '.join(flags)})")
        dist_rows.append(
            {
                "district_name": d.name,
                "latest_feature_date": ef.feature_date if ef else None,
                "data_completeness_pct": comp,
                "station_count": int(st_count),
                "gwl_completeness_pct": ef.gwl_completeness_pct if ef else 0.0,
                "missing_flags": flags,
            }
        )

    return {
        "overall_source_quality_pct": round(
            sum(s.data_quality_score for s in sources if s.records_imported > 0)
            / max(1, len([s for s in sources if s.records_imported > 0])),
            1,
        ),
        "warnings": warnings,
        "districts": dist_rows,
    }


# ---------------------------------------------------------------------------
# 2. Geographic Hierarchy & Stations
# ---------------------------------------------------------------------------


@router.get("/locations/districts")
def list_vidarbha_districts(db: Session = Depends(get_db)) -> Dict[str, Any]:
    rows = db.execute(select(District).order_by(District.division.asc(), District.name.asc())).scalars().all()
    out = []
    for d in rows:
        st_count = db.execute(select(func.count(Station.id)).where(Station.district == d.name)).scalar_one()
        out.append(
            {
                "id": d.id,
                "name": d.name,
                "division": d.division,
                "state": "Maharashtra",
                "latitude": d.latitude,
                "longitude": d.longitude,
                "elevation_m": d.elevation_m,
                "aquifer_type": d.major_aquifer,
                "soil_type": d.dominant_soil,
                "land_use": d.land_use,
                "historical_drought_freq_pct": d.historical_drought_freq_pct,
                "station_count": int(st_count),
            }
        )
    return {"count": len(out), "districts": out}


@router.get("/locations/talukas")
def list_vidarbha_talukas(district: Optional[str] = None, db: Session = Depends(get_db)) -> Dict[str, Any]:
    stmt = select(Taluka).order_by(Taluka.district_name.asc(), Taluka.name.asc())
    if district:
        stmt = stmt.where(Taluka.district_name == district)
    rows = db.execute(stmt).scalars().all()
    return {
        "count": len(rows),
        "talukas": [
            {
                "id": t.id,
                "name": t.name,
                "district_name": t.district_name,
                "latitude": t.latitude,
                "longitude": t.longitude,
                "land_use": t.land_use,
                "resolution_note": "Taluka centroid mapped; meteorological/satellite features inherit district/0.1-0.5° grid unless local stations exist.",
            }
            for t in rows
        ],
    }


@router.get("/locations/villages")
def list_vidarbha_villages(
    district: Optional[str] = None,
    taluka: Optional[str] = None,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = select(Village).order_by(Village.district_name.asc(), Village.taluka_name.asc(), Village.name.asc())
    if district:
        stmt = stmt.where(Village.district_name == district)
    if taluka:
        stmt = stmt.where(Village.taluka_name == taluka)
    rows = db.execute(stmt).scalars().all()
    return {
        "count": len(rows),
        "villages": [
            {
                "id": v.id,
                "name": v.name,
                "taluka_name": v.taluka_name,
                "district_name": v.district_name,
                "latitude": v.latitude,
                "longitude": v.longitude,
                "source_provenance": v.source_provenance,
                "boundary_verified": v.boundary_verified,
                "station_coverage_available": v.station_coverage_available,
            }
            for v in rows
        ],
    }


@router.get("/locations/monitoring-stations")
def list_monitoring_stations(district: Optional[str] = None, db: Session = Depends(get_db)) -> Dict[str, Any]:
    stmt = select(Station).where(Station.is_active.is_(True)).order_by(Station.district.asc(), Station.station_code.asc())
    if district:
        stmt = stmt.where(Station.district == district)
    stations = db.execute(stmt).scalars().all()
    out = []
    for s in stations:
        latest = db.execute(
            select(ValidatedReading)
            .where(ValidatedReading.station_id == s.id, ValidatedReading.qc_status == "VALID")
            .order_by(desc(ValidatedReading.timestamp))
        ).scalars().first()
        prior = db.execute(
            select(ValidatedReading)
            .where(ValidatedReading.station_id == s.id, ValidatedReading.qc_status == "VALID")
            .order_by(ValidatedReading.timestamp.asc())
        ).scalars().first()
        trend_m = (
            round(float(latest.validated_value_m_bgl) - float(prior.validated_value_m_bgl), 3)
            if (latest and prior and latest.validated_value_m_bgl is not None and prior.validated_value_m_bgl is not None)
            else None
        )
        out.append(
            {
                "id": s.id,
                "station_code": s.station_code,
                "name": s.name,
                "district": s.district,
                "taluka": s.taluka,
                "latitude": s.latitude,
                "longitude": s.longitude,
                "aquifer_type": s.aquifer_type,
                "well_depth_m": s.well_depth_m,
                "critical_threshold_m": s.critical_threshold_m,
                "latest_gwl_m_bgl": round(float(latest.validated_value_m_bgl), 3) if latest and latest.validated_value_m_bgl else None,
                "latest_timestamp": latest.timestamp.isoformat() if latest else None,
                "observed_change_m": trend_m,  # positive = water table deeper (decline)
                "data_provenance": "MEASURED_DWLR",
            }
        )
    return {
        "count": len(out),
        "depth_convention": "Depth below ground level (m bgl): larger values mean deeper water table (greater depletion).",
        "stations": out,
    }


# ---------------------------------------------------------------------------
# 3. Historical & Cleaned Environmental Observations
# ---------------------------------------------------------------------------


def _query_observations(db: Session, variables: List[str], district: Optional[str], limit: int) -> List[Dict[str, Any]]:
    stmt = (
        select(ProcessedObservation)
        .where(ProcessedObservation.variable.in_(variables))
        .order_by(desc(ProcessedObservation.observation_date))
        .limit(limit)
    )
    if district:
        stmt = stmt.where(ProcessedObservation.district_name == district)
    rows = db.execute(stmt).scalars().all()
    return [
        {
            "district_name": r.district_name,
            "spatial_id": r.spatial_id,
            "observation_date": r.observation_date,
            "variable": r.variable,
            "value": r.normalized_value,
            "unit": r.unit,
            "source_key": r.source_key,
            "data_provenance": r.data_provenance,
            "spatial_resolution": r.spatial_resolution,
            "quality_flag": r.quality_flag,
        }
        for r in reversed(rows)
    ]


@router.get("/observations/rainfall")
def get_rainfall_observations(
    district: Optional[str] = "Nagpur",
    limit: int = Query(default=180, ge=10, le=2000),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return {"district": district, "observations": _query_observations(db, ["rainfall_mm", "tmax_c", "tmin_c", "tmean_c"], district, limit)}


@router.get("/observations/soil-moisture")
def get_soil_moisture_observations(
    district: Optional[str] = "Nagpur",
    limit: int = Query(default=180, ge=10, le=2000),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return {"district": district, "observations": _query_observations(db, ["soil_moisture_l1", "soil_moisture_l2", "pet_mm"], district, limit)}


@router.get("/observations/vegetation")
def get_vegetation_observations(
    district: Optional[str] = "Nagpur",
    limit: int = Query(default=180, ge=10, le=2000),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return {"district": district, "observations": _query_observations(db, ["ndvi", "ndvi_anomaly", "et_mm"], district, limit)}


@router.get("/observations/groundwater")
def get_groundwater_observations(
    district: Optional[str] = None,
    station_code: Optional[str] = None,
    limit: int = Query(default=200, ge=10, le=2000),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = (
        select(ValidatedReading, Station)
        .join(Station, ValidatedReading.station_id == Station.id)
        .where(ValidatedReading.validated_value_m_bgl.isnot(None))
        .order_by(desc(ValidatedReading.timestamp))
        .limit(limit)
    )
    if district:
        stmt = stmt.where(Station.district == district)
    if station_code:
        stmt = stmt.where(Station.station_code == station_code)
    rows = db.execute(stmt).all()
    series = [
        {
            "station_code": st.station_code,
            "station_name": st.name,
            "district": st.district,
            "timestamp": r.timestamp.isoformat(),
            "depth_m_bgl": round(float(r.validated_value_m_bgl), 3),
            "qc_status": r.qc_status,
            "provenance": "MEASURED_DWLR",
        }
        for r, st in reversed(rows)
    ]
    return {
        "count": len(series),
        "depth_convention": "Inverse: higher m bgl means deeper groundwater table.",
        "observations": series,
    }


@router.get("/observations/features")
def get_district_feature_timeline(
    district: str = "Nagpur",
    months: int = Query(default=36, ge=6, le=140),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.execute(
        select(EnvironmentalFeature)
        .where(EnvironmentalFeature.district_name == district)
        .order_by(desc(EnvironmentalFeature.feature_date))
        .limit(months)
    ).scalars().all()
    return {
        "district_name": district,
        "count": len(rows),
        "timeline": [
            {
                "feature_date": r.feature_date,
                "rain_30d": r.rain_30d,
                "rain_60d": r.rain_60d,
                "rain_90d": r.rain_90d,
                "rainfall_departure_pct": r.rainfall_departure_pct,
                "spi_1": r.spi_1,
                "spi_3": r.spi_3,
                "spi_6": r.spi_6,
                "tmean_c": r.tmean_c,
                "soil_moisture_l1": r.soil_moisture_l1,
                "soil_moisture_pct_rank": r.soil_moisture_pct_rank,
                "ndvi": r.ndvi,
                "ndvi_anomaly": r.ndvi_anomaly,
                "vci_pct": r.vci_pct,
                "et_mm": r.et_mm,
                "agricultural_season": r.agricultural_season,
                "latest_gwl_m_bgl": r.latest_gwl_m_bgl,
                "gwl_trend_30d_m": r.gwl_trend_30d_m,
                "data_completeness_pct": r.data_completeness_pct,
                "missing_flags": r.missing_flags,
            }
            for r in reversed(rows)
        ],
    }


# ---------------------------------------------------------------------------
# 4. Forecasts & Multi-Horizon Comparisons
# ---------------------------------------------------------------------------


def _serialize_forecast(f: DroughtForecast) -> Dict[str, Any]:
    return {
        "id": f.id,
        "forecast_code": f.forecast_code,
        "location_id": f.location_id,
        "district_name": f.district_name,
        "taluka_name": f.taluka_name,
        "location_level": f.location_level,
        "spatial_resolution": f.spatial_resolution,
        "target_type": f.target_type,
        "horizon_days": f.horizon_days,
        "forecast_window_start": f.forecast_window_start,
        "forecast_window_end": f.forecast_window_end,
        "horizon_label": f.horizon_label,
        "is_seasonal_outlook": f.is_seasonal_outlook,
        "model_id": f.model_id,
        "model_name": f.model_name,
        "model_version": f.model_version,
        "evaluation_id": f.evaluation_id,
        "input_data_cutoff": f.input_data_cutoff,
        "data_freshness_hours": f.data_freshness_hours,
        "source_dataset_versions": f.source_dataset_versions,
        "data_sufficiency_status": f.data_sufficiency_status,
        "predicted_value": f.predicted_value,
        "lower_90": f.lower_90,
        "upper_90": f.upper_90,
        "probability": f.probability,
        "risk_category": f.risk_category,
        "confidence_level": f.confidence_level,
        "meteorological_risk_prob": f.meteorological_risk_prob,
        "agricultural_risk_prob": f.agricultural_risk_prob,
        "groundwater_risk_prob": f.groundwater_risk_prob,
        "expected_rainfall_anomaly_pct": f.expected_rainfall_anomaly_pct,
        "expected_soil_moisture_pct": f.expected_soil_moisture_pct,
        "predicted_gwl_depth_m_bgl": f.predicted_gwl_depth_m_bgl,
        "composite_weights": f.composite_weights,
        "shap_factors": f.shap_factors,
        "explanation_en": f.explanation_en,
        "explanation_hi": f.explanation_hi,
        "explanation_mr": f.explanation_mr,
        "preventive_actions": f.preventive_actions,
        "created_at": f.created_at.isoformat() if f.created_at else None,
        "trajectory": [
            {
                "step_day": p.step_day,
                "window_date": p.window_date,
                "predicted_value": p.predicted_value,
                "lower_bound": p.lower_bound,
                "upper_bound": p.upper_bound,
                "probability": p.probability,
            }
            for p in sorted(f.predictions, key=lambda x: x.step_day)
        ],
    }


@router.post("/forecasts/generate")
def generate_forecasts_endpoint(
    payload: ForecastGenerateRequest = ForecastGenerateRequest(),
    db: Session = Depends(get_db),
    _user: User = Depends(
        require_roles(RoleName.POLICYMAKER, RoleName.RESEARCHER, RoleName.WATER_MANAGER, RoleName.DROUGHT_DETECTION)
    ),
) -> Dict[str, Any]:
    try:
        if payload.district_name:
            hs = payload.horizons or [payload.horizon_days]
            res = [
                generate_forecast_for_district(
                    db,
                    district_name=payload.district_name,
                    taluka_name=payload.taluka_name,
                    horizon_days=h,
                    target_type=payload.target_type,
                    auto_create_alerts=payload.auto_create_alerts,
                )
                for h in hs
            ]
        else:
            hs = payload.horizons or [payload.horizon_days]
            res = generate_vidarbha_forecasts(
                db,
                horizons=hs,
                target_type=payload.target_type,
                auto_create_alerts=payload.auto_create_alerts,
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    return {"count": len(res), "forecasts": [_serialize_forecast(f) for f in res]}


@router.get("/forecasts")
def list_forecasts(
    district_name: Optional[str] = None,
    horizon_days: Optional[int] = None,
    target_type: Optional[str] = None,
    limit: int = Query(default=60, ge=1, le=200),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = select(DroughtForecast).order_by(desc(DroughtForecast.created_at)).limit(limit)
    if district_name:
        stmt = stmt.where(DroughtForecast.district_name == district_name)
    if horizon_days:
        stmt = stmt.where(DroughtForecast.horizon_days == horizon_days)
    if target_type:
        stmt = stmt.where(DroughtForecast.target_type == target_type)
    rows = db.execute(stmt).scalars().all()
    return {"count": len(rows), "forecasts": [_serialize_forecast(f) for f in rows]}


@router.get("/forecasts/compare")
def compare_horizons_endpoint(
    district: str = "Nagpur",
    target_type: str = "composite",
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    out = []
    for h in SUPPORTED_HORIZONS:
        fc = db.execute(
            select(DroughtForecast)
            .where(
                DroughtForecast.district_name == district,
                DroughtForecast.horizon_days == h,
                DroughtForecast.target_type == target_type,
            )
            .order_by(desc(DroughtForecast.created_at))
        ).scalars().first()
        if fc is not None:
            out.append(_serialize_forecast(fc))
    return {"district": district, "target_type": target_type, "horizons": out}


@router.get("/forecasts/location/{location_id}")
def get_forecasts_for_location(location_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    rows = db.execute(
        select(DroughtForecast)
        .where((DroughtForecast.location_id == location_id) | (DroughtForecast.district_name == location_id))
        .order_by(desc(DroughtForecast.created_at))
        .limit(20)
    ).scalars().all()
    return {"location_id": location_id, "count": len(rows), "forecasts": [_serialize_forecast(f) for f in rows]}


@router.get("/forecasts/{forecast_id}")
def get_forecast_by_id(forecast_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    fc = db.execute(
        select(DroughtForecast).where((DroughtForecast.id == forecast_id) | (DroughtForecast.forecast_code == forecast_id))
    ).scalar_one_or_none()
    if fc is None:
        raise HTTPException(status_code=404, detail="Forecast not found")
    return _serialize_forecast(fc)


# ---------------------------------------------------------------------------
# 5. Machine Learning Registry & Chronological Evaluation
# ---------------------------------------------------------------------------


@router.post("/models/train")
def train_models_endpoint(
    payload: TrainRequest = TrainRequest(),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: Session = Depends(get_db),
    _user: User = Depends(
        require_roles(RoleName.POLICYMAKER, RoleName.RESEARCHER, RoleName.WATER_MANAGER, RoleName.DROUGHT_DETECTION)
    ),
) -> Dict[str, Any]:
    invalid = [h for h in payload.horizons if h not in SUPPORTED_HORIZONS]
    if invalid:
        raise HTTPException(status_code=400, detail=f"Invalid horizons {invalid}; supported={SUPPORTED_HORIZONS}")
    if payload.background:
        background_tasks.add_task(_bg_train_models, payload.horizons)
        return {"status": "QUEUED", "horizons": payload.horizons}
    return train_jalrakshak_models(db, horizons=payload.horizons, rebuild_features=payload.rebuild_features)


@router.get("/models")
def list_jalrakshak_models(db: Session = Depends(get_db)) -> Dict[str, Any]:
    rows = db.execute(
        select(JalrakshakModel).order_by(JalrakshakModel.target_type.asc(), JalrakshakModel.horizon_days.asc(), desc(JalrakshakModel.is_champion))
    ).scalars().all()
    runs = db.execute(select(ModelTrainingRun).order_by(desc(ModelTrainingRun.started_at)).limit(40)).scalars().all()
    return {
        "count": len(rows),
        "models": [
            {
                "id": m.id,
                "model_key": m.model_key,
                "model_name": m.model_name,
                "target_type": m.target_type,
                "algorithm": m.algorithm,
                "horizon_days": m.horizon_days,
                "version": m.version,
                "artifact_path": m.artifact_path,
                "is_champion": m.is_champion,
                "feature_names": m.feature_names,
                "threshold_definition": m.threshold_definition,
            }
            for m in rows
        ],
        "training_runs": [
            {
                "id": r.id,
                "model_id": r.model_id,
                "status": r.status,
                "train_start_date": r.train_start_date,
                "train_end_date": r.train_end_date,
                "backtest_splits": r.backtest_splits,
                "sample_count": r.sample_count,
                "notes": r.notes,
                "finished_at": r.finished_at.isoformat() if r.finished_at else None,
            }
            for r in runs
        ],
    }


@router.get("/models/performance")
def get_model_performance(
    target_type: Optional[str] = None,
    horizon_days: Optional[int] = None,
    district_name: Optional[str] = None,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = (
        select(ModelEvaluation, JalrakshakModel)
        .join(JalrakshakModel, ModelEvaluation.model_id == JalrakshakModel.id)
        .order_by(JalrakshakModel.target_type.asc(), JalrakshakModel.horizon_days.asc(), desc(JalrakshakModel.is_champion))
    )
    if target_type:
        stmt = stmt.where(ModelEvaluation.target_type == target_type)
    if horizon_days:
        stmt = stmt.where(ModelEvaluation.horizon_days == horizon_days)
    if district_name:
        stmt = stmt.where(ModelEvaluation.district_name == district_name)

    rows = db.execute(stmt).all()
    return {
        "count": len(rows),
        "evaluations": [
            {
                "id": ev.id,
                "model_id": m.id,
                "model_key": m.model_key,
                "model_name": m.model_name,
                "algorithm": m.algorithm,
                "is_champion": m.is_champion,
                "district_name": ev.district_name,
                "target_type": ev.target_type,
                "horizon_days": ev.horizon_days,
                "model_version": ev.model_version,
                "mae": ev.mae,
                "rmse": ev.rmse,
                "r2": ev.r2,
                "precision": ev.precision,
                "recall": ev.recall,
                "f1_score": ev.f1_score,
                "roc_auc": ev.roc_auc,
                "pr_auc": ev.pr_auc,
                "brier_score": ev.brier_score,
                "baseline_f1": ev.baseline_f1,
            }
            for ev, m in rows
        ],
    }


@router.get("/models/{model_id}")
def get_model_detail(model_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    m = db.execute(select(JalrakshakModel).where((JalrakshakModel.id == model_id) | (JalrakshakModel.model_key == model_id))).scalar_one_or_none()
    if m is None:
        raise HTTPException(status_code=404, detail="Model not found")
    evals = db.execute(select(ModelEvaluation).where(ModelEvaluation.model_id == m.id)).scalars().all()
    return {
        "id": m.id,
        "model_key": m.model_key,
        "model_name": m.model_name,
        "target_type": m.target_type,
        "algorithm": m.algorithm,
        "horizon_days": m.horizon_days,
        "version": m.version,
        "is_champion": m.is_champion,
        "feature_names": m.feature_names,
        "threshold_definition": m.threshold_definition,
        "evaluations": [
            {
                "district_name": e.district_name,
                "mae": e.mae,
                "rmse": e.rmse,
                "r2": e.r2,
                "precision": e.precision,
                "recall": e.recall,
                "f1_score": e.f1_score,
                "roc_auc": e.roc_auc,
                "brier_score": e.brier_score,
                "baseline_f1": e.baseline_f1,
            }
            for e in evals
        ],
    }


# ---------------------------------------------------------------------------
# 6. Early Warning Alerts & Interventions + Regional Overview
# ---------------------------------------------------------------------------


@router.get("/alerts")
def list_drought_alerts(
    district_name: Optional[str] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = select(DroughtAlert).order_by(desc(DroughtAlert.created_at))
    if district_name:
        stmt = stmt.where(DroughtAlert.district_name == district_name)
    if status:
        stmt = stmt.where(DroughtAlert.status == status)
    rows = db.execute(stmt).scalars().all()
    return {
        "count": len(rows),
        "alerts": [
            {
                "id": a.id,
                "alert_code": a.alert_code,
                "forecast_id": a.forecast_id,
                "district_name": a.district_name,
                "taluka_name": a.taluka_name,
                "horizon_days": a.horizon_days,
                "risk_category": a.risk_category,
                "probability": a.probability,
                "status": a.status,
                "title": a.title,
                "explanation": a.explanation,
                "top_factors": a.top_factors,
                "preventive_recommendations": a.preventive_recommendations,
                "assigned_role": a.assigned_role,
                "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
                "feedback_notes": a.feedback_notes,
                "post_intervention_outcome": a.post_intervention_outcome,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in rows
        ],
    }


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert_endpoint(
    alert_id: str,
    payload: AcknowledgeAlertRequest = AcknowledgeAlertRequest(),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        alert = acknowledge_drought_alert(
            db,
            alert_id,
            user=user,
            feedback_notes=payload.feedback_notes,
            status=payload.status,
            post_intervention_outcome=payload.post_intervention_outcome,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "id": alert.id,
        "alert_code": alert.alert_code,
        "status": alert.status,
        "acknowledged_at": alert.acknowledged_at.isoformat() if alert.acknowledged_at else None,
        "feedback_notes": alert.feedback_notes,
        "post_intervention_outcome": alert.post_intervention_outcome,
    }


@router.get("/interventions")
def list_interventions(
    district_name: Optional[str] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = select(JalrakshakIntervention).order_by(desc(JalrakshakIntervention.created_at))
    if district_name:
        stmt = stmt.where(JalrakshakIntervention.district_name == district_name)
    if status:
        stmt = stmt.where(JalrakshakIntervention.status == status)
    rows = db.execute(stmt).scalars().all()
    return {
        "count": len(rows),
        "interventions": [
            {
                "id": iv.id,
                "alert_id": iv.alert_id,
                "district_name": iv.district_name,
                "taluka_name": iv.taluka_name,
                "intervention_type": iv.intervention_type,
                "title": iv.title,
                "reason": iv.reason,
                "supporting_data": iv.supporting_data,
                "hydrogeology_check": iv.hydrogeology_check,
                "expected_benefit": iv.expected_benefit,
                "stakeholder": iv.stakeholder,
                "priority": iv.priority,
                "status": iv.status,
                "created_at": iv.created_at.isoformat() if iv.created_at else None,
            }
            for iv in rows
        ],
    }


@router.post("/interventions")
def create_intervention(
    payload: InterventionCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    iv = JalrakshakIntervention(
        alert_id=payload.alert_id,
        district_name=payload.district_name,
        taluka_name=payload.taluka_name,
        intervention_type=payload.intervention_type,
        title=payload.title,
        reason=payload.reason,
        hydrogeology_check=payload.hydrogeology_check,
        expected_benefit=payload.expected_benefit,
        stakeholder=payload.stakeholder,
        priority=payload.priority,
        status="PROPOSED",
        created_by_user_id=user.id,
    )
    db.add(iv)
    db.add(
        AuditLog(
            actor_user_id=user.id,
            actor_role=user.role.name if user.role else "officer",
            action="INTERVENTION_CREATED",
            entity_type="jalrakshak_intervention",
            entity_id=iv.id,
            details={"district": iv.district_name, "title": iv.title},
        )
    )
    db.commit()
    db.refresh(iv)
    return {"id": iv.id, "status": iv.status, "title": iv.title}


@router.patch("/interventions/{intervention_id}")
def patch_intervention(
    intervention_id: str,
    payload: InterventionPatchRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    iv = db.execute(select(JalrakshakIntervention).where(JalrakshakIntervention.id == intervention_id)).scalar_one_or_none()
    if iv is None:
        raise HTTPException(status_code=404, detail="Intervention not found")
    iv.status = payload.status
    if payload.expected_benefit is not None:
        iv.expected_benefit = payload.expected_benefit
    iv.updated_at = _utcnow()
    db.add(
        AuditLog(
            actor_user_id=user.id,
            actor_role=user.role.name if user.role else "officer",
            action="INTERVENTION_UPDATED",
            entity_type="jalrakshak_intervention",
            entity_id=iv.id,
            details={"status": iv.status},
        )
    )
    db.commit()
    return {"id": iv.id, "status": iv.status}


@router.get("/jalrakshak/overview")
def get_vidarbha_overview(
    horizon_days: int = Query(default=30),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    districts = db.execute(select(District).order_by(District.division.asc(), District.name.asc())).scalars().all()
    sources = db.execute(select(DataSource)).scalars().all()
    active_alerts = db.execute(
        select(DroughtAlert).where(DroughtAlert.status != "RESOLVED").order_by(desc(DroughtAlert.created_at))
    ).scalars().all()

    dist_cards = []
    for d in districts:
        ef = db.execute(
            select(EnvironmentalFeature)
            .where(EnvironmentalFeature.district_name == d.name)
            .order_by(desc(EnvironmentalFeature.feature_date))
        ).scalars().first()
        fc = db.execute(
            select(DroughtForecast)
            .where(
                DroughtForecast.district_name == d.name,
                DroughtForecast.horizon_days == horizon_days,
                DroughtForecast.target_type == "composite",
            )
            .order_by(desc(DroughtForecast.created_at))
        ).scalars().first()

        # Also pull 30/60/90 snapshot
        h_probs = {}
        for h in (30, 60, 90):
            h_fc = db.execute(
                select(DroughtForecast)
                .where(
                    DroughtForecast.district_name == d.name,
                    DroughtForecast.horizon_days == h,
                    DroughtForecast.target_type == "composite",
                )
                .order_by(desc(DroughtForecast.created_at))
            ).scalars().first()
            if h_fc:
                h_probs[str(h)] = {"probability": h_fc.probability, "risk_category": h_fc.risk_category}

        dist_cards.append(
            {
                "id": d.id,
                "name": d.name,
                "division": d.division,
                "latitude": d.latitude,
                "longitude": d.longitude,
                "aquifer_type": d.major_aquifer,
                "soil_type": d.dominant_soil,
                "land_use": d.land_use,
                "latest_feature_date": ef.feature_date if ef else None,
                "rain_30d_mm": ef.rain_30d if ef else None,
                "rainfall_departure_pct": ef.rainfall_departure_pct if ef else None,
                "spi_1": ef.spi_1 if ef else None,
                "tmean_c": ef.tmean_c if ef else None,
                "soil_moisture_l1": ef.soil_moisture_l1 if ef else None,
                "soil_moisture_pct_rank": ef.soil_moisture_pct_rank if ef else None,
                "ndvi": ef.ndvi if ef else None,
                "vci_pct": ef.vci_pct if ef else None,
                "agricultural_season": ef.agricultural_season if ef else "Kharif",
                "latest_gwl_m_bgl": ef.latest_gwl_m_bgl if ef else None,
                "station_count": ef.station_count if ef else 0,
                "data_completeness_pct": ef.data_completeness_pct if ef else 0.0,
                "forecast": _serialize_forecast(fc) if fc else None,
                "horizon_summary": h_probs,
            }
        )

    return {
        "region": "Vidarbha, Maharashtra",
        "horizon_days": horizon_days,
        "district_count": len(dist_cards),
        "active_alert_count": len(active_alerts),
        "high_risk_districts": [
            dc["name"]
            for dc in dist_cards
            if dc["forecast"] and dc["forecast"]["risk_category"] in ("High Risk", "Severe Risk")
        ],
        "districts": dist_cards,
        "sources": [_serialize_source(s) for s in sources],
    }
