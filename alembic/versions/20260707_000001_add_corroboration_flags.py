"""add corroboration flags table

Revision ID: 20260707_000001
Revises: 3a9717188009
Create Date: 2026-07-07 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20260707_000001"
down_revision = "3a9717188009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "corroboration_flags",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("check_type", sa.String(length=50), nullable=False),
        sa.Column("related_parameter_key", sa.String(length=50), nullable=True),
        sa.Column("resolved", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_corroboration_flags_id"), "corroboration_flags", ["id"], unique=False)
    op.create_index(op.f("ix_corroboration_flags_user_id"), "corroboration_flags", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_corroboration_flags_user_id"), table_name="corroboration_flags")
    op.drop_index(op.f("ix_corroboration_flags_id"), table_name="corroboration_flags")
    op.drop_table("corroboration_flags")
