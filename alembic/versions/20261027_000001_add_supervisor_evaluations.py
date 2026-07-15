"""add supervisor evaluation tables

Revision ID: 20261027_000001
Revises: 20261026_000001
Create Date: 2026-10-27 00:00:01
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
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("evaluated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("overall_performance", sa.String(20), nullable=True),
        sa.Column("additional_comments", sa.Text(), nullable=True),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_supervisor_evaluations_user_id"),
    )
    op.create_index("ix_supervisor_evaluations_user_id", "supervisor_evaluations", ["user_id"])

    op.create_table(
        "supervisor_evaluation_ratings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "evaluation_id",
            sa.Integer(),
            sa.ForeignKey("supervisor_evaluations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("parameter_key", sa.String(50), nullable=False),
        sa.Column("rating", sa.String(20), nullable=False),
        sa.UniqueConstraint("evaluation_id", "parameter_key", name="uq_supervisor_evaluation_rating_parameter"),
    )
    op.create_index(
        "ix_supervisor_evaluation_ratings_evaluation_id",
        "supervisor_evaluation_ratings",
        ["evaluation_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_supervisor_evaluation_ratings_evaluation_id",
        table_name="supervisor_evaluation_ratings",
    )
    op.drop_table("supervisor_evaluation_ratings")
    op.drop_index("ix_supervisor_evaluations_user_id", table_name="supervisor_evaluations")
    op.drop_table("supervisor_evaluations")
