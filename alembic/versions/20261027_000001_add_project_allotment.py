"""add project allotment tables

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
        "project_openings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("required_skills", sa.JSON(), nullable=True),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_project_openings_batch_id", "project_openings", ["batch_id"])

    op.create_table(
        "allotment_preferences",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("opening_id", sa.Integer(), sa.ForeignKey("project_openings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "opening_id", name="uq_allotment_preference_user_opening"),
    )
    op.create_index("ix_allotment_preferences_user_id", "allotment_preferences", ["user_id"])
    op.create_index("ix_allotment_preferences_opening_id", "allotment_preferences", ["opening_id"])

    op.create_table(
        "allotment_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("opening_id", sa.Integer(), sa.ForeignKey("project_openings.id"), nullable=True),
        sa.Column("matched_preference_rank", sa.Integer(), nullable=True),
        sa.Column("skill_fit_score", sa.Numeric(5, 2), nullable=True),
        sa.Column("finalized_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("finalized_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_allotment_results_user_id", "allotment_results", ["user_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_allotment_results_user_id", "allotment_results")
    op.drop_table("allotment_results")
    op.drop_index("ix_allotment_preferences_opening_id", "allotment_preferences")
    op.drop_index("ix_allotment_preferences_user_id", "allotment_preferences")
    op.drop_table("allotment_preferences")
    op.drop_index("ix_project_openings_batch_id", "project_openings")
    op.drop_table("project_openings")
