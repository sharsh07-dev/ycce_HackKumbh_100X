"""Initial AquaSentinel AI schema (28 tables + TimescaleDB hypertables).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-18 10:20:00
"""

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

from app.db.base import Base
from app.models import domain  # noqa: F401

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    if bind.dialect.name == "postgresql":
        # Create TimescaleDB hypertables for high-frequency 6-hourly telemetry and hydromet
        for tbl in ("raw_readings", "validated_readings", "hydromet_observations"):
            op.execute(
                text(
                    f"SELECT create_hypertable('{tbl}', 'timestamp', if_not_exists => TRUE, migrate_data => TRUE);"
                )
            )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
