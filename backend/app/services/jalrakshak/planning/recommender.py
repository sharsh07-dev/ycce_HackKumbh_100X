"""Hydrogeology-aware preventive recommendation engine and evidence-triggered alert workflow."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import smtplib
from email.message import EmailMessage
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.domain import AuditLog, Role, User
from app.models.jalrakshak import (
    District,
    DroughtAlert,
    DroughtForecast,
    JalrakshakIntervention,
)

logger = logging.getLogger("vidarbha_jalrakshak.planning")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def recommend_preventive_actions(
    *,
    district: District,
    horizon_days: int,
    risk_category: str,
    probability: float,
    met_prob: Optional[float],
    agri_prob: Optional[float],
    gwl_prob: Optional[float],
    season: str,
    feature_snapshot: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Generate rule-based, hydrogeology- & season-checked preventive interventions."""
    actions: List[Dict[str, Any]] = []
    aquifer = district.major_aquifer or "Deccan Trap Basalt"
    soil = district.dominant_soil or "Black Cotton / Vertisol"
    rain_dep = feature_snapshot.get("rainfall_departure_pct")
    sm_rank = feature_snapshot.get("soil_moisture_pct_rank")
    gwl_depth = feature_snapshot.get("latest_gwl_m_bgl")

    is_basalt = "basalt" in aquifer.lower() or "deccan" in aquifer.lower()
    is_crystalline = "metamorphic" in aquifer.lower() or "gondwana" in aquifer.lower() or "crystalline" in aquifer.lower()
    is_high_risk = risk_category in ("High Risk", "Severe Risk")
    priority = "CRITICAL" if risk_category == "Severe Risk" else ("HIGH" if is_high_risk else "MEDIUM")

    # 1. Meteorological deficit -> Rainwater harvesting / farm ponds suited to lithology & soil
    if (met_prob or 0.0) >= 0.45 or (rain_dep is not None and rain_dep <= -15.0):
        hydro_check = (
            "Suitable: Low-permeability Deccan Basalt & Vertisol black cotton soil favors lined farm ponds & check-dam impoundment."
            if is_basalt
            else "Suitable: Alluvial/crystalline pockets require percolation tanks & desilted nala bunds upstream of command wells."
        )
        actions.append(
            {
                "intervention_type": "farm_pond_rainwater_harvesting",
                "title": f"Desilt check dams & accelerate Farm Pond lining ({district.name})",
                "reason": f"Meteorological risk {round((met_prob or probability)*100)}% with rainfall departure {rain_dep if rain_dep is not None else 'N/A'}%.",
                "hydrogeology_check": hydro_check,
                "supporting_data": {"rainfall_departure_pct": rain_dep, "met_risk_prob": met_prob, "soil_type": soil},
                "expected_benefit": "Captures runoff from erratic storm events to stabilize protective Kharif/Rabi irrigation",
                "stakeholder": f"{district.name} Jalyukt Shivar / Soil & Water Conservation Officer",
                "priority": priority,
            }
        )

    # 2. Agricultural stress -> Micro-irrigation & season-matched crop adjustment
    if (agri_prob or 0.0) >= 0.45 or (sm_rank is not None and sm_rank <= 38.0):
        if season == "Kharif":
            crop_advice = "Shift late-sown tracts from water-intensive cotton/paddy toward short-duration tur, soybean-intercrop, or jowar."
        elif season == "Rabi":
            crop_advice = "Restrict flood irrigation in Rabi gram/wheat; mandate sprinkler/drip kits & mulching to curb soil evaporation."
        else:
            crop_advice = "Suspend high-ET Zaid summer paddy/sugarcane irrigation; prioritize fodder & drinking water preservation."

        actions.append(
            {
                "intervention_type": "drip_irrigation_crop_advisory",
                "title": f"Drip Irrigation Mandate & {season} Crop-Calendar Contingency",
                "reason": f"Agricultural drought risk {round((agri_prob or probability)*100)}% (Soil moisture percentile {sm_rank if sm_rank is not None else 'N/A'}%).",
                "hydrogeology_check": f"Checked against {soil} water-holding capacity & {season} ET demand.",
                "supporting_data": {"soil_moisture_pct_rank": sm_rank, "agri_risk_prob": agri_prob, "season": season},
                "expected_benefit": "Reduces consumptive root-zone losses by 25–40% under elevated atmospheric demand",
                "stakeholder": f"District Agriculture Officer (DAO) & Krishi Vigyan Kendra, {district.name}",
                "priority": priority,
            }
        )

    # 3. Groundwater stress (strictly recommended only where station coverage / lithology supports)
    if (gwl_prob is not None and gwl_prob >= 0.45) or (gwl_depth is not None and gwl_depth >= 12.0):
        if is_basalt:
            gw_title = "Targeted Borewell Recharge Shafts in Weathered Basalt Zones"
            gw_check = "Checked: Deccan Basalt vesicular/fractured zones require silt-trap recharge shafts rather than deep unscreened injection."
        elif is_crystalline:
            gw_title = "Spring-Shed & Dug-Well Recharge Structures in Fractured Crystalline Belt"
            gw_check = f"Checked: {aquifer} restricts deep percolation; prioritize dug-well recharge & surface reservoir allocation."
        else:
            gw_title = "Managed Aquifer Recharge & Pumping Regulation"
            gw_check = f"Checked against {aquifer} permeability profile."

        actions.append(
            {
                "intervention_type": "groundwater_recharge_regulation",
                "title": gw_title,
                "reason": f"Station groundwater stress detected (depth {gwl_depth} m bgl; depletion prob {round((gwl_prob or 0)*100)}%).",
                "hydrogeology_check": gw_check,
                "supporting_data": {"latest_gwl_m_bgl": gwl_depth, "gwl_risk_prob": gwl_prob, "aquifer": aquifer},
                "expected_benefit": "Stabilizes local piezometric head around drinking-water sources prior to summer trough",
                "stakeholder": f"GSDA Senior Geologist & District Collector Water Cell, {district.name}",
                "priority": priority,
            }
        )

    # 4. Reservoir allocation / drinking water contingency for High/Severe or longer outlooks
    if is_high_risk or horizon_days >= 90 or not actions:
        actions.append(
            {
                "intervention_type": "water_budgeting_tanker_plan",
                "title": f"{horizon_days}-Day Village Water Budgeting & Tanker Contingency Allocation",
                "reason": f"Composite {horizon_days}-day drought probability {round(probability*100)}% ({risk_category}).",
                "hydrogeology_check": "Applicable across all hydrogeological zones; reserves dead/live surface storage for drinking supply first.",
                "supporting_data": {"composite_prob": probability, "horizon_days": horizon_days},
                "expected_benefit": "Prevents emergency drinking-water scarcity in tail-end habitations",
                "stakeholder": f"CEO Zilla Parishad & Rural Water Supply Division, {district.name}",
                "priority": priority,
            }
        )

    return actions


