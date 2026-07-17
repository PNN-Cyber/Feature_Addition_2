"""make projects.deployment_url nullable

Revision ID: 20261103_000001
Revises: 20261102_000001
Create Date: 2026-11-03 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261103_000001"
down_revision = "20261102_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("projects", "deployment_url", nullable=True, existing_type=sa.String())


def downgrade() -> None:
    op.alter_column("projects", "deployment_url", nullable=False, existing_type=sa.String())
