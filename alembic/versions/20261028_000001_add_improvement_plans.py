"""add improvement_plans and deadline_miss_events tables

Revision ID: 20261028_000001
Revises: 20261027_000001
Create Date: 2026-10-28 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261028_000001"
down_revision = "20261027_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "deadline_miss_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("deadline_type", sa.String(), nullable=False),
        sa.Column("missed_at", sa.DateTime(), nullable=False),
        sa.Column("was_ontime_next", sa.Boolean(), nullable=True),
    )
    op.create_index("ix_deadline_miss_events_user_id", "deadline_miss_events", ["user_id"])
    op.create_index("ix_deadline_miss_events_was_ontime_next", "deadline_miss_events", ["was_ontime_next"])

    op.create_table(
        "improvement_plans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("deadline_type", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="active"),
        sa.Column("acknowledged_at", sa.DateTime(), nullable=True),
        sa.Column("corrected_at", sa.DateTime(), nullable=True),
        sa.Column("consecutive_ontime_threshold", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("consecutive_ontime_count_at_resolution", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_improvement_plans_user_id", "improvement_plans", ["user_id"])
    op.create_index("ix_improvement_plans_status", "improvement_plans", ["status"])


def downgrade() -> None:
    op.drop_index("ix_improvement_plans_status", "improvement_plans")
    op.drop_index("ix_improvement_plans_user_id", "improvement_plans")
    op.drop_table("improvement_plans")
    op.drop_index("ix_deadline_miss_events_was_ontime_next", "deadline_miss_events")
    op.drop_index("ix_deadline_miss_events_user_id", "deadline_miss_events")
    op.drop_table("deadline_miss_events")
