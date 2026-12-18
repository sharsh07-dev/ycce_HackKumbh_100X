"""Complete SQLAlchemy 2.0 relational + time-series schema (all 28 core tables)."""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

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
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# 1. Governance & RBAC (roles, users, audit_logs)
# ---------------------------------------------------------------------------


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    permissions: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    users: Mapped[List["User"]] = relationship("User", back_populates="role")


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[str] = mapped_column(ForeignKey("roles.id"), nullable=False, index=True)
    district = mapped_column(String(100), nullable=True)
    preferred_language: Mapped[str] = mapped_column(String(16), default="en")
    phone = mapped_column(String(32), nullable=True)
    manager_id = mapped_column(ForeignKey("users.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    role: Mapped[Role] = relationship("Role", back_populates="users", lazy="joined")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    actor_user_id = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    actor_role: Mapped[str] = mapped_column(String(50), default="system")
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_id = mapped_column(String(80), nullable=True, index=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    ip_address = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class RevokedToken(Base):
    """Persisted JWT revocation store enabling real-time logout & user deactivation across restarts/workers."""
    __tablename__ = "revoked_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    jti: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    token_type: Mapped[str] = mapped_column(String(16), default="access")
    user_id = mapped_column(String(36), nullable=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------------------
# 2. Hydrogeological Spatial Registry (aquifers, assessment_units, stations)
# ---------------------------------------------------------------------------


class Aquifer(Base):
    __tablename__ = "aquifers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    lithology: Mapped[str] = mapped_column(String(120), nullable=False)  # e.g., Deccan Basalt, Alluvium
    specific_yield: Mapped[float] = mapped_column(Float, nullable=False, default=0.02)
    transmissivity_m2_day = mapped_column(Float, nullable=True)
    hydraulic_conductivity_m_day = mapped_column(Float, nullable=True)
    typical_depth_range_m: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    boundary_geojson = mapped_column(JSON, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AssessmentUnit(Base):
    __tablename__ = "assessment_units"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    unit_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    district: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    taluka: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    aquifer_id = mapped_column(ForeignKey("aquifers.id"), nullable=True)
    annual_extractable_resource_mcm = mapped_column(Float, nullable=True)
    annual_extraction_mcm = mapped_column(Float, nullable=True)
    stage_of_extraction_pct = mapped_column(Float, nullable=True)
    official_category: Mapped[str] = mapped_column(String(40), default="UNKNOWN")  # Safe/Semi-Critical/Critical/Over-Exploited/UNKNOWN
    assessment_year = mapped_column(Integer, nullable=True)
    source_name: Mapped[str] = mapped_column(String(200), default="CGWB / GSDA")
    boundary_geojson = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Station(Base):
    __tablename__ = "stations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    station_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    state: Mapped[str] = mapped_column(String(80), nullable=False, default="Maharashtra", index=True)
    district: Mapped[str] = mapped_column(String(80), nullable=False, default="Nagpur", index=True)
    taluka: Mapped[str] = mapped_column(String(100), nullable=False, default="Nagpur", index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    elevation_m_asl = mapped_column(Float, nullable=True)
    datum_m = mapped_column(Float, nullable=True)
    well_depth_m: Mapped[float] = mapped_column(Float, nullable=False, default=60.0)
    aquifer_id = mapped_column(ForeignKey("aquifers.id"), nullable=True, index=True)
    assessment_unit_id = mapped_column(ForeignKey("assessment_units.id"), nullable=True, index=True)
    aquifer_type: Mapped[str] = mapped_column(String(100), default="Deccan Trap Basalt")
    specific_yield: Mapped[float] = mapped_column(Float, default=0.02)
    soil_type: Mapped[str] = mapped_column(String(100), default="Black Cotton / Vertisol (NBSS)")
    land_use: Mapped[str] = mapped_column(String(100), default="Irrigated Cropland")
    watch_threshold_m: Mapped[float] = mapped_column(Float, default=12.0)
    warning_threshold_m: Mapped[float] = mapped_column(Float, default=15.0)
    critical_threshold_m: Mapped[float] = mapped_column(Float, default=18.0)
    emergency_threshold_m: Mapped[float] = mapped_column(Float, default=22.0)
    threshold_source: Mapped[str] = mapped_column(String(160), default="Station seasonal baseline + CGWB aquifer rule")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    aquifer = relationship("Aquifer", lazy="joined")
    assessment_unit = relationship("AssessmentUnit", lazy="joined")


# ---------------------------------------------------------------------------
# 3. Telemetry, QC & Sensor Health (TimescaleDB-hypertable-ready)
# ---------------------------------------------------------------------------


class RawReading(Base):
    """Immutable raw telemetry archive. TimescaleDB hypertable candidate on timestamp."""
    __tablename__ = "raw_readings"
    __table_args__ = (
        UniqueConstraint("station_id", "timestamp", "payload_hash", name="uq_raw_station_ts_hash"),
        Index("ix_raw_station_ts", "station_id", "timestamp"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    station_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    station_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True, index=True)
    raw_value = mapped_column(Float, nullable=True)
    raw_unit: Mapped[str] = mapped_column(String(32), default="m_bgl")
    discharge_lps = mapped_column(Float, nullable=True)
    battery_voltage = mapped_column(Float, nullable=True)
    signal_csq = mapped_column(Integer, nullable=True)
    temperature_c = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(80), default="stream_api")
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ValidatedReading(Base):
    """QC-processed reading retaining raw vs validated values and decoupled assessments."""
    __tablename__ = "validated_readings"
    __table_args__ = (
        UniqueConstraint("station_id", "timestamp", name="uq_val_station_ts"),
        Index("ix_val_station_ts", "station_id", "timestamp"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    raw_reading_id = mapped_column(String(36), nullable=True, index=True)
    station_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    station_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True, index=True)
    raw_value_m_bgl = mapped_column(Float, nullable=True)
    validated_value_m_bgl = mapped_column(Float, nullable=True)
    water_level_asl_m = mapped_column(Float, nullable=True)
    discharge_lps = mapped_column(Float, nullable=True)
    qc_status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # VALID/SUSPECT/INVALID/MISSING/IMPUTED/DELAYED
    fault_type: Mapped[str] = mapped_column(String(64), default="none")
    detection_method: Mapped[str] = mapped_column(String(120), default="multi_layer_qc")
    sensor_fault_score: Mapped[float] = mapped_column(Float, default=0.0)
    depletion_score: Mapped[float] = mapped_column(Float, default=0.0)
    forecast_eligible: Mapped[bool] = mapped_column(Boolean, default=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    evidence_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    rule_version: Mapped[str] = mapped_column(String(32), default="qc-v1.0.0")
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class QCEvent(Base):
    __tablename__ = "qc_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    event_category: Mapped[str] = mapped_column(String(40), nullable=False)  # SENSOR_FAULT | GENUINE_DEPLETION | COMBINED | GAP | DELAY
    fault_type: Mapped[str] = mapped_column(String(64), nullable=False)
    qc_status: Mapped[str] = mapped_column(String(24), nullable=False)
    sensor_fault_score: Mapped[float] = mapped_column(Float, default=0.0)
    depletion_score: Mapped[float] = mapped_column(Float, default=0.0)
    corroboration_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    explanation: Mapped[str] = mapped_column(Text, default="")
    rule_version: Mapped[str] = mapped_column(String(32), default="qc-v1.0.0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SensorHealth(Base):
    __tablename__ = "sensor_health"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), nullable=False, index=True)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)
    sensor_health_status: Mapped[str] = mapped_column(String(40), nullable=False)  # HEALTHY/DEGRADED/FAULTY/OFFLINE
    data_completeness_pct: Mapped[float] = mapped_column(Float, default=100.0)
    fault_rate_pct: Mapped[float] = mapped_column(Float, default=0.0)
    battery_voltage = mapped_column(Float, nullable=True)
    signal_csq = mapped_column(Integer, nullable=True)
    component_scores: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    summary: Mapped[str] = mapped_column(Text, default="")


class HydrometObservation(Base):
    __tablename__ = "hydromet_observations"
    __table_args__ = (
        UniqueConstraint("station_id", "timestamp", "source", name="uq_hydromet_station_ts_src"),
        Index("ix_hydromet_station_ts", "station_id", "timestamp"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    station_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True, index=True)
    rainfall_mm: Mapped[float] = mapped_column(Float, default=0.0)
    temperature_c: Mapped[float] = mapped_column(Float, default=28.0)
    evapotranspiration_mm: Mapped[float] = mapped_column(Float, default=4.0)
    soil_moisture_idx = mapped_column(Float, nullable=True)
    extraction_demand_m3_day = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(80), default="IMD_ERA5_composite")


# ---------------------------------------------------------------------------
# 4. Hydrology: Recharge & Extraction Assessments
# ---------------------------------------------------------------------------


class RechargeAssessment(Base):
    __tablename__ = "recharge_assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), nullable=False, index=True)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    granularity: Mapped[str] = mapped_column(String(24), default="seasonal")  # daily | monthly | seasonal
    measured_water_table_rise_m: Mapped[float] = mapped_column(Float, default=0.0)
    specific_yield_used = mapped_column(Float, nullable=True)
    estimated_wtf_recharge_mm = mapped_column(Float, nullable=True)
    modelled_recharge_mm = mapped_column(Float, nullable=True)
    officially_assessed_recharge_mcm = mapped_column(Float, nullable=True)
    daily_recharge_index: Mapped[float] = mapped_column(Float, default=0.0)
    rainfall_total_mm: Mapped[float] = mapped_column(Float, default=0.0)
    rainfall_correlation_r = mapped_column(Float, nullable=True)
    rainfall_lag_days = mapped_column(Integer, nullable=True)
    water_table_slope_m_per_day: Mapped[float] = mapped_column(Float, default=0.0)
    assumptions_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ExtractionAssessment(Base):
    __tablename__ = "extraction_assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), nullable=False, index=True)
    assessment_unit_id = mapped_column(ForeignKey("assessment_units.id"), nullable=True)
    annual_extraction_mcm = mapped_column(Float, nullable=True)
    annual_extractable_resource_mcm = mapped_column(Float, nullable=True)
    stage_of_extraction_pct = mapped_column(Float, nullable=True)
    extraction_category: Mapped[str] = mapped_column(String(40), default="UNKNOWN")  # Safe/Semi-Critical/Critical/Over-Exploited/UNKNOWN
    data_status: Mapped[str] = mapped_column(String(24), default="ESTIMATED")  # OFFICIAL | ESTIMATED | UNKNOWN
    source_year = mapped_column(Integer, nullable=True)
    source_reference: Mapped[str] = mapped_column(String(200), default="CGWB / IN-GRES")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------------------
# 5. Multi-Horizon Forecasting & Model Registry
# ---------------------------------------------------------------------------


class ModelRegistry(Base):
    __tablename__ = "model_registry"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    model_family: Mapped[str] = mapped_column(String(40), nullable=False)  # persistence | seasonal_mean | linear | random_forest | xgboost | lstm | hybrid
    horizon: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # 7d | 1m | 6m
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(300), nullable=False)
    is_champion: Mapped[bool] = mapped_column(Boolean, default=False)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    feature_names: Mapped[list[str]] = mapped_column(JSON, default=list)
    train_cutoff = mapped_column(DateTime(timezone=True), nullable=True)
    test_start = mapped_column(DateTime(timezone=True), nullable=True)
    test_end = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ForecastRun(Base):
    __tablename__ = "forecast_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), nullable=False, index=True)
    horizon: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # 7d | 1m | 6m
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_version: Mapped[str] = mapped_column(String(40), nullable=False)
    input_cutoff: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    latest_valid_observation_m: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_end_depth_m: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_stage_pct = mapped_column(Float, nullable=True)
    confidence_label: Mapped[str] = mapped_column(String(24), default="moderate")  # high | moderate | low
    weather_assumption: Mapped[str] = mapped_column(String(200), default="Climatological / recent 14-day rolling baseline (labelled assumption)")
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    feature_attributions: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)

    points: Mapped[List["ForecastPoint"]] = relationship("ForecastPoint", back_populates="forecast_run", cascade="all, delete-orphan")


class ForecastPoint(Base):
    __tablename__ = "forecast_points"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    forecast_run_id: Mapped[str] = mapped_column(ForeignKey("forecast_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    target_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    predicted_depth_m: Mapped[float] = mapped_column(Float, nullable=False)
    lower_bound_m: Mapped[float] = mapped_column(Float, nullable=False)
    upper_bound_m: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_stage_pct = mapped_column(Float, nullable=True)

    forecast_run: Mapped[ForecastRun] = relationship("ForecastRun", back_populates="points")


# ---------------------------------------------------------------------------
# 6. Crisis Risk, Policy RAG, Alerts & Interventions
# ---------------------------------------------------------------------------


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), nullable=False, index=True)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    sensor_health_status: Mapped[str] = mapped_column(String(40), nullable=False)
    groundwater_trend: Mapped[str] = mapped_column(String(40), nullable=False)  # RECOVERING | STABLE | DECLINING | RAPID_DEPLETION
    depletion_risk_level: Mapped[str] = mapped_column(String(24), nullable=False)  # NORMAL | WATCH | WARNING | CRITICAL | EMERGENCY
    data_confidence: Mapped[str] = mapped_column(String(24), nullable=False)  # HIGH | MEDIUM | LOW | INSUFFICIENT
    crisis_status: Mapped[str] = mapped_column(String(64), nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0)
    depletion_probability: Mapped[float] = mapped_column(Float, default=0.0)
    triggered_thresholds: Mapped[list[str]] = mapped_column(JSON, default=list)
    evidence_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    uncertainty_notes: Mapped[str] = mapped_column(Text, default="")


class PolicyDocument(Base):
    __tablename__ = "policy_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    doc_key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    issuing_authority: Mapped[str] = mapped_column(String(200), nullable=False)
    document_date: Mapped[str] = mapped_column(String(40), nullable=False)
    version: Mapped[str] = mapped_column(String(40), default="1.0")
    source_url: Mapped[str] = mapped_column(String(500), default="")
    file_path: Mapped[str] = mapped_column(String(300), default="")
    region_scope: Mapped[str] = mapped_column(String(120), default="India / Maharashtra / Nagpur")
    total_pages: Mapped[int] = mapped_column(Integer, default=1)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class PolicyChunk(Base):
    __tablename__ = "policy_chunks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(ForeignKey("policy_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    section_title: Mapped[str] = mapped_column(String(240), nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    applicable_risk_levels: Mapped[list[str]] = mapped_column(JSON, default=list)
    applicable_aquifers: Mapped[list[str]] = mapped_column(JSON, default=list)
    embedding_json = mapped_column(JSON, nullable=True)

    document: Mapped[PolicyDocument] = relationship("PolicyDocument", lazy="joined")


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), nullable=False, index=True)
    dedup_key: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    alert_category: Mapped[str] = mapped_column(String(40), nullable=False)  # AQUIFER_CRISIS | SENSOR_FAULT | COMBINED
    risk_level: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # NORMAL/WATCH/WARNING/CRITICAL/EMERGENCY
    status: Mapped[str] = mapped_column(String(32), default="OPEN", index=True)  # OPEN/ACKNOWLEDGED/APPROVED/ESCALATED/RESOLVED/CLOSED
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    summary_en: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_intervention: Mapped[str] = mapped_column(Text, nullable=False)
    responsible_role: Mapped[str] = mapped_column(String(80), default="Water Manager")
    expected_timeline: Mapped[str] = mapped_column(String(120), default="24-48 hours")
    uncertainty_note: Mapped[str] = mapped_column(Text, default="")
    triggered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    approved_by_user_id = mapped_column(ForeignKey("users.id"), nullable=True)

    evidence_items: Mapped[List["AlertEvidence"]] = relationship("AlertEvidence", back_populates="alert", cascade="all, delete-orphan")


class AlertEvidence(Base):
    __tablename__ = "alert_evidence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    alert_id: Mapped[str] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"), nullable=False, index=True)
    policy_chunk_id = mapped_column(ForeignKey("policy_chunks.id"), nullable=True)
    document_title: Mapped[str] = mapped_column(String(300), nullable=False)
    issuing_authority: Mapped[str] = mapped_column(String(200), nullable=False)
    document_date: Mapped[str] = mapped_column(String(40), nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    section: Mapped[str] = mapped_column(String(240), nullable=False)
    supporting_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str] = mapped_column(String(500), default="")
    relevance_score: Mapped[float] = mapped_column(Float, default=0.0)
    relevance_reason: Mapped[str] = mapped_column(Text, default="")

    alert: Mapped[Alert] = relationship("Alert", back_populates="evidence_items")


class Intervention(Base):
    __tablename__ = "interventions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    alert_id = mapped_column(ForeignKey("alerts.id"), nullable=True, index=True)
    station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), nullable=False, index=True)
    intervention_type: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    target_extraction_cut_pct: Mapped[float] = mapped_column(Float, default=0.0)
    target_recharge_mm: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(32), default="PROPOSED")  # PROPOSED | APPROVED | IN_PROGRESS | COMPLETED
    approved_by_user_id = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class InterventionScenario(Base):
    __tablename__ = "intervention_scenarios"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    station_id = mapped_column(ForeignKey("stations.id"), nullable=True, index=True)
    district = mapped_column(String(80), nullable=True)
    scenario_name: Mapped[str] = mapped_column(String(160), nullable=False)
    parameters_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    baseline_trajectory: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    simulated_trajectory: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    summary_metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    is_modelled_scenario: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by_user_id = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------------------
