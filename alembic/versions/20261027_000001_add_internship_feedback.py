"""add internship_feedback and internship_feedback_ratings tables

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
        "internship_feedback",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("career_relevance", sa.String(20), nullable=True),
        sa.Column("overall_rating", sa.String(20), nullable=True),
        sa.Column("work_description", sa.Text(), nullable=True),
        sa.Column("most_significant_accomplishment", sa.Text(), nullable=True),
        sa.Column("dislikes", sa.Text(), nullable=True),
        sa.Column("suggestions", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_internship_feedback_user_id"),
    )
    op.create_index("ix_internship_feedback_user_id", "internship_feedback", ["user_id"])

    op.create_table(
        "internship_feedback_ratings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "feedback_id",
            sa.Integer(),
            sa.ForeignKey("internship_feedback.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("statement_key", sa.String(50), nullable=False),
        sa.Column("rating", sa.String(20), nullable=False),
        sa.UniqueConstraint("feedback_id", "statement_key", name="uq_feedback_rating_statement"),
    )
    op.create_index("ix_internship_feedback_ratings_feedback_id", "internship_feedback_ratings", ["feedback_id"])


def downgrade() -> None:
    op.drop_index("ix_internship_feedback_ratings_feedback_id", "internship_feedback_ratings")
    op.drop_table("internship_feedback_ratings")
    op.drop_index("ix_internship_feedback_user_id", "internship_feedback")
    op.drop_table("internship_feedback")
