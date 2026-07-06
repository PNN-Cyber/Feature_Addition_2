"""add weekly_worklog_approvals table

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
        "weekly_worklog_approvals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("intern_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("approver_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("week_start_date", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("approved_at", sa.String(), nullable=True),
        sa.Column("rejection_reason", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.UniqueConstraint("intern_id", "week_start_date", name="uq_worklog_approval_week"),
    )
    op.create_index("ix_weekly_worklog_approvals_intern_id", "weekly_worklog_approvals", ["intern_id"])
    op.create_index("ix_weekly_worklog_approvals_approver_id", "weekly_worklog_approvals", ["approver_id"])
    op.create_index("ix_weekly_worklog_approvals_week_start_date", "weekly_worklog_approvals", ["week_start_date"])


def downgrade() -> None:
    op.drop_index("ix_weekly_worklog_approvals_week_start_date", "weekly_worklog_approvals")
    op.drop_index("ix_weekly_worklog_approvals_approver_id", "weekly_worklog_approvals")
    op.drop_index("ix_weekly_worklog_approvals_intern_id", "weekly_worklog_approvals")
    op.drop_table("weekly_worklog_approvals")
