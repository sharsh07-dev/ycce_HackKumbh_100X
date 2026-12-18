"""Add BHASHINI translation cache table and original_language tracking columns.

Revision ID: 0005_bhashini_translations
Revises: 0004_jalsankat_response_os
Create Date: 2026-12-19 01:00:00
"""

from alembic import op
import sqlalchemy as sa

revision = "0005_bhashini_translations"
down_revision = "0004_jalsankat_response_os"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if "js_citizen_reports" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("js_citizen_reports")}
        if "original_language" not in cols:
            op.add_column(
                "js_citizen_reports",
                sa.Column("original_language", sa.String(16), nullable=False, server_default="en"),
            )

    if "js_field_reports" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("js_field_reports")}
        if "original_language" not in cols:
            op.add_column(
                "js_field_reports",
                sa.Column("original_language", sa.String(16), nullable=False, server_default="en"),
            )

    if "js_translations" not in insp.get_table_names():
        op.create_table(
            "js_translations",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("entity_type", sa.String(48), nullable=False, index=True),
            sa.Column("entity_id", sa.String(64), nullable=False, index=True),
            sa.Column("source_language", sa.String(16), nullable=False, server_default="en"),
            sa.Column("target_language", sa.String(16), nullable=False, index=True),
            sa.Column("original_text", sa.Text(), nullable=False),
            sa.Column("translated_text", sa.Text(), nullable=False),
            sa.Column("provider", sa.String(48), nullable=False, server_default="bhashini_api"),
            sa.Column("model_id", sa.String(120), nullable=False, server_default=""),
            sa.Column("status", sa.String(32), nullable=False, server_default="VERIFIED"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index(
            "ix_js_tr_lookup",
            "js_translations",
            ["entity_type", "entity_id", "source_language", "target_language"],
        )


def downgrade() -> None:
    op.drop_index("ix_js_tr_lookup", table_name="js_translations")
    op.drop_table("js_translations")
    op.drop_column("js_field_reports", "original_language")
    op.drop_column("js_citizen_reports", "original_language")
