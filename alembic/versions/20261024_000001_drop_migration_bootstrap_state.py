"""drop migration_bootstrap_state legacy table

Revision ID: 20261024_000001
Revises: 20261023_000001
Create Date: 2026-10-24 00:00:01
"""

from __future__ import annotations

from alembic import op

revision = "20261024_000001"
down_revision = "20261023_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS migration_bootstrap_state")


def downgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS migration_bootstrap_state (
            key   VARCHAR PRIMARY KEY,
            value VARCHAR,
            created_at TIMESTAMPTZ DEFAULT now()
        )
        """
    )
