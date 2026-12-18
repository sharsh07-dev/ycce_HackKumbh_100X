"""
IoT REST API endpoints for live ESP32 sensor state, temporary surface-water sessions,
and groundwater IoT testbed telemetry ingestion (reusing QC -> Depletion -> Alert pipeline).
"""
from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import get_db
from app.db.models.groundwater import (
    GroundwaterReading,
    GWAlert,
    GWStation,
    QCResult,
    Recommendation,
)
from app.db.models.water_body import WaterBody
from app.services.groundwater import (
    AlertDecisionService,
    GroundwaterDepletionEngine,
    SensorQCEngine,
)
from app.services.iot import (
    iot_service,
    IoTStatusInfo,
    IoTLatestResponse,
)
from app.services.iot.monitoring import (
    IoTAlert,
    MonitoringSessionStatus,
    StartMonitoringResponse,
    StopMonitoringResponse,
    iot_monitoring_engine,
)

router = APIRouter(prefix="/iot", tags=["IoT"])

_gw_qc_engine = SensorQCEngine()
_gw_depletion_engine = GroundwaterDepletionEngine()
_gw_alert_service = AlertDecisionService()


class StartMonitoringRequest(BaseModel):
    water_body_id: Optional[str] = None
    force_start: Optional[bool] = False


class IoTGroundwaterReadingIn(BaseModel):
    station_id: Optional[str] = None
    station_code: Optional[str] = None
    depth_m_bgl: Optional[float] = None
    raw_value: Optional[float] = None
    timestamp: Optional[str] = None
    device_id: str = "esp32-gw-testbed"
    source_unit: str = "m_bgl"
    temperature_c: Optional[float] = None
    tds_ppm: Optional[float] = None
    turbidity_ntu: Optional[float] = None


class IoTGroundwaterBatchIn(BaseModel):
    station_id: Optional[str] = None
    station_code: Optional[str] = None
    device_id: str = "esp32-gw-testbed"
    readings: List[IoTGroundwaterReadingIn] = Field(default_factory=list)


@router.get("/status", response_model=IoTStatusInfo)
def get_iot_status() -> IoTStatusInfo:
    """Return current hardware connection status, serial port, and freshness."""
    return iot_service.get_status()


@router.get("/latest", response_model=IoTLatestResponse)
def get_latest_iot_reading() -> IoTLatestResponse:
    """Return latest in-memory sensor reading from ESP32."""
    return iot_service.get_latest_response()


@router.get("/monitoring/status", response_model=MonitoringSessionStatus)
def get_monitoring_status() -> MonitoringSessionStatus:
    """Return status, sample counts, and baseline state of active monitoring session."""
    return iot_monitoring_engine.get_status()


@router.post("/monitoring/start", response_model=StartMonitoringResponse)
def start_monitoring(
    payload: Optional[StartMonitoringRequest] = None,
    db: Session = Depends(get_db),
) -> StartMonitoringResponse:
    """
    Start a temporary monitoring session.
    Verifies hardware is connected, establishes baseline, and records readings.
    """
    target_name = settings.IOT_TARGET_WATER_BODY_NAME

    # Resolve Harsul Reservoir entity from database
    wb: Optional[WaterBody] = None
    if payload and payload.water_body_id:
        wb = db.query(WaterBody).filter(WaterBody.id == payload.water_body_id).first()

    if not wb:
        wb = db.query(WaterBody).filter(
            (WaterBody.name.ilike(f"%{target_name}%")) | (WaterBody.name.ilike("%harsul%"))
        ).first()

    if not wb:
        # Default fallback coordinates for Harsul Reservoir if DB record is somehow missing
        wb_id = payload.water_body_id if payload else "harsul-default"
        wb_name = target_name
        lat, lon = 19.9291418, 75.3364885
    else:
        wb_id = wb.id
        wb_name = wb.name
        lat = wb.centroid_lat if wb.centroid_lat is not None else 19.9291418
        lon = wb.centroid_lon if wb.centroid_lon is not None else 75.3364885

    force_start = bool(payload and payload.force_start)
    res = iot_monitoring_engine.start_session(
        water_body_id=wb_id,
        water_body_name=wb_name,
        latitude=lat,
        longitude=lon,
        force_start=force_start,
    )
    return res


@router.post("/monitoring/stop", response_model=StopMonitoringResponse)
def stop_monitoring() -> StopMonitoringResponse:
    """
    Stop active monitoring session.
    Deletes temporary CSV file and clears all session detection state.
    """
    return iot_monitoring_engine.stop_session()


