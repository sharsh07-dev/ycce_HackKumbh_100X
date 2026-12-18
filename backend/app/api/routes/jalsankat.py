"""FastAPI router for JalSankat Response OS — Real-Time Drought Relief & Water Resource Coordination."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import io
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.security import RoleName, get_current_user, require_roles
from app.db.session import get_db
from app.models.domain import AuditLog, User
from app.models.jalsankat import (
    AllocationItem,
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
    TranslationRecord,
    VillageWaterDemand,
    WaterSourceMeasurement,
)
from app.services.jalsankat import (
    BHASHINI_LANGUAGES,
    LANGUAGE_MAP,
    build_multilingual_ai_recommendation,
    compute_dashboard_summary,
    detect_script_language,
    ensure_jalsankat_demo_seeded,
    export_jalsankat_csv,
    export_jalsankat_pdf,
    export_jalsankat_receipt_pdf,
    extract_structured_complaint_from_text,
    get_bhashini_status,
    haversine_km,
    recalculate_village_demand,
    run_bhashini_asr,
    run_bhashini_transliterate,
    run_bhashini_tts,
    run_water_allocation_optimization,
    save_translation_correction,
    submit_citizen_report,
    translate_text,
    update_citizen_report_status,
    verify_tanker_delivery,
)

router = APIRouter(tags=["JalSankat Response OS"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _role_name(user: User) -> str:
    return user.role.name if user.role else "unknown"


# Role groupings allowing both specialized JalSankat roles and legacy command roles cleanly
ADMIN_ROLES = (RoleName.DISTRICT_ADMINISTRATOR, RoleName.POLICYMAKER)
WATER_ROLES = (
    RoleName.DISTRICT_ADMINISTRATOR,
    RoleName.WATER_RESOURCE_OFFICER,
    RoleName.WATER_MANAGER,
)
FIELD_ROLES = (
    RoleName.DISTRICT_ADMINISTRATOR,
    RoleName.FIELD_OFFICER,
    RoleName.WATER_RESOURCE_OFFICER,
)
TANKER_ROLES = (
    RoleName.DISTRICT_ADMINISTRATOR,
    RoleName.TANKER_OPERATOR,
    RoleName.FIELD_OFFICER,
)
ALL_JS_ROLES = (
    RoleName.DISTRICT_ADMINISTRATOR,
    RoleName.WATER_RESOURCE_OFFICER,
    RoleName.FIELD_OFFICER,
    RoleName.TANKER_OPERATOR,
    RoleName.CITIZEN_FARMER,
    RoleName.POLICYMAKER,
    RoleName.WATER_MANAGER,
    RoleName.DROUGHT_DETECTION,
    RoleName.RESEARCHER,
)


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------


class CitizenReportCreate(BaseModel):
    reporter_name: str = Field(default="Citizen Reporter", max_length=120)
    reporter_phone: str = Field(default="9800000000", max_length=32)
    village_id: Optional[str] = None
    village_name: str = Field(min_length=2, max_length=120)
    district_name: str = Field(default="Yavatmal", max_length=80)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    category: str = Field(default="drinking_shortage", max_length=48)
    affected_households: int = Field(ge=1, le=50000, default=25)
    estimated_requirement_l: float = Field(gt=0, le=5_000_000, default=8000.0)
    description: str = Field(min_length=5, max_length=2000)
    original_language: Optional[str] = Field(default=None, max_length=16)
    photo_url: str = Field(default="", max_length=300)
    is_offline_sync: bool = False


class PreferencePatch(BaseModel):
    preferred_language: str = Field(min_length=2, max_length=16)


class BhashiniTranslateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    source_language: Optional[str] = None
    target_language: str = "en"
    entity_type: str = "ad_hoc"
    entity_id: Optional[str] = None


class TranslationCorrectionRequest(BaseModel):
    entity_type: str
    entity_id: str
    source_language: str
    target_language: str
    original_text: str
    corrected_text: str = Field(min_length=1, max_length=4000)


class BhashiniAsrRequest(BaseModel):
    audio_base64: str = Field(min_length=4)
    source_language: str = "mr"
    audio_format: str = "wav"
    sampling_rate: int = 16000


class BhashiniTtsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2500)
    source_language: str = "mr"
    gender: str = Field(default="female", pattern="^(male|female)$")


class BhashiniTransliterateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    source_language: str = "en"
    target_language: str = "hi"


class CitizenReportStatusUpdate(BaseModel):
    status: str = Field(pattern="^(SUBMITTED|UNDER_REVIEW|VERIFIED|ASSIGNED|IN_PROGRESS|RESOLVED|REJECTED)$")
    rejection_reason: str = ""
    assigned_officer_id: Optional[str] = None


class WaterSourceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    source_type: str = Field(default="gov_well", max_length=48)
    village_id: Optional[str] = None
    district_name: str = Field(default="Yavatmal", max_length=80)
    taluka_name: str = Field(default="Wani", max_length=100)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    owner_department: str = Field(default="GSDA / Zilla Parishad", max_length=120)
    total_capacity_l: Optional[float] = Field(default=None, ge=0)
    available_volume_l: Optional[float] = Field(default=None, ge=0)
    sustainable_limit_l_day: Optional[float] = Field(default=None, ge=0)
    water_quality_status: str = Field(default="POTABLE", pattern="^(POTABLE|NON_POTABLE_AGRI|UNTESTED|CONTAMINATED)$")
    operational_status: str = Field(
        default="UNVERIFIED",
        pattern="^(AVAILABLE|LIMITED|CRITICAL|DRY|DAMAGED|UNDER_REPAIR|UNVERIFIED)$",
    )
    accessibility: str = Field(default="Tanker Accessible", max_length=64)
    verification_status: str = Field(default="PENDING", pattern="^(VERIFIED|PENDING|REJECTED)$")
    photo_url: str = ""
    data_provenance: str = Field(default="FIELD_VERIFIED", max_length=32)


class WaterSourcePatch(BaseModel):
    available_volume_l: Optional[float] = Field(default=None, ge=0)
    sustainable_limit_l_day: Optional[float] = Field(default=None, ge=0)
    water_quality_status: Optional[str] = Field(default=None, pattern="^(POTABLE|NON_POTABLE_AGRI|UNTESTED|CONTAMINATED)$")
    operational_status: Optional[str] = Field(
        default=None,
        pattern="^(AVAILABLE|LIMITED|CRITICAL|DRY|DAMAGED|UNDER_REPAIR|UNVERIFIED)$",
    )
    verification_status: Optional[str] = Field(default=None, pattern="^(VERIFIED|PENDING|REJECTED)$")
    notes: str = ""


class VillageDemandUpdate(BaseModel):
    lpcd_norm: Optional[float] = Field(default=None, gt=0, le=200)
    livestock_lpcd: Optional[float] = Field(default=None, ge=0, le=120)
    verified_available_supply_l: Optional[float] = Field(default=None, ge=0)
    existing_storage_l: Optional[float] = Field(default=None, ge=0)
    shortage_duration_days: Optional[int] = Field(default=None, ge=0, le=365)
    reason: str = ""


class OptimizeAllocationRequest(BaseModel):
    district_name: str = "Yavatmal"
    tanker_capacity_l: Optional[float] = Field(default=None, gt=1000, le=50000)


class AllocationOverrideRequest(BaseModel):
    override_reason: str = Field(min_length=5, max_length=1000)
    status: str = Field(default="OVERRIDDEN", pattern="^(APPROVED|OVERRIDDEN|EXECUTED)$")


class TankerTripCreate(BaseModel):
    allocation_id: Optional[str] = None
    tanker_id: str
    source_id: str
    village_id: str
    planned_quantity_l: float = Field(gt=0, le=50000)
    scheduled_hours_from_now: int = Field(default=4, ge=1, le=72)


class TankerTripStatusPatch(BaseModel):
    status: str = Field(
        pattern="^(PLANNED|APPROVED|ASSIGNED|EN_ROUTE_TO_SOURCE|LOADING|EN_ROUTE_TO_VILLAGE|DELIVERED|VERIFIED|CANCELLED|FAILED|DELAYED)$"
    )
    loaded_quantity_l: Optional[float] = Field(default=None, ge=0)
    delivered_quantity_l: Optional[float] = Field(default=None, ge=0)
    gps_lat: Optional[float] = None
    gps_lon: Optional[float] = None
    evidence_photo_url: str = ""


class TankerDeliveryVerifyRequest(BaseModel):
    verified_quantity_l: float = Field(gt=0, le=60000)
    gps_lat: float = Field(ge=-90, le=90)
    gps_lon: float = Field(ge=-180, le=180)
    evidence_photo_url: str = ""
    remarks: str = ""


class FieldTaskCreate(BaseModel):
    assigned_officer_id: Optional[str] = None
    village_id: Optional[str] = None
    report_id: Optional[str] = None
    source_id: Optional[str] = None
    district_name: str = "Yavatmal"
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    task_category: str = Field(default="verify_shortage", max_length=48)
    priority: str = Field(default="HIGH", pattern="^(CRITICAL|HIGH|MODERATE|LOW)$")
    description: str = Field(min_length=5, max_length=1500)


class FieldTaskStatusPatch(BaseModel):
    status: str = Field(pattern="^(ASSIGNED|ACCEPTED|IN_PROGRESS|SUBMITTED|COMPLETED)$")
    obstacles_notes: str = ""
    additional_resources_req: str = ""
    before_photo_url: str = ""
    after_photo_url: str = ""


class FieldTaskReportCreate(BaseModel):
    observations: str = Field(min_length=5, max_length=2000)
    gps_lat: float = Field(ge=-90, le=90)
    gps_lon: float = Field(ge=-180, le=180)
    photo_url: str = ""
    is_emergency: bool = False


class RestorationProjectCreate(BaseModel):
    source_id: Optional[str] = None
    district_name: str = "Yavatmal"
    location_name: str = Field(min_length=2, max_length=160)
    issue_type: str = Field(default="damaged_well", max_length=48)
    condition_assessment: str = Field(min_length=5, max_length=1500)
    proposed_intervention: str = Field(min_length=5, max_length=1500)
    estimated_cost_inr: float = Field(ge=0, default=150000.0)
    estimated_capacity_gain_l: float = Field(ge=0, default=200000.0)
    priority_score: float = Field(ge=0, le=100, default=80.0)
    department: str = "GSDA / Zilla Parishad"


class RestorationProjectPatch(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(PROPOSED|APPROVED|IN_PROGRESS|COMPLETED|VERIFIED)$")
    progress_pct: Optional[int] = Field(default=None, ge=0, le=100)
    contractor_team: Optional[str] = None
    before_evidence_url: Optional[str] = None
    after_evidence_url: Optional[str] = None
    verified_recovered_capacity_l: Optional[float] = Field(default=None, ge=0)


# ---------------------------------------------------------------------------
# Serializers
# ---------------------------------------------------------------------------


def _src_dict(s: ReliefWaterSource) -> Dict[str, Any]:
    return {
        "id": s.id,
        "source_code": s.source_code,
        "name": s.name,
        "source_type": s.source_type,
        "village_id": s.village_id,
        "district_name": s.district_name,
        "taluka_name": s.taluka_name,
        "latitude": s.latitude,
        "longitude": s.longitude,
        "owner_department": s.owner_department,
        "total_capacity_l": s.total_capacity_l,
        "available_volume_l": s.available_volume_l,
        "sustainable_limit_l_day": s.sustainable_limit_l_day,
        "extracted_today_l": s.extracted_today_l,
        "water_quality_status": s.water_quality_status,
        "operational_status": s.operational_status,
        "accessibility": s.accessibility,
        "verification_status": s.verification_status,
        "last_inspection_at": s.last_inspection_at.isoformat() if s.last_inspection_at else None,
        "stale_flag": s.stale_flag,
        "photo_url": s.photo_url,
        "data_provenance": s.data_provenance,
        "eligible_for_drinking_allocation": (
            s.verification_status == "VERIFIED"
            and s.water_quality_status == "POTABLE"
            and s.operational_status in ("AVAILABLE", "LIMITED", "CRITICAL")
            and (s.available_volume_l or 0.0) > 0
        ),
    }


def _rep_dict(r: CitizenReport, db: Optional[Session] = None, lang: str = "en") -> Dict[str, Any]:
    orig_lang = getattr(r, "original_language", None) or "en"
    tr_desc = r.description
    tr_prov = "original"
    tr_stat = "ORIGINAL"
    if db is not None and lang and lang != orig_lang:
        res = translate_text(
            db,
            text=r.description,
            source_language=orig_lang,
            target_language=lang,
            entity_type="citizen_report",
            entity_id=r.id,
        )
        tr_desc = res["translated_text"]
        tr_prov = res["provider"]
        tr_stat = res["status"]
    return {
        "id": r.id,
        "complaint_code": r.complaint_code,
        "reporter_user_id": r.reporter_user_id,
        "reporter_name_masked": r.reporter_name_masked,
        "reporter_phone_masked": r.reporter_phone_masked,
        "village_id": r.village_id,
        "village_name": r.village_name,
        "district_name": r.district_name,
        "latitude": r.latitude,
        "longitude": r.longitude,
        "category": r.category,
        "affected_households": r.affected_households,
        "estimated_requirement_l": r.estimated_requirement_l,
        "description": r.description,
        "original_language": orig_lang,
        "translated_description": tr_desc,
        "translation_provider": tr_prov,
        "translation_status": tr_stat,
        "photo_url": r.photo_url,
        "status": r.status,
        "rejection_reason": r.rejection_reason,
        "assigned_officer_id": r.assigned_officer_id,
        "is_offline_sync": r.is_offline_sync,
        "duplicate_of_id": r.duplicate_of_id,
        "data_provenance": r.data_provenance,
        "created_at": r.created_at.isoformat(),
        "updated_at": r.updated_at.isoformat(),
    }


# ---------------------------------------------------------------------------
# Languages, Preferences & BHASHINI Inference Endpoints
# ---------------------------------------------------------------------------


@router.get("/languages")
def list_supported_languages():
    return {
        "languages": BHASHINI_LANGUAGES,
        "count": len(BHASHINI_LANGUAGES),
        "default_fallback": "en",
        "bhashini_status": get_bhashini_status(),
    }


@router.patch("/auth/preferences")
def update_user_language_preference(
    payload: PreferencePatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    code = payload.preferred_language.strip().lower()
    if code not in LANGUAGE_MAP:
        raise HTTPException(status_code=400, detail=f"Unsupported language code: {code}")
    current_user.preferred_language = code
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=_role_name(current_user),
            action="USER_LANGUAGE_UPDATED",
            entity_type="user",
            entity_id=current_user.id,
            details={"preferred_language": code},
        )
    )
    db.commit()
    return {"preferred_language": current_user.preferred_language, "language": LANGUAGE_MAP[code]}


@router.post("/bhashini/translate")
def bhashini_translate_endpoint(
    payload: BhashiniTranslateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    return translate_text(
        db,
        text=payload.text,
        source_language=payload.source_language,
        target_language=payload.target_language,
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
    )


@router.post("/bhashini/correct")
def bhashini_correct_translation(
    payload: TranslationCorrectionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FIELD_ROLES)),
):
    rec = save_translation_correction(
        db,
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        source_language=payload.source_language,
        target_language=payload.target_language,
        original_text=payload.original_text,
        corrected_text=payload.corrected_text,
        user=current_user,
    )
    return {
        "id": rec.id,
        "status": rec.status,
        "provider": rec.provider,
        "original_text": rec.original_text,
        "translated_text": rec.translated_text,
    }


@router.get("/translations")
def list_translations(
    entity_type: Optional[str] = None,
    target_language: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    stmt = select(TranslationRecord).order_by(desc(TranslationRecord.updated_at))
    if entity_type:
        stmt = stmt.where(TranslationRecord.entity_type == entity_type)
    if target_language:
        stmt = stmt.where(TranslationRecord.target_language == target_language)
    rows = db.execute(stmt.limit(100)).scalars().all()
    return {
        "items": [
            {
                "id": r.id,
                "entity_type": r.entity_type,
                "entity_id": r.entity_id,
                "source_language": r.source_language,
                "target_language": r.target_language,
                "original_text": r.original_text,
                "translated_text": r.translated_text,
                "provider": r.provider,
                "status": r.status,
            }
            for r in rows
        ]
    }


@router.post("/bhashini/asr")
def bhashini_asr_endpoint(
    payload: BhashiniAsrRequest,
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    return run_bhashini_asr(
        payload.audio_base64,
        source_language=payload.source_language,
        audio_format=payload.audio_format,
        sampling_rate=payload.sampling_rate,
    )


@router.post("/bhashini/extract-complaint")
def extract_complaint_from_transcript(
    text: str = Query(..., min_length=2),
    lang: str = Query(default="mr"),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    return extract_structured_complaint_from_text(text, lang=lang)


@router.post("/bhashini/tts")
def bhashini_tts_endpoint(
    payload: BhashiniTtsRequest,
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    return run_bhashini_tts(payload.text, source_language=payload.source_language, gender=payload.gender)


@router.post("/bhashini/transliterate")
def bhashini_transliterate_endpoint(
    payload: BhashiniTransliterateRequest,
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    return run_bhashini_transliterate(payload.text, source_language=payload.source_language, target_language=payload.target_language)


# ---------------------------------------------------------------------------
# Auth Check & Demo Reset
# ---------------------------------------------------------------------------


@router.get("/auth/me")
def jalsankat_me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "username": current_user.username,
        "full_name": current_user.full_name,
        "email": current_user.email,
        "role": _role_name(current_user),
        "district": current_user.district,
        "preferred_language": current_user.preferred_language,
    }


@router.post("/demo/reset")
def reset_demo_scenario(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES)),
):
    res = ensure_jalsankat_demo_seeded(db, force_reset=True)
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=_role_name(current_user),
            action="JALSANKAT_DEMO_RESET",
            entity_type="system",
            details=res,
        )
    )
    db.commit()
    return {"status": "reset_complete", "demo_label": "DEMO DATA", "seeded": res}


# ---------------------------------------------------------------------------
# Module 1: Citizen Water-Shortage Reporting
# ---------------------------------------------------------------------------


@router.post("/reports", status_code=status.HTTP_201_CREATED)
def create_report(
    payload: CitizenReportCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    rep = submit_citizen_report(
        db,
        user=current_user,
        reporter_name=payload.reporter_name,
        reporter_phone=payload.reporter_phone,
        village_id=payload.village_id,
        village_name=payload.village_name,
        district_name=payload.district_name,
        latitude=payload.latitude,
        longitude=payload.longitude,
        category=payload.category,
        affected_households=payload.affected_households,
        estimated_requirement_l=payload.estimated_requirement_l,
        description=payload.description,
        original_language=payload.original_language,
        photo_url=payload.photo_url,
        is_offline_sync=payload.is_offline_sync,
    )
    return _rep_dict(rep)


@router.post("/reports/sync-offline")
def sync_offline_reports(
    drafts: List[CitizenReportCreate],
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    created = []
    for payload in drafts[:20]:
        rep = submit_citizen_report(
            db,
            user=current_user,
            reporter_name=payload.reporter_name,
            reporter_phone=payload.reporter_phone,
            village_id=payload.village_id,
            village_name=payload.village_name,
            district_name=payload.district_name,
            latitude=payload.latitude,
            longitude=payload.longitude,
            category=payload.category,
            affected_households=payload.affected_households,
            estimated_requirement_l=payload.estimated_requirement_l,
            description=payload.description,
            original_language=payload.original_language,
            photo_url=payload.photo_url,
            is_offline_sync=True,
        )
        created.append(_rep_dict(rep))
    return {"synced_count": len(created), "reports": created}


@router.get("/reports")
def list_reports(
    district: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    lang: str = Query(default="en"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    role = _role_name(current_user)
    stmt = select(CitizenReport).order_by(desc(CitizenReport.created_at))
    if district:
        stmt = stmt.where(CitizenReport.district_name == district)
    if status_filter:
        stmt = stmt.where(CitizenReport.status == status_filter)
    # Citizens see their own submitted reports + verified public status summaries, never private unverified reports of others outside their user_id
    if role == RoleName.CITIZEN_FARMER.value:
        stmt = stmt.where(
            (CitizenReport.reporter_user_id == current_user.id)
            | (CitizenReport.status.in_(["VERIFIED", "IN_PROGRESS", "RESOLVED"]))
        )
    rows = db.execute(stmt.offset(offset).limit(limit)).scalars().all()
    return {"items": [_rep_dict(r, db=db, lang=lang) for r in rows], "count": len(rows), "limit": limit, "offset": offset}


@router.get("/reports/{report_id}")
def get_report(
    report_id: str,
    lang: str = Query(default="en"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    rep = db.execute(select(CitizenReport).where(CitizenReport.id == report_id)).scalar_one_or_none()
    if rep is None:
        raise HTTPException(status_code=404, detail="Complaint report not found")
    role = _role_name(current_user)
    if (
        role == RoleName.CITIZEN_FARMER.value
        and rep.reporter_user_id != current_user.id
        and rep.status not in ("VERIFIED", "IN_PROGRESS", "RESOLVED")
    ):
        raise HTTPException(status_code=403, detail="Unauthorized to view private unverified complaint")
    return _rep_dict(rep, db=db, lang=lang)


@router.patch("/reports/{report_id}/status")
def patch_report_status(
    report_id: str,
    payload: CitizenReportStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FIELD_ROLES)),
):
    try:
        rep = update_citizen_report_status(
            db,
            report_id,
            user=current_user,
            status=payload.status,
            rejection_reason=payload.rejection_reason,
            assigned_officer_id=payload.assigned_officer_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _rep_dict(rep)


# ---------------------------------------------------------------------------
# Module 2: Water Resource Inventory
# ---------------------------------------------------------------------------


@router.post("/water-sources", status_code=status.HTTP_201_CREATED)
def create_water_source(
    payload: WaterSourceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WATER_ROLES, RoleName.FIELD_OFFICER)),
):
    # Enforce rule: unverified or unknown capacity cannot silently become available
    avail = payload.available_volume_l
    if avail is None and payload.operational_status == "AVAILABLE":
        raise HTTPException(status_code=400, detail="Unknown capacity source cannot be marked AVAILABLE.")

    src = ReliefWaterSource(
        source_code=f"JS-SRC-{payload.district_name[:3].upper()}-{uuid.uuid4().hex[:5].upper()}",
        name=payload.name,
        source_type=payload.source_type,
        village_id=payload.village_id,
        district_name=payload.district_name,
        taluka_name=payload.taluka_name,
        latitude=payload.latitude,
        longitude=payload.longitude,
        owner_department=payload.owner_department,
        total_capacity_l=payload.total_capacity_l,
        available_volume_l=avail,
        sustainable_limit_l_day=payload.sustainable_limit_l_day,
        water_quality_status=payload.water_quality_status,
        operational_status=payload.operational_status,
        accessibility=payload.accessibility,
        verification_status=payload.verification_status,
        last_inspection_at=_utcnow() if payload.verification_status == "VERIFIED" else None,
        photo_url=payload.photo_url,
        data_provenance=payload.data_provenance,
    )
    db.add(src)
    db.flush()
    db.add(
        WaterSourceMeasurement(
            source_id=src.id,
            available_volume_l=avail,
            water_quality_status=src.water_quality_status,
            operational_status=src.operational_status,
            measured_by_user_id=current_user.id,
            notes="Initial source registration",
        )
    )
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=_role_name(current_user),
            action="WATER_SOURCE_REGISTERED",
            entity_type="js_water_source",
            entity_id=src.id,
            details={"source_code": src.source_code, "status": src.operational_status},
        )
    )
    db.commit()
    db.refresh(src)
    return _src_dict(src)


@router.get("/water-sources")
def list_water_sources(
    district: Optional[str] = None,
    source_type: Optional[str] = None,
    operational_status: Optional[str] = None,
    verification_status: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    stmt = select(ReliefWaterSource).where(ReliefWaterSource.is_deleted.is_(False))
    if district:
        stmt = stmt.where(ReliefWaterSource.district_name == district)
    if source_type:
        stmt = stmt.where(ReliefWaterSource.source_type == source_type)
    if operational_status:
        stmt = stmt.where(ReliefWaterSource.operational_status == operational_status)
    if verification_status:
        stmt = stmt.where(ReliefWaterSource.verification_status == verification_status)
    rows = db.execute(stmt.order_by(ReliefWaterSource.name)).scalars().all()
    return {"items": [_src_dict(s) for s in rows], "count": len(rows)}


@router.get("/water-sources/map")
def water_sources_geojson(
    district: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    stmt = select(ReliefWaterSource).where(ReliefWaterSource.is_deleted.is_(False))
    if district:
        stmt = stmt.where(ReliefWaterSource.district_name == district)
    rows = db.execute(stmt).scalars().all()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [s.longitude, s.latitude]},
                "properties": _src_dict(s),
            }
            for s in rows
        ],
    }


@router.patch("/water-sources/{source_id}")
def patch_water_source(
    source_id: str,
    payload: WaterSourcePatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WATER_ROLES, RoleName.FIELD_OFFICER)),
):
    src = db.execute(select(ReliefWaterSource).where(ReliefWaterSource.id == source_id)).scalar_one_or_none()
    if src is None:
        raise HTTPException(status_code=404, detail="Water source not found")

    if payload.available_volume_l is not None:
        src.available_volume_l = payload.available_volume_l
    if payload.sustainable_limit_l_day is not None:
        src.sustainable_limit_l_day = payload.sustainable_limit_l_day
    if payload.water_quality_status is not None:
        src.water_quality_status = payload.water_quality_status
    if payload.operational_status is not None:
        if payload.operational_status == "AVAILABLE" and (src.available_volume_l or 0.0) <= 0:
            raise HTTPException(status_code=400, detail="Source with 0 or unknown volume cannot be marked AVAILABLE.")
        src.operational_status = payload.operational_status
    if payload.verification_status is not None:
        src.verification_status = payload.verification_status
        if payload.verification_status == "VERIFIED":
            src.last_inspection_at = _utcnow()
            src.stale_flag = False
    src.updated_at = _utcnow()

    db.add(
        WaterSourceMeasurement(
            source_id=src.id,
            available_volume_l=src.available_volume_l,
            water_quality_status=src.water_quality_status,
            operational_status=src.operational_status,
            measured_by_user_id=current_user.id,
            notes=payload.notes or "Field/officer measurement update",
        )
    )
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=_role_name(current_user),
            action="WATER_SOURCE_UPDATED",
            entity_type="js_water_source",
            entity_id=src.id,
            details={"operational_status": src.operational_status, "verification_status": src.verification_status},
        )
    )
    db.commit()
    db.refresh(src)
    return _src_dict(src)


@router.post("/water-sources/import-csv")
async def import_water_sources_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WATER_ROLES)),
):
    raw = (await file.read()).decode("utf-8", errors="ignore")
    reader = csv.DictReader(io.StringIO(raw))
    imported = 0
    for row in reader:
        name = (row.get("name") or "").strip()
        if not name:
            continue
        src = ReliefWaterSource(
            source_code=f"JS-CSV-{uuid.uuid4().hex[:6].upper()}",
            name=name,
            source_type=(row.get("source_type") or "gov_well").strip(),
            district_name=(row.get("district_name") or "Yavatmal").strip(),
            taluka_name=(row.get("taluka_name") or "").strip(),
            latitude=float(row.get("latitude") or 20.3888),
            longitude=float(row.get("longitude") or 78.1204),
            total_capacity_l=float(row["total_capacity_l"]) if row.get("total_capacity_l") else None,
            available_volume_l=float(row["available_volume_l"]) if row.get("available_volume_l") else None,
            sustainable_limit_l_day=float(row["sustainable_limit_l_day"]) if row.get("sustainable_limit_l_day") else None,
            water_quality_status=(row.get("water_quality_status") or "UNTESTED").strip(),
            operational_status=(row.get("operational_status") or "UNVERIFIED").strip(),
            verification_status="PENDING",
            data_provenance="VERIFIED_GOV_CSV",
        )
        db.add(src)
        imported += 1
    db.commit()
    return {"imported": imported, "note": "Imported sources start as PENDING verification before allocation eligibility."}


# ---------------------------------------------------------------------------
# Module 3: Village Demand Management
# ---------------------------------------------------------------------------


@router.get("/villages")
def list_villages(
    district: Optional[str] = None,
    lang: str = Query(default="en"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    stmt = (
        select(ReliefVillage, VillageWaterDemand)
        .join(VillageWaterDemand, ReliefVillage.id == VillageWaterDemand.village_id)
        .where(ReliefVillage.is_deleted.is_(False))
    )
    if district:
        stmt = stmt.where(ReliefVillage.district_name == district)
    rows = db.execute(stmt.order_by(desc(VillageWaterDemand.vulnerability_score))).all()
    items = []
    for v, d in rows:
        rec = build_multilingual_ai_recommendation(
            db,
            village_name=v.name,
            village_code=v.village_code,
            priority_level=d.priority_level,
            deficit_l=d.water_deficit_l,
            coverage_pct=d.coverage_pct,
            lang=lang,
        )
        items.append({
            "id": v.id,
            "village_code": v.village_code,
            "name": v.name,
            "taluka_name": v.taluka_name,
            "district_name": v.district_name,
            "latitude": v.latitude,
            "longitude": v.longitude,
            "population": v.population,
            "households": v.households,
            "vulnerable_households": v.vulnerable_households,
            "livestock_count": v.livestock_count,
            "agricultural_area_ha": v.agricultural_area_ha,
            "tanker_accessible": v.tanker_accessible,
            "alternative_sources_count": v.alternative_sources_count,
            "data_provenance": v.data_provenance,
            "ai_recommendation": rec["text"],
            "ai_recommendation_original_en": rec["original_en"],
            "ai_recommendation_provider": rec["provider"],
            "demand": {
                "lpcd_norm": d.lpcd_norm,
                "livestock_lpcd": d.livestock_lpcd,
                "drinking_demand_l_day": d.drinking_demand_l_day,
                "livestock_demand_l_day": d.livestock_demand_l_day,
                "agricultural_demand_l_day": d.agricultural_demand_l_day,
                "total_essential_demand_l_day": d.total_essential_demand_l_day,
                "verified_available_supply_l": d.verified_available_supply_l,
                "existing_storage_l": d.existing_storage_l,
                "delivered_today_l": d.delivered_today_l,
                "water_deficit_l": d.water_deficit_l,
                "coverage_pct": d.coverage_pct,
                "shortage_duration_days": d.shortage_duration_days,
                "vulnerability_score": d.vulnerability_score,
                "priority_level": d.priority_level,
                "priority_reasons": d.priority_reasons,
                "assumptions_json": d.assumptions_json,
                "last_verified_at": d.last_verified_at.isoformat() if d.last_verified_at else None,
            },
        })
    return {"items": items, "count": len(items)}


@router.get("/villages/{village_id}/demand")
def get_village_demand(
    village_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    row = db.execute(
        select(ReliefVillage, VillageWaterDemand)
        .join(VillageWaterDemand, ReliefVillage.id == VillageWaterDemand.village_id)
        .where(ReliefVillage.id == village_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Village not found")
    v, d = row
    return {
        "village_id": v.id,
        "village_name": v.name,
        "district_name": v.district_name,
        "lpcd_norm": d.lpcd_norm,
        "total_essential_demand_l_day": d.total_essential_demand_l_day,
        "verified_available_supply_l": d.verified_available_supply_l,
        "water_deficit_l": d.water_deficit_l,
        "coverage_pct": d.coverage_pct,
        "vulnerability_score": d.vulnerability_score,
        "priority_level": d.priority_level,
        "priority_reasons": d.priority_reasons,
        "assumptions_json": d.assumptions_json,
    }


@router.post("/villages/{village_id}/demand")
def update_village_demand(
    village_id: str,
    payload: VillageDemandUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES, RoleName.WATER_RESOURCE_OFFICER, RoleName.FIELD_OFFICER)),
):
    row = db.execute(
        select(ReliefVillage, VillageWaterDemand)
        .join(VillageWaterDemand, ReliefVillage.id == VillageWaterDemand.village_id)
        .where(ReliefVillage.id == village_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Village demand record not found")
    v, d = row
    if payload.lpcd_norm is not None:
        d.lpcd_norm = payload.lpcd_norm
    if payload.livestock_lpcd is not None:
        d.livestock_lpcd = payload.livestock_lpcd
    if payload.verified_available_supply_l is not None:
        d.verified_available_supply_l = payload.verified_available_supply_l
    if payload.existing_storage_l is not None:
        d.existing_storage_l = payload.existing_storage_l
    if payload.shortage_duration_days is not None:
        d.shortage_duration_days = payload.shortage_duration_days
    d.last_verified_at = _utcnow()
    recalculate_village_demand(v, d)
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=_role_name(current_user),
            action="VILLAGE_DEMAND_RECALCULATED",
            entity_type="js_village_demand",
            entity_id=v.id,
            details={"lpcd_norm": d.lpcd_norm, "deficit_l": d.water_deficit_l, "reason": payload.reason},
        )
    )
    db.commit()
    db.refresh(d)
    return {
        "village_id": v.id,
        "village_name": v.name,
        "total_essential_demand_l_day": d.total_essential_demand_l_day,
        "verified_available_supply_l": d.verified_available_supply_l,
        "water_deficit_l": d.water_deficit_l,
        "coverage_pct": d.coverage_pct,
        "vulnerability_score": d.vulnerability_score,
        "priority_level": d.priority_level,
        "priority_reasons": d.priority_reasons,
    }


# ---------------------------------------------------------------------------
# Module 4: Intelligent Water Allocation Engine (Google OR-Tools)
# ---------------------------------------------------------------------------


def _serialize_plan(db: Session, plan: AllocationPlan) -> Dict[str, Any]:
    villages = {v.id: v for v in db.execute(select(ReliefVillage)).scalars().all()}
    sources = {s.id: s for s in db.execute(select(ReliefWaterSource)).scalars().all()}
    return {
        "id": plan.id,
        "allocation_code": plan.allocation_code,
        "district_name": plan.district_name,
        "status": plan.status,
        "solver_engine": plan.solver_engine,
        "total_essential_demand_l": plan.total_essential_demand_l,
        "total_allocated_l": plan.total_allocated_l,
        "unresolved_shortage_l": plan.unresolved_shortage_l,
        "total_distance_km": plan.total_distance_km,
        "notes": plan.notes,
        "override_reason": plan.override_reason,
        "approved_at": plan.approved_at.isoformat() if plan.approved_at else None,
        "created_at": plan.created_at.isoformat(),
        "items": [
            {
                "id": it.id,
                "village_id": it.village_id,
                "village_name": villages[it.village_id].name if it.village_id in villages else it.village_id,
                "source_id": it.source_id,
                "source_name": sources[it.source_id].name if it.source_id in sources else it.source_id,
                "allocated_l": it.allocated_l,
                "remaining_shortage_l": it.remaining_shortage_l,
                "distance_km": it.distance_km,
                "tankers_required": it.tankers_required,
                "priority_rank": it.priority_rank,
                "explanation": it.explanation,
            }
            for it in plan.items
        ],
    }


@router.post("/allocations/optimize")
def optimize_allocation(
    payload: OptimizeAllocationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES, RoleName.WATER_RESOURCE_OFFICER)),
):
    plan = run_water_allocation_optimization(
        db,
        district_name=payload.district_name,
        user=current_user,
        tanker_capacity_l=payload.tanker_capacity_l,
    )
    return _serialize_plan(db, plan)


@router.get("/allocations")
def list_allocations(
    district: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    stmt = select(AllocationPlan).order_by(desc(AllocationPlan.created_at))
    if district:
        stmt = stmt.where(AllocationPlan.district_name == district)
    plans = db.execute(stmt.limit(20)).scalars().all()
    return {"items": [_serialize_plan(db, p) for p in plans]}


@router.get("/allocations/{allocation_id}")
def get_allocation(
    allocation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    plan = db.execute(select(AllocationPlan).where(AllocationPlan.id == allocation_id)).scalar_one_or_none()
    if plan is None:
        raise HTTPException(status_code=404, detail="Allocation plan not found")
    return _serialize_plan(db, plan)


@router.post("/allocations/{allocation_id}/approve")
def approve_allocation(
    allocation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES)),
):
    plan = db.execute(select(AllocationPlan).where(AllocationPlan.id == allocation_id)).scalar_one_or_none()
    if plan is None:
        raise HTTPException(status_code=404, detail="Allocation plan not found")
    plan.status = "APPROVED"
    plan.approved_by_user_id = current_user.id
    plan.approved_at = _utcnow()
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=_role_name(current_user),
            action="ALLOCATION_PLAN_APPROVED",
            entity_type="js_allocation",
            entity_id=plan.id,
            details={"allocation_code": plan.allocation_code, "total_allocated_l": plan.total_allocated_l},
        )
    )
    db.commit()
    db.refresh(plan)
    return _serialize_plan(db, plan)


@router.post("/allocations/{allocation_id}/override")
def override_allocation(
    allocation_id: str,
    payload: AllocationOverrideRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES)),
):
    plan = db.execute(select(AllocationPlan).where(AllocationPlan.id == allocation_id)).scalar_one_or_none()
    if plan is None:
        raise HTTPException(status_code=404, detail="Allocation plan not found")
    plan.status = payload.status
    plan.override_reason = payload.override_reason
    plan.approved_by_user_id = current_user.id
    plan.approved_at = _utcnow()
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=_role_name(current_user),
            action="ALLOCATION_PLAN_OVERRIDDEN",
            entity_type="js_allocation",
            entity_id=plan.id,
            details={"reason": payload.override_reason, "status": payload.status},
        )
    )
    db.commit()
    db.refresh(plan)
    return _serialize_plan(db, plan)


# ---------------------------------------------------------------------------
# Module 5: Smart Tanker Management & Delivery Verification
# ---------------------------------------------------------------------------


@router.get("/tankers")
def list_tankers(
    district: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    stmt = select(Tanker)
    if district:
        stmt = stmt.where(Tanker.district_name == district)
    rows = db.execute(stmt).scalars().all()
    return {
        "items": [
            {
                "id": t.id,
                "registration_no": t.registration_no,
                "capacity_l": t.capacity_l,
                "district_name": t.district_name,
                "operator_user_id": t.operator_user_id,
                "operator_name": t.operator_name,
                "operator_phone": t.operator_phone,
                "current_lat": t.current_lat,
                "current_lon": t.current_lon,
                "is_available": t.is_available,
                "operational_status": t.operational_status,
                "gps_mode": t.gps_mode,
                "data_provenance": t.data_provenance,
            }
            for t in rows
        ]
    }


@router.post("/tanker-trips", status_code=status.HTTP_201_CREATED)
def create_tanker_trip(
    payload: TankerTripCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES, RoleName.WATER_RESOURCE_OFFICER)),
):
    tanker = db.execute(select(Tanker).where(Tanker.id == payload.tanker_id)).scalar_one_or_none()
    if tanker is None:
        raise HTTPException(status_code=404, detail="Tanker not found")
    if payload.planned_quantity_l > tanker.capacity_l:
        raise HTTPException(status_code=400, detail=f"Planned quantity exceeds tanker capacity ({tanker.capacity_l} L).")

    src = db.execute(select(ReliefWaterSource).where(ReliefWaterSource.id == payload.source_id)).scalar_one_or_none()
    vil = db.execute(select(ReliefVillage).where(ReliefVillage.id == payload.village_id)).scalar_one_or_none()
    if src is None or vil is None:
        raise HTTPException(status_code=404, detail="Source or Village not found")
    if src.verification_status != "VERIFIED" or src.operational_status in ("DRY", "DAMAGED", "UNDER_REPAIR", "UNVERIFIED"):
        raise HTTPException(status_code=400, detail="Cannot dispatch tanker from unverified, dry, or damaged water source.")
    if src.water_quality_status != "POTABLE":
        raise HTTPException(status_code=400, detail="Source is not certified POTABLE for drinking-water dispatch.")

    if payload.allocation_id:
        plan = db.execute(select(AllocationPlan).where(AllocationPlan.id == payload.allocation_id)).scalar_one_or_none()
        if plan and plan.status not in ("APPROVED", "EXECUTED", "OVERRIDDEN"):
            raise HTTPException(status_code=400, detail="Allocation plan must be APPROVED before tanker dispatch.")

    dist_km = haversine_km(src.latitude, src.longitude, vil.latitude, vil.longitude)
    trip = TankerTrip(
        trip_code=f"JS-TRP-{vil.district_name[:3].upper()}-{uuid.uuid4().hex[:5].upper()}",
        allocation_id=payload.allocation_id,
        tanker_id=tanker.id,
        source_id=src.id,
        village_id=vil.id,
        district_name=vil.district_name,
        planned_quantity_l=payload.planned_quantity_l,
        distance_km=dist_km,
        status="ASSIGNED",
        gps_lat=tanker.current_lat,
        gps_lon=tanker.current_lon,
        dispatched_at=_utcnow(),
    )
    tanker.is_available = False
    db.add(trip)
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=_role_name(current_user),
            action="TANKER_TRIP_DISPATCHED",
            entity_type="js_tanker_trip",
            entity_id=trip.id,
            details={"trip_code": trip.trip_code, "tanker": tanker.registration_no, "village": vil.name},
        )
    )
    db.commit()
    db.refresh(trip)
    return {
        "id": trip.id,
        "trip_code": trip.trip_code,
        "status": trip.status,
        "planned_quantity_l": trip.planned_quantity_l,
        "distance_km": trip.distance_km,
    }


@router.get("/tanker-trips")
def list_tanker_trips(
    district: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    stmt = select(TankerTrip).order_by(desc(TankerTrip.created_at))
    if district:
        stmt = stmt.where(TankerTrip.district_name == district)
    trips = db.execute(stmt.limit(100)).scalars().all()
    tankers = {t.id: t for t in db.execute(select(Tanker)).scalars().all()}
    sources = {s.id: s for s in db.execute(select(ReliefWaterSource)).scalars().all()}
    villages = {v.id: v for v in db.execute(select(ReliefVillage)).scalars().all()}
    return {
        "items": [
            {
                "id": tr.id,
                "trip_code": tr.trip_code,
                "allocation_id": tr.allocation_id,
                "tanker_id": tr.tanker_id,
                "tanker_reg": tankers[tr.tanker_id].registration_no if tr.tanker_id in tankers else tr.tanker_id,
                "tanker_capacity_l": tankers[tr.tanker_id].capacity_l if tr.tanker_id in tankers else 10000.0,
                "source_id": tr.source_id,
                "source_name": sources[tr.source_id].name if tr.source_id in sources else tr.source_id,
                "source_lat": sources[tr.source_id].latitude if tr.source_id in sources else None,
                "source_lon": sources[tr.source_id].longitude if tr.source_id in sources else None,
                "village_id": tr.village_id,
                "village_name": villages[tr.village_id].name if tr.village_id in villages else tr.village_id,
                "village_lat": villages[tr.village_id].latitude if tr.village_id in villages else None,
                "village_lon": villages[tr.village_id].longitude if tr.village_id in villages else None,
                "district_name": tr.district_name,
                "planned_quantity_l": tr.planned_quantity_l,
                "loaded_quantity_l": tr.loaded_quantity_l,
                "delivered_quantity_l": tr.delivered_quantity_l,
                "quantity_mismatch_flag": tr.quantity_mismatch_flag,
                "distance_km": tr.distance_km,
                "status": tr.status,
                "gps_lat": tr.gps_lat,
                "gps_lon": tr.gps_lon,
                "gps_mode": tankers[tr.tanker_id].gps_mode if tr.tanker_id in tankers else "SIMULATED_DEMO",
                "evidence_photo_url": tr.evidence_photo_url,
                "delivered_at": tr.delivered_at.isoformat() if tr.delivered_at else None,
                "verified_at": tr.verified_at.isoformat() if tr.verified_at else None,
                "created_at": tr.created_at.isoformat(),
            }
            for tr in trips
        ]
    }


@router.patch("/tanker-trips/{trip_id}/status")
def update_trip_status(
    trip_id: str,
    payload: TankerTripStatusPatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*TANKER_ROLES)),
):
    trip = db.execute(select(TankerTrip).where(TankerTrip.id == trip_id)).scalar_one_or_none()
    if trip is None:
        raise HTTPException(status_code=404, detail="Tanker trip not found")
    if payload.status == "VERIFIED":
        raise HTTPException(status_code=400, detail="Use POST /tanker-trips/{id}/verify for official verification.")

    tanker = db.execute(select(Tanker).where(Tanker.id == trip.tanker_id)).scalar_one_or_none()
    if payload.loaded_quantity_l is not None:
        if tanker and payload.loaded_quantity_l > tanker.capacity_l * 1.05:
            raise HTTPException(status_code=400, detail="Loaded quantity exceeds tanker capacity.")
        trip.loaded_quantity_l = payload.loaded_quantity_l
    if payload.delivered_quantity_l is not None:
        if tanker and payload.delivered_quantity_l > tanker.capacity_l * 1.05:
            raise HTTPException(status_code=400, detail="Delivered quantity exceeds tanker capacity.")
        trip.delivered_quantity_l = payload.delivered_quantity_l
    if payload.gps_lat is not None and payload.gps_lon is not None:
        trip.gps_lat = payload.gps_lat
        trip.gps_lon = payload.gps_lon
        if tanker:
            tanker.current_lat = payload.gps_lat
            tanker.current_lon = payload.gps_lon
    if payload.evidence_photo_url:
        trip.evidence_photo_url = payload.evidence_photo_url
    trip.status = payload.status
    if payload.status == "DELIVERED":
        trip.delivered_at = _utcnow()
    if payload.status in ("CANCELLED", "FAILED") and tanker:
        tanker.is_available = True

    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=_role_name(current_user),
            action=f"TANKER_TRIP_{payload.status}",
            entity_type="js_tanker_trip",
            entity_id=trip.id,
            details={"loaded": trip.loaded_quantity_l, "delivered": trip.delivered_quantity_l},
        )
    )
    db.commit()
    db.refresh(trip)
    return {"id": trip.id, "trip_code": trip.trip_code, "status": trip.status}


@router.post("/tanker-trips/{trip_id}/verify")
def verify_trip_delivery(
    trip_id: str,
    payload: TankerDeliveryVerifyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FIELD_ROLES)),
):
    try:
        trip = verify_tanker_delivery(
            db,
            trip_id,
            user=current_user,
            verified_quantity_l=payload.verified_quantity_l,
            gps_lat=payload.gps_lat,
            gps_lon=payload.gps_lon,
            evidence_photo_url=payload.evidence_photo_url,
            remarks=payload.remarks,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "id": trip.id,
        "trip_code": trip.trip_code,
        "status": trip.status,
        "delivered_quantity_l": trip.delivered_quantity_l,
        "quantity_mismatch_flag": trip.quantity_mismatch_flag,
        "verified_at": trip.verified_at.isoformat() if trip.verified_at else None,
    }


# ---------------------------------------------------------------------------
# Module 6: Field Officer Tasks & Inspections
# ---------------------------------------------------------------------------


@router.get("/field-tasks")
def list_field_tasks(
    district: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FIELD_ROLES)),
):
    stmt = select(ReliefFieldTask).order_by(desc(ReliefFieldTask.created_at))
    if district:
        stmt = stmt.where(ReliefFieldTask.district_name == district)
    tasks = db.execute(stmt).scalars().all()
    reports_map: Dict[str, List[Dict[str, Any]]] = {}
    for fr in db.execute(select(ReliefFieldReport).order_by(desc(ReliefFieldReport.submitted_at))).scalars().all():
        reports_map.setdefault(fr.task_id, []).append(
            {
                "id": fr.id,
                "observations": fr.observations,
                "gps_lat": fr.gps_lat,
                "gps_lon": fr.gps_lon,
                "photo_url": fr.photo_url,
                "is_emergency": fr.is_emergency,
                "submitted_at": fr.submitted_at.isoformat(),
            }
        )
    return {
        "items": [
            {
                "id": t.id,
                "task_code": t.task_code,
                "assigned_officer_id": t.assigned_officer_id,
                "village_id": t.village_id,
                "report_id": t.report_id,
                "source_id": t.source_id,
                "district_name": t.district_name,
                "latitude": t.latitude,
                "longitude": t.longitude,
                "task_category": t.task_category,
                "priority": t.priority,
                "description": t.description,
                "status": t.status,
                "before_photo_url": t.before_photo_url,
                "after_photo_url": t.after_photo_url,
                "obstacles_notes": t.obstacles_notes,
                "additional_resources_req": t.additional_resources_req,
                "reports": reports_map.get(t.id, []),
                "created_at": t.created_at.isoformat(),
            }
            for t in tasks
        ]
    }


@router.post("/field-tasks", status_code=status.HTTP_201_CREATED)
def create_field_task(
    payload: FieldTaskCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES, RoleName.WATER_RESOURCE_OFFICER)),
):
    tsk = ReliefFieldTask(
        task_code=f"JS-TSK-{uuid.uuid4().hex[:5].upper()}",
        assigned_officer_id=payload.assigned_officer_id,
        village_id=payload.village_id,
        report_id=payload.report_id,
        source_id=payload.source_id,
        district_name=payload.district_name,
        latitude=payload.latitude,
        longitude=payload.longitude,
        task_category=payload.task_category,
        priority=payload.priority,
        description=payload.description,
        status="ASSIGNED",
    )
    db.add(tsk)
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=_role_name(current_user),
            action="FIELD_TASK_CREATED",
            entity_type="js_field_task",
            entity_id=tsk.id,
            details={"task_code": tsk.task_code, "category": tsk.task_category},
        )
    )
    db.commit()
    db.refresh(tsk)
    return {"id": tsk.id, "task_code": tsk.task_code, "status": tsk.status}


@router.patch("/field-tasks/{task_id}/status")
def update_field_task_status(
    task_id: str,
    payload: FieldTaskStatusPatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FIELD_ROLES)),
):
    tsk = db.execute(select(ReliefFieldTask).where(ReliefFieldTask.id == task_id)).scalar_one_or_none()
    if tsk is None:
        raise HTTPException(status_code=404, detail="Field task not found")
    tsk.status = payload.status
    if payload.obstacles_notes:
        tsk.obstacles_notes = payload.obstacles_notes
    if payload.additional_resources_req:
        tsk.additional_resources_req = payload.additional_resources_req
    if payload.before_photo_url:
        tsk.before_photo_url = payload.before_photo_url
    if payload.after_photo_url:
        tsk.after_photo_url = payload.after_photo_url
    tsk.updated_at = _utcnow()
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=_role_name(current_user),
            action=f"FIELD_TASK_{payload.status}",
            entity_type="js_field_task",
            entity_id=tsk.id,
            details={"task_code": tsk.task_code},
        )
    )
    db.commit()
    return {"id": tsk.id, "task_code": tsk.task_code, "status": tsk.status}


@router.post("/field-tasks/{task_id}/reports", status_code=status.HTTP_201_CREATED)
def submit_field_task_report(
    task_id: str,
    payload: FieldTaskReportCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FIELD_ROLES)),
):
    tsk = db.execute(select(ReliefFieldTask).where(ReliefFieldTask.id == task_id)).scalar_one_or_none()
    if tsk is None:
        raise HTTPException(status_code=404, detail="Field task not found")

    fr = ReliefFieldReport(
        task_id=tsk.id,
        officer_user_id=current_user.id,
        observations=payload.observations,
        gps_lat=payload.gps_lat,
        gps_lon=payload.gps_lon,
        photo_url=payload.photo_url,
        is_emergency=payload.is_emergency,
    )
    db.add(fr)
    tsk.status = "COMPLETED"
    tsk.updated_at = _utcnow()

    if payload.is_emergency:
        db.add(
            ReliefAlert(
                alert_code=f"JS-ALT-FLD-{uuid.uuid4().hex[:5].upper()}",
                severity="CRITICAL",
                trigger_rule="FIELD_OFFICER_EMERGENCY",
                location_label=f"Task {tsk.task_code} ({tsk.district_name})",
                district_name=tsk.district_name,
                reason_en=f"Emergency flagged by field officer: {payload.observations[:160]}",
                triggering_measurement="Field Inspection Escalation",
                recommended_action="Immediate administrative intervention & water diversion review.",
                assigned_authority="district_administrator",
                status="ACTIVE",
            )
        )

    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=_role_name(current_user),
            action="FIELD_REPORT_SUBMITTED",
            entity_type="js_field_task",
            entity_id=tsk.id,
            details={"is_emergency": payload.is_emergency},
        )
    )
    db.commit()
    return {"id": fr.id, "task_id": tsk.id, "status": tsk.status}


# ---------------------------------------------------------------------------
# Module 7: Water Source Restoration Projects
# ---------------------------------------------------------------------------


@router.get("/restoration-projects")
def list_restorations(
    district: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    stmt = select(RestorationProject).order_by(desc(RestorationProject.priority_score))
    if district:
        stmt = stmt.where(RestorationProject.district_name == district)
    rows = db.execute(stmt).scalars().all()
    return {
        "items": [
            {
                "id": rp.id,
                "project_code": rp.project_code,
                "source_id": rp.source_id,
                "district_name": rp.district_name,
                "location_name": rp.location_name,
                "issue_type": rp.issue_type,
                "condition_assessment": rp.condition_assessment,
                "proposed_intervention": rp.proposed_intervention,
                "estimated_cost_inr": rp.estimated_cost_inr,
                "estimated_capacity_gain_l": rp.estimated_capacity_gain_l,
                "verified_recovered_capacity_l": rp.verified_recovered_capacity_l,
                "priority_score": rp.priority_score,
                "department": rp.department,
                "contractor_team": rp.contractor_team,
                "status": rp.status,
                "progress_pct": rp.progress_pct,
                "before_evidence_url": rp.before_evidence_url,
                "after_evidence_url": rp.after_evidence_url,
                "start_date": rp.start_date,
                "expected_completion_date": rp.expected_completion_date,
                "data_provenance": rp.data_provenance,
            }
            for rp in rows
        ]
    }


@router.post("/restoration-projects", status_code=status.HTTP_201_CREATED)
def create_restoration(
    payload: RestorationProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WATER_ROLES, RoleName.FIELD_OFFICER)),
):
    rp = RestorationProject(
        project_code=f"JS-RST-{payload.district_name[:3].upper()}-{uuid.uuid4().hex[:5].upper()}",
        source_id=payload.source_id,
        district_name=payload.district_name,
        location_name=payload.location_name,
        issue_type=payload.issue_type,
        condition_assessment=payload.condition_assessment,
        proposed_intervention=payload.proposed_intervention,
        estimated_cost_inr=payload.estimated_cost_inr,
        estimated_capacity_gain_l=payload.estimated_capacity_gain_l,
        verified_recovered_capacity_l=None,  # Strict constraint: NEVER claim recovered capacity before verification
        priority_score=payload.priority_score,
        department=payload.department,
        status="PROPOSED",
        data_provenance="FIELD_VERIFIED",
    )
    db.add(rp)
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=_role_name(current_user),
            action="RESTORATION_PROJECT_CREATED",
            entity_type="js_restoration",
            entity_id=rp.id,
            details={"project_code": rp.project_code},
        )
    )
    db.commit()
    db.refresh(rp)
    return {"id": rp.id, "project_code": rp.project_code, "status": rp.status}


@router.patch("/restoration-projects/{project_id}")
def patch_restoration(
    project_id: str,
    payload: RestorationProjectPatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WATER_ROLES, RoleName.FIELD_OFFICER)),
):
    rp = db.execute(select(RestorationProject).where(RestorationProject.id == project_id)).scalar_one_or_none()
    if rp is None:
        raise HTTPException(status_code=404, detail="Restoration project not found")
    if payload.verified_recovered_capacity_l is not None and (payload.status or rp.status) != "VERIFIED":
        raise HTTPException(
            status_code=400,
            detail="Verified recovered water capacity can only be recorded when restoration status is VERIFIED.",
        )
    if payload.status is not None:
        rp.status = payload.status
    if payload.progress_pct is not None:
        rp.progress_pct = payload.progress_pct
    if payload.contractor_team is not None:
        rp.contractor_team = payload.contractor_team
    if payload.before_evidence_url is not None:
        rp.before_evidence_url = payload.before_evidence_url
    if payload.after_evidence_url is not None:
        rp.after_evidence_url = payload.after_evidence_url
    if payload.verified_recovered_capacity_l is not None:
        rp.verified_recovered_capacity_l = payload.verified_recovered_capacity_l
    rp.updated_at = _utcnow()
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=_role_name(current_user),
            action="RESTORATION_PROJECT_UPDATED",
            entity_type="js_restoration",
            entity_id=rp.id,
            details={"status": rp.status, "verified_capacity": rp.verified_recovered_capacity_l},
        )
    )
    db.commit()
    db.refresh(rp)
    return {
        "id": rp.id,
        "project_code": rp.project_code,
        "status": rp.status,
        "progress_pct": rp.progress_pct,
        "verified_recovered_capacity_l": rp.verified_recovered_capacity_l,
    }


# ---------------------------------------------------------------------------
# Module 8 & 9: Rule-Based Alerts, Dashboard Impact KPIs & Exports
# ---------------------------------------------------------------------------


@router.get("/alerts")
def list_alerts(
    district: Optional[str] = None,
    lang: str = Query(default="en"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    stmt = select(ReliefAlert).order_by(desc(ReliefAlert.created_at))
    if district:
        stmt = stmt.where(ReliefAlert.district_name == district)
    rows = db.execute(stmt).scalars().all()
    items = []
    for a in rows:
        if lang == "mr" and a.reason_mr:
            reason_txt = a.reason_mr
        elif lang == "hi" and a.reason_hi:
            reason_txt = a.reason_hi
        elif lang != "en":
            reason_txt = translate_text(
                db,
                text=a.reason_en,
                source_language="en",
                target_language=lang,
                entity_type="relief_alert",
                entity_id=a.id,
            )["translated_text"]
        else:
            reason_txt = a.reason_en
        items.append({
            "id": a.id,
            "alert_code": a.alert_code,
            "severity": a.severity,
            "trigger_rule": a.trigger_rule,
            "location_label": a.location_label,
            "district_name": a.district_name,
            "reason": reason_txt,
            "reason_en": a.reason_en,
            "reason_mr": a.reason_mr,
            "reason_hi": a.reason_hi,
            "triggering_measurement": a.triggering_measurement,
            "recommended_action": a.recommended_action,
            "assigned_authority": a.assigned_authority,
            "status": a.status,
            "created_at": a.created_at.isoformat(),
            "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
            "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
        })
    return {"items": items}


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert(
    alert_id: str,
    resolve: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FIELD_ROLES)),
):
    al = db.execute(select(ReliefAlert).where(ReliefAlert.id == alert_id)).scalar_one_or_none()
    if al is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    if resolve:
        al.status = "RESOLVED"
        al.resolved_at = _utcnow()
    else:
        al.status = "ACKNOWLEDGED"
        al.acknowledged_by_user_id = current_user.id
        al.acknowledged_at = _utcnow()
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role=_role_name(current_user),
            action="JALSANKAT_ALERT_" + al.status,
            entity_type="js_alert",
            entity_id=al.id,
        )
    )
    db.commit()
    return {"id": al.id, "status": al.status}


@router.get("/dashboard/summary")
def dashboard_summary(
    district: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    return compute_dashboard_summary(db, district_name=district)


@router.get("/dashboard/water-balance")
def dashboard_water_balance(
    district: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    s = compute_dashboard_summary(db, district_name=district)
    return {"village_balance": s["village_balance"], "source_availability": s["source_availability"]}


@router.get("/dashboard/impact")
def dashboard_impact(
    district: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    s = compute_dashboard_summary(db, district_name=district)
    audits = db.execute(
        select(AuditLog).order_by(desc(AuditLog.created_at)).limit(40)
    ).scalars().all()
    officers = db.execute(select(User)).scalars().all()
    return {
        "summary": s,
        "audit_logs": [
            {
                "id": a.id,
                "actor_role": a.actor_role,
                "action": a.action,
                "entity_type": a.entity_type,
                "details": a.details,
                "created_at": a.created_at.isoformat(),
            }
            for a in audits
        ],
        "officers": [
            {"id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role.name if u.role else "", "district": u.district}
            for u in officers
        ],
    }


@router.get("/exports/report.csv")
def export_csv(
    district: Optional[str] = None,
    lang: str = Query(default="en"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES, RoleName.WATER_RESOURCE_OFFICER, RoleName.FIELD_OFFICER)),
):
    data = export_jalsankat_csv(db, district_name=district, lang=lang)
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="jalsankat_report_{lang}.csv"'},
    )


@router.get("/exports/report.pdf")
def export_pdf(
    district: Optional[str] = None,
    lang: str = Query(default="en"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES, RoleName.WATER_RESOURCE_OFFICER, RoleName.FIELD_OFFICER)),
):
    data = export_jalsankat_pdf(db, district_name=district, lang=lang)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="jalsankat_report_{lang}.pdf"'},
    )


@router.get("/exports/receipt.pdf")
def export_receipt_pdf(
    kind: str = Query(..., pattern="^(complaint|trip)$"),
    id: str = Query(...),
    lang: str = Query(default="en"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_JS_ROLES)),
):
    try:
        data = export_jalsankat_receipt_pdf(db, kind=kind, item_id=id, lang=lang)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="jalsankat_{kind}_receipt_{lang}.pdf"'},
    )
