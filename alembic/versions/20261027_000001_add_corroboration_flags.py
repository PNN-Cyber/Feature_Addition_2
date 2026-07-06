"""add corroboration_flags table

Revision ID: 20261027_000001
Revises: 20261026_000001
Create Date: 2026-10-27 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261027_000001"
down_revision = "20261026_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "corroboration_flags",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("check_type", sa.String(50), nullable=False),
        sa.Column("flagged_date", sa.Date(), nullable=False),
        sa.Column("related_parameter_key", sa.String(50), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("resolved", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_corroboration_flags_user_id", "corroboration_flags", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_corroboration_flags_user_id", "corroboration_flags")
    op.drop_table("corroboration_flags")
