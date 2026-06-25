"""add team_change_enabled to batches

Revision ID: 20261025_000001
Revises: 20261024_000001
Create Date: 2026-10-25 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261025_000001"
down_revision = "20261024_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "batches",
        sa.Column("team_change_enabled", sa.Boolean(), nullable=False, server_default="false"),
    )


def downgrade() -> None:
    op.drop_column("batches", "team_change_enabled")
