"""add lunch break columns to attendance_logs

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
    op.add_column(
        "attendance_logs",
        sa.Column("lunch_start_time", sa.DateTime(), nullable=True),
    )
    op.add_column(
        "attendance_logs",
        sa.Column("lunch_end_time", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("attendance_logs", "lunch_end_time")
    op.drop_column("attendance_logs", "lunch_start_time")
