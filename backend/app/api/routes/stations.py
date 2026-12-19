"""DWLR stations, GIS GeoJSON layers, Digital Twin profile, and historical time slider endpoints."""

import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import RoleName, require_roles
from app.db.session import get_db
from app.models.domain import (
    Alert,
    AlertEvidence,
    Aquifer,
    AssessmentUnit,
    AuditLog,
    ExtractionAssessment,
    FieldReport,
    ForecastPoint,
    ForecastRun,
    HydrometObservation,
    Intervention,
    InterventionScenario,
    Notification,
    OfficerTicket,
    Outcome,
    QCEvent,
    RawReading,
    RechargeAssessment,
    RiskAssessment,
    SensorHealth,
    Station,
    User,
    ValidatedReading,
)
from app.services.hydrology.analytics import compute_station_hydrology
from app.services.realtime.event_bus import event_bus

router = APIRouter(prefix="/stations", tags=["Stations & GIS"])


@router.get("")
def list_stations(
    district: Optional[str] = None,
    taluka: Optional[str] = None,
    risk_level: Optional[str] = None,
    aquifer_type: Optional[str] = None,
    sensor_health: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = select(Station).where(Station.is_active.is_(True)).order_by(Station.station_code.asc())
    if district:
        q = q.where(Station.district.ilike(f"%{district}%"))
    if taluka:
        q = q.where(Station.taluka.ilike(f"%{taluka}%"))
    if aquifer_type:
        q = q.where(Station.aquifer_type.ilike(f"%{aquifer_type}%"))

    stations = db.execute(q).scalars().all()
    items: List[Dict[str, Any]] = []
    for st in stations:
        lv = db.execute(
            select(ValidatedReading)
            .where(ValidatedReading.station_id == st.id, ValidatedReading.qc_status == "VALID")
            .order_by(ValidatedReading.timestamp.desc())
            .limit(1)
        ).scalar_one_or_none()
        lr = db.execute(
            select(RiskAssessment).where(RiskAssessment.station_id == st.id).order_by(RiskAssessment.assessed_at.desc()).limit(1)
        ).scalar_one_or_none()
        lh = db.execute(
            select(SensorHealth).where(SensorHealth.station_id == st.id).order_by(SensorHealth.evaluated_at.desc()).limit(1)
        ).scalar_one_or_none()
        latest_ext = db.execute(
            select(ExtractionAssessment).where(ExtractionAssessment.station_id == st.id).order_by(ExtractionAssessment.created_at.desc()).limit(1)
        ).scalar_one_or_none()
        open_tkt = db.execute(
            select(OfficerTicket).where(OfficerTicket.station_id == st.id, OfficerTicket.status != "CLOSED").limit(1)
        ).scalar_one_or_none()

        r_lvl = lr.depletion_risk_level if lr else "NORMAL"
        sh_status = lh.sensor_health_status if lh else ("UNKNOWN" if lv is None else "HEALTHY")
        if risk_level and r_lvl.upper() != risk_level.upper():
            continue
        if sensor_health and sh_status.upper() != sensor_health.upper():
            continue

        au = st.assessment_unit
        stage_pct = (
            latest_ext.stage_of_extraction_pct
            if (latest_ext and latest_ext.stage_of_extraction_pct is not None)
            else (au.stage_of_extraction_pct if au else None)
        )
        items.append({
            "id": st.id,
            "station_code": st.station_code,
            "name": st.name,
            "state": st.state,
            "district": st.district,
            "taluka": st.taluka,
            "latitude": st.latitude,
            "longitude": st.longitude,
            "elevation_m_asl": st.elevation_m_asl,
            "well_depth_m": st.well_depth_m,
            "aquifer_type": st.aquifer_type,
            "specific_yield": st.specific_yield,
            "soil_type": st.soil_type,
            "land_use": st.land_use,
            "latest_valid_depth_m": round(lv.validated_value_m_bgl, 3) if (lv and lv.validated_value_m_bgl is not None) else None,
            "latest_timestamp": lv.timestamp.isoformat() if lv else None,
            "risk_level": r_lvl,
            "risk_score": lr.risk_score if lr else 0.0,
            "crisis_status": lr.crisis_status if lr else "Insufficient evidence",
            "sensor_health": sh_status,
            "health_score": lh.overall_score if lh else None,
            "data_completeness_pct": lh.data_completeness_pct if lh else 0.0,
            "stage_of_extraction_pct": stage_pct,
            "extraction_category": latest_ext.extraction_category if latest_ext else (au.official_category if au else "UNKNOWN"),
            "extraction_data_status": latest_ext.data_status if latest_ext else ("OFFICIAL" if (au and au.stage_of_extraction_pct is not None) else "UNKNOWN"),
            "has_open_ticket": open_tkt is not None,
            "thresholds": {
                "watch": st.watch_threshold_m,
                "warning": st.warning_threshold_m,
                "critical": st.critical_threshold_m,
                "emergency": st.emergency_threshold_m,
            },
        })
    return {"count": len(items), "stations": items}


@router.get("/gis/layers")
def get_gis_layers(db: Session = Depends(get_db)):
    """Return GIS layers: stations, Nagpur OSM water bodies GeoJSON, assessment units, active tickets."""
    settings = get_settings()
    wb_path = settings.DATA_DIR / "external" / "nagpur_water_bodies.geojson"
    water_bodies = json.loads(wb_path.read_text(encoding="utf-8")) if wb_path.exists() else {"type": "FeatureCollection", "features": []}

    stations_resp = list_stations(db=db)["stations"]
    units = db.execute(select(AssessmentUnit)).scalars().all()
    tickets = db.execute(select(OfficerTicket).where(OfficerTicket.status != "CLOSED")).scalars().all()

    return {
        "stations": stations_resp,
        "nagpur_water_bodies": water_bodies,
        "assessment_units": [
            {
                "unit_code": u.unit_code,
                "district": u.district,
                "taluka": u.taluka,
                "stage_of_extraction_pct": u.stage_of_extraction_pct,
                "official_category": u.official_category,
                "assessment_year": u.assessment_year,
                "source_name": u.source_name,
            }
            for u in units
        ],
        "active_tickets": [
            {
                "ticket_code": t.ticket_code,
                "station_id": t.station_id,
                "risk_level": t.risk_level,
                "status": t.status,
                "latitude": t.latitude,
                "longitude": t.longitude,
                "location_label": t.location_label,
            }
            for t in tickets
        ],
    }


@router.get("/{station_code}/profile")
def get_station_digital_twin(
    station_code: str,
    limit: int = Query(default=240, le=2000),
    db: Session = Depends(get_db),
):
    """Complete Station Digital Twin: telemetry (raw vs validated), QC events, hydrology, forecasts, risk."""
    st = db.execute(select(Station).where(Station.station_code == station_code)).scalar_one_or_none()
    if st is None:
        raise HTTPException(status_code=404, detail=f"Station {station_code} not found")

    val_rows = (
        db.execute(
            select(ValidatedReading)
            .where(ValidatedReading.station_id == st.id)
            .order_by(ValidatedReading.timestamp.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    val_rows = list(reversed(val_rows))

    hm_rows = (
        db.execute(
            select(HydrometObservation)
            .where(HydrometObservation.station_id == st.id)
            .order_by(HydrometObservation.timestamp.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    hm_map = {h.timestamp.isoformat(): h for h in hm_rows}

    qc_events = (
        db.execute(
            select(QCEvent).where(QCEvent.station_id == st.id).order_by(QCEvent.timestamp.desc()).limit(50)
        )
        .scalars()
        .all()
    )
    latest_risk = db.execute(
        select(RiskAssessment).where(RiskAssessment.station_id == st.id).order_by(RiskAssessment.assessed_at.desc()).limit(1)
    ).scalar_one_or_none()
    latest_health = db.execute(
        select(SensorHealth).where(SensorHealth.station_id == st.id).order_by(SensorHealth.evaluated_at.desc()).limit(1)
    ).scalar_one_or_none()

    forecasts: Dict[str, Any] = {}
    for h_label in ("7d", "1m", "6m"):
        fr = db.execute(
            select(ForecastRun)
            .where(ForecastRun.station_id == st.id, ForecastRun.horizon == h_label)
            .order_by(ForecastRun.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if fr:
            pts = db.execute(
                select(ForecastPoint).where(ForecastPoint.forecast_run_id == fr.id).order_by(ForecastPoint.step_index.asc())
            ).scalars().all()
            forecasts[h_label] = {
                "model_name": fr.model_name,
                "model_version": fr.model_version,
                "input_cutoff": fr.input_cutoff.isoformat(),
                "latest_valid_observation_m": fr.latest_valid_observation_m,
                "predicted_end_depth_m": fr.predicted_end_depth_m,
                "predicted_stage_pct": fr.predicted_stage_pct,
                "confidence_label": fr.confidence_label,
                "weather_assumption": fr.weather_assumption,
                "metrics": fr.metrics_json,
                "feature_attributions": fr.feature_attributions,
                "points": [
                    {
                        "step": p.step_index,
                        "timestamp": p.target_timestamp.isoformat(),
                        "predicted_depth_m": p.predicted_depth_m,
                        "lower_bound_m": p.lower_bound_m,
                        "upper_bound_m": p.upper_bound_m,
                    }
                    for p in pts
                ],
            }

    hydro = compute_station_hydrology(db, st, persist=False)
    series = []
    for r in val_rows:
        hm = hm_map.get(r.timestamp.isoformat())
        series.append({
            "timestamp": r.timestamp.isoformat(),
            "raw_value_m_bgl": r.raw_value_m_bgl,
            "validated_value_m_bgl": r.validated_value_m_bgl,
            "qc_status": r.qc_status,
            "fault_type": r.fault_type,
            "sensor_fault_score": r.sensor_fault_score,
            "depletion_score": r.depletion_score,
            "forecast_eligible": r.forecast_eligible,
            "discharge_lps": r.discharge_lps,
            "rainfall_mm": hm.rainfall_mm if hm else 0.0,
            "temperature_c": hm.temperature_c if hm else None,
            "reason": r.reason,
        })

    return {
        "station": {
            "id": st.id,
            "station_code": st.station_code,
            "name": st.name,
            "state": st.state,
            "district": st.district,
            "taluka": st.taluka,
            "latitude": st.latitude,
            "longitude": st.longitude,
            "well_depth_m": st.well_depth_m,
            "aquifer_type": st.aquifer_type,
            "specific_yield": st.specific_yield,
            "soil_type": st.soil_type,
            "land_use": st.land_use,
            "thresholds": {
                "watch": st.watch_threshold_m,
                "warning": st.warning_threshold_m,
                "critical": st.critical_threshold_m,
                "emergency": st.emergency_threshold_m,
            },
        },
        "risk_assessment": {
            "sensor_health_status": latest_risk.sensor_health_status if latest_risk else "UNKNOWN",
            "groundwater_trend": latest_risk.groundwater_trend if latest_risk else "UNKNOWN",
            "depletion_risk_level": latest_risk.depletion_risk_level if latest_risk else "NORMAL",
            "data_confidence": latest_risk.data_confidence if latest_risk else "INSUFFICIENT",
            "crisis_status": latest_risk.crisis_status if latest_risk else "Insufficient evidence",
            "risk_score": latest_risk.risk_score if latest_risk else 0.0,
            "depletion_probability": latest_risk.depletion_probability if latest_risk else 0.0,
            "triggered_thresholds": latest_risk.triggered_thresholds if latest_risk else [],
            "uncertainty_notes": latest_risk.uncertainty_notes if latest_risk else "",
        },
        "sensor_health": {
            "overall_score": latest_health.overall_score if latest_health else None,
            "status": latest_health.sensor_health_status if latest_health else "UNKNOWN",
            "data_completeness_pct": latest_health.data_completeness_pct if latest_health else 0.0,
            "fault_rate_pct": latest_health.fault_rate_pct if latest_health else 0.0,
            "battery_voltage": latest_health.battery_voltage if latest_health else None,
            "signal_csq": latest_health.signal_csq if latest_health else None,
            "component_scores": latest_health.component_scores if latest_health else {},
        },
        "hydrology": hydro,
        "forecasts": forecasts,
        "series": series,
        "qc_events": [
            {
                "id": e.id,
                "timestamp": e.timestamp.isoformat(),
                "event_category": e.event_category,
                "fault_type": e.fault_type,
                "qc_status": e.qc_status,
                "sensor_fault_score": e.sensor_fault_score,
                "depletion_score": e.depletion_score,
                "explanation": e.explanation,
            }
            for e in qc_events
        ],
    }


@router.get("/{station_code}/analytics")
def get_station_recharge_and_extraction_analytics(
    station_code: str,
    db: Session = Depends(get_db),
):
    """Live Telemetry -> QC Pipeline -> Recharge & Extraction Analytics endpoint."""
    st = db.execute(select(Station).where(Station.station_code == station_code)).scalar_one_or_none()
    if st is None:
        raise HTTPException(status_code=404, detail=f"Station {station_code} not found")

    qc_statuses = (
        db.execute(
            select(ValidatedReading.qc_status).where(ValidatedReading.station_id == st.id)
        )
        .scalars()
        .all()
    )
    hydro = compute_station_hydrology(db, st, persist=False)
    hydro["qc_pipeline"] = {
        "raw_readings_count": len(qc_statuses),
        "valid_readings_count": sum(1 for s in qc_statuses if s == "VALID"),
        "faults_excluded_count": sum(1 for s in qc_statuses if s != "VALID"),
    }
    hydro["station"] = {
        "station_code": st.station_code,
        "name": st.name,
        "district": st.district,
        "taluka": st.taluka,
        "aquifer_type": st.aquifer_type,
        "specific_yield": st.specific_yield,
        "warning_threshold_m": st.warning_threshold_m,
        "critical_threshold_m": st.critical_threshold_m,
    }
    return hydro


class StationCreateRequest(BaseModel):
    station_code: str = Field(..., min_length=3, max_length=64)
    name: str = Field(..., min_length=2, max_length=160)
    state: str = "Maharashtra"
    district: str = "Nagpur"
    taluka: str = "Nagpur"
    latitude: float = 21.1458
    longitude: float = 79.0882
    well_depth_m: float = 60.0
    aquifer_type: str = "Deccan Basalt"
    specific_yield: float = 0.02
    watch_threshold_m: float = 12.0
    warning_threshold_m: float = 15.0
    critical_threshold_m: float = 18.0
    emergency_threshold_m: float = 22.0


class StationUpdateRequest(BaseModel):
    name: Optional[str] = None
    district: Optional[str] = None
    taluka: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    well_depth_m: Optional[float] = None
    aquifer_type: Optional[str] = None
    specific_yield: Optional[float] = None
    watch_threshold_m: Optional[float] = None
    warning_threshold_m: Optional[float] = None
    critical_threshold_m: Optional[float] = None
    emergency_threshold_m: Optional[float] = None


@router.post("", status_code=201)
def create_station(
    payload: StationCreateRequest,
    current_user: User = Depends(require_roles(RoleName.POLICYMAKER, RoleName.WATER_MANAGER, RoleName.RESEARCHER)),
    db: Session = Depends(get_db),
):
    code = payload.station_code.strip().upper()
    existing = db.execute(select(Station).where(Station.station_code == code)).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail=f"Station {code} already exists")

    aq = db.execute(
        select(Aquifer).where(Aquifer.lithology.ilike(f"%{payload.aquifer_type.split()[0]}%"))
    ).scalars().first()
    au = db.execute(
        select(AssessmentUnit).where(
            AssessmentUnit.district.ilike(payload.district),
            AssessmentUnit.taluka.ilike(payload.taluka),
        )
    ).scalars().first()
    if au is None:
        au = db.execute(select(AssessmentUnit).where(AssessmentUnit.district.ilike(payload.district))).scalars().first()

    st = Station(
        station_code=code,
        name=payload.name.strip(),
        state=payload.state.strip(),
        district=payload.district.strip(),
        taluka=payload.taluka.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        well_depth_m=payload.well_depth_m,
        aquifer_id=aq.id if aq else None,
        assessment_unit_id=au.id if au else None,
        aquifer_type=payload.aquifer_type.strip(),
        specific_yield=payload.specific_yield,
        watch_threshold_m=payload.watch_threshold_m,
        warning_threshold_m=payload.warning_threshold_m,
        critical_threshold_m=payload.critical_threshold_m,
        emergency_threshold_m=payload.emergency_threshold_m,
        threshold_source="Authority Dashboard Configured",
        metadata_json={"created_by": current_user.username},
    )
    db.add(st)
    db.flush()
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=current_user.role.name if current_user.role else "user",
            action="STATION_CREATED",
            entity_type="station",
            entity_id=st.id,
            details={"station_code": st.station_code, "district": st.district, "taluka": st.taluka},
        )
    )
    db.commit()
    event_bus.publish(
        "station",
        "created",
        {"station_code": st.station_code, "name": st.name, "district": st.district},
        actor_role=current_user.role.name if current_user.role else "user",
    )
    return {
        "id": st.id,
        "station_code": st.station_code,
        "name": st.name,
        "district": st.district,
        "taluka": st.taluka,
        "aquifer_type": st.aquifer_type,
        "specific_yield": st.specific_yield,
        "thresholds": {
            "watch": st.watch_threshold_m,
            "warning": st.warning_threshold_m,
            "critical": st.critical_threshold_m,
            "emergency": st.emergency_threshold_m,
        },
    }


@router.patch("/{station_code}")
def update_station(
    station_code: str,
    payload: StationUpdateRequest,
    current_user: User = Depends(require_roles(RoleName.POLICYMAKER, RoleName.WATER_MANAGER, RoleName.RESEARCHER)),
    db: Session = Depends(get_db),
):
    st = db.execute(select(Station).where(Station.station_code == station_code)).scalar_one_or_none()
    if st is None:
        raise HTTPException(status_code=404, detail=f"Station {station_code} not found")

    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(st, field, val.strip() if isinstance(val, str) else val)

    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=current_user.role.name if current_user.role else "user",
            action="STATION_UPDATED",
            entity_type="station",
            entity_id=st.id,
            details={"station_code": st.station_code, "fields": list(payload.model_dump(exclude_none=True).keys())},
        )
    )
    db.commit()
    event_bus.publish(
        "station",
        "updated",
        {"station_code": st.station_code, "name": st.name, "critical_threshold_m": st.critical_threshold_m},
        actor_role=current_user.role.name if current_user.role else "user",
    )
    return {
        "station_code": st.station_code,
        "name": st.name,
        "district": st.district,
        "taluka": st.taluka,
        "aquifer_type": st.aquifer_type,
        "specific_yield": st.specific_yield,
        "well_depth_m": st.well_depth_m,
        "thresholds": {
            "watch": st.watch_threshold_m,
            "warning": st.warning_threshold_m,
            "critical": st.critical_threshold_m,
            "emergency": st.emergency_threshold_m,
        },
    }


@router.delete("/{station_code}")
def delete_station(
    station_code: str,
    current_user: User = Depends(require_roles(RoleName.POLICYMAKER, RoleName.WATER_MANAGER)),
    db: Session = Depends(get_db),
):
    st = db.execute(select(Station).where(Station.station_code == station_code)).scalar_one_or_none()
    if st is None:
        raise HTTPException(status_code=404, detail=f"Station {station_code} not found")

    st_id = st.id
    tkt_ids = db.execute(select(OfficerTicket.id).where(OfficerTicket.station_id == st_id)).scalars().all()
    alert_ids = db.execute(select(Alert.id).where(Alert.station_id == st_id)).scalars().all()
    fc_ids = db.execute(select(ForecastRun.id).where(ForecastRun.station_id == st_id)).scalars().all()

    db.execute(delete(Notification).where(Notification.station_id == st_id))
    db.execute(delete(Outcome).where(Outcome.station_id == st_id))
    if tkt_ids:
        db.execute(delete(FieldReport).where(FieldReport.ticket_id.in_(tkt_ids)))
    db.execute(delete(OfficerTicket).where(OfficerTicket.station_id == st_id))
    db.execute(delete(Intervention).where(Intervention.station_id == st_id))
    db.execute(delete(InterventionScenario).where(InterventionScenario.station_id == st_id))
    if alert_ids:
        db.execute(delete(AlertEvidence).where(AlertEvidence.alert_id.in_(alert_ids)))
    db.execute(delete(Alert).where(Alert.station_id == st_id))
    db.execute(delete(RiskAssessment).where(RiskAssessment.station_id == st_id))
    if fc_ids:
        db.execute(delete(ForecastPoint).where(ForecastPoint.forecast_run_id.in_(fc_ids)))
    db.execute(delete(ForecastRun).where(ForecastRun.station_id == st_id))
    db.execute(delete(RechargeAssessment).where(RechargeAssessment.station_id == st_id))
    db.execute(delete(ExtractionAssessment).where(ExtractionAssessment.station_id == st_id))
    db.execute(delete(HydrometObservation).where(HydrometObservation.station_id == st_id))
    db.execute(delete(SensorHealth).where(SensorHealth.station_id == st_id))
    db.execute(delete(QCEvent).where(QCEvent.station_id == st_id))
    db.execute(delete(ValidatedReading).where(ValidatedReading.station_id == st_id))
    db.execute(delete(RawReading).where(RawReading.station_id == st_id))
    db.delete(st)
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=current_user.role.name if current_user.role else "user",
            action="STATION_DELETED",
            entity_type="station",
            entity_id=st_id,
            details={"station_code": station_code},
        )
    )
    db.commit()
    event_bus.publish(
        "station",
        "deleted",
        {"station_code": station_code},
        actor_role=current_user.role.name if current_user.role else "user",
    )
    return {"deleted": True, "station_code": station_code}


