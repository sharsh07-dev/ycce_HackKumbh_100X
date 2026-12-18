"""SQLAlchemy Models package"""
from app.db.models.water_body import WaterBody
from app.db.models.satellite_scene import SatelliteScene
from app.db.models.satellite_asset import SatelliteAsset
from app.db.models.satellite_observation import SatelliteObservation
from app.db.models.analysis_run import AnalysisRun
from app.db.models.cache_entry import CacheEntry
from app.db.models.telegram_subscriber import TelegramSubscriber
from app.db.models.groundwater import (
    User,
    GWStation,
    GWDataset,
    GroundwaterReading,
    RainfallReading,
    QCResult,
    DepletionResult,
    ForecastRecord,
    GWAlert,
    Recommendation,
    ProcessingJob,
    SimulationRun,
    AuditLog,
)

__all__ = [
    "WaterBody",
    "SatelliteScene",
    "SatelliteAsset",
    "SatelliteObservation",
    "AnalysisRun",
    "CacheEntry",
    "TelegramSubscriber",
    "User",
    "GWStation",
    "GWDataset",
    "GroundwaterReading",
    "RainfallReading",
    "QCResult",
    "DepletionResult",
    "ForecastRecord",
    "GWAlert",
    "Recommendation",
    "ProcessingJob",
    "SimulationRun",
    "AuditLog",
]
