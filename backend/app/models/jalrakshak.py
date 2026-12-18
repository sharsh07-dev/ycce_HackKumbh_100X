"""Normalized SQLAlchemy 2.0 models for VIDARBHA JALRAKSHAK drought prediction & early warning."""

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
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# 1. Public Data Sources & Ingestion Telemetry
# ---------------------------------------------------------------------------


class DataSource(Base):
    __tablename__ = "jalrakshak_data_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    source_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False, index=True)  # rainfall | soil_moisture_climate | vegetation | groundwater
    provider_url: Mapped[str] = mapped_column(String(300), default="")
    access_mode: Mapped[str] = mapped_column(String(40), default="public_api")  # public_api | keyed_api | local_archive | manual_upload
    auth_required: Mapped[bool] = mapped_column(Boolean, default=False)
    is_configured: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(32), default="READY", index=True)  # READY | SYNCED | AUTH_REQUIRED | FAILED | STALE | MANUAL_UPLOAD
    spatial_resolution: Mapped[str] = mapped_column(String(120), default="District / Gridded")
    spatial_coverage: Mapped[str] = mapped_column(String(160), default="11 Vidarbha Districts")
    update_cadence: Mapped[str] = mapped_column(String(80), default="Daily")
    historical_coverage: Mapped[str] = mapped_column(String(120), default="2015-present")
    latest_observation_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    next_scheduled_sync: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    records_imported: Mapped[int] = mapped_column(Integer, default=0)
    data_quality_score: Mapped[float] = mapped_column(Float, default=100.0)
    license_notes: Mapped[str] = mapped_column(Text, default="")
    error_details: Mapped[str] = mapped_column(Text, default="")
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class DataIngestionJob(Base):
    __tablename__ = "jalrakshak_ingestion_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    source_id: Mapped[str] = mapped_column(ForeignKey("jalrakshak_data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    source_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), default="RUNNING", index=True)  # RUNNING | SUCCEEDED | FAILED | RETRYING
    trigger_type: Mapped[str] = mapped_column(String(32), default="manual")
    date_from: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    date_to: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    records_fetched: Mapped[int] = mapped_column(Integer, default=0)
    records_cleaned: Mapped[int] = mapped_column(Integer, default=0)
    records_rejected: Mapped[int] = mapped_column(Integer, default=0)
    attempt_count: Mapped[int] = mapped_column(Integer, default=1)
    error_message: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


# ---------------------------------------------------------------------------
# 2. Vidarbha Geographic Hierarchy (Districts, Talukas, Villages, Locations)
# ---------------------------------------------------------------------------


