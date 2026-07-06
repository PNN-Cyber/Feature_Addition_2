"""add worklog_faculty_approvals table

Revision ID: 20261202_000001
Revises: 20261201_000001
Create Date: 2026-12-02 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261202_000001"
down_revision = "20261201_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "worklog_faculty_approvals",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("week_start_date", sa.Date(), nullable=False),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("comments", sa.String(), nullable=True),
        sa.Column("approved_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("user_id", "week_start_date", name="uq_worklog_faculty_approval"),
    )
    op.create_index(
        op.f("ix_worklog_faculty_approvals_user_id"), "worklog_faculty_approvals", ["user_id"], unique=False
    )
    op.create_index(
        op.f("ix_worklog_faculty_approvals_week_start_date"),
        "worklog_faculty_approvals",
        ["week_start_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_worklog_faculty_approvals_approved_by"), "worklog_faculty_approvals", ["approved_by"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_worklog_faculty_approvals_approved_by"), table_name="worklog_faculty_approvals")
    op.drop_index(op.f("ix_worklog_faculty_approvals_week_start_date"), table_name="worklog_faculty_approvals")
    op.drop_index(op.f("ix_worklog_faculty_approvals_user_id"), table_name="worklog_faculty_approvals")
    op.drop_constraint("uq_worklog_faculty_approval", "worklog_faculty_approvals", type_="unique")
    op.drop_table("worklog_faculty_approvals")
