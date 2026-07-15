"""add supervisor evaluations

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
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("evaluation_date", sa.Date(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_supervisor_evaluations_intern_id", "supervisor_evaluations", ["intern_id"])
    op.create_index("ix_supervisor_evaluations_mentor_id", "supervisor_evaluations", ["mentor_id"])
    op.create_index("ix_supervisor_evaluations_batch_id", "supervisor_evaluations", ["batch_id"])

    op.create_table(
        "supervisor_evaluation_ratings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "evaluation_id",
            sa.Integer(),
            sa.ForeignKey("supervisor_evaluations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("parameter_key", sa.String(80), nullable=False),
        sa.Column("rating", sa.String(32), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.UniqueConstraint("evaluation_id", "parameter_key", name="uq_supervisor_evaluation_rating_parameter"),
        sa.CheckConstraint(
            "parameter_key IN ('gives_professional_appearance')",
            name="ck_supervisor_evaluation_rating_parameter_key",
        ),
        sa.CheckConstraint(
            "rating IN ('needs_improvement', 'satisfactory', 'good', 'excellent')",
            name="ck_supervisor_evaluation_rating_value",
        ),
    )
    op.create_index(
        "ix_supervisor_evaluation_ratings_evaluation_id", "supervisor_evaluation_ratings", ["evaluation_id"]
    )
    op.create_index(
        "ix_supervisor_evaluation_ratings_parameter_key", "supervisor_evaluation_ratings", ["parameter_key"]
    )


def downgrade() -> None:
    op.drop_index("ix_supervisor_evaluation_ratings_parameter_key", "supervisor_evaluation_ratings")
    op.drop_index("ix_supervisor_evaluation_ratings_evaluation_id", "supervisor_evaluation_ratings")
    op.drop_table("supervisor_evaluation_ratings")
    op.drop_index("ix_supervisor_evaluations_batch_id", "supervisor_evaluations")
    op.drop_index("ix_supervisor_evaluations_mentor_id", "supervisor_evaluations")
    op.drop_index("ix_supervisor_evaluations_intern_id", "supervisor_evaluations")
    op.drop_table("supervisor_evaluations")
