"""Add JalSankat Response OS normalized drought relief coordination tables.

Revision ID: 0004_jalsankat_response_os
Revises: 0003_vidarbha_jalrakshak
Create Date: 2026-12-19 00:50:00
"""

from typing import Sequence, Union

from alembic import op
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
    VillageWaterDemand,
    WaterSourceMeasurement,
)

revision: str = "0004_jalsankat_response_os"
down_revision: Union[str, None] = "0003_vidarbha_jalrakshak"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLES = [
    ReliefVillage.__table__,
    VillageWaterDemand.__table__,
    ReliefWaterSource.__table__,
    WaterSourceMeasurement.__table__,
    CitizenReport.__table__,
    AllocationPlan.__table__,
    AllocationItem.__table__,
    Tanker.__table__,
    TankerTrip.__table__,
    DeliveryVerification.__table__,
    ReliefFieldTask.__table__,
    ReliefFieldReport.__table__,
    RestorationProject.__table__,
    ReliefAlert.__table__,
]


def upgrade() -> None:
    bind = op.get_bind()
    for tbl in _TABLES:
        tbl.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    for tbl in reversed(_TABLES):
        tbl.drop(bind=bind, checkfirst=True)
