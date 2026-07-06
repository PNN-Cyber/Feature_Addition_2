"""add deadline_interventions table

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
        "deadline_interventions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("intern_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("deadline_type", sa.String(50), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_deadline_interventions_intern_id", "deadline_interventions", ["intern_id"])
    op.create_index("ix_deadline_interventions_batch_id", "deadline_interventions", ["batch_id"])
    op.create_index("ix_deadline_interventions_deadline_type", "deadline_interventions", ["deadline_type"])
    op.create_index("ix_deadline_interventions_status", "deadline_interventions", ["status"])
    op.create_index("ix_deadline_interventions_created_by", "deadline_interventions", ["created_by"])


def downgrade() -> None:
    op.drop_index("ix_deadline_interventions_created_by", "deadline_interventions")
    op.drop_index("ix_deadline_interventions_status", "deadline_interventions")
    op.drop_index("ix_deadline_interventions_deadline_type", "deadline_interventions")
    op.drop_index("ix_deadline_interventions_batch_id", "deadline_interventions")
    op.drop_index("ix_deadline_interventions_intern_id", "deadline_interventions")
    op.drop_table("deadline_interventions")