def _send_email_if_configured(recipient_email: str, subject: str, body: str) -> str:
    settings = get_settings()
    if not settings.SMTP_HOST or not settings.SMTP_FROM_EMAIL or not recipient_email:
        return "SMTP_NOT_CONFIGURED_IN_APP_ONLY"
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = settings.SMTP_FROM_EMAIL
        msg["To"] = recipient_email
        msg.set_content(body)
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=8) as server:
            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                server.starttls()
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)
        return "EMAIL_SENT"
    except Exception as exc:
        logger.warning("SMTP delivery failed for %s: %s", recipient_email, exc)
        return f"EMAIL_FAILED:{exc}"


def create_alert_from_forecast_if_needed(
    db: Session,
    forecast: DroughtForecast,
    *,
    force_trigger: bool = False,
) -> Optional[DroughtAlert]:
    """Create a persistent DroughtAlert only when validated model thresholds are crossed."""
    if forecast.data_sufficiency_status != "SUFFICIENT":
        return None
    if not force_trigger and forecast.risk_category not in ("High Risk", "Severe Risk"):
        return None

    # Deduplicate active alerts for the same district + horizon within current window
    existing = db.execute(
        select(DroughtAlert).where(
            DroughtAlert.district_name == forecast.district_name,
            DroughtAlert.horizon_days == forecast.horizon_days,
            DroughtAlert.status.in_(["NEW", "ACKNOWLEDGED", "ACTION_IN_PROGRESS"]),
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    # Route to responsible district/regional officer (Water Manager / Field Officer / Drought Detection)
    officer = db.execute(
        select(User)
        .join(Role, User.role_id == Role.id)
        .where(
            User.is_active.is_(True),
            Role.name.in_(["water_manager", "field_officer", "drought_detection"]),
            User.district == forecast.district_name,
        )
        .order_by(User.created_at.asc())
    ).scalars().first()
    if officer is None:
        officer = db.execute(
            select(User)
            .join(Role, User.role_id == Role.id)
            .where(User.is_active.is_(True), Role.name.in_(["water_manager", "drought_detection"]))
        ).scalars().first()

    officer_role = officer.role.name if officer and officer.role else "water_manager"
    code = f"JR-ALT-{forecast.district_name[:3].upper()}-{forecast.horizon_days}D-{uuid.uuid4().hex[:6].upper()}"
    alert = DroughtAlert(
        alert_code=code,
        forecast_id=forecast.id,
        district_name=forecast.district_name,
        taluka_name=forecast.taluka_name,
        horizon_days=forecast.horizon_days,
        risk_category=forecast.risk_category,
        probability=round(float(forecast.probability), 4),
        status="NEW",
        title=f"{forecast.risk_category}: {forecast.district_name} ({forecast.horizon_days}-Day Outlook)",
        explanation=forecast.explanation_en,
        top_factors=forecast.shap_factors or [],
        preventive_recommendations=forecast.preventive_actions or [],
        assigned_to_user_id=officer.id if officer else None,
        assigned_role=officer_role,
    )
    db.add(alert)
    db.flush()

    email_status = _send_email_if_configured(
        officer.email if officer else "",
        f"[Vidarbha Jalrakshak] {alert.title}",
        f"{alert.title}\nProbability: {round(alert.probability*100, 1)}%\n{alert.explanation}",
    )

    db.add(
        AuditLog(
            actor_user_id=officer.id if officer else None,
            actor_role=officer_role if officer else "system",
            action="DROUGHT_ALERT_CREATED",
            entity_type="drought_alert",
            entity_id=alert.id,
            details={
                "district": alert.district_name,
                "horizon_days": alert.horizon_days,
                "probability": alert.probability,
                "risk_category": alert.risk_category,
                "forecast_code": forecast.forecast_code,
                "notification_channel_status": email_status,
            },
        )
    )

    # Seed top recommended preventive interventions in PROPOSED status tied to this alert
    for act in (forecast.preventive_actions or [])[:2]:
        db.add(
            JalrakshakIntervention(
                alert_id=alert.id,
                district_name=forecast.district_name,
                taluka_name=forecast.taluka_name,
                intervention_type=act.get("intervention_type", "water_budgeting"),
                title=act.get("title", "Preventive Drought Intervention"),
                reason=act.get("reason", forecast.explanation_en),
                supporting_data=act.get("supporting_data", {}),
                hydrogeology_check=act.get("hydrogeology_check", "Verified"),
                expected_benefit=act.get("expected_benefit", ""),
                stakeholder=act.get("stakeholder", "District Collector"),
                priority=act.get("priority", "HIGH"),
                status="PROPOSED",
                created_by_user_id=officer.id if officer else None,
            )
        )

    db.commit()
    db.refresh(alert)
    return alert


def acknowledge_drought_alert(
    db: Session,
    alert_id: str,
    *,
    user: User,
    feedback_notes: str = "",
    status: str = "ACKNOWLEDGED",
    post_intervention_outcome: str = "",
) -> DroughtAlert:
    alert = db.execute(select(DroughtAlert).where(DroughtAlert.id == alert_id)).scalar_one_or_none()
    if alert is None:
        raise ValueError(f"Alert '{alert_id}' not found")

    if status == "RESOLVED" and not (feedback_notes or alert.feedback_notes):
        raise ValueError("Closing a drought alert requires field verification remarks (audit trail constraint).")

    alert.status = status
    if alert.acknowledged_at is None:
        alert.acknowledged_at = _utcnow()
        alert.acknowledged_by_user_id = user.id
    if feedback_notes:
        alert.feedback_notes = feedback_notes
    if post_intervention_outcome:
        alert.post_intervention_outcome = post_intervention_outcome
    alert.updated_at = _utcnow()

    db.add(
        AuditLog(
            actor_user_id=user.id,
            actor_role=user.role.name if user.role else "officer",
            action=f"DROUGHT_ALERT_{status}",
            entity_type="drought_alert",
            entity_id=alert.id,
            details={"feedback_notes": feedback_notes, "post_intervention_outcome": post_intervention_outcome},
        )
    )
    db.commit()
    db.refresh(alert)
    return alert
