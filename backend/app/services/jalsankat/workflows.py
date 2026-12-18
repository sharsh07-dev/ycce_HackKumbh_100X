"""Transactional operational workflows for Citizen Reporting, Tanker Dispatch Verification, Field Tasks & Restoration."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import io
import csv
import os
from typing import Any, Dict, List, Optional
import uuid

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.domain import AuditLog, User
from app.models.jalsankat import (
    AllocationPlan,
    CitizenReport,
    DeliveryVerification,
    ReliefAlert,
    ReliefFieldReport,
    ReliefFieldTask,
    ReliefVillage,
    ReliefWaterSource,
    RestorationProject,
    Tanker,
    TankerTrip,
    VillageWaterDemand,
)
from app.services.jalsankat.bhashini import LANGUAGE_MAP, detect_script_language
from app.services.jalsankat.optimizer import haversine_km
from app.services.jalsankat.seed_demo import recalculate_village_demand


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _mask_name(name: str) -> str:
    parts = [p for p in name.strip().split() if p]
    if not parts:
        return "Citizen"
    return " ".join(p[0] + "***" for p in parts[:2])


# ---------------------------------------------------------------------------
# 1. Citizen Reports & Duplicate Guard
# ---------------------------------------------------------------------------


def submit_citizen_report(
    db: Session,
    *,
    user: Optional[User],
    reporter_name: str,
    reporter_phone: str,
    village_id: Optional[str],
    village_name: str,
    district_name: str,
    latitude: float,
    longitude: float,
    category: str,
    affected_households: int,
    estimated_requirement_l: float,
    description: str,
    original_language: Optional[str] = None,
    photo_url: str = "",
    is_offline_sync: bool = False,
) -> CitizenReport:
    # Duplicate detection within 24h for same village & category (or <0.5 km GPS + category)
    cutoff = _utcnow() - timedelta(hours=24)
    recent_same = db.execute(
        select(CitizenReport).where(
            CitizenReport.category == category,
            CitizenReport.district_name == district_name,
            CitizenReport.created_at >= cutoff,
            CitizenReport.status != "REJECTED",
        )
    ).scalars().all()

    dup_id: Optional[str] = None
    for prev in recent_same:
        if (village_id and prev.village_id == village_id) or (
            haversine_km(latitude, longitude, prev.latitude, prev.longitude) <= 0.5
        ):
            dup_id = prev.id
            break

    rep = CitizenReport(
        complaint_code=f"JS-CMP-{district_name[:3].upper()}-{uuid.uuid4().hex[:5].upper()}",
        reporter_user_id=user.id if user else None,
        reporter_name_masked=_mask_name(reporter_name or (user.full_name if user else "Citizen")),
        reporter_phone_masked=f"******{(reporter_phone or '0000')[-4:]}",
        village_id=village_id,
        village_name=village_name,
        district_name=district_name,
        latitude=latitude,
        longitude=longitude,
        category=category,
        affected_households=affected_households,
        estimated_requirement_l=estimated_requirement_l,
        description=description,
        original_language=detect_script_language(description, original_language),
        photo_url=photo_url,
        status="SUBMITTED",
        is_offline_sync=is_offline_sync,
        duplicate_of_id=dup_id,
    )
    db.add(rep)
    db.flush()

    if affected_households >= 80 or category in ("damaged_pipeline", "drinking_shortage"):
        db.add(
            ReliefAlert(
                alert_code=f"JS-ALT-CMP-{uuid.uuid4().hex[:5].upper()}",
                severity="HIGH" if affected_households >= 80 else "MODERATE",
                trigger_rule="CITIZEN_EMERGENCY_REPORT",
                location_label=f"{village_name}, {district_name}",
                district_name=district_name,
                reason_en=f"Citizen report {rep.complaint_code} ({category}): {affected_households} households impacted ({estimated_requirement_l:,.0f} L requested).",
                reason_mr=f"नागरिक तक्रार {rep.complaint_code}: {village_name} येथे {affected_households} कुटुंबांना पाणी टंचाई.",
                reason_hi=f"नागरिक शिकायत {rep.complaint_code}: {village_name} में {affected_households} परिवार प्रभावित।",
                triggering_measurement=f"{affected_households} households",
                recommended_action="Assign field officer for site verification & check village water deficit.",
                assigned_authority="district_administrator",
                status="ACTIVE",
            )
        )

    db.add(
        AuditLog(
            actor_user_id=user.id if user else None,
            actor_role=user.role.name if user and user.role else "citizen_farmer",
            action="CITIZEN_REPORT_SUBMITTED",
            entity_type="js_citizen_report",
            entity_id=rep.id,
            details={"complaint_code": rep.complaint_code, "duplicate_of": dup_id, "offline_sync": is_offline_sync},
        )
    )
    db.commit()
    db.refresh(rep)
    return rep


def update_citizen_report_status(
    db: Session,
    report_id: str,
    *,
    user: User,
    status: str,
    rejection_reason: str = "",
    assigned_officer_id: Optional[str] = None,
) -> CitizenReport:
    rep = db.execute(select(CitizenReport).where(CitizenReport.id == report_id)).scalar_one_or_none()
    if rep is None:
        raise ValueError("Report not found")
    if status == "REJECTED" and not rejection_reason.strip():
        raise ValueError("Rejected reports require an explicit rejection reason.")

    rep.status = status
    if rejection_reason:
        rep.rejection_reason = rejection_reason
    if assigned_officer_id:
        rep.assigned_officer_id = assigned_officer_id
    rep.updated_at = _utcnow()

    # Automatically create a field verification task if transitioning to VERIFIED/ASSIGNED without one
    if status in ("UNDER_REVIEW", "ASSIGNED") and assigned_officer_id:
        existing_t = db.execute(
            select(ReliefFieldTask).where(ReliefFieldTask.report_id == rep.id)
        ).scalar_one_or_none()
        if existing_t is None:
            db.add(
                ReliefFieldTask(
                    task_code=f"JS-TSK-{uuid.uuid4().hex[:5].upper()}",
                    assigned_officer_id=assigned_officer_id,
                    village_id=rep.village_id,
                    report_id=rep.id,
                    district_name=rep.district_name,
                    latitude=rep.latitude,
                    longitude=rep.longitude,
                    task_category="verify_shortage",
                    priority="HIGH",
                    description=f"Verify citizen complaint {rep.complaint_code}: {rep.description}",
                    deadline_at=_utcnow() + timedelta(hours=12),
                    status="ASSIGNED",
                )
            )

    db.add(
        AuditLog(
            actor_user_id=user.id,
            actor_role=user.role.name if user.role else "officer",
            action=f"CITIZEN_REPORT_{status}",
            entity_type="js_citizen_report",
            entity_id=rep.id,
            details={"rejection_reason": rejection_reason, "assigned_officer_id": assigned_officer_id},
        )
    )
    db.commit()
    db.refresh(rep)
    return rep


# ---------------------------------------------------------------------------
# 2. Tanker Delivery Verification (Atomic DB Update to Village Balance!)
# ---------------------------------------------------------------------------


def verify_tanker_delivery(
    db: Session,
    trip_id: str,
    *,
    user: User,
    verified_quantity_l: float,
    gps_lat: float,
    gps_lon: float,
    evidence_photo_url: str = "",
    remarks: str = "",
) -> TankerTrip:
    trip = db.execute(select(TankerTrip).where(TankerTrip.id == trip_id)).scalar_one_or_none()
    if trip is None:
        raise ValueError("Tanker trip not found")
    if trip.status == "VERIFIED":
        raise ValueError("Trip already verified")

    tanker = db.execute(select(Tanker).where(Tanker.id == trip.tanker_id)).scalar_one_or_none()
    if tanker and verified_quantity_l > tanker.capacity_l * 1.05:
        raise ValueError(f"Delivered quantity ({verified_quantity_l} L) exceeds tanker physical capacity ({tanker.capacity_l} L).")

    trip.delivered_quantity_l = round(float(verified_quantity_l), 1)
    if trip.loaded_quantity_l is not None and trip.loaded_quantity_l > 0:
        diff_pct = abs(trip.loaded_quantity_l - verified_quantity_l) / trip.loaded_quantity_l
        trip.quantity_mismatch_flag = diff_pct > 0.05
    trip.gps_lat = gps_lat
    trip.gps_lon = gps_lon
    if evidence_photo_url:
        trip.evidence_photo_url = evidence_photo_url
    trip.status = "VERIFIED"
    trip.delivered_at = trip.delivered_at or _utcnow()
    trip.verified_at = _utcnow()

    db.add(
        DeliveryVerification(
            trip_id=trip.id,
            verifier_user_id=user.id,
            verifier_role=user.role.name if user.role else "field_officer",
            verified_quantity_l=verified_quantity_l,
            gps_lat=gps_lat,
            gps_lon=gps_lon,
            remarks=remarks or ("Delivery mismatch >5% flagged" if trip.quantity_mismatch_flag else "Verified on site"),
        )
    )

    # Free tanker back to fleet pool
    if tanker:
        tanker.is_available = True

    # Atomically deduct from source & credit village verified water balance!
    src = db.execute(select(ReliefWaterSource).where(ReliefWaterSource.id == trip.source_id)).scalar_one_or_none()
    if src:
        src.extracted_today_l = round(float(src.extracted_today_l) + float(verified_quantity_l), 1)
        if src.available_volume_l is not None:
            src.available_volume_l = max(0.0, round(float(src.available_volume_l) - float(verified_quantity_l), 1))
            if src.available_volume_l == 0.0:
                src.operational_status = "DRY"

    village = db.execute(select(ReliefVillage).where(ReliefVillage.id == trip.village_id)).scalar_one_or_none()
    demand = db.execute(select(VillageWaterDemand).where(VillageWaterDemand.village_id == trip.village_id)).scalar_one_or_none()
    if village and demand:
        demand.verified_available_supply_l = round(float(demand.verified_available_supply_l) + float(verified_quantity_l), 1)
        demand.delivered_today_l = round(float(demand.delivered_today_l) + float(verified_quantity_l), 1)
        demand.last_verified_at = _utcnow()
        recalculate_village_demand(village, demand)

    if trip.quantity_mismatch_flag:
        db.add(
            ReliefAlert(
                alert_code=f"JS-ALT-MISMATCH-{uuid.uuid4().hex[:5].upper()}",
                severity="HIGH",
                trigger_rule="TANKER_QUANTITY_MISMATCH",
                location_label=f"Trip {trip.trip_code} ({trip.district_name})",
                district_name=trip.district_name,
                reason_en=f"Tanker trip {trip.trip_code} loaded {trip.loaded_quantity_l} L but delivered {verified_quantity_l} L (>5% discrepancy).",
                triggering_measurement=f"Delta {abs((trip.loaded_quantity_l or 0) - verified_quantity_l):.0f} L",
                recommended_action="Audit loading log & operator transit route.",
                assigned_authority="district_administrator",
                status="ACTIVE",
            )
        )

    db.add(
        AuditLog(
            actor_user_id=user.id,
            actor_role=user.role.name if user.role else "field_officer",
            action="TANKER_DELIVERY_VERIFIED",
            entity_type="js_tanker_trip",
            entity_id=trip.id,
            details={
                "verified_quantity_l": verified_quantity_l,
                "village_id": trip.village_id,
                "mismatch": trip.quantity_mismatch_flag,
            },
        )
    )
    db.commit()
    db.refresh(trip)
    return trip


# ---------------------------------------------------------------------------
# 3. Real Database-Backed Dashboard KPIs & Accountability Exports
# ---------------------------------------------------------------------------


def compute_dashboard_summary(db: Session, district_name: Optional[str] = None) -> Dict[str, Any]:
    v_stmt = select(ReliefVillage, VillageWaterDemand).join(VillageWaterDemand, ReliefVillage.id == VillageWaterDemand.village_id).where(ReliefVillage.is_deleted.is_(False))
    if district_name:
        v_stmt = v_stmt.where(ReliefVillage.district_name == district_name)
    v_rows = db.execute(v_stmt).all()

    s_stmt = select(ReliefWaterSource).where(ReliefWaterSource.is_deleted.is_(False))
    if district_name:
        s_stmt = s_stmt.where(ReliefWaterSource.district_name == district_name)
    s_rows = db.execute(s_stmt).scalars().all()

    t_stmt = select(Tanker)
    trip_stmt = select(TankerTrip)
    rep_stmt = select(CitizenReport)
    tsk_stmt = select(ReliefFieldTask)
    rst_stmt = select(RestorationProject)
    alt_stmt = select(ReliefAlert).where(ReliefAlert.status != "RESOLVED")
    if district_name:
        t_stmt = t_stmt.where(Tanker.district_name == district_name)
        trip_stmt = trip_stmt.where(TankerTrip.district_name == district_name)
        rep_stmt = rep_stmt.where(CitizenReport.district_name == district_name)
        tsk_stmt = tsk_stmt.where(ReliefFieldTask.district_name == district_name)
        rst_stmt = rst_stmt.where(RestorationProject.district_name == district_name)
        alt_stmt = alt_stmt.where(ReliefAlert.district_name == district_name)

    tankers = db.execute(t_stmt).scalars().all()
    trips = db.execute(trip_stmt).scalars().all()
    reports = db.execute(rep_stmt).scalars().all()
    tasks = db.execute(tsk_stmt).scalars().all()
    restorations = db.execute(rst_stmt).scalars().all()
    alerts = db.execute(alt_stmt).scalars().all()

    verified_sources = [s for s in s_rows if s.verification_status == "VERIFIED" and s.operational_status in ("AVAILABLE", "LIMITED", "CRITICAL")]
    avail_vol = sum(float(s.available_volume_l or 0.0) for s in verified_sources)
    total_demand = sum(float(d.total_essential_demand_l_day) for _, d in v_rows)
    total_deficit = sum(float(d.water_deficit_l) for _, d in v_rows)
    total_dispatched = sum(float(tr.planned_quantity_l) for tr in trips if tr.status not in ("CANCELLED", "FAILED", "PLANNED"))
    total_delivered = sum(float(tr.delivered_quantity_l or 0.0) for tr in trips if tr.status in ("DELIVERED", "VERIFIED"))
    verified_village_ids = {tr.village_id for tr in trips if tr.status in ("DELIVERED", "VERIFIED")}
    hh_served = sum(v.households for v, _ in v_rows if v.id in verified_village_ids or v_rows and _ )
    # Compute households served proportional to verified supply vs deficit or deliveries
    hh_served = sum(
        round(v.households * (d.coverage_pct / 100.0))
        for v, d in v_rows
    )

    return {
        "district_scope": district_name or "All Vidarbha",
        "demo_banner": "DEMO DATA (Yavatmal Crisis Relief Scenario — DB-Backed Live Transactions)",
        "total_villages_monitored": len(v_rows),
        "critical_shortage_villages": sum(1 for _, d in v_rows if d.priority_level == "CRITICAL"),
        "verified_water_sources": len(verified_sources),
        "available_water_volume_l": round(avail_vol, 1),
        "total_estimated_demand_l": round(total_demand, 1),
        "remaining_water_deficit_l": round(total_deficit, 1),
        "total_litres_dispatched": round(total_dispatched, 1),
        "total_litres_delivered": round(total_delivered, 1),
        "households_served": int(hh_served),
        "active_tankers": sum(1 for tk in tankers if tk.operational_status == "ACTIVE"),
        "pending_complaints": sum(1 for r in reports if r.status not in ("RESOLVED", "REJECTED")),
        "completed_field_tasks": sum(1 for ft in tasks if ft.status == "COMPLETED"),
        "sources_restored": sum(1 for rp in restorations if rp.status == "VERIFIED"),
        "unresolved_emergencies": len(alerts),
        "village_balance": [
            {
                "village_id": v.id,
                "village_name": v.name,
                "taluka_name": v.taluka_name,
                "essential_demand_l": d.total_essential_demand_l_day,
                "verified_supply_l": d.verified_available_supply_l,
                "delivered_today_l": d.delivered_today_l,
                "deficit_l": d.water_deficit_l,
                "coverage_pct": d.coverage_pct,
                "vulnerability_score": d.vulnerability_score,
                "priority_level": d.priority_level,
            }
            for v, d in sorted(v_rows, key=lambda x: x[1].vulnerability_score, reverse=True)
        ],
        "source_availability": [
            {
                "source_code": s.source_code,
                "name": s.name,
                "source_type": s.source_type,
                "available_volume_l": s.available_volume_l or 0.0,
                "total_capacity_l": s.total_capacity_l or 0.0,
                "status": s.operational_status,
                "verified": s.verification_status,
            }
            for s in s_rows
        ],
        "tanker_utilization": [
            {
                "registration_no": tk.registration_no,
                "capacity_l": tk.capacity_l,
                "trip_count": sum(1 for tr in trips if tr.tanker_id == tk.id),
                "delivered_l": sum(float(tr.delivered_quantity_l or 0.0) for tr in trips if tr.tanker_id == tk.id and tr.status in ("DELIVERED", "VERIFIED")),
            }
            for tk in tankers
        ],
    }


_DOC_STRINGS: Dict[str, Dict[str, str]] = {
    "en": {
        "title": "JalSankat Response OS — District Accountability Report",
        "meta_villages": "Villages",
        "meta_critical": "Critical",
        "meta_delivered": "Delivered (L)",
        "meta_deficit": "Remaining Deficit (L)",
        "section": "Village Water Balance Breakdown",
        "col_village": "Village",
        "col_taluka": "Taluka",
        "col_demand": "Essential Demand (L)",
        "col_supply": "Verified Supply (L)",
        "col_deliv": "Delivered Today (L)",
        "col_deficit": "Deficit (L)",
        "col_cov": "Coverage (%)",
        "col_score": "Vulnerability Score",
        "col_prio": "Priority",
        "receipt_complaint": "Citizen Water Shortage Complaint Receipt",
        "receipt_trip": "Verified Tanker Water Delivery Receipt",
    },
    "mr": {
        "title": "जलसंकट प्रतिसाद प्रणाली — जिल्हा पाणी उत्तरदायित्व अहवाल",
        "meta_villages": "निरीक्षित गावे",
        "meta_critical": "अतिगंभीर गावे",
        "meta_delivered": "वितरित पाणी (लिटर)",
        "meta_deficit": "शिल्लक तूट (लिटर)",
        "section": "गावनिहाय पाणी संतुलन तपशील",
        "col_village": "गाव",
        "col_taluka": "तालुका",
        "col_demand": "अत्यावश्यक मागणी (लि)",
        "col_supply": "सत्यापित पुरवठा (लि)",
        "col_deliv": "आजचे वितरण (लि)",
        "col_deficit": "पाणी तूट (लि)",
        "col_cov": "पुरवठा (%)",
        "col_score": "संवेदनशीलता गुण",
        "col_prio": "प्राधान्य",
        "receipt_complaint": "नागरिक पाणी टंचाई तक्रार पावती",
        "receipt_trip": "सत्यापित टँकर पाणी वितरण पावती",
    },
    "hi": {
        "title": "जलसंकट रिस्पॉन्स ओएस — जिला जल जवाबदेही रिपोर्ट",
        "meta_villages": "निगरानी गांव",
        "meta_critical": "गंभीर गांव",
        "meta_delivered": "वितरित जल (लीटर)",
        "meta_deficit": "शेष कमी (लीटर)",
        "section": "ग्राम-वार जल संतुलन विवरण",
        "col_village": "गांव",
        "col_taluka": "तालुका",
        "col_demand": "आवश्यक मांग (ली)",
        "col_supply": "सत्यापित आपूर्ति (ली)",
        "col_deliv": "आज वितरित (ली)",
        "col_deficit": "कमी (ली)",
        "col_cov": "कवरेज (%)",
        "col_score": "संवेदनशीलता अंक",
        "col_prio": "प्राथमिकता",
        "receipt_complaint": "नागरिक जल संकट शिकायत रसीद",
        "receipt_trip": "सत्यापित टैंकर जल वितरण रसीद",
    },
    "ur": {
        "title": "جَل سنکٹ ریسپانس او ایس — ضلعی آبی جوابدہی رپورٹ",
        "meta_villages": "دیہات",
        "meta_critical": "شدید متاثرہ",
        "meta_delivered": "فراہم کردہ پانی (لیٹر)",
        "meta_deficit": "باقی کمی (لیٹر)",
        "section": "گاؤں کے لحاظ سے پانی کا توازن",
        "col_village": "گاؤں",
        "col_taluka": "تعلقہ",
        "col_demand": "بنیادی طلب",
        "col_supply": "تصدیق شدہ فراہمی",
        "col_deliv": "آج کی ترسیل",
        "col_deficit": "کمی",
        "col_cov": "کوریج %",
        "col_score": "اسکور",
        "col_prio": "ترجیح",
        "receipt_complaint": "شہری آبی قلت شکایت رسید",
        "receipt_trip": "تصدیق شدہ ٹینکر پانی ترسیل رسید",
    },
    "bn": {"title": "জলসঙ্কট রেসপন্স ওএস — জেলা জল জবাবদিহি প্রতিবেদন", "meta_villages": "গ্রাম", "meta_critical": "সংকটজনক", "meta_delivered": "সরবরাহ (লিটার)", "meta_deficit": "ঘাটতি (লিটার)", "section": "গ্রামভিত্তিক জল ভারসাম্য", "col_village": "গ্রাম", "col_taluka": "তালুকা", "col_demand": "চাহিদা", "col_supply": "যাচাইকৃত সরবরাহ", "col_deliv": "আজকের বিতরণ", "col_deficit": "ঘাটতি", "col_cov": "কভারেজ %", "col_score": "স্কোর", "col_prio": "অগ্রাধিকার", "receipt_complaint": "নাগরিক জল সংকট অভিযোগ রসিদ", "receipt_trip": "যাচাইকৃত ট্যাঙ্কার জল বিতরণ রসিদ"},
    "gu": {"title": "જળસંકટ રિસ્પોન્સ ઓએસ — જિલ્લા જળ જવાબદારી અહેવાલ", "meta_villages": "ગામો", "meta_critical": "ગંભીર", "meta_delivered": "પૂરું પાડેલ (લિ)", "meta_deficit": "ઘટ (લિ)", "section": "ગામ મુજબ જળ સંતુલન", "col_village": "ગામ", "col_taluka": "તાલુકો", "col_demand": "માંગ", "col_supply": "ચકાસાયેલ પુરવઠો", "col_deliv": "આજનું વિતરણ", "col_deficit": "ઘટ", "col_cov": "કવરેજ %", "col_score": "સ્કોર", "col_prio": "પ્રાથમિકતા", "receipt_complaint": "નાગરિક પાણી અછત ફરિયાદ રસીદ", "receipt_trip": "ચકાસાયેલ ટેન્કર વિતરણ રસીદ"},
    "ta": {"title": "ஜல்சங்கட் OS — மாவட்ட நீர் பொறுப்புணர்வு அறிக்கை", "meta_villages": "கிராமங்கள்", "meta_critical": "மிக தீவிரம்", "meta_delivered": "விநியோகம் (லி)", "meta_deficit": "பற்றாக்குறை (லி)", "section": "கிராம நீர் சமநிலை விவரம்", "col_village": "கிராமம்", "col_taluka": "தாலுகா", "col_demand": "தேவை", "col_supply": "சரிபார்க்கப்பட்ட நீர்", "col_deliv": "இன்று விநியோகம்", "col_deficit": "பற்றாக்குறை", "col_cov": "சதவீதம் %", "col_score": "மதிப்பெண்", "col_prio": "முன்னுரிமை", "receipt_complaint": "குடிநீர் பற்றாக்குறை புகார் ரசீது", "receipt_trip": "டேங்கர் நீர் விநியோக ரசீது"},
    "te": {"title": "జల్‌సంకట్ OS — జిల్లా నీటి జవాబుదారీ నివేదిక", "meta_villages": "గ్రామాలు", "meta_critical": "తీవ్రం", "meta_delivered": "అందించిన నీరు (లీ)", "meta_deficit": "లోటు (లీ)", "section": "గ్రామాల వారీగా నీటి సమతుల్యత", "col_village": "గ్రామం", "col_taluka": "తాలూకా", "col_demand": "అవసరం", "col_supply": "ధృవీకరించబడిన సరఫరా", "col_deliv": "నేటి పంపిణీ", "col_deficit": "లోటు", "col_cov": "కవరేజ్ %", "col_score": "స్కోరు", "col_prio": "ప్రాధాన్యత", "receipt_complaint": "నీటి కొరత ఫిర్యాదు రసీదు", "receipt_trip": "ట్యాంకర్ నీటి పంపిణీ రసీదు"},
}


def _doc_t(lang: str, key: str) -> str:
    return (_DOC_STRINGS.get(lang) or _DOC_STRINGS["en"]).get(key) or _DOC_STRINGS["en"][key]


def _pick_pdf_font(lang: str) -> str:
    # Register Unicode fonts cleanly with fallback to ArialUnicode (38,918 glyphs)
    font_candidates = [
        ("OlChiki" if lang == "sat" else "", "/System/Library/Fonts/Supplemental/NotoSansOlChiki-Regular.ttf", None),
        ("Meitei" if lang == "mni" else "", "/System/Library/Fonts/Supplemental/NotoSansMeeteiMayek-Regular.ttf", None),
        ("ArialUnicode", "/System/Library/Fonts/Supplemental/Arial Unicode.ttf", None),
        ("DevanagariMT", "/System/Library/Fonts/Supplemental/DevanagariMT.ttc", 0),
    ]
    for name, path, idx in font_candidates:
        if not name or not os.path.exists(path):
            continue
        try:
            if name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(name, path, subfontIndex=idx) if idx is not None else TTFont(name, path))
            return name
        except Exception:
            continue
    return "Helvetica"


def _shape_pdf_text(text: str, lang: str) -> str:
    if lang in ("ur", "ks", "sd"):
        try:
            reshaped = arabic_reshaper.reshape(text)
            return get_display(reshaped)
        except Exception:
            return text
    return text


def export_jalsankat_csv(db: Session, district_name: Optional[str] = None, lang: str = "en") -> bytes:
    summary = compute_dashboard_summary(db, district_name=district_name)
    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM for Microsoft Excel / LibreOffice Indic script compatibility
    writer = csv.writer(buf)
    writer.writerow([_doc_t(lang, "title"), summary["district_scope"], f"Lang: {lang}"])
    writer.writerow([
        _doc_t(lang, "meta_villages"),
        summary["total_villages_monitored"],
        _doc_t(lang, "meta_critical"),
        summary["critical_shortage_villages"],
        _doc_t(lang, "meta_delivered"),
        summary["total_litres_delivered"],
    ])
    writer.writerow([])
    writer.writerow([
        _doc_t(lang, "col_village"),
        _doc_t(lang, "col_taluka"),
        _doc_t(lang, "col_demand"),
        _doc_t(lang, "col_supply"),
        _doc_t(lang, "col_deliv"),
        _doc_t(lang, "col_deficit"),
        _doc_t(lang, "col_cov"),
        _doc_t(lang, "col_score"),
        _doc_t(lang, "col_prio"),
    ])
    for vb in summary["village_balance"]:
        writer.writerow([
            vb["village_name"],
            vb["taluka_name"],
            vb["essential_demand_l"],
            vb["verified_supply_l"],
            vb["delivered_today_l"],
            vb["deficit_l"],
            vb["coverage_pct"],
            vb["vulnerability_score"],
            vb["priority_level"],
        ])
    return buf.getvalue().encode("utf-8")


def export_jalsankat_pdf(db: Session, district_name: Optional[str] = None, lang: str = "en") -> bytes:
    summary = compute_dashboard_summary(db, district_name=district_name)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    font_name = _pick_pdf_font(lang)
    is_rtl = LANGUAGE_MAP.get(lang, {}).get("dir") == "rtl"

    def _draw(x: float, y_pos: float, raw_txt: str, size: int = 10):
        c.setFont(font_name, size)
        shaped = _shape_pdf_text(raw_txt, lang)
        if is_rtl:
            c.drawRightString(564, y_pos, shaped)
        else:
            c.drawString(x, y_pos, shaped)

    _draw(48, 750, f"{_doc_t(lang, 'title')} ({summary['district_scope']})", 13)
    _draw(48, 730, f"Language: {LANGUAGE_MAP.get(lang, {}).get('native', lang)} ({lang}) | {_utcnow().isoformat()[:19]}Z", 9)
    _draw(
        48,
        710,
        f"{_doc_t(lang, 'meta_villages')}: {summary['total_villages_monitored']} | "
        f"{_doc_t(lang, 'meta_critical')}: {summary['critical_shortage_villages']} | "
        f"{_doc_t(lang, 'meta_delivered')}: {summary['total_litres_delivered']:,.0f} | "
        f"{_doc_t(lang, 'meta_deficit')}: {summary['remaining_water_deficit_l']:,.0f}",
        9,
    )
    _draw(48, 684, f"{_doc_t(lang, 'section')}:", 11)
    y = 662
    for vb in summary["village_balance"]:
        line = (
            f"• {vb['village_name']} ({vb['taluka_name']}): "
            f"{vb['essential_demand_l']:,.0f} L | {vb['verified_supply_l']:,.0f} L | "
            f"{_doc_t(lang, 'col_deficit')}: {vb['deficit_l']:,.0f} L ({vb['coverage_pct']}%) [{vb['priority_level']}]"
        )
        _draw(52, y, line, 9)
        y -= 18
        if y < 60:
            c.showPage()
            y = 740
    c.save()
    return buf.getvalue()


def export_jalsankat_receipt_pdf(db: Session, kind: str, item_id: str, lang: str = "en") -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    font_name = _pick_pdf_font(lang)
    is_rtl = LANGUAGE_MAP.get(lang, {}).get("dir") == "rtl"

    def _draw(y_pos: float, raw_txt: str, size: int = 10):
        c.setFont(font_name, size)
        shaped = _shape_pdf_text(raw_txt, lang)
        if is_rtl:
            c.drawRightString(564, y_pos, shaped)
        else:
            c.drawString(48, y_pos, shaped)

    if kind == "complaint":
        rep = db.execute(select(CitizenReport).where(CitizenReport.id == item_id)).scalar_one_or_none()
        if rep is None:
            raise ValueError("Complaint not found")
        _draw(745, f"{_doc_t(lang, 'receipt_complaint')} — {rep.complaint_code}", 13)
        _draw(720, f"Status: {rep.status} | District: {rep.district_name} | Village: {rep.village_name}", 10)
        _draw(700, f"Households: {rep.affected_households} | Requirement: {rep.estimated_requirement_l:,.0f} L", 10)
        _draw(675, f"Original ({rep.original_language}): {rep.description}", 10)
    else:
        tr = db.execute(select(TankerTrip).where(TankerTrip.id == item_id)).scalar_one_or_none()
        if tr is None:
            raise ValueError("Tanker trip not found")
        _draw(745, f"{_doc_t(lang, 'receipt_trip')} — {tr.trip_code}", 13)
        _draw(720, f"Status: {tr.status} | Planned: {tr.planned_quantity_l:,.0f} L | Delivered: {tr.delivered_quantity_l or 0:,.0f} L", 10)
        _draw(700, f"Distance: {tr.distance_km} km | District: {tr.district_name}", 10)

    c.save()
    return buf.getvalue()
