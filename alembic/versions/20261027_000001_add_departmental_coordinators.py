"""add departmental_coordinators table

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
        "departmental_coordinators",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("assigned_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("assigned_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("user_id", "batch_id", name="uq_departmental_coordinator_user_batch"),
    )
    op.create_index("ix_departmental_coordinators_id", "departmental_coordinators", ["id"])
    op.create_index("ix_departmental_coordinators_user_id", "departmental_coordinators", ["user_id"])
    op.create_index("ix_departmental_coordinators_batch_id", "departmental_coordinators", ["batch_id"])


def downgrade() -> None:
    op.drop_index("ix_departmental_coordinators_batch_id", "departmental_coordinators")
    op.drop_index("ix_departmental_coordinators_user_id", "departmental_coordinators")
    op.drop_index("ix_departmental_coordinators_id", "departmental_coordinators")
    op.drop_table("departmental_coordinators")
