"""Add Vidarbha Jalrakshak tables for multi-source drought ingestion, features, ML models, forecasts & alerts.

Revision ID: 0003_vidarbha_jalrakshak
Revises: 0002_revoked_tokens
Create Date: 2026-12-18 23:25:00
"""

from typing import Sequence, Union

from alembic import op
from app.models.jalrakshak import (
    DataIngestionJob,
    DataSource,
    District,
    DroughtAlert,
    DroughtForecast,
    DroughtForecastPrediction,
    EnvironmentalFeature,
    GeographicLocation,
    JalrakshakIntervention,
    JalrakshakModel,
    ModelEvaluation,
    ModelTrainingRun,
    ProcessedObservation,
    RawObservation,
    Taluka,
    Village,
)

revision: str = "0003_vidarbha_jalrakshak"
down_revision: Union[str, None] = "0002_revoked_tokens"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLES = [
    DataSource.__table__,
    DataIngestionJob.__table__,
    District.__table__,
    Taluka.__table__,
    Village.__table__,
    GeographicLocation.__table__,
    RawObservation.__table__,
    ProcessedObservation.__table__,
    EnvironmentalFeature.__table__,
    JalrakshakModel.__table__,
    ModelTrainingRun.__table__,
    ModelEvaluation.__table__,
    DroughtForecast.__table__,
    DroughtForecastPrediction.__table__,
    DroughtAlert.__table__,
    JalrakshakIntervention.__table__,
]


def upgrade() -> None:
    bind = op.get_bind()
    for tbl in _TABLES:
        tbl.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    for tbl in reversed(_TABLES):
        tbl.drop(bind=bind, checkfirst=True)
