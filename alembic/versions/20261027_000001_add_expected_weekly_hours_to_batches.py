"""add expected_weekly_hours to batches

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
    op.add_column(
        "batches",
        sa.Column("expected_weekly_hours", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("batches", "expected_weekly_hours")