import asyncio
import json
from fastapi import Request
from fastapi.responses import StreamingResponse
from app.services.iot.monitoring.event_bus import alert_event_bus


@router.get("/monitoring/alerts", response_model=List[IoTAlert])
def get_monitoring_alerts() -> List[IoTAlert]:
    """Return all alerts generated during the current active monitoring session."""
    return iot_monitoring_engine.get_alerts()


@router.get(
    "/monitoring/alerts/stream",
    summary="Real-time Server-Sent Events (SSE) stream for IoT alerts",
    description="Streams real-time iot_alert and session_stopped events directly to browser clients.",
)
async def stream_monitoring_alerts(request: Request):
    """
    Server-Sent Events endpoint pushing live anomaly alerts directly to the frontend.
    """
    async def event_generator():
        q: asyncio.Queue = asyncio.Queue()
        alert_event_bus.subscribe(q)
        try:
            yield "event: connected\ndata: {\"status\": \"connected\"}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event_type, event_data = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield f"event: {event_type}\ndata: {json.dumps(event_data)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            alert_event_bus.unsubscribe(q)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _resolve_gw_station(db: Session, station_id: Optional[str], station_code: Optional[str]) -> GWStation:
    st: Optional[GWStation] = None
    if station_id:
        st = db.execute(select(GWStation).where(GWStation.id == station_id)).scalar_one_or_none()
    if not st and station_code:
        st = db.execute(select(GWStation).where(GWStation.station_code == station_code)).scalar_one_or_none()
    if not st:
        st = db.execute(
            select(GWStation).where(GWStation.is_active == True).order_by(GWStation.station_code.asc()).limit(1)  # noqa: E712
        ).scalar_one_or_none()
    if not st:
        raise HTTPException(status_code=404, detail={"code": "STATION_NOT_FOUND", "message": "No groundwater station found."})
    return st


def _parse_iso_ts(ts_str: Optional[str]) -> datetime:
    if not ts_str:
        return datetime.now(timezone.utc)
    try:
        dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": "INVALID_TIMESTAMP", "message": str(exc)})


@router.post("/readings", status_code=status.HTTP_201_CREATED, summary="Ingest live ESP32/IoT testbed groundwater reading")
def ingest_iot_groundwater_reading(
    payload: IoTGroundwaterReadingIn,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Ingest a physical IoT testbed reading tagged strictly with source='iot_testbed' and
    data_origin='iot_testbed' (distinct from official CGWB/IMD/NWDP datasets), preserve
    raw_value immutably, and execute the full QC -> Depletion -> Alert pipeline.
    """
    st = _resolve_gw_station(db, payload.station_id, payload.station_code)
    val = payload.raw_value if payload.raw_value is not None else payload.depth_m_bgl
    if val is None:
        raise HTTPException(
            status_code=400,
            detail={"code": "MISSING_VALUE", "message": "Provide depth_m_bgl or raw_value."},
        )

    depth_m = float(val) / 100.0 if payload.source_unit.lower() in ("cm", "cm_bgl") else float(val)
    ts = _parse_iso_ts(payload.timestamp)
    record_id = f"iot:{payload.device_id}:{uuid.uuid4().hex[:10]}"

    reading = GroundwaterReading(
        station_id=st.id,
        timestamp=ts,
        original_timestamp_str=ts.isoformat(),
        raw_value=float(val),
        processed_value=round(depth_m, 4),
        source_unit=payload.source_unit,
        depth_m_bgl=round(depth_m, 4),
        qc_status="valid",
        data_origin="iot_testbed",
        is_synthetic=False,
        original_record_id=record_id,
    )
    db.add(reading)
    db.commit()
    db.refresh(reading)

    # Re-run real QC -> Depletion -> Alert pipeline on non-synthetic station stream
    qc_summary = _gw_qc_engine.run_for_station(db, st, include_synthetic=False)
    dep_summary = _gw_depletion_engine.evaluate_station(db, st, window_days=7, include_synthetic=False, persist=True)

    db.refresh(reading)
    qc_row = db.execute(select(QCResult).where(QCResult.reading_id == reading.id)).scalar_one_or_none()

    created_alerts: List[Dict[str, Any]] = []
    if reading.qc_status != "valid":
        al = _gw_alert_service.create_or_dedup_alert(
            db=db,
            station=st,
            alert_type="sensor_fault",
            severity="watch",
            trigger_reason=(
                f"[IoT Testbed {payload.device_id}] Sensor reading ({reading.raw_value} m BGL) "
                f"flagged as {reading.qc_status} ({reading.fault_type or 'anomaly'})."
            ),
            evidence={
                "source": "iot_testbed",
                "device_id": payload.device_id,
                "fault_types": [reading.fault_type] if reading.fault_type else ["anomaly"],
                "reading_id": reading.id,
            },
            risk_score=45.0,
            is_synthetic=False,
            dedup_suffix=f"iot:{datetime.now(timezone.utc).strftime('%Y-%m-%d')}",
        )
        created_alerts.append({"id": al.id, "alert_type": al.alert_type, "severity": al.severity})

    if dep_summary["depletion_status"] in ("watch", "warning", "critical"):
        al = _gw_alert_service.create_or_dedup_alert(
            db=db,
            station=st,
            alert_type="depletion",
            severity=dep_summary["depletion_status"],
            trigger_reason=(
                f"[IoT Testbed {payload.device_id}] Sustained valid depth increase detected "
                f"(risk score {dep_summary['risk_score']}/100)."
            ),
            evidence={
                "source": "iot_testbed",
                "device_id": payload.device_id,
                "score_breakdown": dep_summary.get("score_breakdown", {}),
                "evidence": dep_summary.get("evidence", []),
            },
            risk_score=dep_summary["risk_score"],
            is_synthetic=False,
            dedup_suffix=f"iot:{datetime.now(timezone.utc).strftime('%Y-%m-%d')}",
        )
        created_alerts.append({"id": al.id, "alert_type": al.alert_type, "severity": al.severity})

    return {
        "source": "iot_testbed",
        "data_origin": "iot_testbed",
        "is_synthetic": False,
        "device_id": payload.device_id,
        "station_id": st.id,
        "station_code": st.station_code,
        "station_name": st.name,
        "reading": {
            "id": reading.id,
            "station_id": reading.station_id,
            "timestamp": reading.timestamp.isoformat(),
            "raw_value": reading.raw_value,
            "processed_value": reading.processed_value,
            "qc_status": reading.qc_status,
            "fault_type": reading.fault_type,
            "detection_method": qc_row.method if qc_row else None,
            "reason": qc_row.reason if qc_row else None,
            "data_origin": reading.data_origin,
            "source": "iot_testbed",
        },
        "qc_summary": qc_summary,
        "depletion_summary": dep_summary,
        "alerts_triggered": created_alerts,
        "auxiliary_telemetry": {
            "temperature_c": payload.temperature_c,
            "tds_ppm": payload.tds_ppm,
            "turbidity_ntu": payload.turbidity_ntu,
        },
    }


@router.get("/readings", summary="List live IoT testbed groundwater readings (source='iot_testbed')")
def list_iot_groundwater_readings(
    station_id: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = select(GroundwaterReading).where(GroundwaterReading.data_origin == "iot_testbed")
    if station_id:
        stmt = stmt.where(GroundwaterReading.station_id == station_id)
    rows = list(db.execute(stmt.order_by(GroundwaterReading.timestamp.desc()).limit(limit)).scalars().all())
    rows.reverse()
    return {
        "source": "iot_testbed",
        "count": len(rows),
        "readings": [
            {
                "id": r.id,
                "station_id": r.station_id,
                "timestamp": r.timestamp.isoformat(),
                "raw_value": r.raw_value,
                "processed_value": r.processed_value,
                "qc_status": r.qc_status,
                "fault_type": r.fault_type,
                "data_origin": r.data_origin,
                "source": "iot_testbed",
                "is_synthetic": r.is_synthetic,
            }
            for r in rows
        ],
    }


@router.delete("/readings", summary="Clear IoT testbed readings cleanly without touching official CGWB/IMD datasets")
def clear_iot_groundwater_readings(
    station_id: Optional[str] = None,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = select(GroundwaterReading.id).where(GroundwaterReading.data_origin == "iot_testbed")
    if station_id:
        stmt = stmt.where(GroundwaterReading.station_id == station_id)
    r_ids = list(db.execute(stmt).scalars().all())
    if r_ids:
        db.execute(delete(QCResult).where(QCResult.reading_id.in_(r_ids)))
        db.execute(delete(GroundwaterReading).where(GroundwaterReading.id.in_(r_ids)))
    # Also remove IoT-testbed deduped alerts cleanly
    iot_alerts = list(
        db.execute(select(GWAlert.id).where(GWAlert.dedup_key.contains(":iot:"))).scalars().all()
    )
    if iot_alerts:
        db.execute(delete(Recommendation).where(Recommendation.alert_id.in_(iot_alerts)))
        db.execute(delete(GWAlert).where(GWAlert.id.in_(iot_alerts)))
    db.commit()
    return {"success": True, "deleted_iot_readings": len(r_ids)}
