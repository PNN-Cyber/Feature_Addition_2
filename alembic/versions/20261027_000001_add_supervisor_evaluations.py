"""add supervisor_evaluations table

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
        "supervisor_evaluations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("intern_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("mentor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parameter", sa.String(100), nullable=False),
        sa.Column("rating", sa.String(50), nullable=False),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("intern_id", "mentor_id", "parameter", name="uq_supervisor_evaluation_param"),
    )
    op.create_index("ix_supervisor_evaluations_intern_id", "supervisor_evaluations", ["intern_id"])
    op.create_index("ix_supervisor_evaluations_mentor_id", "supervisor_evaluations", ["mentor_id"])


def downgrade() -> None:
    op.drop_index("ix_supervisor_evaluations_mentor_id", "supervisor_evaluations")
    op.drop_index("ix_supervisor_evaluations_intern_id", "supervisor_evaluations")
    op.drop_table("supervisor_evaluations")
