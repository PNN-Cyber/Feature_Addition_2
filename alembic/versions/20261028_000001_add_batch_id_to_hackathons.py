"""add batch_id to hackathons table

Revision ID: 20261028_000001
Revises: 20261027_000002
Create Date: 2026-10-28 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261028_000001"
down_revision = "20261027_000002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("hackathons", sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id"), nullable=True))
    op.create_index(op.f("ix_hackathons_batch_id"), "hackathons", ["batch_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_hackathons_batch_id"), table_name="hackathons")
    op.drop_column("hackathons", "batch_id")
