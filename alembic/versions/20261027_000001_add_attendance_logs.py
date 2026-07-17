"""add attendance_logs table for daily QR check-in/out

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
        "attendance_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("login_time", sa.DateTime(), nullable=False),
        sa.Column("logout_time", sa.DateTime(), nullable=True),
        sa.Column("scanned_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.UniqueConstraint("user_id", "date", name="uq_attendance_per_day"),
    )
    op.create_index("ix_attendance_logs_user_id", "attendance_logs", ["user_id"])
    op.create_index("ix_attendance_logs_date", "attendance_logs", ["date"])


def downgrade() -> None:
    op.drop_index("ix_attendance_logs_date", "attendance_logs")
    op.drop_index("ix_attendance_logs_user_id", "attendance_logs")
    op.drop_table("attendance_logs")
