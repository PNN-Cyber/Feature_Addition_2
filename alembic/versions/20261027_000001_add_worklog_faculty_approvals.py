"""add worklog_faculty_approvals table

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
    op.add_column("users", sa.Column("faculty_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True))
    op.create_index("ix_users_faculty_id", "users", ["faculty_id"])

    op.create_table(
        "worklog_daily_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("work_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("self_approved_at", sa.DateTime(), nullable=True),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.UniqueConstraint("user_id", "work_date", name="uq_worklog_daily_entry_user_date"),
    )
    op.create_index("ix_worklog_daily_entries_user_id", "worklog_daily_entries", ["user_id"])
    op.create_index("ix_worklog_daily_entries_work_date", "worklog_daily_entries", ["work_date"])

    op.create_table(
        "worklog_faculty_approvals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("week_start_date", sa.Date(), nullable=False),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.Column("approved_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("user_id", "week_start_date", name="uq_faculty_approval_week"),
    )
    op.create_index("ix_worklog_faculty_approvals_user_id", "worklog_faculty_approvals", ["user_id"])
    op.create_index("ix_worklog_faculty_approvals_approved_by", "worklog_faculty_approvals", ["approved_by"])


def downgrade() -> None:
    op.drop_index("ix_worklog_faculty_approvals_approved_by", "worklog_faculty_approvals")
    op.drop_index("ix_worklog_faculty_approvals_user_id", "worklog_faculty_approvals")
    op.drop_table("worklog_faculty_approvals")
    op.drop_index("ix_worklog_daily_entries_work_date", "worklog_daily_entries")
    op.drop_index("ix_worklog_daily_entries_user_id", "worklog_daily_entries")
    op.drop_table("worklog_daily_entries")
    op.drop_index("ix_users_faculty_id", "users")
    op.drop_column("users", "faculty_id")
