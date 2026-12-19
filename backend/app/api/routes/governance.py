"""Governance routes: alerts, approvals, officer tickets, geo-tagged field reports, verification, multilingual dispatch."""

from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import RoleName, get_current_user, require_roles
from app.db.session import get_db
from app.models.domain import (
    Alert,
    AlertEvidence,
    AuditLog,
    FieldReport,
    Intervention,
    Notification,
    OfficerTicket,
    Outcome,
    Station,
    User,
    ValidatedReading,
)
from app.services.realtime.event_bus import event_bus
from app.services.alerts.multilingual import SUPPORTED_LANGUAGES, dispatch_multilingual_alerts
from app.services.decision_support.policymaker_brief import list_interventions_with_monitoring
from app.services.governance.workflow import (
    acknowledge_alert,
    approve_alert_and_intervention,
    assign_ticket,
    create_ad_hoc_inspection_ticket,
    create_or_approve_station_intervention,
    create_or_update_ticket_for_alert,
    escalate_ticket_case,
    submit_field_report,
    sync_offline_field_report,
    update_intervention_status,
    update_ticket_status,
    verify_alert,
    verify_report_and_close_outcome,
)

router = APIRouter(prefix="/governance", tags=["Governance & Field Operations"])


class ApproveAlertRequest(BaseModel):
    intervention_notes: Optional[str] = None


class AssignTicketRequest(BaseModel):
    officer_id: str


class FieldReportRequest(BaseModel):
    gps_latitude: float
    gps_longitude: float
    gps_accuracy_m: Optional[float] = 10.0
    observed_water_depth_m: Optional[float] = None
    pump_status: str = "operational"
    observations: str = Field(..., min_length=5)
    action_taken: str = ""
    photo_paths: List[str] = Field(default_factory=list)
    is_offline_draft: bool = False
    inspection_timestamp: Optional[datetime] = None


class TicketStatusUpdateRequest(BaseModel):
    status: str
    notes: Optional[str] = None


class VerifyReportRequest(BaseModel):
    approved: bool = True
    supervisor_feedback: str = Field(..., min_length=3)
    outcome_status: str = "MITIGATED"
    water_level_change_m: Optional[float] = None
    extraction_reduction_achieved_pct: Optional[float] = None


class SendMultilingualRequest(BaseModel):
    alert_id: str
    languages: List[str] = Field(default_factory=lambda: ["en", "mr", "hi"])
    use_external_bhashini: bool = False


class CreateInterventionRequest(BaseModel):
    station_code: str
    title: Optional[str] = None
    intervention_type: str = "WATER_CONSERVATION"
    description: Optional[str] = None
    target_extraction_cut_pct: float = 20.0
    target_recharge_mm: float = 60.0
    approve_immediately: bool = True
    dispatch_ticket: bool = True


class UpdateInterventionStatusRequest(BaseModel):
    status: str
    notes: Optional[str] = None


class AcknowledgeAlertRequest(BaseModel):
    notes: Optional[str] = None


class VerifyAlertRequest(BaseModel):
    verification_outcome: str = "CONFIRMED_CRISIS"
    notes: Optional[str] = None
    dispatch_ticket: bool = True


class CreateTicketRequest(BaseModel):
    station_code: str
    officer_id: Optional[str] = None
    reason: str = "Operational inspection requested by Water Manager"
    risk_level: str = "WARNING"


class EscalateTicketRequest(BaseModel):
    reason: str = Field(..., min_length=3)
    new_risk_level: str = "EMERGENCY"


@router.get("/alerts")
def list_alerts(status: Optional[str] = None, db: Session = Depends(get_db)):
    q = select(Alert, Station.station_code, Station.name).join(Station, Alert.station_id == Station.id).order_by(Alert.triggered_at.desc())
    if status:
        q = q.where(Alert.status == status)
    rows = db.execute(q).all()
    out = []
    for al, st_code, st_name in rows:
        ev_rows = db.execute(select(AlertEvidence).where(AlertEvidence.alert_id == al.id)).scalars().all()
        out.append({
            "id": al.id,
            "station_code": st_code,
            "station_name": st_name,
            "alert_category": al.alert_category,
            "risk_level": al.risk_level,
            "status": al.status,
            "title": al.title,
            "summary_en": al.summary_en,
            "recommended_intervention": al.recommended_intervention,
            "responsible_role": al.responsible_role,
            "expected_timeline": al.expected_timeline,
            "uncertainty_note": al.uncertainty_note,
            "triggered_at": al.triggered_at.isoformat(),
            "evidence": [
                {
                    "document_title": e.document_title,
                    "issuing_authority": e.issuing_authority,
                    "document_date": e.document_date,
                    "page_number": e.page_number,
                    "section": e.section,
                    "supporting_excerpt": e.supporting_excerpt,
                    "source_url": e.source_url,
                    "relevance_score": e.relevance_score,
                    "relevance_reason": e.relevance_reason,
                }
                for e in ev_rows
            ],
        })
    return out


