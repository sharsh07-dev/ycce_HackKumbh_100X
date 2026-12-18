"""Water Manager Regional Operations workspace aggregator."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import (
    Alert,
    ForecastRun,
    OfficerTicket,
    QCEvent,
    RiskAssessment,
    SensorHealth,
    Station,
    ValidatedReading,
)


def build_water_manager_workspace(db: Session, *, district: Optional[str] = None) -> Dict[str, Any]:
    """Assemble assigned jurisdiction stations, sensor health, 7d/1m/6m forecasts, fault vs crisis alerts, and ticket counts."""
    q = select(Station).where(Station.is_active.is_(True)).order_by(Station.station_code.asc())
    if district and district.upper() != "ALL":
        q = q.where(Station.district.ilike(f"%{district}%"))
    stations = [s for s in db.execute(q).scalars().all() if not s.station_code.startswith("ABL-")]

    station_ids = [s.id for s in stations]
    alerts = (
        db.execute(select(Alert).where(Alert.station_id.in_(station_ids)).order_by(Alert.triggered_at.desc())).scalars().all()
        if station_ids
        else []
    )
    tickets = (
        db.execute(select(OfficerTicket).where(OfficerTicket.station_id.in_(station_ids)).order_by(OfficerTicket.created_at.desc())).scalars().all()
        if station_ids
        else []
    )

    station_rows: List[Dict[str, Any]] = []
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

        fault_cnt = len(
            db.execute(select(QCEvent.id).where(QCEvent.station_id == st.id, QCEvent.event_category.in_(["SENSOR_FAULT", "COMBINED"]))).scalars().all()
        )
        fc_map: Dict[str, Any] = {}
        for h_label in ("7d", "1m", "6m"):
            fr = db.execute(
                select(ForecastRun)
                .where(ForecastRun.station_id == st.id, ForecastRun.horizon == h_label)
                .order_by(ForecastRun.created_at.desc())
                .limit(1)
            ).scalar_one_or_none()
            if fr:
                fc_map[h_label] = {
                    "predicted_depth_m": round(fr.predicted_end_depth_m, 2),
                    "model_name": fr.model_name,
                }

        st_alerts = [a for a in alerts if a.station_id == st.id and a.status not in {"RESOLVED", "CLOSED", "FALSE_ALARM"}]
        st_open_tkt = next((t for t in tickets if t.station_id == st.id and t.status != "CLOSED"), None)

        station_rows.append({
            "station_code": st.station_code,
            "name": st.name,
            "district": st.district,
            "taluka": st.taluka,
            "aquifer_type": st.aquifer_type,
            "latest_valid_depth_m": round(lv.validated_value_m_bgl, 3) if (lv and lv.validated_value_m_bgl is not None) else None,
            "latest_timestamp": lv.timestamp.isoformat() if lv else None,
            "sensor_health": lh.sensor_health_status if lh else ("UNKNOWN" if lv is None else "HEALTHY"),
            "health_score": round(lh.overall_score, 1) if lh else None,
            "data_completeness_pct": round(lh.data_completeness_pct, 1) if lh else 0.0,
            "faults_quarantined": fault_cnt,
            "risk_level": lr.depletion_risk_level if lr else "NORMAL",
            "crisis_status": lr.crisis_status if lr else "Normal",
            "forecasts": fc_map,
            "active_alerts_count": len(st_alerts),
            "open_ticket_code": st_open_tkt.ticket_code if st_open_tkt else None,
            "open_ticket_status": st_open_tkt.status if st_open_tkt else None,
        })

    pending_tkts = [t for t in tickets if t.status != "CLOSED"]
    completed_tkts = [t for t in tickets if t.status == "CLOSED"]
    fault_alerts = [a for a in alerts if a.alert_category == "SENSOR_FAULT"]
    depletion_alerts = [a for a in alerts if a.alert_category != "SENSOR_FAULT"]

    return {
        "jurisdiction": district or "ALL",
        "summary": {
            "stations_monitored": len(station_rows),
            "healthy_sensors": sum(1 for s in station_rows if s["sensor_health"] == "HEALTHY"),
            "degraded_or_faulty_sensors": sum(1 for s in station_rows if s["sensor_health"] in {"DEGRADED", "FAULTY", "OFFLINE"}),
            "depletion_alerts_total": len(depletion_alerts),
            "fault_alerts_total": len(fault_alerts),
            "unacknowledged_alerts": sum(1 for a in alerts if a.status == "OPEN"),
            "escalated_cases": sum(1 for a in alerts if a.status == "ESCALATED") + sum(1 for t in tickets if t.status == "ESCALATED"),
            "pending_inspections": len(pending_tkts),
            "completed_inspections": len(completed_tkts),
        },
        "stations": station_rows,
    }