# 7. Field Operations, Tickets, Geo-tagged Reports, Outcomes, Notifications
# ---------------------------------------------------------------------------


class OfficerTicket(Base):
    __tablename__ = "officer_tickets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    ticket_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    alert_id = mapped_column(ForeignKey("alerts.id"), nullable=True, index=True)
    station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), nullable=False, index=True)
    risk_level: Mapped[str] = mapped_column(String(24), nullable=False)
    location_label: Mapped[str] = mapped_column(String(240), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    evidence_summary: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_intervention: Mapped[str] = mapped_column(Text, nullable=False)
    assigned_officer_id = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    assigned_by_user_id = mapped_column(ForeignKey("users.id"), nullable=True)
    sla_deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ASSIGNED", index=True)  # OPEN/ASSIGNED/IN_PROGRESS/REPORT_SUBMITTED/VERIFIED/CLOSED
    transition_history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class FieldReport(Base):
    __tablename__ = "field_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("officer_tickets.id", ondelete="CASCADE"), nullable=False, index=True)
    officer_id = mapped_column(ForeignKey("users.id"), nullable=True)
    observed_water_depth_m = mapped_column(Float, nullable=True)
    pump_status: Mapped[str] = mapped_column(String(80), default="operational")
    observations: Mapped[str] = mapped_column(Text, nullable=False)
    action_taken: Mapped[str] = mapped_column(Text, default="")
    gps_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    gps_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    gps_accuracy_m = mapped_column(Float, nullable=True)
    photo_paths: Mapped[list[str]] = mapped_column(JSON, default=list)
    is_offline_draft: Mapped[bool] = mapped_column(Boolean, default=False)
    supervisor_status: Mapped[str] = mapped_column(String(32), default="PENDING_VERIFICATION")  # PENDING_VERIFICATION | VERIFIED | REJECTED
    supervisor_feedback: Mapped[str] = mapped_column(Text, default="")
    verified_by_user_id = mapped_column(ForeignKey("users.id"), nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    verified_at = mapped_column(DateTime(timezone=True), nullable=True)


class Outcome(Base):
    __tablename__ = "outcomes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("officer_tickets.id", ondelete="CASCADE"), nullable=False, index=True)
    station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), nullable=False, index=True)
    alert_id = mapped_column(ForeignKey("alerts.id"), nullable=True)
    outcome_status: Mapped[str] = mapped_column(String(40), nullable=False)  # CONFIRMED_CRISIS | FALSE_ALARM | MITIGATED | MONITORING_ONGOING
    water_level_change_m = mapped_column(Float, nullable=True)
    extraction_reduction_achieved_pct = mapped_column(Float, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    closed_by_user_id = mapped_column(ForeignKey("users.id"), nullable=True)
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    alert_id = mapped_column(ForeignKey("alerts.id"), nullable=True, index=True)
    ticket_id = mapped_column(ForeignKey("officer_tickets.id"), nullable=True)
    station_id: Mapped[str] = mapped_column(ForeignKey("stations.id"), nullable=False, index=True)
    language_code: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    language_name: Mapped[str] = mapped_column(String(64), nullable=False)
    channel: Mapped[str] = mapped_column(String(32), default="dashboard_sms")
    translation_provider: Mapped[str] = mapped_column(String(40), default="offline_template")  # bhashini_api | offline_template
    recipient_role: Mapped[str] = mapped_column(String(64), default="field_officer")
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(32), default="DELIVERED")  # QUEUED | DELIVERED | ACKNOWLEDGED | FALLBACK_ENGLISH
    acknowledged_at = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------------------
# 8. Evaluation Runs (60s Live Stage & Crisis Replay Studio)
# ---------------------------------------------------------------------------


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    run_type: Mapped[str] = mapped_column(String(40), default="live_60s")  # live_60s | replay_studio | qc_ablation
    input_source: Mapped[str] = mapped_column(String(300), nullable=False)
    total_readings: Mapped[int] = mapped_column(Integer, default=0)
    faults_filtered: Mapped[int] = mapped_column(Integer, default=0)
    depletion_breaches_detected: Mapped[int] = mapped_column(Integer, default=0)
    forecasts_refreshed: Mapped[int] = mapped_column(Integer, default=0)
    alerts_triggered: Mapped[int] = mapped_column(Integer, default=0)
    tickets_created: Mapped[int] = mapped_column(Integer, default=0)
    total_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    within_60s_sla: Mapped[bool] = mapped_column(Boolean, default=True)
    stage_timings_ms: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    report_summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
