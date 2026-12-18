"""
JalNetra Groundwater Resource Evaluation & Crisis Decision OS REST API.
Implements all endpoints specified in PRD Section 9 & Integration Spec Section 7.
"""
from datetime import datetime, timedelta, timezone
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, get_optional_user, require_roles
from app.db.database import get_db
from app.db.models.groundwater import (
    AuditLog,
    DepletionResult,
    GroundwaterReading,
    GWAlert,
    GWDataset,
    GWStation,
    QCResult,
    RainfallReading,
    Recommendation,
    User,
)
from app.services.groundwater import (
    MAHARASHTRA_2024_ASSESSMENT,
    NAGPUR_AQUIFERS_GEOJSON,
    NAGPUR_BOUNDARIES_GEOJSON,
    SIMULATION_SCENARIOS,
    AlertDecisionService,
    DatasetIngestionService,
    GroundwaterDepletionEngine,
    GroundwaterForecastEngine,
    SensorQCEngine,
    SimulationService,
)

router = APIRouter(tags=["Groundwater Intelligence OS"])

qc_engine = SensorQCEngine()
depletion_engine = GroundwaterDepletionEngine()
forecast_engine = GroundwaterForecastEngine()
alert_service = AlertDecisionService()
ingestion_service = DatasetIngestionService()
simulation_service = SimulationService()


# ─── Request Schemas ──────────────────────────────────────────────────────────

class QCAnalyzeRequest(BaseModel):
    station_id: Optional[str] = None
    include_synthetic: bool = False
    simulation_id: Optional[str] = None


class QCOverrideRequest(BaseModel):
    qc_status: str = Field(..., pattern="^(valid|suspect|invalid)$")
    reason: str = Field(..., min_length=3)


class DepletionAnalyzeRequest(BaseModel):
    station_id: Optional[str] = None
    window_days: int = Field(default=30, ge=7, le=180)
    include_synthetic: bool = False
    simulation_id: Optional[str] = None


class AlertStatusUpdateRequest(BaseModel):
    status: str
    assigned_to: Optional[str] = None
    reason: Optional[str] = None


class SimulationStartRequest(BaseModel):
    station_id: str
    scenario_type: str = "spike"
    seed: int = 42
    intervals: int = Field(default=48, ge=6, le=120)
    severity_multiplier: float = Field(default=1.0, ge=0.5, le=3.0)
    custom_values: Optional[List[float]] = None
    replace_previous: bool = False


# ─── Dashboard KPIs & Freshness ───────────────────────────────────────────────