@router.post("/alerts/{alert_id}/approve")
def approve_alert(
    alert_id: str,
    payload: ApproveAlertRequest,
    current_user: User = Depends(require_roles(RoleName.POLICYMAKER, RoleName.WATER_MANAGER)),
    db: Session = Depends(get_db),
):
    try:
        res = approve_alert_and_intervention(db, alert_id=alert_id, user=current_user, intervention_notes=payload.intervention_notes)
        db.commit()
        event_bus.publish("alert", "approved", {"alert_id": alert_id}, actor_role=current_user.role.name if current_user.role else "policymaker")
        return res
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert_endpoint(
    alert_id: str,
    payload: AcknowledgeAlertRequest,
    current_user: User = Depends(require_roles(RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    try:
        res = acknowledge_alert(db, alert_id=alert_id, actor=current_user, notes=payload.notes)
        db.commit()
        event_bus.publish("alert", "acknowledged", {"alert_id": alert_id}, actor_role=current_user.role.name if current_user.role else "water_manager")
        return res
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/alerts/{alert_id}/verify")
def verify_alert_endpoint(
    alert_id: str,
    payload: VerifyAlertRequest,
    current_user: User = Depends(require_roles(RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    try:
        res = verify_alert(
            db,
            alert_id=alert_id,
            actor=current_user,
            verification_outcome=payload.verification_outcome,
            notes=payload.notes,
            dispatch_ticket=payload.dispatch_ticket,
        )
        db.commit()
        event_bus.publish("alert", "verified", {"alert_id": alert_id, "outcome": payload.verification_outcome}, actor_role=current_user.role.name if current_user.role else "water_manager")
        return res
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tickets")
def dispatch_station_ticket_endpoint(
    payload: CreateTicketRequest,
    current_user: User = Depends(require_roles(RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    try:
        tkt = create_ad_hoc_inspection_ticket(
            db,
            station_code=payload.station_code,
            actor=current_user,
            officer_id=payload.officer_id,
            reason=payload.reason,
            risk_level=payload.risk_level,
        )
        db.commit()
        event_bus.publish("ticket", "created", {"ticket_id": tkt.id, "station_code": payload.station_code, "risk_level": payload.risk_level}, actor_role=current_user.role.name if current_user.role else "water_manager")
        return {"ticket_id": tkt.id, "ticket_code": tkt.ticket_code, "status": tkt.status}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/tickets/{ticket_id}/escalate")
def escalate_ticket_endpoint(
    ticket_id: str,
    payload: EscalateTicketRequest,
    current_user: User = Depends(require_roles(RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    try:
        res = escalate_ticket_case(
            db,
            ticket_id=ticket_id,
            actor=current_user,
            reason=payload.reason,
            new_risk_level=payload.new_risk_level,
        )
        db.commit()
        event_bus.publish("ticket", "escalated", {"ticket_id": ticket_id, "new_risk_level": payload.new_risk_level}, actor_role=current_user.role.name if current_user.role else "water_manager")
        return res
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/alerts/{alert_id}/create-ticket")
def create_ticket_endpoint(
    alert_id: str,
    officer_id: Optional[str] = None,
    current_user: User = Depends(require_roles(RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    al = db.get(Alert, alert_id)
    if al is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    st = db.get(Station, al.station_id)
    if st is None:
        raise HTTPException(status_code=404, detail="Station not found")
    tkt = create_or_update_ticket_for_alert(db, station=st, alert=al, assigned_officer_id=officer_id, actor_user_id=current_user.id)
    db.commit()
    return {"ticket_id": tkt.id, "ticket_code": tkt.ticket_code, "status": tkt.status}


@router.get("/tickets")
def list_tickets(
    assigned_only: bool = False,
    status: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = select(OfficerTicket).order_by(OfficerTicket.created_at.desc())
    role_val = current_user.role.name if current_user.role else ""
    if assigned_only or role_val == RoleName.FIELD_OFFICER.value:
        # Field officers see tickets assigned to them (or open tickets in their district)
        q = q.where(OfficerTicket.assigned_officer_id == current_user.id)
    if status:
        q = q.where(OfficerTicket.status == status)
    tickets = db.execute(q).scalars().all()
    out = []
    for t in tickets:
        st = db.get(Station, t.station_id)
        off = db.get(User, t.assigned_officer_id) if t.assigned_officer_id else None
        al = db.get(Alert, t.alert_id) if t.alert_id else None
        lv = (
            db.execute(
                select(ValidatedReading)
                .where(ValidatedReading.station_id == t.station_id, ValidatedReading.qc_status == "VALID")
                .order_by(ValidatedReading.timestamp.desc())
                .limit(1)
            ).scalar_one_or_none()
        )
        reports = db.execute(select(FieldReport).where(FieldReport.ticket_id == t.id).order_by(FieldReport.submitted_at.desc())).scalars().all()
        outcome = db.execute(select(Outcome).where(Outcome.ticket_id == t.id)).scalar_one_or_none()
        out.append({
            "id": t.id,
            "ticket_code": t.ticket_code,
            "alert_id": t.alert_id,
            "alert_title": al.title if al else None,
            "alert_category": al.alert_category if al else None,
            "station_code": st.station_code if st else None,
            "aquifer_type": st.aquifer_type if st else None,
            "latest_valid_depth_m": round(lv.validated_value_m_bgl, 2) if (lv and lv.validated_value_m_bgl is not None) else None,
            "risk_level": t.risk_level,
            "location_label": t.location_label,
            "latitude": t.latitude,
            "longitude": t.longitude,
            "evidence_summary": t.evidence_summary,
            "recommended_intervention": t.recommended_intervention,
            "assigned_officer": {"id": off.id, "full_name": off.full_name} if off else None,
            "sla_deadline": t.sla_deadline.isoformat(),
            "status": t.status,
            "transition_history": t.transition_history,
            "field_reports": [
                {
                    "id": r.id,
                    "observed_water_depth_m": r.observed_water_depth_m,
                    "pump_status": r.pump_status,
                    "observations": r.observations,
                    "action_taken": r.action_taken,
                    "gps_latitude": r.gps_latitude,
                    "gps_longitude": r.gps_longitude,
                    "gps_accuracy_m": r.gps_accuracy_m,
                    "photo_paths": r.photo_paths,
                    "is_offline_draft": r.is_offline_draft,
                    "supervisor_status": r.supervisor_status,
                    "supervisor_feedback": r.supervisor_feedback,
                    "submitted_at": r.submitted_at.isoformat(),
                }
                for r in reports
            ],
            "outcome": {
                "outcome_status": outcome.outcome_status,
                "water_level_change_m": outcome.water_level_change_m,
                "extraction_reduction_achieved_pct": outcome.extraction_reduction_achieved_pct,
                "notes": outcome.notes,
                "closed_at": outcome.closed_at.isoformat(),
            }
            if outcome
            else None,
            "created_at": t.created_at.isoformat(),
        })
    return out


@router.post("/tickets/{ticket_id}/assign")
def assign_ticket_endpoint(
    ticket_id: str,
    payload: AssignTicketRequest,
    current_user: User = Depends(require_roles(RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    try:
        tkt = assign_ticket(db, ticket_id=ticket_id, officer_id=payload.officer_id, actor=current_user)
        db.commit()
        event_bus.publish("ticket", "assigned", {"ticket_id": tkt.id, "assigned_officer_id": tkt.assigned_officer_id}, actor_role=current_user.role.name if current_user.role else "water_manager")
        return {"ticket_id": tkt.id, "status": tkt.status, "assigned_officer_id": tkt.assigned_officer_id}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/tickets/{ticket_id}/field-report")
def submit_field_report_endpoint(
    ticket_id: str,
    payload: FieldReportRequest,
    current_user: User = Depends(require_roles(RoleName.FIELD_OFFICER, RoleName.WATER_MANAGER)),
    db: Session = Depends(get_db),
):
    try:
        rep = submit_field_report(
            db,
            ticket_id=ticket_id,
            officer=current_user,
            gps_latitude=payload.gps_latitude,
            gps_longitude=payload.gps_longitude,
            gps_accuracy_m=payload.gps_accuracy_m,
            observed_water_depth_m=payload.observed_water_depth_m,
            pump_status=payload.pump_status,
            observations=payload.observations,
            action_taken=payload.action_taken,
            photo_paths=payload.photo_paths,
            is_offline_draft=payload.is_offline_draft,
            inspection_timestamp=payload.inspection_timestamp,
        )
        db.commit()
        event_bus.publish("field_report", "created", {"report_id": rep.id, "ticket_id": ticket_id}, actor_role=current_user.role.name if current_user.role else "field_officer")
        return {"report_id": rep.id, "ticket_id": ticket_id, "supervisor_status": rep.supervisor_status}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/tickets/{ticket_id}/status")
def update_ticket_status_endpoint(
    ticket_id: str,
    payload: TicketStatusUpdateRequest,
    current_user: User = Depends(require_roles(RoleName.FIELD_OFFICER, RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    try:
        tkt = update_ticket_status(
            db,
            ticket_id=ticket_id,
            actor=current_user,
            new_status=payload.status,
            notes=payload.notes,
        )
        db.commit()
        event_bus.publish("ticket", "status_updated", {"ticket_id": tkt.id, "status": tkt.status}, actor_role=current_user.role.name if current_user.role else "field_officer")
        return {"ticket_id": tkt.id, "ticket_code": tkt.ticket_code, "status": tkt.status}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/field-reports/{report_id}/sync")
def sync_offline_report_endpoint(
    report_id: str,
    current_user: User = Depends(require_roles(RoleName.FIELD_OFFICER, RoleName.WATER_MANAGER)),
    db: Session = Depends(get_db),
):
    try:
        res = sync_offline_field_report(db, report_id=report_id, actor=current_user)
        db.commit()
        return res
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/photos/upload")
async def upload_geotagged_field_photo(
    file: UploadFile = File(...),
    gps_latitude: Optional[float] = Form(default=None),
    gps_longitude: Optional[float] = Form(default=None),
    captured_at: Optional[str] = Form(default=None),
    current_user: User = Depends(require_roles(RoleName.FIELD_OFFICER, RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
):
    upload_dir = get_settings().DATA_DIR / "uploads" / "field_photos"
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file.filename or "field_photo.jpg").name
    stored_name = f"{uuid.uuid4().hex[:10]}_{safe_name}"
    dest = upload_dir / stored_name
    content = await file.read()
    dest.write_bytes(content)
    return {
        "photo_path": f"field_photos/{stored_name}",
        "filename": safe_name,
        "size_bytes": len(content),
        "gps_latitude": gps_latitude,
        "gps_longitude": gps_longitude,
        "captured_at": captured_at or datetime.now(timezone.utc).isoformat(),
    }


@router.post("/field-reports/{report_id}/verify")
def verify_report_endpoint(
    report_id: str,
    payload: VerifyReportRequest,
    current_user: User = Depends(require_roles(RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    try:
        res = verify_report_and_close_outcome(
            db,
            report_id=report_id,
            verifier=current_user,
            approved=payload.approved,
            supervisor_feedback=payload.supervisor_feedback,
            outcome_status=payload.outcome_status,
            water_level_change_m=payload.water_level_change_m,
            extraction_reduction_achieved_pct=payload.extraction_reduction_achieved_pct,
        )
        db.commit()
        event_bus.publish("field_report", "verified", {"report_id": report_id, "approved": payload.approved}, actor_role=current_user.role.name if current_user.role else "water_manager")
        return res
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/languages")
def list_supported_languages():
    return {"count": len(SUPPORTED_LANGUAGES), "languages": SUPPORTED_LANGUAGES}


@router.get("/notifications")
def list_notifications(limit: int = Query(default=100, le=500), db: Session = Depends(get_db)):
    rows = db.execute(select(Notification).order_by(Notification.created_at.desc()).limit(limit)).scalars().all()
    return [
        {
            "id": n.id,
            "alert_id": n.alert_id,
            "ticket_id": n.ticket_id,
            "station_id": n.station_id,
            "language_code": n.language_code,
            "language_name": n.language_name,
            "channel": n.channel,
            "translation_provider": n.translation_provider,
            "message_text": n.message_text,
            "delivery_status": n.delivery_status,
            "acknowledged_at": n.acknowledged_at.isoformat() if n.acknowledged_at else None,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.post("/notifications/{notification_id}/acknowledge")
def acknowledge_notification(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from datetime import datetime, timezone
    n = db.get(Notification, notification_id)
    if n is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.delivery_status = "ACKNOWLEDGED"
    n.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": n.id, "delivery_status": n.delivery_status}


@router.post("/notifications/dispatch")
def dispatch_alert_translations(
    payload: SendMultilingualRequest,
    current_user: User = Depends(require_roles(RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    al = db.get(Alert, payload.alert_id)
    if al is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    st = db.get(Station, al.station_id)
    if st is None:
        raise HTTPException(status_code=404, detail="Station not found")
    from app.services.forecasting.forecaster import refresh_station_forecasts
    fc = refresh_station_forecasts(db, st, persist=False)
    ev = db.execute(select(AlertEvidence).where(AlertEvidence.alert_id == al.id)).scalars().all()
    cits = [
        {"document_title": e.document_title, "section": e.section, "page_number": e.page_number}
        for e in ev
    ]
    res = dispatch_multilingual_alerts(
        db,
        station=st,
        alert=al,
        ticket_id=None,
        depth_m=fc.get("horizons", {}).get("7d", {}).get("latest_valid_observation_m", 15.0),
        forecasts=fc,
        faults_filtered=0,
        citations=cits,
        languages=payload.languages,
        allow_external_bhashini=payload.use_external_bhashini,
    )
    db.commit()
    return {"dispatched": res}


@router.get("/interventions")
def list_interventions(
    district: Optional[str] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    return list_interventions_with_monitoring(db, district=district, status=status)


@router.post("/interventions")
def create_intervention_endpoint(
    payload: CreateInterventionRequest,
    current_user: User = Depends(require_roles(RoleName.POLICYMAKER, RoleName.WATER_MANAGER)),
    db: Session = Depends(get_db),
):
    try:
        res = create_or_approve_station_intervention(
            db,
            station_code=payload.station_code,
            user=current_user,
            title=payload.title,
            intervention_type=payload.intervention_type,
            description=payload.description,
            target_extraction_cut_pct=payload.target_extraction_cut_pct,
            target_recharge_mm=payload.target_recharge_mm,
            approve_immediately=payload.approve_immediately,
            dispatch_ticket=payload.dispatch_ticket,
        )
        db.commit()
        event_bus.publish("intervention", "created", {"station_code": payload.station_code}, actor_role=current_user.role.name if current_user.role else "policymaker")
        return res
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/interventions/{intervention_id}/status")
def update_intervention_status_endpoint(
    intervention_id: str,
    payload: UpdateInterventionStatusRequest,
    current_user: User = Depends(require_roles(RoleName.POLICYMAKER, RoleName.WATER_MANAGER)),
    db: Session = Depends(get_db),
):
    try:
        res = update_intervention_status(
            db,
            intervention_id=intervention_id,
            status=payload.status,
            actor=current_user,
            notes=payload.notes,
        )
        db.commit()
        event_bus.publish("intervention", "status_updated", {"intervention_id": intervention_id, "status": payload.status}, actor_role=current_user.role.name if current_user.role else "policymaker")
        return res
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class AndroidReportIngestRequest(BaseModel):
    report_id: str = Field(..., min_length=1, max_length=64)
    activityType: str = "Water Complaint"
    description: str = ""
    gpsLocation: str = ""
    latitude: float = 21.1458
    longitude: float = 79.0882
    imageUrl: str = ""
    reporter: str = "Mobile Citizen"
    status: str = "PENDING"
    severity: str = "MODERATE"
    submittedAt: Optional[str] = None


class AndroidReportStatusPatchRequest(BaseModel):
    status: str = Field(..., min_length=2, max_length=24)
    notes: Optional[str] = None


def _map_android_category(activity_type: str) -> str:
    low = (activity_type or "").lower()
    if "dry" in low and "well" in low:
        return "dry_well"
    if "borewell" in low:
        return "failed_borewell"
    if "tanker" in low:
        return "tanker_request"
    if "pipeline" in low or "leak" in low or "drain" in low:
        return "damaged_pipeline"
    if "shortage" in low or "drinking" in low:
        return "drinking_shortage"
    return "water_hazard"


def _infer_vidarbha_district(lat: float, lon: float) -> str:
    centers = {
        "Nagpur": (21.1458, 79.0882),
        "Wardha": (20.7453, 78.6022),
        "Amravati": (20.9320, 77.7523),
        "Yavatmal": (20.3899, 78.1307),
        "Akola": (20.7002, 77.0082),
        "Bhandara": (21.1667, 79.6500),
        "Chandrapur": (19.9615, 79.2961),
    }
    best_name, best_dist = "Nagpur", 999999.0
    for name, (clat, clon) in centers.items():
        d = (lat - clat) ** 2 + (lon - clon) ** 2
        if d < best_dist:
            best_dist = d
            best_name = name
    return best_name


@router.post("/android-reports")
def ingest_android_report(payload: AndroidReportIngestRequest, db: Session = Depends(get_db)):
    """Idempotently ingest a citizen report/complaint submitted from the Android APK."""
    from app.models.domain import AuditLog
    from app.models.jalsankat import CitizenReport, ReliefAlert, ReliefVillage

    clean_id = payload.report_id.strip()
    complaint_code = f"APP-{clean_id[:40]}"
    existing = db.execute(select(CitizenReport).where(CitizenReport.complaint_code == complaint_code)).scalar_one_or_none()
    if existing is not None:
        return {
            "id": existing.id,
            "report_id": clean_id,
            "complaint_code": existing.complaint_code,
            "status": existing.status,
            "district_name": existing.district_name,
            "created": False,
        }

    lat = float(payload.latitude or 21.1458)
    lon = float(payload.longitude or 79.0882)
    district = _infer_vidarbha_district(lat, lon)
    nearest_village = (
        db.execute(select(ReliefVillage).where(ReliefVillage.district_name == district).limit(1)).scalar_one_or_none()
    )
    cat = _map_android_category(payload.activityType)
    mapped_status = payload.status.upper() if payload.status else "PENDING"
    if mapped_status == "PENDING":
        mapped_status = "SUBMITTED"

    rep = CitizenReport(
        complaint_code=complaint_code,
        reporter_name_masked=payload.reporter[:100] or "Mobile Citizen",
        reporter_phone_masked="MOBILE-APP",
        village_id=nearest_village.id if nearest_village else None,
        village_name=nearest_village.name if nearest_village else (payload.gpsLocation[:80] or f"{district} Sector"),
        district_name=district,
        latitude=lat,
        longitude=lon,
        category=cat,
        affected_households=65 if payload.severity.upper() in ("HIGH", "CRITICAL") else 25,
        estimated_requirement_l=12000.0 if cat in ("drinking_shortage", "tanker_request", "dry_well") else 5000.0,
        description=f"[{payload.activityType}] {payload.description}".strip(),
        original_language="en",
        photo_url=(payload.imageUrl or "")[:300],
        status=mapped_status,
        data_provenance="ANDROID_APP",
    )
    db.add(rep)
    db.flush()

    if payload.severity.upper() in ("HIGH", "CRITICAL") or cat in ("drinking_shortage", "damaged_pipeline", "dry_well"):
        db.add(
            ReliefAlert(
                alert_code=f"APP-ALT-{uuid.uuid4().hex[:6].upper()}",
                severity="CRITICAL" if payload.severity.upper() == "CRITICAL" else "HIGH",
                trigger_rule="ANDROID_CITIZEN_REPORT",
                location_label=payload.gpsLocation or f"{rep.village_name}, {district}",
                district_name=district,
                reason_en=f"Android Report {complaint_code} ({payload.activityType}): {payload.description[:180]}",
                reason_mr=f"मोबाईल तक्रार {complaint_code} ({payload.activityType}): {payload.description[:140]}",
                reason_hi=f"मोबाइल शिकायत {complaint_code} ({payload.activityType}): {payload.description[:140]}",
                triggering_measurement=payload.activityType,
                recommended_action="Verify Android field photo/GPS on Policy Checker Desk & dispatch inspection.",
                assigned_authority="policymaker",
                status="ACTIVE",
            )
        )

    db.add(
        AuditLog(
            actor_role="android_citizen",
            action="ANDROID_REPORT_RECEIVED",
            entity_type="js_citizen_report",
            entity_id=rep.id,
            details={"complaint_code": complaint_code, "activityType": payload.activityType, "district": district},
        )
    )
    db.commit()
    return {
        "id": rep.id,
        "report_id": clean_id,
        "complaint_code": rep.complaint_code,
        "status": rep.status,
        "district_name": rep.district_name,
        "created": True,
    }


@router.get("/android-reports")
def list_android_reports(limit: int = Query(default=50, le=200), db: Session = Depends(get_db)):
    """Return mobile citizen reports synced from Android / Firebase."""
    from app.models.jalsankat import CitizenReport

    rows = (
        db.execute(
            select(CitizenReport)
            .where(CitizenReport.data_provenance == "ANDROID_APP")
            .order_by(CitizenReport.created_at.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": r.id,
            "report_id": r.complaint_code.replace("APP-", "", 1),
            "complaint_code": r.complaint_code,
            "activityType": r.category,
            "description": r.description,
            "district_name": r.district_name,
            "village_name": r.village_name,
            "latitude": r.latitude,
            "longitude": r.longitude,
            "imageUrl": r.photo_url,
            "reporter": r.reporter_name_masked,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.patch("/android-reports/{report_id}/status")
def update_android_report_status_endpoint(
    report_id: str,
    payload: AndroidReportStatusPatchRequest,
    current_user: User = Depends(require_roles(RoleName.POLICYMAKER, RoleName.WATER_MANAGER, RoleName.FIELD_OFFICER)),
    db: Session = Depends(get_db),
):
    from app.models.domain import AuditLog
    from app.models.jalsankat import CitizenReport

    clean_id = report_id.strip()
    rep = db.execute(
        select(CitizenReport).where(
            (CitizenReport.complaint_code == f"APP-{clean_id[:40]}") | (CitizenReport.id == clean_id)
        )
    ).scalar_one_or_none()
    if rep is None:
        return {"report_id": clean_id, "status": payload.status.upper(), "persisted_in_db": False}

    rep.status = payload.status.upper()
    if payload.notes and rep.status == "REJECTED":
        rep.rejection_reason = payload.notes
    rep.updated_at = datetime.now(timezone.utc)
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=current_user.role.name if current_user.role else "policymaker",
            action="ANDROID_REPORT_STATUS_UPDATED",
            entity_type="js_citizen_report",
            entity_id=rep.id,
            details={"complaint_code": rep.complaint_code, "status": rep.status, "notes": payload.notes},
        )
    )
    db.commit()
    event_bus.publish("android_report", "status_updated", {"report_id": clean_id, "status": rep.status}, actor_role=current_user.role.name if current_user.role else "policymaker")
    return {"report_id": clean_id, "complaint_code": rep.complaint_code, "status": rep.status, "persisted_in_db": True}


# ---------------------------------------------------------------------------
# Full Update & Delete CRUD across Alerts, Tickets, Field Reports, Interventions, Android Reports
# ---------------------------------------------------------------------------


class AlertPatchRequest(BaseModel):
    risk_level: Optional[str] = None
    status: Optional[str] = None
    title: Optional[str] = None
    summary_en: Optional[str] = None
    recommended_intervention: Optional[str] = None


class TicketPatchRequest(BaseModel):
    risk_level: Optional[str] = None
    status: Optional[str] = None
    location_label: Optional[str] = None
    recommended_intervention: Optional[str] = None


class FieldReportPatchRequest(BaseModel):
    observed_water_depth_m: Optional[float] = None
    pump_status: Optional[str] = None
    observations: Optional[str] = None
    action_taken: Optional[str] = None


class InterventionPatchRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    intervention_type: Optional[str] = None
    target_extraction_cut_pct: Optional[float] = None
    target_recharge_mm: Optional[float] = None
    status: Optional[str] = None


@router.patch("/alerts/{alert_id}")
def update_alert_crud(
    alert_id: str,
    payload: AlertPatchRequest,
    current_user: User = Depends(require_roles(RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    al = db.get(Alert, alert_id)
    if al is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(al, k, v.strip() if isinstance(v, str) else v)
    al.updated_at = datetime.now(timezone.utc)
    db.commit()
    event_bus.publish("alert", "updated", {"alert_id": al.id, "status": al.status, "risk_level": al.risk_level}, actor_role=current_user.role.name if current_user.role else "water_manager")
    return {"id": al.id, "risk_level": al.risk_level, "status": al.status, "title": al.title, "summary_en": al.summary_en}


@router.delete("/alerts/{alert_id}")
def delete_alert_crud(
    alert_id: str,
    current_user: User = Depends(require_roles(RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    al = db.get(Alert, alert_id)
    if al is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    db.execute(delete(Notification).where(Notification.alert_id == alert_id))
    db.execute(delete(AlertEvidence).where(AlertEvidence.alert_id == alert_id))
    for iv in db.execute(select(Intervention).where(Intervention.alert_id == alert_id)).scalars().all():
        iv.alert_id = None
    for tkt in db.execute(select(OfficerTicket).where(OfficerTicket.alert_id == alert_id)).scalars().all():
        tkt.alert_id = None
    for oc in db.execute(select(Outcome).where(Outcome.alert_id == alert_id)).scalars().all():
        oc.alert_id = None
    db.delete(al)
    db.add(AuditLog(actor_user_id=current_user.id, actor_role=current_user.role.name if current_user.role else "water_manager", action="ALERT_DELETED", entity_type="alert", entity_id=alert_id, details={}))
    db.commit()
    event_bus.publish("alert", "deleted", {"alert_id": alert_id}, actor_role=current_user.role.name if current_user.role else "water_manager")
    return {"deleted": True, "alert_id": alert_id}


@router.patch("/tickets/{ticket_id}")
def update_ticket_crud(
    ticket_id: str,
    payload: TicketPatchRequest,
    current_user: User = Depends(require_roles(RoleName.WATER_MANAGER, RoleName.POLICYMAKER, RoleName.FIELD_OFFICER)),
    db: Session = Depends(get_db),
):
    tkt = db.get(OfficerTicket, ticket_id)
    if tkt is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(tkt, k, v.strip() if isinstance(v, str) else v)
    tkt.updated_at = datetime.now(timezone.utc)
    db.commit()
    event_bus.publish("ticket", "updated", {"ticket_id": tkt.id, "ticket_code": tkt.ticket_code, "status": tkt.status}, actor_role=current_user.role.name if current_user.role else "water_manager")
    return {"id": tkt.id, "ticket_code": tkt.ticket_code, "status": tkt.status, "risk_level": tkt.risk_level, "location_label": tkt.location_label}


@router.delete("/tickets/{ticket_id}")
def delete_ticket_crud(
    ticket_id: str,
    current_user: User = Depends(require_roles(RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    tkt = db.get(OfficerTicket, ticket_id)
    if tkt is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    db.execute(delete(Notification).where(Notification.ticket_id == ticket_id))
    db.execute(delete(Outcome).where(Outcome.ticket_id == ticket_id))
    db.execute(delete(FieldReport).where(FieldReport.ticket_id == ticket_id))
    db.delete(tkt)
    db.add(AuditLog(actor_user_id=current_user.id, actor_role=current_user.role.name if current_user.role else "water_manager", action="TICKET_DELETED", entity_type="officer_ticket", entity_id=ticket_id, details={}))
    db.commit()
    event_bus.publish("ticket", "deleted", {"ticket_id": ticket_id}, actor_role=current_user.role.name if current_user.role else "water_manager")
    return {"deleted": True, "ticket_id": ticket_id}


@router.patch("/field-reports/{report_id}")
def update_field_report_crud(
    report_id: str,
    payload: FieldReportPatchRequest,
    current_user: User = Depends(require_roles(RoleName.FIELD_OFFICER, RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    rep = db.get(FieldReport, report_id)
    if rep is None:
        raise HTTPException(status_code=404, detail="Field report not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(rep, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    event_bus.publish("field_report", "updated", {"report_id": rep.id, "ticket_id": rep.ticket_id}, actor_role=current_user.role.name if current_user.role else "field_officer")
    return {"id": rep.id, "observations": rep.observations, "pump_status": rep.pump_status, "observed_water_depth_m": rep.observed_water_depth_m}


@router.delete("/field-reports/{report_id}")
def delete_field_report_crud(
    report_id: str,
    current_user: User = Depends(require_roles(RoleName.FIELD_OFFICER, RoleName.WATER_MANAGER, RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    rep = db.get(FieldReport, report_id)
    if rep is None:
        raise HTTPException(status_code=404, detail="Field report not found")
    db.delete(rep)
    db.add(AuditLog(actor_user_id=current_user.id, actor_role=current_user.role.name if current_user.role else "field_officer", action="FIELD_REPORT_DELETED", entity_type="field_report", entity_id=report_id, details={}))
    db.commit()
    event_bus.publish("field_report", "deleted", {"report_id": report_id}, actor_role=current_user.role.name if current_user.role else "field_officer")
    return {"deleted": True, "report_id": report_id}


@router.patch("/interventions/{intervention_id}")
def update_intervention_crud(
    intervention_id: str,
    payload: InterventionPatchRequest,
    current_user: User = Depends(require_roles(RoleName.POLICYMAKER, RoleName.WATER_MANAGER)),
    db: Session = Depends(get_db),
):
    iv = db.get(Intervention, intervention_id)
    if iv is None:
        raise HTTPException(status_code=404, detail="Intervention not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(iv, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    event_bus.publish("intervention", "updated", {"intervention_id": iv.id, "status": iv.status, "title": iv.title}, actor_role=current_user.role.name if current_user.role else "policymaker")
    return {"id": iv.id, "title": iv.title, "status": iv.status, "target_extraction_cut_pct": iv.target_extraction_cut_pct, "target_recharge_mm": iv.target_recharge_mm}


@router.delete("/interventions/{intervention_id}")
def delete_intervention_crud(
    intervention_id: str,
    current_user: User = Depends(require_roles(RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    iv = db.get(Intervention, intervention_id)
    if iv is None:
        raise HTTPException(status_code=404, detail="Intervention not found")
    db.delete(iv)
    db.add(AuditLog(actor_user_id=current_user.id, actor_role=current_user.role.name if current_user.role else "policymaker", action="INTERVENTION_DELETED", entity_type="intervention", entity_id=intervention_id, details={}))
    db.commit()
    event_bus.publish("intervention", "deleted", {"intervention_id": intervention_id}, actor_role=current_user.role.name if current_user.role else "policymaker")
    return {"deleted": True, "intervention_id": intervention_id}


@router.delete("/android-reports/{report_id}")
def delete_android_report_crud(
    report_id: str,
    current_user: User = Depends(require_roles(RoleName.POLICYMAKER, RoleName.WATER_MANAGER)),
    db: Session = Depends(get_db),
):
    from app.models.jalsankat import CitizenReport

    clean_id = report_id.strip()
    rep = db.execute(
        select(CitizenReport).where(
            (CitizenReport.complaint_code == f"APP-{clean_id[:40]}") | (CitizenReport.id == clean_id)
        )
    ).scalar_one_or_none()
    if rep is None:
        raise HTTPException(status_code=404, detail="Citizen report not found")
    db.delete(rep)
    db.add(AuditLog(actor_user_id=current_user.id, actor_role=current_user.role.name if current_user.role else "policymaker", action="ANDROID_REPORT_DELETED", entity_type="js_citizen_report", entity_id=clean_id, details={}))
    db.commit()
    event_bus.publish("android_report", "deleted", {"report_id": clean_id}, actor_role=current_user.role.name if current_user.role else "policymaker")
    return {"deleted": True, "report_id": clean_id}
