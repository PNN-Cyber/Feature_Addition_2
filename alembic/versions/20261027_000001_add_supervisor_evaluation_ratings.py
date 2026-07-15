"""add supervisor_evaluation_ratings table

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
        "supervisor_evaluation_ratings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("intern_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("mentor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parameter_key", sa.String(80), nullable=False),
        sa.Column("rating", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            "intern_id",
            "mentor_id",
            "batch_id",
            "parameter_key",
            name="uq_supervisor_evaluation_rating_parameter",
        ),
    )
    op.create_index("ix_supervisor_evaluation_ratings_intern_id", "supervisor_evaluation_ratings", ["intern_id"])
    op.create_index("ix_supervisor_evaluation_ratings_mentor_id", "supervisor_evaluation_ratings", ["mentor_id"])
    op.create_index("ix_supervisor_evaluation_ratings_batch_id", "supervisor_evaluation_ratings", ["batch_id"])


def downgrade() -> None:
    op.drop_index("ix_supervisor_evaluation_ratings_batch_id", "supervisor_evaluation_ratings")
    op.drop_index("ix_supervisor_evaluation_ratings_mentor_id", "supervisor_evaluation_ratings")
    op.drop_index("ix_supervisor_evaluation_ratings_intern_id", "supervisor_evaluation_ratings")
    op.drop_table("supervisor_evaluation_ratings")
