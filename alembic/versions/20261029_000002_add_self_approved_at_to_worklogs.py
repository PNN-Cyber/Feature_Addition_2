"""add self_approved_at to worklogs

Revision ID: 20261029_000002
Revises: 20261029_000001
Create Date: 2026-10-29 00:00:01
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261029_000002"
down_revision = "20261029_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "worklogs",
        sa.Column("self_approved_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("worklogs", "self_approved_at")