@router.get("/dashboard/summary", summary="Dashboard KPIs, risk distribution, and data freshness")
def get_dashboard_summary(
    include_synthetic: bool = Query(False, description="Include synthetic simulation records (demo only)"),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stations = list(db.execute(select(GWStation).where(GWStation.is_active == True)).scalars().all())  # noqa: E712
    total_stations = len(stations)

    now = datetime.now(timezone.utc)
    freshness_cutoff = now - timedelta(hours=24)

    # Latest valid/non-synthetic reading per station
    reporting_stations = 0
    latest_depths: List[float] = []
    latest_ts: Optional[datetime] = None

    for st in stations:
        r_stmt = select(GroundwaterReading).where(GroundwaterReading.station_id == st.id)
        if not include_synthetic:
            r_stmt = r_stmt.where(GroundwaterReading.is_synthetic == False)  # noqa: E712
        latest_r = db.execute(r_stmt.order_by(GroundwaterReading.timestamp.desc()).limit(1)).scalar_one_or_none()
        if latest_r:
            ts_val = latest_r.timestamp
            if ts_val.tzinfo is None:
                ts_val = ts_val.replace(tzinfo=timezone.utc)
            if ts_val >= freshness_cutoff:
                reporting_stations += 1
            if latest_ts is None or ts_val > latest_ts:
                latest_ts = ts_val
            if latest_r.qc_status == "valid" and latest_r.depth_m_bgl is not None:
                latest_depths.append(float(latest_r.depth_m_bgl))

    # Counts of valid vs suspect readings (30d window)
    window_start = now - timedelta(days=30)
    base_read_filter = [GroundwaterReading.timestamp >= window_start]
    if not include_synthetic:
        base_read_filter.append(GroundwaterReading.is_synthetic == False)  # noqa: E712

    valid_readings = db.execute(
        select(func.count()).select_from(GroundwaterReading).where(*base_read_filter, GroundwaterReading.qc_status == "valid")
    ).scalar() or 0
    suspect_readings = db.execute(
        select(func.count()).select_from(GroundwaterReading).where(*base_read_filter, GroundwaterReading.qc_status.in_(["suspect", "invalid", "missing"]))
    ).scalar() or 0

    alert_filter = [GWAlert.status.notin_(["resolved", "false_alarm"])]
    if not include_synthetic:
        alert_filter.append(GWAlert.is_synthetic == False)  # noqa: E712

    active_depletion_alerts = db.execute(
        select(func.count()).select_from(GWAlert).where(*alert_filter, GWAlert.alert_type == "depletion")
    ).scalar() or 0
    active_sensor_alerts = db.execute(
        select(func.count()).select_from(GWAlert).where(*alert_filter, GWAlert.alert_type == "sensor_fault")
    ).scalar() or 0

    # Risk distribution across stations (latest DepletionResult per station)
    risk_distribution = {"normal": 0, "watch": 0, "warning": 0, "critical": 0, "insufficient_data": 0}
    critical_locations = 0
    for st in stations:
        dep_stmt = select(DepletionResult).where(DepletionResult.station_id == st.id)
        if not include_synthetic:
            dep_stmt = dep_stmt.where(DepletionResult.is_synthetic == False)  # noqa: E712
        latest_dep = db.execute(dep_stmt.order_by(DepletionResult.evaluated_at.desc()).limit(1)).scalar_one_or_none()
        st_status = latest_dep.depletion_status if latest_dep else "insufficient_data"
        risk_distribution[st_status] = risk_distribution.get(st_status, 0) + 1
        if st_status == "critical":
            critical_locations += 1

    avg_depth = round(sum(latest_depths) / len(latest_depths), 2) if latest_depths else None
    coverage_pct = round((reporting_stations / total_stations) * 100.0, 1) if total_stations > 0 else 0.0

    return {
        "scope": "Nagpur District, Maharashtra",
        "period": "Last 30 days (24h freshness window)",
        "include_synthetic": include_synthetic,
        "last_updated": latest_ts.isoformat() if latest_ts else None,
        "kpis": {
            "monitoring_stations": total_stations,
            "reporting_stations": reporting_stations,
            "data_coverage_percent": coverage_pct,
            "data_coverage_ratio": f"{reporting_stations}/{total_stations}",
            "valid_readings_30d": valid_readings,
            "suspect_readings_30d": suspect_readings,
            "active_depletion_alerts": active_depletion_alerts,
            "active_sensor_alerts": active_sensor_alerts,
            "critical_locations": critical_locations,
            "average_depth_m_bgl": avg_depth,
            "average_depth_station_count": len(latest_depths),
        },
        "risk_distribution": risk_distribution,
    }


# ─── Stations & Readings ──────────────────────────────────────────────────────

@router.get("/stations", summary="List monitoring stations with latest reading, QC, and risk")
def list_stations(
    district: Optional[str] = None,
    taluka: Optional[str] = None,
    qc_status: Optional[str] = None,
    risk: Optional[str] = None,
    include_synthetic: bool = False,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = select(GWStation).where(GWStation.is_active == True)  # noqa: E712
    if district:
        stmt = stmt.where(func.lower(GWStation.district) == district.strip().lower())
    if taluka:
        stmt = stmt.where(func.lower(GWStation.taluka) == taluka.strip().lower())

    stations = list(db.execute(stmt.order_by(GWStation.station_code.asc())).scalars().all())
    items = []

    for st in stations:
        r_stmt = select(GroundwaterReading).where(GroundwaterReading.station_id == st.id)
        if not include_synthetic:
            r_stmt = r_stmt.where(GroundwaterReading.is_synthetic == False)  # noqa: E712
        latest_r = db.execute(r_stmt.order_by(GroundwaterReading.timestamp.desc()).limit(1)).scalar_one_or_none()

        dep_stmt = select(DepletionResult).where(DepletionResult.station_id == st.id)
        if not include_synthetic:
            dep_stmt = dep_stmt.where(DepletionResult.is_synthetic == False)  # noqa: E712
        latest_dep = db.execute(dep_stmt.order_by(DepletionResult.evaluated_at.desc()).limit(1)).scalar_one_or_none()

        st_qc = latest_r.qc_status if latest_r else "missing"
        st_risk = latest_dep.depletion_status if latest_dep else "insufficient_data"

        if qc_status and st_qc != qc_status:
            continue
        if risk and st_risk != risk:
            continue

        items.append({
            "id": st.id,
            "station_code": st.station_code,
            "name": st.name,
            "state": st.state,
            "district": st.district,
            "taluka": st.taluka,
            "village": st.village,
            "latitude": st.latitude,
            "longitude": st.longitude,
            "has_coordinates": st.latitude is not None and st.longitude is not None,
            "aquifer_name": st.aquifer_name,
            "aquifer_type": st.aquifer_type,
            "well_type": st.well_type,
            "source": st.source,
            "cadence_hours": st.cadence_hours,
            "latest_reading": {
                "timestamp": latest_r.timestamp.isoformat(),
                "depth_m_bgl": latest_r.depth_m_bgl,
                "raw_value": latest_r.raw_value,
                "qc_status": latest_r.qc_status,
                "fault_type": latest_r.fault_type,
                "data_origin": latest_r.data_origin,
                "is_synthetic": latest_r.is_synthetic,
            } if latest_r else None,
            "depletion_status": st_risk,
            "risk_score": latest_dep.risk_score if latest_dep else None,
            "trend": latest_dep.trend if latest_dep else "insufficient_data",
            "assessment_2024": alert_service.get_assessment_context(st.taluka),
        })

    return {"total": len(items), "items": items}


@router.get("/stations/{station_id}", summary="Get station metadata, latest depletion evidence, and 2024 context")
def get_station(station_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    st = db.execute(select(GWStation).where(GWStation.id == station_id)).scalar_one_or_none()
    if not st:
        raise HTTPException(status_code=404, detail={"code": "STATION_NOT_FOUND", "message": "Station not found."})

    latest_dep = db.execute(
        select(DepletionResult)
        .where(DepletionResult.station_id == st.id, DepletionResult.is_synthetic == False)  # noqa: E712
        .order_by(DepletionResult.evaluated_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    evidence_obj = {}
    if latest_dep and latest_dep.evidence_json:
        try:
            evidence_obj = json.loads(latest_dep.evidence_json)
        except Exception:
            pass

    return {
        "id": st.id,
        "station_code": st.station_code,
        "name": st.name,
        "state": st.state,
        "district": st.district,
        "taluka": st.taluka,
        "village": st.village,
        "latitude": st.latitude,
        "longitude": st.longitude,
        "aquifer_name": st.aquifer_name,
        "aquifer_type": st.aquifer_type,
        "well_type": st.well_type,
        "source": st.source,
        "cadence_hours": st.cadence_hours,
        "latest_depletion": {
            "status": latest_dep.depletion_status,
            "risk_score": latest_dep.risk_score,
            "trend": latest_dep.trend,
            "confidence": latest_dep.confidence,
            "evaluated_at": latest_dep.evaluated_at.isoformat(),
            "limitations": latest_dep.limitations,
            **evidence_obj,
        } if latest_dep else None,
        "assessment_2024": alert_service.get_assessment_context(st.taluka),
    }


@router.get("/stations/{station_id}/readings", summary="Retrieve station time series with raw vs processed and provenance")
def get_station_readings(
    station_id: str,
    include_synthetic: bool = False,
    limit: int = Query(400, ge=1, le=2000),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    st = db.execute(select(GWStation).where(GWStation.id == station_id)).scalar_one_or_none()
    if not st:
        raise HTTPException(status_code=404, detail={"code": "STATION_NOT_FOUND", "message": "Station not found."})

    stmt = select(GroundwaterReading).where(GroundwaterReading.station_id == st.id)
    if not include_synthetic:
        stmt = stmt.where(GroundwaterReading.is_synthetic == False)  # noqa: E712

    rows = list(db.execute(stmt.order_by(GroundwaterReading.timestamp.desc()).limit(limit)).scalars().all())
    rows.reverse()

    r_ids = [r.id for r in rows]
    qc_map: Dict[str, QCResult] = {}
    if r_ids:
        for q in db.execute(select(QCResult).where(QCResult.reading_id.in_(r_ids))).scalars().all():
            qc_map[q.reading_id] = q

    return {
        "station_id": st.id,
        "station_code": st.station_code,
        "station_name": st.name,
        "source": st.source,
        "unit": "m_bgl",
        "count": len(rows),
        "readings": [
            {
                "id": r.id,
                "station_id": r.station_id,
                "timestamp": r.timestamp.isoformat(),
                "raw_value": r.raw_value,
                "processed_value": r.processed_value,
                "depth_m_bgl": r.depth_m_bgl,
                "source_unit": r.source_unit,
                "source": "iot_testbed" if r.data_origin == "iot_testbed" else ("synthetic" if r.is_synthetic else st.source),
                "qc_status": r.qc_status,
                "fault_type": r.fault_type,
                "detection_method": qc_map[r.id].method if r.id in qc_map else None,
                "reason": qc_map[r.id].reason if r.id in qc_map else None,
                "data_origin": r.data_origin,
                "is_synthetic": r.is_synthetic,
                "simulation_id": r.simulation_id,
                "original_record_id": r.original_record_id,
            }
            for r in rows
        ],
    }


@router.get("/groundwater/readings", summary="Query groundwater observations across stations")
def query_groundwater_readings(
    station_id: Optional[str] = None,
    qc_status: Optional[str] = None,
    data_origin: Optional[str] = None,
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = select(GroundwaterReading)
    if station_id:
        stmt = stmt.where(GroundwaterReading.station_id == station_id)
    if qc_status:
        stmt = stmt.where(GroundwaterReading.qc_status == qc_status)
    if data_origin:
        stmt = stmt.where(GroundwaterReading.data_origin == data_origin)
    else:
        stmt = stmt.where(GroundwaterReading.is_synthetic == False)  # noqa: E712

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0
    rows = list(
        db.execute(stmt.order_by(GroundwaterReading.timestamp.desc()).limit(limit).offset(offset)).scalars().all()
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "id": r.id,
                "station_id": r.station_id,
                "timestamp": r.timestamp.isoformat(),
                "raw_value": r.raw_value,
                "processed_value": r.processed_value,
                "depth_m_bgl": r.depth_m_bgl,
                "source_unit": r.source_unit,
                "source": "iot_testbed" if r.data_origin == "iot_testbed" else ("synthetic" if r.is_synthetic else "CGWB / GSDA Reference"),
                "qc_status": r.qc_status,
                "fault_type": r.fault_type,
                "data_origin": r.data_origin,
                "is_synthetic": r.is_synthetic,
            }
            for r in rows
        ],
    }


@router.get("/rainfall", summary="Retrieve rainfall observations linked to stations")
def query_rainfall_readings(
    station_id: Optional[str] = None,
    limit: int = Query(120, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = select(RainfallReading)
    if station_id:
        stmt = stmt.where(RainfallReading.station_id == station_id)
    rows = list(db.execute(stmt.order_by(RainfallReading.date.desc()).limit(limit)).scalars().all())
    rows.reverse()
    return {
        "count": len(rows),
        "items": [
            {
                "id": r.id,
                "station_id": r.station_id,
                "grid_cell_id": r.grid_cell_id,
                "date": r.date.strftime("%Y-%m-%d"),
                "rainfall_mm": r.rainfall_mm,
                "source": r.source,
                "data_origin": r.data_origin,
            }
            for r in rows
        ],
    }


# ─── Datasets & Ingestion ─────────────────────────────────────────────────────

@router.post("/datasets/upload", status_code=status.HTTP_201_CREATED, summary="Upload and ingest CSV/XLSX dataset")
async def upload_dataset(
    file: UploadFile = File(...),
    dataset_name: str = Form("Uploaded Groundwater Dataset"),
    dataset_type: str = Form("groundwater"),
    source: str = Form("User Upload"),
    data_origin: str = Form("observed"),
    source_unit: str = Form("m_bgl"),
    cadence_hours: int = Form(6),
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    content = await file.read()
    try:
        res = ingestion_service.ingest_tabular_dataset(
            db=db,
            file_bytes=content,
            file_name=file.filename or "upload.csv",
            dataset_name=dataset_name,
            dataset_type=dataset_type,
            source=source,
            data_origin=data_origin,
            source_unit=source_unit,
            cadence_hours=cadence_hours,
        )
        db.add(
            AuditLog(
                user_id=current_user.id,
                entity_type="dataset",
                entity_id=res["dataset_id"],
                action="upload",
                after_value=json.dumps({"file_name": file.filename, "accepted": res["validation_report"]["accepted"]}),
                reason=f"Uploaded {dataset_type} dataset",
            )
        )
        db.commit()
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": "INVALID_DATASET", "message": str(exc)})


@router.get("/datasets", summary="List imported datasets and provenance metadata")
def list_datasets(db: Session = Depends(get_db)) -> Dict[str, Any]:
    datasets = list(db.execute(select(GWDataset).order_by(GWDataset.imported_at.desc())).scalars().all())
    return {
        "total": len(datasets),
        "items": [
            {
                "id": d.id,
                "name": d.name,
                "dataset_type": d.dataset_type,
                "source": d.source,
                "version": d.version,
                "file_name": d.file_name,
                "checksum": d.checksum,
                "data_origin": d.data_origin,
                "row_count": d.row_count,
                "accepted_count": d.accepted_count,
                "rejected_count": d.rejected_count,
                "duplicate_count": d.duplicate_count,
                "period_start": d.period_start.isoformat() if d.period_start else None,
                "period_end": d.period_end.isoformat() if d.period_end else None,
                "imported_at": d.imported_at.isoformat(),
                "status": d.status,
                "validation_report": json.loads(d.validation_report_json) if d.validation_report_json else None,
            }
            for d in datasets
        ],
    }


@router.get("/datasets/{dataset_id}", summary="Get single dataset details")
def get_dataset(dataset_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    d = db.execute(select(GWDataset).where(GWDataset.id == dataset_id)).scalar_one_or_none()
    if not d:
        raise HTTPException(status_code=404, detail={"code": "DATASET_NOT_FOUND", "message": "Dataset not found."})
    return {
        "id": d.id,
        "name": d.name,
        "dataset_type": d.dataset_type,
        "source": d.source,
        "file_name": d.file_name,
        "checksum": d.checksum,
        "data_origin": d.data_origin,
        "row_count": d.row_count,
        "accepted_count": d.accepted_count,
        "rejected_count": d.rejected_count,
        "duplicate_count": d.duplicate_count,
        "status": d.status,
        "validation_report": json.loads(d.validation_report_json) if d.validation_report_json else None,
    }


@router.post("/datasets/{dataset_id}/validate", summary="Validate or summarize dataset provenance")
def validate_dataset(
    dataset_id: str,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    d = db.execute(select(GWDataset).where(GWDataset.id == dataset_id)).scalar_one_or_none()
    if not d:
        raise HTTPException(status_code=404, detail={"code": "DATASET_NOT_FOUND", "message": "Dataset not found."})
    return {
        "dataset_id": d.id,
        "status": d.status,
        "validated_by": current_user.email,
        "validation_report": json.loads(d.validation_report_json) if d.validation_report_json else {"accepted": d.accepted_count},
    }


# ─── Sensor Quality Control (QC) ──────────────────────────────────────────────

@router.post("/qc/analyze", summary="Run sensor quality control on one or all stations")
def run_qc_analysis(
    payload: QCAnalyzeRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    if payload.station_id:
        st = db.execute(select(GWStation).where(GWStation.id == payload.station_id)).scalar_one_or_none()
        if not st:
            raise HTTPException(status_code=404, detail={"code": "STATION_NOT_FOUND", "message": "Station not found."})
        stations = [st]
    else:
        stations = list(db.execute(select(GWStation).where(GWStation.is_active == True)).scalars().all())  # noqa: E712

    results = [
        qc_engine.run_for_station(
            db, st, include_synthetic=payload.include_synthetic, simulation_id=payload.simulation_id
        )
        for st in stations
    ]
    return {"evaluated_by": current_user.email, "stations_analyzed": len(results), "results": results}


@router.get("/qc/results", summary="Retrieve QC findings and flagged readings")
def get_qc_results(
    station_id: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(150, ge=1, le=500),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = (
        select(QCResult, GroundwaterReading, GWStation)
        .join(GroundwaterReading, QCResult.reading_id == GroundwaterReading.id)
        .join(GWStation, QCResult.station_id == GWStation.id)
    )
    if station_id:
        stmt = stmt.where(QCResult.station_id == station_id)
    if status_filter:
        stmt = stmt.where(QCResult.status == status_filter)
    else:
        # Prioritize suspect/invalid/missing findings when unfiltered
        stmt = stmt.where(QCResult.status != "valid")

    rows = db.execute(stmt.order_by(GroundwaterReading.timestamp.desc()).limit(limit)).all()
    return {
        "count": len(rows),
        "items": [
            {
                "qc_id": qc.id,
                "reading_id": r.id,
                "station_id": st.id,
                "station_code": st.station_code,
                "station_name": st.name,
                "timestamp": r.timestamp.isoformat(),
                "raw_value": r.raw_value,
                "processed_value": r.processed_value,
                "status": qc.status,
                "fault_type": qc.fault_type,
                "method": qc.method,
                "detection_method": qc.method,
                "confidence": qc.confidence,
                "reason": qc.reason,
                "data_origin": r.data_origin,
                "is_synthetic": r.is_synthetic,
                "overridden_by": qc.overridden_by,
                "override_reason": qc.override_reason,
            }
            for qc, r, st in rows
        ],
    }


@router.post("/qc/{reading_id}/override", summary="Analyst override of QC classification with audit log")
def override_qc_status(
    reading_id: str,
    payload: QCOverrideRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    reading = db.execute(select(GroundwaterReading).where(GroundwaterReading.id == reading_id)).scalar_one_or_none()
    if not reading:
        raise HTTPException(status_code=404, detail={"code": "READING_NOT_FOUND", "message": "Reading not found."})

    before = reading.qc_status
    reading.qc_status = payload.qc_status
    reading.processed_value = reading.depth_m_bgl if payload.qc_status == "valid" else None

    qc_row = db.execute(select(QCResult).where(QCResult.reading_id == reading.id)).scalar_one_or_none()
    if qc_row:
        qc_row.status = payload.qc_status
        qc_row.overridden_by = current_user.id
        qc_row.override_reason = payload.reason

    db.add(
        AuditLog(
            user_id=current_user.id,
            entity_type="qc_result",
            entity_id=reading.id,
            action="qc_override",
            before_value=before,
            after_value=payload.qc_status,
            reason=payload.reason,
        )
    )
    db.commit()
    return {"success": True, "reading_id": reading.id, "qc_status": reading.qc_status}


# ─── Depletion Detection ──────────────────────────────────────────────────────

@router.post("/depletion/analyze", summary="Run genuine groundwater depletion detection on valid observations")
def run_depletion_analysis(
    payload: DepletionAnalyzeRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    if payload.station_id:
        st = db.execute(select(GWStation).where(GWStation.id == payload.station_id)).scalar_one_or_none()
        if not st:
            raise HTTPException(status_code=404, detail={"code": "STATION_NOT_FOUND", "message": "Station not found."})
        stations = [st]
    else:
        stations = list(db.execute(select(GWStation).where(GWStation.is_active == True)).scalars().all())  # noqa: E712

    results = [
        depletion_engine.evaluate_station(
            db,
            st,
            window_days=payload.window_days,
            include_synthetic=payload.include_synthetic,
            simulation_id=payload.simulation_id,
            persist=True,
        )
        for st in stations
    ]
    return {"evaluated_by": current_user.email, "count": len(results), "results": results}


@router.get("/depletion/results", summary="Retrieve latest depletion evaluation across stations")
def get_depletion_results(
    station_id: Optional[str] = None,
    window_days: int = Query(30, ge=7, le=180),
    include_synthetic: bool = False,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    if station_id:
        st = db.execute(select(GWStation).where(GWStation.id == station_id)).scalar_one_or_none()
        if not st:
            raise HTTPException(status_code=404, detail={"code": "STATION_NOT_FOUND", "message": "Station not found."})
        stations = [st]
    else:
        stations = list(db.execute(select(GWStation).where(GWStation.is_active == True)).scalars().all())  # noqa: E712

    items = [
        depletion_engine.evaluate_station(
            db, st, window_days=window_days, include_synthetic=include_synthetic, persist=False
        )
        for st in stations
    ]
    return {"window_days": window_days, "count": len(items), "items": items}


# ─── Forecasting ──────────────────────────────────────────────────────────────

@router.get("/forecast/{station_id}", summary="Evaluate models chronologically and generate groundwater forecast")
def get_station_forecast(
    station_id: str,
    horizon_days: int = Query(30, ge=7, le=90),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    st = db.execute(select(GWStation).where(GWStation.id == station_id)).scalar_one_or_none()
    if not st:
        raise HTTPException(status_code=404, detail={"code": "STATION_NOT_FOUND", "message": "Station not found."})
    return forecast_engine.generate_forecast(db, st, horizon_days=horizon_days, persist=True)


# ─── Alerts & Decision Recommendations ────────────────────────────────────────

@router.get("/alerts", summary="List groundwater depletion and sensor fault alerts")
def list_alerts(
    alert_type: Optional[str] = None,
    severity: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    include_synthetic: bool = False,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = select(GWAlert, GWStation).join(GWStation, GWAlert.station_id == GWStation.id)
    if alert_type:
        stmt = stmt.where(GWAlert.alert_type == alert_type)
    if severity:
        stmt = stmt.where(GWAlert.severity == severity)
    if status_filter:
        stmt = stmt.where(GWAlert.status == status_filter)
    if not include_synthetic:
        stmt = stmt.where(GWAlert.is_synthetic == False)  # noqa: E712

    rows = db.execute(stmt.order_by(GWAlert.created_at.desc())).all()
    items = []
    for alert, st in rows:
        recs = list(
            db.execute(select(Recommendation).where(Recommendation.alert_id == alert.id)).scalars().all()
        )
        primary_action = recs[0].action_text if recs else alert.trigger_reason
        items.append({
            "id": alert.id,
            "station_id": st.id,
            "station_code": st.station_code,
            "station_name": st.name,
            "taluka": st.taluka,
            "alert_type": alert.alert_type,
            "severity": alert.severity,
            "status": alert.status,
            "risk_score": alert.risk_score,
            "trigger_reason": alert.trigger_reason,
            "evidence": json.loads(alert.evidence_json) if alert.evidence_json else {},
            "assigned_to": alert.assigned_to,
            "is_synthetic": alert.is_synthetic,
            "created_at": alert.created_at.isoformat(),
            "updated_at": alert.updated_at.isoformat(),
            "recommendations": [
                {
                    "id": rec.id,
                    "action_text": rec.action_text,
                    "rationale": rec.rationale,
                    "priority": rec.priority,
                    "status": rec.status,
                }
                for rec in recs
            ],
            "multilingual_advisory": alert_service.build_multilingual_advisory(
                station=st,
                alert_type=alert.alert_type,
                severity=alert.severity,
                risk_score=alert.risk_score,
                action_text=primary_action,
            ),
            "assessment_2024": alert_service.get_assessment_context(st.taluka),
        })
    return {"total": len(items), "items": items}


@router.get("/alerts/{alert_id}", summary="Get alert details, evidence, and recommendations")
def get_alert_detail(alert_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    row = db.execute(
        select(GWAlert, GWStation)
        .join(GWStation, GWAlert.station_id == GWStation.id)
        .where(GWAlert.id == alert_id)
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail={"code": "ALERT_NOT_FOUND", "message": "Alert not found."})
    alert, st = row
    recs = list(db.execute(select(Recommendation).where(Recommendation.alert_id == alert.id)).scalars().all())
    logs = list(
        db.execute(
            select(AuditLog).where(AuditLog.entity_type == "alert", AuditLog.entity_id == alert.id).order_by(AuditLog.created_at.desc())
        ).scalars().all()
    )
    return {
        "id": alert.id,
        "station_id": st.id,
        "station_code": st.station_code,
        "station_name": st.name,
        "taluka": st.taluka,
        "alert_type": alert.alert_type,
        "severity": alert.severity,
        "status": alert.status,
        "risk_score": alert.risk_score,
        "trigger_reason": alert.trigger_reason,
        "evidence": json.loads(alert.evidence_json) if alert.evidence_json else {},
        "assigned_to": alert.assigned_to,
        "is_synthetic": alert.is_synthetic,
        "created_at": alert.created_at.isoformat(),
        "recommendations": [
            {
                "id": rec.id,
                "action_text": rec.action_text,
                "rationale": rec.rationale,
                "priority": rec.priority,
                "status": rec.status,
            }
            for rec in recs
        ],
        "assessment_2024": alert_service.get_assessment_context(st.taluka),
        "audit_logs": [
            {
                "id": log.id,
                "user_id": log.user_id,
                "action": log.action,
                "before_value": log.before_value,
                "after_value": log.after_value,
                "reason": log.reason,
                "created_at": log.created_at.isoformat(),
            }
            for log in logs
        ],
    }


@router.patch("/alerts/{alert_id}/status", summary="Acknowledge, assign, or update alert lifecycle status")
def patch_alert_status(
    alert_id: str,
    payload: AlertStatusUpdateRequest,
    current_user: User = Depends(require_roles("officer", "analyst", "admin")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        updated = alert_service.update_alert_status(
            db=db,
            alert_id=alert_id,
            new_status=payload.status,
            user=current_user,
            assigned_to=payload.assigned_to,
            reason=payload.reason,
        )
        return {
            "id": updated.id,
            "status": updated.status,
            "assigned_to": updated.assigned_to,
            "updated_at": updated.updated_at.isoformat(),
            "updated_by": current_user.email,
        }
    except LookupError as exc:
        raise HTTPException(status_code=404, detail={"code": "ALERT_NOT_FOUND", "message": str(exc)})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": "INVALID_STATUS", "message": str(exc)})


@router.get("/recommendations/{alert_id}", summary="Get decision recommendations for an alert")
def get_alert_recommendations(alert_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    alert = db.execute(select(GWAlert).where(GWAlert.id == alert_id)).scalar_one_or_none()
    if not alert:
        raise HTTPException(status_code=404, detail={"code": "ALERT_NOT_FOUND", "message": "Alert not found."})
    st = db.execute(select(GWStation).where(GWStation.id == alert.station_id)).scalar_one_or_none()
    recs = list(db.execute(select(Recommendation).where(Recommendation.alert_id == alert_id)).scalars().all())
    primary_action = recs[0].action_text if recs else alert.trigger_reason
    return {
        "alert_id": alert_id,
        "station_name": st.name if st else None,
        "assessment_2024": alert_service.get_assessment_context(st.taluka if st else None),
        "recommendations": [
            {
                "id": r.id,
                "action_text": r.action_text,
                "rationale": r.rationale,
                "priority": r.priority,
                "status": r.status,
                "evidence": json.loads(r.evidence_json) if r.evidence_json else {},
                "created_at": r.created_at.isoformat(),
            }
            for r in recs
        ],
        "multilingual_advisory": alert_service.build_multilingual_advisory(
            station=st,
            alert_type=alert.alert_type,
            severity=alert.severity,
            risk_score=alert.risk_score,
            action_text=primary_action,
        ),
    }


@router.get("/assessment/nagpur-2024", summary="Official Maharashtra 2024 Groundwater Resource Assessment context")
def get_nagpur_2024_assessment() -> Dict[str, Any]:
    return {
        "assessment_year": 2024,
        "badge": "Official 2024 Assessment",
        "assessed_units_count": len(MAHARASHTRA_2024_ASSESSMENT),
        "disclaimer": "Official 2024 Nagpur District assessment-unit & year-specific context (GSDA/CGWB); distinct from live station telemetry & alerts.",
        "blocks": list(MAHARASHTRA_2024_ASSESSMENT.values()),
    }


@router.get("/audit-logs", summary="Inspect recent system audit trail")
def list_audit_logs(
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(require_roles("officer", "analyst", "admin")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    _ = current_user
    logs = list(db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).scalars().all())
    return {
        "count": len(logs),
        "items": [
            {
                "id": l.id,
                "user_id": l.user_id,
                "entity_type": l.entity_type,
                "entity_id": l.entity_id,
                "action": l.action,
                "before_value": l.before_value,
                "after_value": l.after_value,
                "reason": l.reason,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ],
    }


# ─── GIS GeoJSON Endpoints ────────────────────────────────────────────────────

@router.get("/geojson/aquifers", summary="Nagpur District Aquifer Zones GeoJSON")
def get_aquifers_geojson() -> Dict[str, Any]:
    return NAGPUR_AQUIFERS_GEOJSON


@router.get("/geojson/boundaries", summary="Nagpur District Taluka Boundaries GeoJSON")
def get_boundaries_geojson() -> Dict[str, Any]:
    return NAGPUR_BOUNDARIES_GEOJSON


# ─── Synthetic Simulation Lab ─────────────────────────────────────────────────

@router.get("/simulation/scenarios", summary="List supported synthetic fault & depletion scenarios")
def list_simulation_scenarios() -> Dict[str, Any]:
    return {
        "scenarios": [
            {"id": k, "description": v} for k, v in SIMULATION_SCENARIOS.items()
        ]
    }


@router.post("/simulation/start", summary="Start reproducible synthetic fault or depletion simulation")
def start_simulation(
    payload: SimulationStartRequest,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    st = db.execute(select(GWStation).where(GWStation.id == payload.station_id)).scalar_one_or_none()
    if not st:
        raise HTTPException(status_code=404, detail={"code": "STATION_NOT_FOUND", "message": "Station not found."})

    try:
        res = simulation_service.start_simulation(
            db=db,
            station=st,
            scenario_type=payload.scenario_type,
            seed=payload.seed,
            intervals=payload.intervals,
            severity_multiplier=payload.severity_multiplier,
            custom_values=payload.custom_values,
            replace_previous=payload.replace_previous,
        )
        db.add(
            AuditLog(
                user_id=current_user.id if current_user else None,
                entity_type="simulation",
                entity_id=res["simulation_id"],
                action="start",
                after_value=json.dumps({"scenario": payload.scenario_type, "station_code": st.station_code}),
                reason="Started controlled synthetic scenario",
            )
        )
        db.commit()
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": "INVALID_SCENARIO", "message": str(exc)})


@router.get("/simulation/{simulation_id}/status", summary="Get synthetic simulation state and tagged readings")
def get_simulation_status(simulation_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    try:
        return simulation_service.get_simulation_status(db, simulation_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail={"code": "SIMULATION_NOT_FOUND", "message": str(exc)})


@router.post("/simulation/{simulation_id}/reset", summary="Remove synthetic simulation records and reset cleanly")
def reset_simulation(
    simulation_id: str,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    _ = current_user
    try:
        return simulation_service.reset_simulation(db, simulation_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail={"code": "SIMULATION_NOT_FOUND", "message": str(exc)})
