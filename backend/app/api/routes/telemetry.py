"""DWLR telemetry ingestion (JSON & CSV), live pipeline trigger, and QC audit endpoints."""

import time
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import RoleName, get_optional_user, require_roles
from app.db.session import get_db
from app.models.domain import EvaluationRun, QCEvent, Station, User, ValidatedReading
from app.schemas.telemetry import StationFivePointAssessment, TelemetryIngestBatchRequest
from app.services.alerts.multilingual import dispatch_multilingual_alerts
from app.services.decision_support.crisis_engine import evaluate_crisis_and_generate_alert
from app.services.forecasting.forecaster import refresh_station_forecasts
from app.services.governance.workflow import create_or_update_ticket_for_alert
from app.services.hydrology.analytics import compute_station_hydrology
from app.services.ingestion.pipeline import ingest_and_qc_batch, parse_csv_rows
from app.services.policy_rag.rag_engine import PolicyRAGEngine
from app.services.realtime.event_bus import event_bus
from pydantic import BaseModel, Field

router = APIRouter(prefix="/telemetry", tags=["Telemetry & Sensor QC"])


def _run_downstream_for_stations(db: Session, qc_out: dict, start_t: float, source_label: str) -> dict:
    rag = PolicyRAGEngine()
    rag.index_policy_corpus(db)
    downstream = []
    alerts_count = 0
    tickets_count = 0
    forecasts_count = 0
    breaches_count = 0

    for st_code, summary_dict in qc_out["station_summaries"].items():
        st = db.execute(select(Station).where(Station.station_code == st_code)).scalar_one()
        hydro = compute_station_hydrology(db, st, persist=True)
        fc = refresh_station_forecasts(db, st, persist=True)
        forecasts_count += 3
        five_pt = StationFivePointAssessment(**summary_dict)
        crisis = evaluate_crisis_and_generate_alert(db, st, five_pt, hydro, fc, rag_engine=rag)

        if five_pt.genuine_depletion_flagged or crisis["risk_level"] in {"WARNING", "CRITICAL", "EMERGENCY"}:
            breaches_count += 1

        ticket_info = None
        notifs = []
        if crisis["alert_id"]:
            alerts_count += 1
            from app.models.domain import Alert
            al = db.get(Alert, crisis["alert_id"])
            if al and crisis["alert_category"] != "SENSOR_FAULT":
                tkt = create_or_update_ticket_for_alert(db, station=st, alert=al)
                tickets_count += 1
                ticket_info = {"ticket_id": tkt.id, "ticket_code": tkt.ticket_code, "status": tkt.status}
                notifs = dispatch_multilingual_alerts(
                    db,
                    station=st,
                    alert=al,
                    ticket_id=tkt.id,
                    depth_m=five_pt.latest_valid_depth_m or 0.0,
                    forecasts=fc,
                    faults_filtered=five_pt.sensor_fault_count,
                    citations=crisis["policy_citations"],
                )
        downstream.append({
            "station_code": st_code,
            "risk_level": crisis["risk_level"],
            "crisis_status": five_pt.crisis_status,
            "alert_id": crisis["alert_id"],
            "alert_category": crisis["alert_category"],
            "ticket": ticket_info,
            "notifications_count": len(notifs),
        })

    latency_ms = round((time.perf_counter() - start_t) * 1000.0, 2)
    db.add(
        EvaluationRun(
            run_type="live_stream_ingest",
            input_source=source_label,
            total_readings=qc_out["raw_inserted"] + qc_out["duplicates_skipped_idempotently"],
            faults_filtered=qc_out["faults_filtered"],
            depletion_breaches_detected=breaches_count,
            forecasts_refreshed=forecasts_count,
            alerts_triggered=alerts_count,
            tickets_created=tickets_count,
            total_latency_ms=latency_ms,
            within_60s_sla=latency_ms < 60000.0,
            stage_timings_ms={"end_to_end_ms": latency_ms},
        )
    )
    db.commit()
    return {"downstream": downstream, "total_latency_ms": latency_ms, "within_60s_sla": latency_ms < 60000.0}


