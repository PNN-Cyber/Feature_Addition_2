"""add supervisor evaluation rubric

Revision ID: 20260706_000002
Revises: 20261026_000001
Create Date: 2026-07-06 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20260706_000002"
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
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", name="uq_supervisor_evaluations_user_id"),
    )
    op.create_index("ix_supervisor_evaluations_user_id", "supervisor_evaluations", ["user_id"])
    op.create_index("ix_supervisor_evaluations_evaluated_by", "supervisor_evaluations", ["evaluated_by"])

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
        sa.UniqueConstraint("evaluation_id", "parameter_key", name="uq_supervisor_eval_parameter"),
    )
    op.create_index(
        "ix_supervisor_evaluation_ratings_evaluation_id", "supervisor_evaluation_ratings", ["evaluation_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_supervisor_evaluation_ratings_evaluation_id", "supervisor_evaluation_ratings")
    op.drop_table("supervisor_evaluation_ratings")
    op.drop_index("ix_supervisor_evaluations_evaluated_by", "supervisor_evaluations")
    op.drop_index("ix_supervisor_evaluations_user_id", "supervisor_evaluations")
    op.drop_table("supervisor_evaluations")