class District(Base):
    __tablename__ = "jalrakshak_districts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    division: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # Amravati Division | Nagpur Division
    headquarters: Mapped[str] = mapped_column(String(80), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    elevation_m: Mapped[float] = mapped_column(Float, default=310.0)
    area_sqkm: Mapped[float] = mapped_column(Float, default=0.0)
    major_aquifer: Mapped[str] = mapped_column(String(120), default="Deccan Trap Basalt")
    dominant_soil: Mapped[str] = mapped_column(String(120), default="Black Cotton / Vertisol")
    land_use: Mapped[str] = mapped_column(String(120), default="Kharif Cotton-Soybean & Irrigated Citrus")
    normal_annual_rain_mm: Mapped[float] = mapped_column(Float, default=950.0)
    historical_drought_freq_pct: Mapped[float] = mapped_column(Float, default=15.0)
    boundary_status: Mapped[str] = mapped_column(String(64), default="District centroid + taluka hierarchy verified")
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Taluka(Base):
    __tablename__ = "jalrakshak_talukas"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    district_id: Mapped[str] = mapped_column(ForeignKey("jalrakshak_districts.id", ondelete="CASCADE"), nullable=False, index=True)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    aquifer_type: Mapped[str] = mapped_column(String(120), default="Deccan Trap Basalt")
    soil_type: Mapped[str] = mapped_column(String(120), default="Vertisol / Black Cotton")
    land_use: Mapped[str] = mapped_column(String(120), default="Mixed Rainfed & Borewell Irrigation")
    spatial_resolution_note: Mapped[str] = mapped_column(
        String(180),
        default="Taluka anchor point; meteorological & satellite indices inherited from 0.1°-0.5° district/grid cells",
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Village(Base):
    __tablename__ = "jalrakshak_villages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    taluka_id: Mapped[str] = mapped_column(ForeignKey("jalrakshak_talukas.id", ondelete="CASCADE"), nullable=False, index=True)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    taluka_name: Mapped[str] = mapped_column(String(100), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    boundary_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    station_coverage_available: Mapped[bool] = mapped_column(Boolean, default=False)
    source_provenance: Mapped[str] = mapped_column(
        String(200),
        default="Coarse climate grid proxy only (no direct village DWLR piezometer unless linked)",
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class GeographicLocation(Base):
    __tablename__ = "jalrakshak_locations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    location_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    level: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # district | taluka | village | station | grid_cell
    parent_code: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    division: Mapped[str] = mapped_column(String(64), default="Nagpur Division")
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    taluka_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    elevation_m: Mapped[float] = mapped_column(Float, default=300.0)
    aquifer_type: Mapped[str] = mapped_column(String(120), default="Deccan Trap Basalt")
    soil_type: Mapped[str] = mapped_column(String(120), default="Black Cotton / Vertisol")
    land_use: Mapped[str] = mapped_column(String(120), default="Mixed Cropland")
    spatial_resolution_label: Mapped[str] = mapped_column(String(140), default="District & Grid (0.1°-0.5°)")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------------------
# 3. Raw, Cleaned & Feature Observations
# ---------------------------------------------------------------------------


class RawObservation(Base):
    __tablename__ = "jalrakshak_raw_observations"
    __table_args__ = (
        UniqueConstraint("source_key", "spatial_id", "variable", "observation_date", name="uq_jraw_src_sp_var_dt"),
        Index("ix_jraw_sp_dt", "spatial_id", "observation_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    source_id: Mapped[str] = mapped_column(ForeignKey("jalrakshak_data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    source_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    dataset_version: Mapped[str] = mapped_column(String(48), default="1.0")
    spatial_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    location_level: Mapped[str] = mapped_column(String(24), default="district")
    variable: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    observation_date: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    original_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(32), default="")
    quality_flag: Mapped[str] = mapped_column(String(32), default="VALID")  # VALID | MISSING_SENTINEL | OUT_OF_RANGE
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class ProcessedObservation(Base):
    __tablename__ = "jalrakshak_processed_observations"
    __table_args__ = (
        UniqueConstraint("source_key", "spatial_id", "variable", "observation_date", name="uq_jproc_src_sp_var_dt"),
        Index("ix_jproc_dist_var_dt", "district_name", "variable", "observation_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    raw_observation_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    source_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    dataset_version: Mapped[str] = mapped_column(String(48), default="1.0")
    spatial_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    observation_date: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    variable: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    normalized_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(32), default="")
    data_provenance: Mapped[str] = mapped_column(String(32), default="REANALYSIS")  # MEASURED | SATELLITE | REANALYSIS | ARCHIVE_COMPOSITE
    spatial_resolution: Mapped[str] = mapped_column(String(120), default="District / Gridded")
    quality_flag: Mapped[str] = mapped_column(String(32), default="VALID")  # VALID | SUSPECT | MISSING | REJECTED
    processing_version: Mapped[str] = mapped_column(String(32), default="prep-v1.0")
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class EnvironmentalFeature(Base):
    __tablename__ = "jalrakshak_environmental_features"
    __table_args__ = (
        UniqueConstraint("spatial_id", "feature_date", name="uq_jfeat_sp_dt"),
        Index("ix_jfeat_dist_dt", "district_name", "feature_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    spatial_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    feature_date: Mapped[str] = mapped_column(String(32), nullable=False, index=True)

    # Rainfall features
    rain_7d: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rain_15d: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rain_30d: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rain_60d: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rain_90d: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rain_120d: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    seasonal_rain_mm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rainfall_departure_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    consecutive_dry_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    rain_days_30d: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    heavy_rain_days_30d: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    spi_1: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    spi_3: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    spi_6: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Atmospheric & temperature features
    tmax_c: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    tmin_c: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    tmean_c: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    temp_anomaly_c: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rh_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    et_mm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pet_mm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    heatwave_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Soil & agricultural features
    soil_moisture_l1: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    soil_moisture_l2: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    soil_moisture_pct_rank: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ndvi: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ndvi_anomaly: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    evi: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    vci_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    agricultural_season: Mapped[str] = mapped_column(String(24), default="Kharif")

    # Groundwater features (depth m_bgl: larger value = deeper water table = higher stress)
    latest_gwl_m_bgl: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    gwl_trend_7d_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    gwl_trend_30d_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    gwl_trend_90d_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    gwl_completeness_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    station_count: Mapped[int] = mapped_column(Integer, default=0)

    data_completeness_pct: Mapped[float] = mapped_column(Float, default=0.0)
    missing_flags: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------------------
# 4. ML Models, Training Runs, Chronological Evaluations & Reproducible Forecasts
# ---------------------------------------------------------------------------


class JalrakshakModel(Base):
    __tablename__ = "jalrakshak_models"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    model_key: Mapped[str] = mapped_column(String(96), unique=True, nullable=False, index=True)
    model_name: Mapped[str] = mapped_column(String(160), nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # meteorological | agricultural | groundwater | composite
    algorithm: Mapped[str] = mapped_column(String(48), nullable=False)  # xgboost | random_forest | climatology | persistence
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, index=True)  # 30 | 60 | 90 | 120 | 180
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(300), default="")
    is_champion: Mapped[bool] = mapped_column(Boolean, default=False)
    feature_names: Mapped[list[str]] = mapped_column(JSON, default=list)
    threshold_definition: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ModelTrainingRun(Base):
    __tablename__ = "jalrakshak_training_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    model_id: Mapped[str] = mapped_column(ForeignKey("jalrakshak_models.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), default="SUCCEEDED")
    train_start_date: Mapped[str] = mapped_column(String(32), default="")
    train_end_date: Mapped[str] = mapped_column(String(32), default="")
    backtest_splits: Mapped[int] = mapped_column(Integer, default=4)
    sample_count: Mapped[int] = mapped_column(Integer, default=0)
    dataset_versions: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    hyperparameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    notes: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class ModelEvaluation(Base):
    __tablename__ = "jalrakshak_model_evaluations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    training_run_id: Mapped[str] = mapped_column(ForeignKey("jalrakshak_training_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    model_id: Mapped[str] = mapped_column(ForeignKey("jalrakshak_models.id", ondelete="CASCADE"), nullable=False, index=True)
    district_name: Mapped[str] = mapped_column(String(80), default="ALL", index=True)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(40), nullable=False)
    mae: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rmse: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    r2: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    precision: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    recall: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    f1_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    roc_auc: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pr_auc: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    brier_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    baseline_f1: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class DroughtForecast(Base):
    __tablename__ = "jalrakshak_forecasts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    forecast_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    location_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    taluka_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    location_level: Mapped[str] = mapped_column(String(24), default="district")
    spatial_resolution: Mapped[str] = mapped_column(String(160), default="District / Gridded")
    target_type: Mapped[str] = mapped_column(String(32), default="composite", index=True)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    forecast_window_start: Mapped[str] = mapped_column(String(32), nullable=False)
    forecast_window_end: Mapped[str] = mapped_column(String(32), nullable=False)
    horizon_label: Mapped[str] = mapped_column(String(120), default="30-day window")
    is_seasonal_outlook: Mapped[bool] = mapped_column(Boolean, default=False)
    model_id: Mapped[Optional[str]] = mapped_column(ForeignKey("jalrakshak_models.id"), nullable=True)
    model_name: Mapped[str] = mapped_column(String(120), default="")
    model_version: Mapped[str] = mapped_column(String(40), default="")
    evaluation_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    input_data_cutoff: Mapped[str] = mapped_column(String(32), default="")
    data_freshness_hours: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source_dataset_versions: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    data_sufficiency_status: Mapped[str] = mapped_column(String(24), default="SUFFICIENT")
    predicted_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lower_90: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    upper_90: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    probability: Mapped[float] = mapped_column(Float, default=0.0)
    risk_category: Mapped[str] = mapped_column(String(32), default="Moderate Risk", index=True)
    confidence_level: Mapped[str] = mapped_column(String(24), default="MEDIUM")
    meteorological_risk_prob: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    agricultural_risk_prob: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    groundwater_risk_prob: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    expected_rainfall_anomaly_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    expected_soil_moisture_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    predicted_gwl_depth_m_bgl: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    composite_weights: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    shap_factors: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    explanation_en: Mapped[str] = mapped_column(Text, default="")
    explanation_hi: Mapped[str] = mapped_column(Text, default="")
    explanation_mr: Mapped[str] = mapped_column(Text, default="")
    preventive_actions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)

    predictions: Mapped[List["DroughtForecastPrediction"]] = relationship(
        "DroughtForecastPrediction", back_populates="forecast", cascade="all, delete-orphan"
    )


class DroughtForecastPrediction(Base):
    __tablename__ = "jalrakshak_forecast_predictions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    forecast_id: Mapped[str] = mapped_column(ForeignKey("jalrakshak_forecasts.id", ondelete="CASCADE"), nullable=False, index=True)
    step_day: Mapped[int] = mapped_column(Integer, nullable=False)
    window_date: Mapped[str] = mapped_column(String(32), nullable=False)
    predicted_value: Mapped[float] = mapped_column(Float, nullable=False)
    lower_bound: Mapped[float] = mapped_column(Float, nullable=False)
    upper_bound: Mapped[float] = mapped_column(Float, nullable=False)
    probability: Mapped[float] = mapped_column(Float, default=0.0)

    forecast: Mapped[DroughtForecast] = relationship("DroughtForecast", back_populates="predictions")


# ---------------------------------------------------------------------------
# 5. Early Warning Alerts & Preventive Interventions
# ---------------------------------------------------------------------------


class DroughtAlert(Base):
    __tablename__ = "jalrakshak_drought_alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    alert_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    forecast_id: Mapped[Optional[str]] = mapped_column(ForeignKey("jalrakshak_forecasts.id", ondelete="SET NULL"), nullable=True, index=True)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    taluka_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    horizon_days: Mapped[int] = mapped_column(Integer, default=30)
    risk_category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    probability: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(32), default="NEW", index=True)  # NEW | ACKNOWLEDGED | ACTION_IN_PROGRESS | RESOLVED
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="")
    top_factors: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    preventive_recommendations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    assigned_to_user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    assigned_role: Mapped[str] = mapped_column(String(64), default="water_manager")
    acknowledged_by_user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    feedback_notes: Mapped[str] = mapped_column(Text, default="")
    post_intervention_outcome: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class JalrakshakIntervention(Base):
    __tablename__ = "jalrakshak_interventions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    alert_id: Mapped[Optional[str]] = mapped_column(ForeignKey("jalrakshak_drought_alerts.id", ondelete="SET NULL"), nullable=True, index=True)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    taluka_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    intervention_type: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    hydrogeology_check: Mapped[str] = mapped_column(String(200), default="Verified against local lithology & soil suitability")
    expected_benefit: Mapped[str] = mapped_column(String(200), default="")
    stakeholder: Mapped[str] = mapped_column(String(120), default="District Water Management Officer")
    priority: Mapped[str] = mapped_column(String(24), default="HIGH")
    status: Mapped[str] = mapped_column(String(32), default="PROPOSED", index=True)  # PROPOSED | APPROVED | IN_PROGRESS | COMPLETED | VERIFIED
    created_by_user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