@router.post("/ingest")
def ingest_json_stream(
    payload: TelemetryIngestBatchRequest,
    current_user: User = Depends(require_roles(RoleName.WATER_MANAGER, RoleName.POLICYMAKER, RoleName.RESEARCHER)),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    qc_out = ingest_and_qc_batch(
        db,
        payload.readings,
        source=payload.source,
        default_timezone=payload.default_timezone,
    )
    extra = {}
    if payload.run_downstream_pipeline:
        extra = _run_downstream_for_stations(db, qc_out, t0, payload.source)
    else:
        db.commit()

    event_bus.publish(
        "telemetry",
        "ingested",
        {
            "stations_processed": qc_out["stations_processed"],
            "raw_inserted": qc_out["raw_inserted"],
            "valid_readings": qc_out["valid_readings"],
            "faults_filtered": qc_out["faults_filtered"],
        },
        actor_role=current_user.role.name if current_user.role else "user",
    )

    return {
        "stations_processed": qc_out["stations_processed"],
        "raw_inserted": qc_out["raw_inserted"],
        "duplicates_skipped_idempotently": qc_out["duplicates_skipped_idempotently"],
        "valid_readings": qc_out["valid_readings"],
        "faults_filtered": qc_out["faults_filtered"],
        "missing_gaps_detected": qc_out["missing_gaps_detected"],
        "normalization_errors": qc_out["normalization_errors"],
        "station_summaries": qc_out["station_summaries"],
        **extra,
    }


@router.post("/ingest-csv")
async def ingest_csv_file(
    file: UploadFile = File(...),
    source: str = Query(default="csv_upload"),
    run_downstream: bool = Query(default=True),
    current_user: User = Depends(require_roles(RoleName.WATER_MANAGER, RoleName.POLICYMAKER, RoleName.RESEARCHER)),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    raw_bytes = await file.read()
    try:
        csv_text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        csv_text = raw_bytes.decode("latin-1")
    rows = parse_csv_rows(csv_text)
    if not rows:
        raise HTTPException(status_code=400, detail="CSV file contains no data rows")

    qc_out = ingest_and_qc_batch(db, rows, source=source)
    extra = _run_downstream_for_stations(db, qc_out, t0, file.filename or source) if run_downstream else {}
    if not run_downstream:
        db.commit()

    event_bus.publish(
        "telemetry",
        "ingested_csv",
        {
            "filename": file.filename,
            "stations_processed": qc_out["stations_processed"],
            "raw_inserted": qc_out["raw_inserted"],
            "faults_filtered": qc_out["faults_filtered"],
        },
        actor_role=current_user.role.name if current_user.role else "user",
    )

    csv_stations = qc_out.get("csv_stations", qc_out["stations_processed"])
    persisted_summary = None
    if not qc_out["stations_processed"] and csv_stations:
        persisted_rows = db.execute(
            select(ValidatedReading.qc_status, ValidatedReading.fault_type).where(
                ValidatedReading.station_code.in_(csv_stations)
            )
        ).all()
        valid_c = sum(1 for st_val, _ in persisted_rows if st_val == "VALID")
        faults_list = sorted({ft for st_val, ft in persisted_rows if st_val != "VALID" and ft and ft != "none"})
        fault_c = sum(1 for st_val, ft in persisted_rows if st_val != "VALID" and ft and ft != "none")
        persisted_summary = {
            "total_readings": len(persisted_rows),
            "valid_readings": valid_c,
            "faults_filtered": fault_c,
            "fault_types": faults_list,
        }

    return {
        "filename": file.filename,
        "stations_processed": qc_out["stations_processed"],
        "csv_stations": csv_stations,
        "raw_inserted": qc_out["raw_inserted"],
        "duplicates_skipped_idempotently": qc_out["duplicates_skipped_idempotently"],
        "valid_readings": qc_out["valid_readings"],
        "faults_filtered": qc_out["faults_filtered"],
        "missing_gaps_detected": qc_out["missing_gaps_detected"],
        "persisted_summary": persisted_summary,
        "station_summaries": qc_out["station_summaries"],
        **extra,
    }


@router.get("/qc-events")
def list_qc_events(
    station_code: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = Query(default=100, le=1000),
    db: Session = Depends(get_db),
):
    q = select(QCEvent, Station.station_code).join(Station, QCEvent.station_id == Station.id).order_by(QCEvent.timestamp.desc()).limit(limit)
    if station_code:
        q = q.where(Station.station_code == station_code)
    if category:
        q = q.where(QCEvent.event_category == category)
    rows = db.execute(q).all()
    return [
        {
            "id": ev.id,
            "station_code": st_code,
            "timestamp": ev.timestamp.isoformat(),
            "event_category": ev.event_category,
            "fault_type": ev.fault_type,
            "qc_status": ev.qc_status,
            "sensor_fault_score": ev.sensor_fault_score,
            "depletion_score": ev.depletion_score,
            "corroboration_summary": ev.corroboration_summary,
            "explanation": ev.explanation,
            "rule_version": ev.rule_version,
        }
        for ev, st_code in rows
    ]


@router.get("/validated-readings")
def list_validated_readings(
    station_code: Optional[str] = None,
    qc_status: Optional[str] = None,
    limit: int = Query(default=200, le=2000),
    db: Session = Depends(get_db),
):
    q = select(ValidatedReading).order_by(ValidatedReading.timestamp.desc()).limit(limit)
    if station_code:
        q = q.where(ValidatedReading.station_code == station_code)
    if qc_status:
        q = q.where(ValidatedReading.qc_status == qc_status)
    rows = db.execute(q).scalars().all()
    return [
        {
            "id": r.id,
            "station_code": r.station_code,
            "timestamp": r.timestamp.isoformat(),
            "raw_value_m_bgl": r.raw_value_m_bgl,
            "validated_value_m_bgl": r.validated_value_m_bgl,
            "qc_status": r.qc_status,
            "fault_type": r.fault_type,
            "sensor_fault_score": r.sensor_fault_score,
            "depletion_score": r.depletion_score,
            "forecast_eligible": r.forecast_eligible,
            "detection_method": r.detection_method,
            "reason": r.reason,
        }
        for r in rows
    ]


class ReadingUpdateRequest(BaseModel):
    validated_value_m_bgl: Optional[float] = None
    qc_status: Optional[str] = None
    forecast_eligible: Optional[bool] = None
    reason: Optional[str] = None


@router.patch("/validated-readings/{reading_id}")
def update_validated_reading(
    reading_id: str,
    payload: ReadingUpdateRequest,
    current_user: User = Depends(require_roles(RoleName.RESEARCHER, RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    row = db.execute(select(ValidatedReading).where(ValidatedReading.id == reading_id)).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Validated reading not found")
    if payload.validated_value_m_bgl is not None:
        row.validated_value_m_bgl = float(payload.validated_value_m_bgl)
    if payload.qc_status is not None:
        row.qc_status = payload.qc_status.strip().upper()
    if payload.forecast_eligible is not None:
        row.forecast_eligible = bool(payload.forecast_eligible)
    if payload.reason is not None:
        row.reason = payload.reason.strip()
    st = db.execute(select(Station).where(Station.id == row.station_id)).scalar_one_or_none()
    if st:
        compute_station_hydrology(db, st, persist=True)
    db.commit()
    event_bus.publish(
        "telemetry",
        "updated",
        {"reading_id": row.id, "station_code": row.station_code, "qc_status": row.qc_status},
        actor_role=current_user.role.name if current_user.role else "researcher",
    )
    return {
        "id": row.id,
        "station_code": row.station_code,
        "validated_value_m_bgl": row.validated_value_m_bgl,
        "qc_status": row.qc_status,
        "forecast_eligible": row.forecast_eligible,
        "reason": row.reason,
    }


@router.delete("/validated-readings/{reading_id}")
def delete_validated_reading(
    reading_id: str,
    current_user: User = Depends(require_roles(RoleName.RESEARCHER, RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    row = db.execute(select(ValidatedReading).where(ValidatedReading.id == reading_id)).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Validated reading not found")
    st_code = row.station_code
    st_id = row.station_id
    db.delete(row)
    db.flush()
    st = db.execute(select(Station).where(Station.id == st_id)).scalar_one_or_none()
    if st:
        compute_station_hydrology(db, st, persist=True)
    db.commit()
    event_bus.publish(
        "telemetry",
        "deleted",
        {"reading_id": reading_id, "station_code": st_code},
        actor_role=current_user.role.name if current_user.role else "researcher",
    )
    return {"deleted": True, "id": reading_id, "station_code": st_code}
