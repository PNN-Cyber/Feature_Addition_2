"""add_supervisor_evaluations

Revision ID: 20261028_000001
Revises: 20261026_000001
Create Date: 2026-10-28 00:00:01.000000

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261028_000001"
down_revision: Union[str, None] = "20261026_000001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── supervisor_evaluations ─────────────────────────────────────────────────
    op.create_table(
        "supervisor_evaluations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("intern_id", sa.Integer(), nullable=False),
        sa.Column("mentor_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["intern_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mentor_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("intern_id", "mentor_id", "batch_id", name="uq_supervisor_evaluation"),
    )
    op.create_index(op.f("ix_supervisor_evaluations_id"), "supervisor_evaluations", ["id"], unique=False)
    op.create_index(
        op.f("ix_supervisor_evaluations_intern_id"), "supervisor_evaluations", ["intern_id"], unique=False
    )
    op.create_index(
        op.f("ix_supervisor_evaluations_mentor_id"), "supervisor_evaluations", ["mentor_id"], unique=False
    )
    op.create_index(
        op.f("ix_supervisor_evaluations_batch_id"), "supervisor_evaluations", ["batch_id"], unique=False
    )

    # ── supervisor_evaluation_ratings ──────────────────────────────────────────
    op.create_table(
        "supervisor_evaluation_ratings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("evaluation_id", sa.Integer(), nullable=False),
        sa.Column("parameter_key", sa.String(length=100), nullable=False),
        sa.Column("rating", sa.String(length=50), nullable=False),
        sa.ForeignKeyConstraint(["evaluation_id"], ["supervisor_evaluations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("evaluation_id", "parameter_key", name="uq_evaluation_rating"),
    )
    op.create_index(
        op.f("ix_supervisor_evaluation_ratings_id"), "supervisor_evaluation_ratings", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_supervisor_evaluation_ratings_evaluation_id"),
        "supervisor_evaluation_ratings",
        ["evaluation_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_supervisor_evaluation_ratings_evaluation_id"), table_name="supervisor_evaluation_ratings"
    )
    op.drop_index(op.f("ix_supervisor_evaluation_ratings_id"), table_name="supervisor_evaluation_ratings")
    op.drop_table("supervisor_evaluation_ratings")

    op.drop_index(op.f("ix_supervisor_evaluations_batch_id"), table_name="supervisor_evaluations")
    op.drop_index(op.f("ix_supervisor_evaluations_mentor_id"), table_name="supervisor_evaluations")
    op.drop_index(op.f("ix_supervisor_evaluations_intern_id"), table_name="supervisor_evaluations")
    op.drop_index(op.f("ix_supervisor_evaluations_id"), table_name="supervisor_evaluations")
    op.drop_table("supervisor_evaluations")
