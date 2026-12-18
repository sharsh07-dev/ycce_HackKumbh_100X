"""Normalized SQLAlchemy 2.0 ORM models for JalSankat Response OS (Drought Relief & Water Coordination)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, List, Optional
import uuid

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# 1. Villages & Demand Assessments
# ---------------------------------------------------------------------------


class ReliefVillage(Base):
    __tablename__ = "js_villages"
    __table_args__ = (Index("ix_js_vil_dist_tal", "district_name", "taluka_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    village_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    taluka_name: Mapped[str] = mapped_column(String(100), nullable=False)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    population: Mapped[int] = mapped_column(Integer, default=1200)
    households: Mapped[int] = mapped_column(Integer, default=260)
    vulnerable_households: Mapped[int] = mapped_column(Integer, default=35)
    livestock_count: Mapped[int] = mapped_column(Integer, default=180)
    agricultural_area_ha: Mapped[float] = mapped_column(Float, default=120.0)
    tanker_accessible: Mapped[bool] = mapped_column(Boolean, default=True)
    alternative_sources_count: Mapped[int] = mapped_column(Integer, default=1)
    data_provenance: Mapped[str] = mapped_column(String(32), default="DEMO_SAMPLE")  # VERIFIED_GOV | FIELD_VERIFIED | DEMO_SAMPLE
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class VillageWaterDemand(Base):
    __tablename__ = "js_village_water_demands"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    village_id: Mapped[str] = mapped_column(ForeignKey("js_villages.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    lpcd_norm: Mapped[float] = mapped_column(Float, default=55.0)  # Configurable official norm (e.g., 55 LPCD JJM or 40 LPCD emergency)
    livestock_lpcd: Mapped[float] = mapped_column(Float, default=30.0)
    drinking_demand_l_day: Mapped[float] = mapped_column(Float, default=0.0)
    livestock_demand_l_day: Mapped[float] = mapped_column(Float, default=0.0)
    agricultural_demand_l_day: Mapped[float] = mapped_column(Float, default=0.0)
    total_essential_demand_l_day: Mapped[float] = mapped_column(Float, default=0.0)
    verified_available_supply_l: Mapped[float] = mapped_column(Float, default=0.0)
    existing_storage_l: Mapped[float] = mapped_column(Float, default=0.0)
    delivered_today_l: Mapped[float] = mapped_column(Float, default=0.0)
    water_deficit_l: Mapped[float] = mapped_column(Float, default=0.0)
    coverage_pct: Mapped[float] = mapped_column(Float, default=0.0)
    shortage_duration_days: Mapped[int] = mapped_column(Integer, default=7)
    vulnerability_score: Mapped[float] = mapped_column(Float, default=0.0)
    priority_level: Mapped[str] = mapped_column(String(24), default="HIGH", index=True)  # CRITICAL | HIGH | MODERATE | LOW
    priority_reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    assumptions_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    data_provenance: Mapped[str] = mapped_column(String(32), default="DEMO_SAMPLE")
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------------------
# 2. Geospatial Water Source Inventory & Historical Measurements
# ---------------------------------------------------------------------------


class ReliefWaterSource(Base):
    __tablename__ = "js_water_sources"
    __table_args__ = (Index("ix_js_src_dist_stat", "district_name", "operational_status", "verification_status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    source_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    # gov_well | public_borewell | authorized_private_well | village_pond | lake | reservoir | storage_tank | treatment_facility | filling_station | supply_infra
    village_id: Mapped[Optional[str]] = mapped_column(ForeignKey("js_villages.id", ondelete="SET NULL"), nullable=True, index=True)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    taluka_name: Mapped[str] = mapped_column(String(100), default="")
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    owner_department: Mapped[str] = mapped_column(String(120), default="District Water Conservation / Zilla Parishad")
    total_capacity_l: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    available_volume_l: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sustainable_limit_l_day: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    extracted_today_l: Mapped[float] = mapped_column(Float, default=0.0)
    water_quality_status: Mapped[str] = mapped_column(String(32), default="POTABLE")  # POTABLE | NON_POTABLE_AGRI | UNTESTED | CONTAMINATED
    operational_status: Mapped[str] = mapped_column(String(24), default="UNVERIFIED", index=True)
    # AVAILABLE | LIMITED | CRITICAL | DRY | DAMAGED | UNDER_REPAIR | UNVERIFIED
    accessibility: Mapped[str] = mapped_column(String(64), default="Tanker Accessible (Paved Road)")
    verification_status: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)  # VERIFIED | PENDING | REJECTED
    last_inspection_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    stale_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    photo_url: Mapped[str] = mapped_column(String(300), default="")
    data_provenance: Mapped[str] = mapped_column(String(32), default="DEMO_SAMPLE")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class WaterSourceMeasurement(Base):
    __tablename__ = "js_water_source_measurements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    source_id: Mapped[str] = mapped_column(ForeignKey("js_water_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    available_volume_l: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    water_quality_status: Mapped[str] = mapped_column(String(32), default="POTABLE")
    operational_status: Mapped[str] = mapped_column(String(24), default="AVAILABLE")
    measured_by_user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


# ---------------------------------------------------------------------------
# 3. Citizen Water-Shortage Reporting
# ---------------------------------------------------------------------------


class CitizenReport(Base):
    __tablename__ = "js_citizen_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    complaint_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    reporter_user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    reporter_name_masked: Mapped[str] = mapped_column(String(120), default="Anonymous Citizen")
    reporter_phone_masked: Mapped[str] = mapped_column(String(32), default="******0000")
    village_id: Mapped[Optional[str]] = mapped_column(ForeignKey("js_villages.id", ondelete="SET NULL"), nullable=True, index=True)
    village_name: Mapped[str] = mapped_column(String(120), nullable=False)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    # drinking_shortage | dry_well | failed_borewell | damaged_pipeline | tanker_request | agri_emergency | livestock_shortage
    affected_households: Mapped[int] = mapped_column(Integer, default=20)
    estimated_requirement_l: Mapped[float] = mapped_column(Float, default=5000.0)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    original_language: Mapped[str] = mapped_column(String(16), default="en")
    photo_url: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(24), default="SUBMITTED", index=True)
    # SUBMITTED | UNDER_REVIEW | VERIFIED | ASSIGNED | IN_PROGRESS | RESOLVED | REJECTED
    rejection_reason: Mapped[str] = mapped_column(Text, default="")
    assigned_officer_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    is_offline_sync: Mapped[bool] = mapped_column(Boolean, default=False)
    duplicate_of_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    data_provenance: Mapped[str] = mapped_column(String(32), default="CITIZEN_REPORT")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------------------
# 4. Intelligent OR-Tools Water Allocation Plans
# ---------------------------------------------------------------------------


class AllocationPlan(Base):
    __tablename__ = "js_allocations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    allocation_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT", index=True)  # DRAFT | APPROVED | EXECUTED | OVERRIDDEN
    solver_engine: Mapped[str] = mapped_column(String(64), default="GOOGLE_OR_TOOLS_GLOP")
    total_essential_demand_l: Mapped[float] = mapped_column(Float, default=0.0)
    total_allocated_l: Mapped[float] = mapped_column(Float, default=0.0)
    unresolved_shortage_l: Mapped[float] = mapped_column(Float, default=0.0)
    total_distance_km: Mapped[float] = mapped_column(Float, default=0.0)
    notes: Mapped[str] = mapped_column(Text, default="")
    override_reason: Mapped[str] = mapped_column(Text, default="")
    created_by_user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_by_user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)

    items: Mapped[List["AllocationItem"]] = relationship(
        "AllocationItem", back_populates="allocation", cascade="all, delete-orphan"
    )


class AllocationItem(Base):
    __tablename__ = "js_allocation_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    allocation_id: Mapped[str] = mapped_column(ForeignKey("js_allocations.id", ondelete="CASCADE"), nullable=False, index=True)
    village_id: Mapped[str] = mapped_column(ForeignKey("js_villages.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("js_water_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    allocated_l: Mapped[float] = mapped_column(Float, nullable=False)
    remaining_shortage_l: Mapped[float] = mapped_column(Float, default=0.0)
    distance_km: Mapped[float] = mapped_column(Float, default=0.0)
    tankers_required: Mapped[int] = mapped_column(Integer, default=1)
    priority_rank: Mapped[int] = mapped_column(Integer, default=1)
    explanation: Mapped[str] = mapped_column(Text, default="")

    allocation: Mapped[AllocationPlan] = relationship("AllocationPlan", back_populates="items")


# ---------------------------------------------------------------------------
# 5. Smart Tanker Dispatch & Verified Delivery Logs
# ---------------------------------------------------------------------------


class Tanker(Base):
    __tablename__ = "js_tankers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    registration_no: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    capacity_l: Mapped[float] = mapped_column(Float, default=10000.0)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    operator_user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    operator_name: Mapped[str] = mapped_column(String(120), nullable=False)
    operator_phone: Mapped[str] = mapped_column(String(32), default="+91-9800000000")
    current_lat: Mapped[float] = mapped_column(Float, default=20.3888)
    current_lon: Mapped[float] = mapped_column(Float, default=78.1204)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    operational_status: Mapped[str] = mapped_column(String(24), default="ACTIVE")  # ACTIVE | MAINTENANCE | OFF_DUTY
    gps_mode: Mapped[str] = mapped_column(String(32), default="SIMULATED_DEMO")  # LIVE_GPS | SIMULATED_DEMO
    data_provenance: Mapped[str] = mapped_column(String(32), default="DEMO_SAMPLE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class TankerTrip(Base):
    __tablename__ = "js_tanker_trips"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    trip_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    allocation_id: Mapped[Optional[str]] = mapped_column(ForeignKey("js_allocations.id", ondelete="SET NULL"), nullable=True, index=True)
    tanker_id: Mapped[str] = mapped_column(ForeignKey("js_tankers.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("js_water_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    village_id: Mapped[str] = mapped_column(ForeignKey("js_villages.id", ondelete="CASCADE"), nullable=False, index=True)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    planned_quantity_l: Mapped[float] = mapped_column(Float, nullable=False)
    loaded_quantity_l: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    delivered_quantity_l: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    quantity_mismatch_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    distance_km: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(32), default="PLANNED", index=True)
    # PLANNED | APPROVED | ASSIGNED | EN_ROUTE_TO_SOURCE | LOADING | EN_ROUTE_TO_VILLAGE | DELIVERED | VERIFIED | CANCELLED | FAILED | DELAYED
    evidence_photo_url: Mapped[str] = mapped_column(String(300), default="")
    gps_lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    gps_lon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    scheduled_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    dispatched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class DeliveryVerification(Base):
    __tablename__ = "js_delivery_verifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("js_tanker_trips.id", ondelete="CASCADE"), nullable=False, index=True)
    verifier_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    verifier_role: Mapped[str] = mapped_column(String(48), nullable=False)
    verified_quantity_l: Mapped[float] = mapped_column(Float, nullable=False)
    gps_lat: Mapped[float] = mapped_column(Float, nullable=False)
    gps_lon: Mapped[float] = mapped_column(Float, nullable=False)
    remarks: Mapped[str] = mapped_column(Text, default="")
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------------------
# 6. Field Officer Operations & Restoration Management
# ---------------------------------------------------------------------------


class ReliefFieldTask(Base):
    __tablename__ = "js_field_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    assigned_officer_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    village_id: Mapped[Optional[str]] = mapped_column(ForeignKey("js_villages.id", ondelete="SET NULL"), nullable=True, index=True)
    report_id: Mapped[Optional[str]] = mapped_column(ForeignKey("js_citizen_reports.id", ondelete="SET NULL"), nullable=True, index=True)
    source_id: Mapped[Optional[str]] = mapped_column(ForeignKey("js_water_sources.id", ondelete="SET NULL"), nullable=True, index=True)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    task_category: Mapped[str] = mapped_column(String(48), nullable=False)
    # verify_shortage | inspect_well | inspect_borewell | inspect_pond | verify_water_quality | verify_tanker_delivery | inspect_damaged_pipeline | assess_restoration
    priority: Mapped[str] = mapped_column(String(24), default="HIGH", index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    deadline_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="ASSIGNED", index=True)
    # ASSIGNED | ACCEPTED | IN_PROGRESS | SUBMITTED | COMPLETED
    before_photo_url: Mapped[str] = mapped_column(String(300), default="")
    after_photo_url: Mapped[str] = mapped_column(String(300), default="")
    obstacles_notes: Mapped[str] = mapped_column(Text, default="")
    additional_resources_req: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ReliefFieldReport(Base):
    __tablename__ = "js_field_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(ForeignKey("js_field_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    officer_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    observations: Mapped[str] = mapped_column(Text, nullable=False)
    original_language: Mapped[str] = mapped_column(String(16), default="en")
    gps_lat: Mapped[float] = mapped_column(Float, nullable=False)
    gps_lon: Mapped[float] = mapped_column(Float, nullable=False)
    photo_url: Mapped[str] = mapped_column(String(300), default="")
    is_emergency: Mapped[bool] = mapped_column(Boolean, default=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class RestorationProject(Base):
    __tablename__ = "js_restoration_projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    source_id: Mapped[Optional[str]] = mapped_column(ForeignKey("js_water_sources.id", ondelete="SET NULL"), nullable=True, index=True)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    location_name: Mapped[str] = mapped_column(String(160), nullable=False)
    issue_type: Mapped[str] = mapped_column(String(48), nullable=False)
    # damaged_well | non_op_borewell | desilting | damaged_pond | pipeline_leakage | broken_storage | failed_pump
    condition_assessment: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_intervention: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_cost_inr: Mapped[float] = mapped_column(Float, default=150000.0)
    estimated_capacity_gain_l: Mapped[float] = mapped_column(Float, default=250000.0)
    verified_recovered_capacity_l: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # NULL until field verified!
    priority_score: Mapped[float] = mapped_column(Float, default=75.0)
    department: Mapped[str] = mapped_column(String(120), default="GSDA & Minor Irrigation Dept")
    contractor_team: Mapped[str] = mapped_column(String(120), default="Unassigned")
    status: Mapped[str] = mapped_column(String(24), default="PROPOSED", index=True)  # PROPOSED | APPROVED | IN_PROGRESS | COMPLETED | VERIFIED
    progress_pct: Mapped[int] = mapped_column(Integer, default=0)
    before_evidence_url: Mapped[str] = mapped_column(String(300), default="")
    after_evidence_url: Mapped[str] = mapped_column(String(300), default="")
    start_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    expected_completion_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    data_provenance: Mapped[str] = mapped_column(String(32), default="DEMO_SAMPLE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------------------
# 7. Rule-Based Alerts & Multilingual Notifications
# ---------------------------------------------------------------------------


class ReliefAlert(Base):
    __tablename__ = "js_alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    alert_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # CRITICAL | HIGH | MODERATE
    trigger_rule: Mapped[str] = mapped_column(String(64), nullable=False)
    location_label: Mapped[str] = mapped_column(String(160), nullable=False)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    reason_en: Mapped[str] = mapped_column(Text, nullable=False)
    reason_mr: Mapped[str] = mapped_column(Text, default="")
    reason_hi: Mapped[str] = mapped_column(Text, default="")
    triggering_measurement: Mapped[str] = mapped_column(String(160), default="")
    recommended_action: Mapped[str] = mapped_column(Text, default="")
    assigned_authority: Mapped[str] = mapped_column(String(80), default="district_administrator")
    status: Mapped[str] = mapped_column(String(24), default="ACTIVE", index=True)  # ACTIVE | ACKNOWLEDGED | RESOLVED
    acknowledged_by_user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


# ---------------------------------------------------------------------------
# 8. BHASHINI Dynamic Translation Cache & Verified Overrides
# ---------------------------------------------------------------------------


class TranslationRecord(Base):
    __tablename__ = "js_translations"
    __table_args__ = (
        Index("ix_js_tr_lookup", "entity_type", "entity_id", "source_language", "target_language"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    entity_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    target_language: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    translated_text: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(String(48), default="bhashini_api")  # bhashini_api | verified_domain_glossary | human_verified
    model_id: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(32), default="VERIFIED")  # VERIFIED | MACHINE_TRANSLATED | USER_CORRECTED
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
