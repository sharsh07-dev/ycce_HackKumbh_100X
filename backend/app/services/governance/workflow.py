"""End-to-end Alert -> Approval -> Officer Assignment -> Field Report -> Verification -> Outcome closure workflow."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import RoleName, record_audit_log
from app.models.domain import (
    Alert,
    FieldReport,
    Intervention,
    OfficerTicket,
    Outcome,
    Role,
    Station,
    User,
)


SLA_HOURS_BY_RISK = {
    "EMERGENCY": 6,
    "CRITICAL": 24,
    "WARNING": 48,
    "WATCH": 72,
    "NORMAL": 96,
}


def _select_default_officer(db: Session, district: str) -> Optional[User]:
    officers = (
        db.execute(
            select(User)
            .join(Role, User.role_id == Role.id)
            .where(Role.name == RoleName.FIELD_OFFICER.value, User.is_active.is_(True))
        )
        .scalars()
        .all()
    )
    if not officers:
        return None
    for off in officers:
        if off.district and off.district.lower() == district.lower():
            return off
    return officers[0]


def create_or_update_ticket_for_alert(
    db: Session,
    *,
    station: Station,
    alert: Alert,
    assigned_officer_id: Optional[str] = None,
    actor_user_id: Optional[str] = None,
) -> OfficerTicket:
    """Create a geo-tagged field-officer ticket from an active crisis alert (idempotent per active alert)."""
    existing = db.execute(
        select(OfficerTicket).where(
            OfficerTicket.alert_id == alert.id,
            OfficerTicket.status.notin_(["CLOSED"]),
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    officer = db.get(User, assigned_officer_id) if assigned_officer_id else _select_default_officer(db, station.district)
    now_utc = datetime.now(timezone.utc)
    sla_h = SLA_HOURS_BY_RISK.get(alert.risk_level, 48)
    ticket_code = f"TKT-{station.station_code}-{uuid.uuid4().hex[:6].upper()}"

    ticket = OfficerTicket(
        ticket_code=ticket_code,
        alert_id=alert.id,
        station_id=station.id,
        risk_level=alert.risk_level,
        location_label=f"{station.name} ({station.taluka}, {station.district})",
        latitude=station.latitude,
        longitude=station.longitude,
        evidence_summary=alert.summary_en,
        recommended_intervention=alert.recommended_intervention,
        assigned_officer_id=officer.id if officer else None,
        assigned_by_user_id=actor_user_id,
        sla_deadline=now_utc + timedelta(hours=sla_h),
        status="ASSIGNED" if officer else "OPEN",
        transition_history=[
            {
                "status": "ASSIGNED" if officer else "OPEN",
                "timestamp": now_utc.isoformat(),
                "actor": officer.full_name if officer else "Automated Crisis Engine",
                "notes": f"Ticket created from {alert.risk_level} alert {alert.id}. SLA={sla_h}h.",
            }
        ],
    )
    db.add(ticket)
    db.flush()
    record_audit_log(
        db,
        actor_user_id=actor_user_id,
        actor_role="system",
        action="TICKET_CREATED",
        entity_type="officer_ticket",
        entity_id=ticket.id,
        details={"ticket_code": ticket_code, "station_code": station.station_code, "risk_level": alert.risk_level},
    )
    return ticket


def approve_alert_and_intervention(
    db: Session,
    *,
    alert_id: str,
    user: User,
    intervention_notes: Optional[str] = None,
) -> Dict[str, Any]:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise ValueError(f"Alert {alert_id} not found")
    now_utc = datetime.now(timezone.utc)
    alert.status = "APPROVED"
    alert.approved_by_user_id = user.id
    alert.updated_at = now_utc

    station = db.get(Station, alert.station_id)
    intervention = Intervention(
        alert_id=alert.id,
        station_id=alert.station_id,
        intervention_type="CRISIS_MITIGATION",
        title=f"Approved Mitigation for {station.station_code if station else alert.station_id}",
        description=intervention_notes or alert.recommended_intervention,
        target_extraction_cut_pct=25.0 if alert.risk_level in {"CRITICAL", "EMERGENCY"} else 15.0,
        target_recharge_mm=50.0,
        status="APPROVED",
        approved_by_user_id=user.id,
        approved_at=now_utc,
    )
    db.add(intervention)
    ticket = create_or_update_ticket_for_alert(db, station=station, alert=alert, actor_user_id=user.id) if station else None
    record_audit_log(
        db,
        actor_user_id=user.id,
        actor_role=user.role.name,
        action="ALERT_AND_INTERVENTION_APPROVED",
        entity_type="alert",
        entity_id=alert.id,
        details={"intervention_id": intervention.id, "ticket_id": ticket.id if ticket else None},
    )
    db.flush()
    return {"alert_id": alert.id, "status": alert.status, "intervention_id": intervention.id, "ticket_id": ticket.id if ticket else None}


def assign_ticket(
    db: Session,
    *,
    ticket_id: str,
    officer_id: str,
    actor: User,
) -> OfficerTicket:
    ticket = db.get(OfficerTicket, ticket_id)
    if ticket is None:
        raise ValueError(f"Ticket {ticket_id} not found")
    officer = db.get(User, officer_id)
    if officer is None:
        raise ValueError(f"Officer {officer_id} not found")
    now_utc = datetime.now(timezone.utc)
    ticket.assigned_officer_id = officer.id
    ticket.assigned_by_user_id = actor.id
    ticket.status = "ASSIGNED"
    ticket.updated_at = now_utc
    hist = list(ticket.transition_history or [])
    hist.append({
        "status": "ASSIGNED",
        "timestamp": now_utc.isoformat(),
        "actor": actor.full_name,
        "notes": f"Assigned to field officer {officer.full_name}",
    })
    ticket.transition_history = hist
    record_audit_log(
        db,
        actor_user_id=actor.id,
        actor_role=actor.role.name,
        action="TICKET_ASSIGNED",
        entity_type="officer_ticket",
        entity_id=ticket.id,
        details={"officer_id": officer.id, "officer_name": officer.full_name},
    )
    db.flush()
    return ticket


def submit_field_report(
    db: Session,
    *,
    ticket_id: str,
    officer: User,
    gps_latitude: float,
    gps_longitude: float,
    gps_accuracy_m: Optional[float],
    observed_water_depth_m: Optional[float],
    pump_status: str,
    observations: str,
    action_taken: str,
    photo_paths: Optional[list[str]] = None,
    is_offline_draft: bool = False,
    inspection_timestamp: Optional[datetime] = None,
) -> FieldReport:
    ticket = db.get(OfficerTicket, ticket_id)
    if ticket is None:
        raise ValueError(f"Ticket {ticket_id} not found")
    now_utc = datetime.now(timezone.utc)
    obs_time = inspection_timestamp or now_utc
    if obs_time.tzinfo is None:
        obs_time = obs_time.replace(tzinfo=timezone.utc)
    report = FieldReport(
        ticket_id=ticket.id,
        officer_id=officer.id,
        observed_water_depth_m=observed_water_depth_m,
        pump_status=pump_status,
        observations=observations,
        action_taken=action_taken,
        gps_latitude=gps_latitude,
        gps_longitude=gps_longitude,
        gps_accuracy_m=gps_accuracy_m,
        photo_paths=photo_paths or [],
        is_offline_draft=is_offline_draft,
        supervisor_status="PENDING_VERIFICATION",
        submitted_at=obs_time,
    )
    db.add(report)
    if not is_offline_draft:
        ticket.status = "REPORT_SUBMITTED"
        ticket.updated_at = now_utc
        hist = list(ticket.transition_history or [])
        hist.append({
            "status": "REPORT_SUBMITTED",
            "timestamp": now_utc.isoformat(),
            "actor": officer.full_name,
            "notes": f"Geo-tagged field report submitted at ({gps_latitude:.5f}, {gps_longitude:.5f}). {observations[:120]}",
        })
        ticket.transition_history = hist

    record_audit_log(
        db,
        actor_user_id=officer.id,
        actor_role=officer.role.name,
        action="FIELD_REPORT_SUBMITTED",
        entity_type="field_report",
        entity_id=report.id,
        details={"ticket_id": ticket.id, "gps": [gps_latitude, gps_longitude], "offline_draft": is_offline_draft},
    )
    db.flush()
    return report


def verify_report_and_close_outcome(
    db: Session,
    *,
    report_id: str,
    verifier: User,
    approved: bool,
    supervisor_feedback: str,
    outcome_status: str = "MITIGATED",
    water_level_change_m: Optional[float] = None,
    extraction_reduction_achieved_pct: Optional[float] = None,
) -> Dict[str, Any]:
    report = db.get(FieldReport, report_id)
    if report is None:
        raise ValueError(f"Field report {report_id} not found")
    ticket = db.get(OfficerTicket, report.ticket_id)
    if ticket is None:
        raise ValueError("Associated ticket not found")

    now_utc = datetime.now(timezone.utc)
    report.supervisor_status = "VERIFIED" if approved else "REJECTED"
    report.supervisor_feedback = supervisor_feedback
    report.verified_by_user_id = verifier.id
    report.verified_at = now_utc

    outcome_obj: Optional[Outcome] = None
    hist = list(ticket.transition_history or [])
    if approved:
        ticket.status = "CLOSED"
        hist.append({
            "status": "VERIFIED",
            "timestamp": now_utc.isoformat(),
            "actor": verifier.full_name,
            "notes": f"Supervisor verified field report: {supervisor_feedback}",
        })
        hist.append({
            "status": "CLOSED",
            "timestamp": now_utc.isoformat(),
            "actor": verifier.full_name,
            "notes": f"Outcome logged: {outcome_status}",
        })
        outcome_obj = Outcome(
            ticket_id=ticket.id,
            station_id=ticket.station_id,
            alert_id=ticket.alert_id,
            outcome_status=outcome_status,
            water_level_change_m=water_level_change_m,
            extraction_reduction_achieved_pct=extraction_reduction_achieved_pct,
            notes=supervisor_feedback,
            closed_by_user_id=verifier.id,
            closed_at=now_utc,
        )
        db.add(outcome_obj)
        if ticket.alert_id:
            alert = db.get(Alert, ticket.alert_id)
            if alert:
                alert.status = "RESOLVED"
                alert.updated_at = now_utc
    else:
        ticket.status = "IN_PROGRESS"
        hist.append({
            "status": "IN_PROGRESS",
            "timestamp": now_utc.isoformat(),
            "actor": verifier.full_name,
            "notes": f"Report returned for follow-up: {supervisor_feedback}",
        })

    ticket.transition_history = hist
    ticket.updated_at = now_utc
    record_audit_log(
        db,
        actor_user_id=verifier.id,
        actor_role=verifier.role.name,
        action="FIELD_REPORT_VERIFIED" if approved else "FIELD_REPORT_REJECTED",
        entity_type="officer_ticket",
        entity_id=ticket.id,
        details={"report_id": report.id, "outcome_status": outcome_status if approved else None},
    )
    db.flush()
    return {
        "ticket_id": ticket.id,
        "ticket_status": ticket.status,
        "report_status": report.supervisor_status,
        "outcome_id": outcome_obj.id if outcome_obj else None,
    }


def create_or_approve_station_intervention(
    db: Session,
    *,
    station_code: str,
    user: User,
    title: Optional[str] = None,
    intervention_type: str = "WATER_CONSERVATION",
    description: Optional[str] = None,
    target_extraction_cut_pct: float = 20.0,
    target_recharge_mm: float = 60.0,
    approve_immediately: bool = True,
    dispatch_ticket: bool = True,
) -> Dict[str, Any]:
    """Policymaker action: propose or directly approve & dispatch a groundwater conservation intervention for a village/station."""
    station = db.execute(select(Station).where(Station.station_code == station_code)).scalar_one_or_none()
    if station is None:
        raise ValueError(f"Station {station_code} not found")

    open_alert = db.execute(
        select(Alert)
        .where(
            Alert.station_id == station.id,
            Alert.alert_category != "SENSOR_FAULT",
            Alert.status.in_(["OPEN", "ACKNOWLEDGED", "ESCALATED"]),
        )
        .order_by(Alert.triggered_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    now_utc = datetime.now(timezone.utc)
    if open_alert and approve_immediately:
        open_alert.status = "APPROVED"
        open_alert.approved_by_user_id = user.id
        open_alert.updated_at = now_utc

    status_val = "APPROVED" if approve_immediately else "PROPOSED"
    intervention = Intervention(
        alert_id=open_alert.id if open_alert else None,
        station_id=station.id,
        intervention_type=intervention_type,
        title=title or f"Conservation Intervention — {station.name} ({station.taluka})",
        description=description
        or (open_alert.recommended_intervention if open_alert else "Artificial recharge + extraction regulation under CGWB & Atal Jal guidelines."),
        target_extraction_cut_pct=target_extraction_cut_pct,
        target_recharge_mm=target_recharge_mm,
        status=status_val,
        approved_by_user_id=user.id if approve_immediately else None,
        approved_at=now_utc if approve_immediately else None,
    )
    db.add(intervention)
    db.flush()

    ticket = None
    if dispatch_ticket and approve_immediately:
        if open_alert:
            ticket = create_or_update_ticket_for_alert(db, station=station, alert=open_alert, actor_user_id=user.id)
        else:
            officer = _select_default_officer(db, station.district)
            t_code = f"TKT-{station.station_code}-{uuid.uuid4().hex[:6].upper()}"
            ticket = OfficerTicket(
                ticket_code=t_code,
                alert_id=None,
                station_id=station.id,
                risk_level="WARNING",
                location_label=f"{station.name} ({station.taluka}, {station.district})",
                latitude=station.latitude,
                longitude=station.longitude,
                evidence_summary=f"Policymaker approved preventive conservation work: {intervention.title}",
                recommended_intervention=intervention.description,
                assigned_officer_id=officer.id if officer else None,
                assigned_by_user_id=user.id,
                sla_deadline=now_utc + timedelta(hours=72),
                status="ASSIGNED" if officer else "OPEN",
                transition_history=[
                    {
                        "status": "ASSIGNED" if officer else "OPEN",
                        "timestamp": now_utc.isoformat(),
                        "actor": user.full_name,
                        "notes": f"Policymaker authorized intervention {intervention.id}.",
                    }
                ],
            )
            db.add(ticket)
            db.flush()

    record_audit_log(
        db,
        actor_user_id=user.id,
        actor_role=user.role.name if user.role else "policymaker",
        action="INTERVENTION_APPROVED" if approve_immediately else "INTERVENTION_PROPOSED",
        entity_type="intervention",
        entity_id=intervention.id,
        details={
            "station_code": station.station_code,
            "status": status_val,
            "target_extraction_cut_pct": target_extraction_cut_pct,
            "target_recharge_mm": target_recharge_mm,
            "ticket_id": ticket.id if ticket else None,
        },
    )
    return {
        "intervention_id": intervention.id,
        "station_code": station.station_code,
        "status": intervention.status,
        "alert_id": open_alert.id if open_alert else None,
        "ticket_id": ticket.id if ticket else None,
        "ticket_code": ticket.ticket_code if ticket else None,
    }


VALID_INTERVENTION_STATUSES = {"PROPOSED", "APPROVED", "IN_PROGRESS", "COMPLETED"}


def update_intervention_status(
    db: Session,
    *,
    intervention_id: str,
    status: str,
    actor: User,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    iv = db.get(Intervention, intervention_id)
    if iv is None:
        raise ValueError(f"Intervention {intervention_id} not found")
    norm_status = status.strip().upper()
    if norm_status not in VALID_INTERVENTION_STATUSES:
        raise ValueError(f"Unsupported status '{status}'. Allowed: {sorted(VALID_INTERVENTION_STATUSES)}")
    now_utc = datetime.now(timezone.utc)
    prev = iv.status
    iv.status = norm_status
    if norm_status == "APPROVED" and iv.approved_by_user_id is None:
        iv.approved_by_user_id = actor.id
        iv.approved_at = now_utc
    if notes:
        iv.description = f"{iv.description}\n[{norm_status} update by {actor.full_name}]: {notes}"

    record_audit_log(
        db,
        actor_user_id=actor.id,
        actor_role=actor.role.name if actor.role else "policymaker",
        action="INTERVENTION_STATUS_UPDATED",
        entity_type="intervention",
        entity_id=iv.id,
        details={"previous_status": prev, "new_status": norm_status, "notes": notes},
    )
    db.flush()
    return {"id": iv.id, "previous_status": prev, "status": iv.status}


def acknowledge_alert(
    db: Session,
    *,
    alert_id: str,
    actor: User,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise ValueError(f"Alert {alert_id} not found")
    now_utc = datetime.now(timezone.utc)
    prev = alert.status
    if alert.status == "OPEN":
        alert.status = "ACKNOWLEDGED"
    alert.updated_at = now_utc
    record_audit_log(
        db,
        actor_user_id=actor.id,
        actor_role=actor.role.name if actor.role else "water_manager",
        action="ALERT_ACKNOWLEDGED",
        entity_type="alert",
        entity_id=alert.id,
        details={"previous_status": prev, "new_status": alert.status, "notes": notes},
    )
    db.flush()
    return {"alert_id": alert.id, "previous_status": prev, "status": alert.status}


VALID_ALERT_VERIFICATIONS = {"CONFIRMED_CRISIS", "CONFIRMED_SENSOR_FAULT", "FALSE_ALARM", "ESCALATED"}


def _tighten_sla_deadline(current_sla: datetime, now_utc: datetime, hours: int = 6) -> datetime:
    sla_utc = current_sla if current_sla.tzinfo else current_sla.replace(tzinfo=timezone.utc)
    return min(sla_utc, now_utc + timedelta(hours=hours))


def verify_alert(
    db: Session,
    *,
    alert_id: str,
    actor: User,
    verification_outcome: str = "CONFIRMED_CRISIS",
    notes: Optional[str] = None,
    dispatch_ticket: bool = True,
) -> Dict[str, Any]:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise ValueError(f"Alert {alert_id} not found")
    norm_outcome = verification_outcome.strip().upper()
    if norm_outcome not in VALID_ALERT_VERIFICATIONS:
        raise ValueError(f"Unsupported verification outcome '{verification_outcome}'")

    now_utc = datetime.now(timezone.utc)
    prev = alert.status
    if norm_outcome == "CONFIRMED_CRISIS":
        alert.status = "VERIFIED"
    elif norm_outcome == "CONFIRMED_SENSOR_FAULT":
        alert.status = "VERIFIED"
    elif norm_outcome == "FALSE_ALARM":
        alert.status = "FALSE_ALARM"
    else:
        alert.status = "ESCALATED"
        alert.risk_level = "EMERGENCY"

    if notes:
        alert.uncertainty_note = f"{alert.uncertainty_note} | Verification ({actor.full_name}): {notes}".strip(" |")
    alert.updated_at = now_utc

    station = db.get(Station, alert.station_id)
    ticket = None
    if dispatch_ticket and station is not None and norm_outcome in {"CONFIRMED_CRISIS", "ESCALATED"}:
        ticket = create_or_update_ticket_for_alert(db, station=station, alert=alert, actor_user_id=actor.id)
        if norm_outcome == "ESCALATED":
            ticket.status = "ESCALATED"
            ticket.risk_level = "EMERGENCY"
            ticket.sla_deadline = _tighten_sla_deadline(ticket.sla_deadline, now_utc, hours=6)
            hist = list(ticket.transition_history or [])
            hist.append({
                "status": "ESCALATED",
                "timestamp": now_utc.isoformat(),
                "actor": actor.full_name,
                "notes": notes or "Escalated during Water Manager alert verification.",
            })
            ticket.transition_history = hist

    record_audit_log(
        db,
        actor_user_id=actor.id,
        actor_role=actor.role.name if actor.role else "water_manager",
        action="ALERT_VERIFIED",
        entity_type="alert",
        entity_id=alert.id,
        details={"previous_status": prev, "verification_outcome": norm_outcome, "status": alert.status, "notes": notes},
    )
    db.flush()
    return {
        "alert_id": alert.id,
        "status": alert.status,
        "risk_level": alert.risk_level,
        "verification_outcome": norm_outcome,
        "ticket_id": ticket.id if ticket else None,
        "ticket_code": ticket.ticket_code if ticket else None,
    }


def escalate_ticket_case(
    db: Session,
    *,
    ticket_id: str,
    actor: User,
    reason: str,
    new_risk_level: str = "EMERGENCY",
) -> Dict[str, Any]:
    ticket = db.get(OfficerTicket, ticket_id)
    if ticket is None:
        raise ValueError(f"Ticket {ticket_id} not found")
    now_utc = datetime.now(timezone.utc)
    prev_status = ticket.status
    ticket.status = "ESCALATED"
    ticket.risk_level = new_risk_level.upper()
    ticket.sla_deadline = _tighten_sla_deadline(ticket.sla_deadline, now_utc, hours=6)
    ticket.updated_at = now_utc

    hist = list(ticket.transition_history or [])
    hist.append({
        "status": "ESCALATED",
        "timestamp": now_utc.isoformat(),
        "actor": actor.full_name,
        "notes": f"Case escalated ({new_risk_level.upper()}): {reason}",
    })
    ticket.transition_history = hist

    if ticket.alert_id:
        al = db.get(Alert, ticket.alert_id)
        if al:
            al.status = "ESCALATED"
            al.risk_level = new_risk_level.upper()
            al.updated_at = now_utc

    record_audit_log(
        db,
        actor_user_id=actor.id,
        actor_role=actor.role.name if actor.role else "water_manager",
        action="TICKET_ESCALATED",
        entity_type="officer_ticket",
        entity_id=ticket.id,
        details={"previous_status": prev_status, "new_risk_level": ticket.risk_level, "reason": reason},
    )
    db.flush()
    return {"ticket_id": ticket.id, "ticket_code": ticket.ticket_code, "status": ticket.status, "risk_level": ticket.risk_level}


def create_ad_hoc_inspection_ticket(
    db: Session,
    *,
    station_code: str,
    actor: User,
    officer_id: Optional[str] = None,
    reason: str = "Operational inspection & piezometer verification requested by Water Manager",
    risk_level: str = "WARNING",
) -> OfficerTicket:
    station = db.execute(select(Station).where(Station.station_code == station_code)).scalar_one_or_none()
    if station is None:
        raise ValueError(f"Station {station_code} not found")
    officer = db.get(User, officer_id) if officer_id else _select_default_officer(db, station.district)
    now_utc = datetime.now(timezone.utc)
    sla_h = SLA_HOURS_BY_RISK.get(risk_level.upper(), 48)
    t_code = f"TKT-{station.station_code}-{uuid.uuid4().hex[:6].upper()}"

    open_alert = db.execute(
        select(Alert).where(Alert.station_id == station.id, Alert.status.in_(["OPEN", "ACKNOWLEDGED", "VERIFIED", "ESCALATED"])).order_by(Alert.triggered_at.desc()).limit(1)
    ).scalar_one_or_none()

    ticket = OfficerTicket(
        ticket_code=t_code,
        alert_id=open_alert.id if open_alert else None,
        station_id=station.id,
        risk_level=risk_level.upper(),
        location_label=f"{station.name} ({station.taluka}, {station.district})",
        latitude=station.latitude,
        longitude=station.longitude,
        evidence_summary=reason,
        recommended_intervention=open_alert.recommended_intervention if open_alert else "Verify DWLR transducer calibration, measure tape depth, and log GPS well inspection.",
        assigned_officer_id=officer.id if officer else None,
        assigned_by_user_id=actor.id,
        sla_deadline=now_utc + timedelta(hours=sla_h),
        status="ASSIGNED" if officer else "OPEN",
        transition_history=[
            {
                "status": "ASSIGNED" if officer else "OPEN",
                "timestamp": now_utc.isoformat(),
                "actor": actor.full_name,
                "notes": f"Inspection dispatched by {actor.full_name} to {officer.full_name if officer else 'unassigned queue'}: {reason}",
            }
        ],
    )
    db.add(ticket)
    db.flush()
    record_audit_log(
        db,
        actor_user_id=actor.id,
        actor_role=actor.role.name if actor.role else "water_manager",
        action="INSPECTION_TASK_DISPATCHED",
        entity_type="officer_ticket",
        entity_id=ticket.id,
        details={"ticket_code": t_code, "station_code": station_code, "officer_id": officer.id if officer else None},
    )
    return ticket


ALLOWED_TICKET_STATUS_UPDATES = {"PENDING", "ASSIGNED", "IN_PROGRESS", "COMPLETED", "REPORT_SUBMITTED"}


def update_ticket_status(
    db: Session,
    *,
    ticket_id: str,
    actor: User,
    new_status: str,
    notes: Optional[str] = None,
) -> OfficerTicket:
    ticket = db.get(OfficerTicket, ticket_id)
    if ticket is None:
        raise ValueError(f"Ticket {ticket_id} not found")
    role_name = actor.role.name if actor.role else ""
    if role_name == RoleName.FIELD_OFFICER.value and ticket.assigned_officer_id not in (None, actor.id):
        raise PermissionError("Field Officer can only update status on assigned inspection tasks.")

    norm_st = new_status.strip().upper()
    if norm_st not in ALLOWED_TICKET_STATUS_UPDATES:
        raise ValueError(f"Invalid ticket status '{new_status}'. Allowed: {sorted(ALLOWED_TICKET_STATUS_UPDATES)}")

    now_utc = datetime.now(timezone.utc)
    prev = ticket.status
    ticket.status = norm_st
    ticket.updated_at = now_utc
    hist = list(ticket.transition_history or [])
    hist.append({
        "status": norm_st,
        "timestamp": now_utc.isoformat(),
        "actor": actor.full_name,
        "notes": notes or f"Ticket status updated from {prev} to {norm_st} by {actor.full_name}.",
    })
    ticket.transition_history = hist
    record_audit_log(
        db,
        actor_user_id=actor.id,
        actor_role=role_name or "field_officer",
        action="TICKET_STATUS_UPDATED",
        entity_type="officer_ticket",
        entity_id=ticket.id,
        details={"previous_status": prev, "new_status": norm_st, "notes": notes},
    )
    db.flush()
    return ticket


def sync_offline_field_report(db: Session, *, report_id: str, actor: User) -> Dict[str, Any]:
    report = db.get(FieldReport, report_id)
    if report is None:
        raise ValueError(f"Field report {report_id} not found")
    ticket = db.get(OfficerTicket, report.ticket_id)
    now_utc = datetime.now(timezone.utc)
    report.is_offline_draft = False
    if ticket is not None:
        ticket.status = "REPORT_SUBMITTED"
        ticket.updated_at = now_utc
        hist = list(ticket.transition_history or [])
        hist.append({
            "status": "REPORT_SUBMITTED",
            "timestamp": now_utc.isoformat(),
            "actor": actor.full_name,
            "notes": f"Offline draft report {report.id} synchronized upon connectivity recovery.",
        })
        ticket.transition_history = hist
    record_audit_log(
        db,
        actor_user_id=actor.id,
        actor_role=actor.role.name if actor.role else "field_officer",
        action="OFFLINE_REPORT_SYNCED",
        entity_type="field_report",
        entity_id=report.id,
        details={"ticket_id": report.ticket_id},
    )
    db.flush()
    return {"report_id": report.id, "is_offline_draft": False, "ticket_status": ticket.status if ticket else None}
