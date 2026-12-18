"""Add revoked_tokens table for real-time JWT revocation.

Revision ID: 0002_revoked_tokens
Revises: 0001_initial_schema
Create Date: 2026-12-18 11:42:00
"""

from typing import Sequence, Union

from alembic import op
from app.models.domain import RevokedToken

revision: str = "0002_revoked_tokens"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    RevokedToken.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    op.drop_table("revoked_tokens")
