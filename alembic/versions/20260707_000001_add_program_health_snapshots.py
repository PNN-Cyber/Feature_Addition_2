"""add program health snapshots

Revision ID: 20260707_000001
Revises: 20260706_000002
Create Date: 2026-07-07 00:00:00
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260707_000001"
down_revision = "20260706_000002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "program_health_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("metric_key", sa.String(50), nullable=False),
        sa.Column("scope_type", sa.String(20), nullable=False),
        sa.Column("scope_id", sa.Integer(), nullable=True),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("value", sa.Numeric(10, 2), nullable=True),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "metric_key", "scope_type", "scope_id", "period_start", "period_end",
            name="uq_program_health_snapshot_period",
        ),
    )
    op.create_index("ix_program_health_snapshots_metric_key", "program_health_snapshots", ["metric_key"])
    op.create_index("ix_program_health_snapshots_scope", "program_health_snapshots", ["scope_type", "scope_id"])


def downgrade() -> None:
    op.drop_index("ix_program_health_snapshots_scope", "program_health_snapshots")
    op.drop_index("ix_program_health_snapshots_metric_key", "program_health_snapshots")
    op.drop_table("program_health_snapshots")