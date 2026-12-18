"""Pydantic v2 schemas for DWLR ingestion, QC outputs, and fault vs depletion assessments."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class NormalizedReading(BaseModel):
    station_code: str
    timestamp_utc: datetime
    raw_value: Optional[float] = None
    raw_unit: str = "m_bgl"
    depth_m_bgl: Optional[float] = None
    water_level_asl_m: Optional[float] = None
    discharge_lps: Optional[float] = None
    battery_voltage: Optional[float] = None
    signal_csq: Optional[int] = None
    temperature_c: Optional[float] = None
    rainfall_mm: Optional[float] = None
    evapotranspiration_mm: Optional[float] = None
    source: str = "stream_api"
    payload_hash: str
    raw_payload: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    normalization_warnings: List[str] = Field(default_factory=list)


class SensorFaultAssessment(BaseModel):
    reading_status: str  # VALID | SUSPECT | INVALID | MISSING | IMPUTED | DELAYED
    fault_type: str
    sensor_fault_score: float = Field(..., ge=0.0, le=1.0, description="Heuristic/model score (not a calibrated probability)")
    score_type: str = "heuristic_and_ml_score"
    forecast_eligible: bool
    detection_method: str
    explanation: str
    evidence: Dict[str, Any] = Field(default_factory=dict)
    rule_version: str = "qc-v1.0.0"


class AquiferDepletionAssessment(BaseModel):
    depletion_score: float = Field(..., ge=0.0, le=1.0, description="Multi-evidence depletion confidence score")
    is_genuine_depletion: bool
    persistence_steps: int = 0
    cumulative_drop_m: float = 0.0
    rate_m_per_day: float = 0.0
    peer_corroboration: Dict[str, Any] = Field(default_factory=dict)
    outcome_classification: str
    explanation: str


class ReadingQCResult(BaseModel):
    station_code: str
    timestamp_utc: datetime
    raw_value_m_bgl: Optional[float]
    validated_value_m_bgl: Optional[float]
    sensor_fault: SensorFaultAssessment
    aquifer_depletion: AquiferDepletionAssessment


class StationFivePointAssessment(BaseModel):
    station_code: str
    evaluated_at: datetime
    sensor_health: str
    groundwater_trend: str
    depletion_risk: str
    data_confidence: str
    crisis_status: str
    outcome_label: str
    latest_valid_depth_m: Optional[float]
    sensor_fault_count: int
    genuine_depletion_flagged: bool
    evidence: Dict[str, Any] = Field(default_factory=dict)


class TelemetryIngestBatchRequest(BaseModel):
    readings: List[Dict[str, Any]] = Field(..., min_length=1, max_length=25000)
    source: str = "stream_api"
    default_timezone: str = "UTC"
    run_downstream_pipeline: bool = True
