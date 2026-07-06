"""add worklog_faculty_approvals table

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
        "worklog_faculty_approvals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("week_start_date", sa.Date(), nullable=False),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.Column("approved_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("user_id", "week_start_date", name="uq_faculty_approval_week"),
    )
    op.create_index("ix_worklog_faculty_approvals_user_id", "worklog_faculty_approvals", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_worklog_faculty_approvals_user_id", "worklog_faculty_approvals")
    op.drop_table("worklog_faculty_approvals")
