"""add allotment and skill assessment tables

Revision ID: 20261028_000001
Revises: 20261027_000001
Create Date: 2026-10-28
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "20261028_000001"
down_revision: Union[str, None] = "20261027_000001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. skill_assessments
    op.create_table(
        "skill_assessments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("skill_name", sa.String(length=100), nullable=False),
        sa.Column("proficiency", sa.String(length=20), nullable=False),
        sa.Column("phase", sa.String(length=10), nullable=False),
        sa.Column("assessed_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "skill_name", "phase", name="uq_skill_assessment_user_name_phase"),
    )
    op.create_index("ix_skill_assessments_user_id", "skill_assessments", ["user_id"])

    # 2. project_openings
    op.create_table(
        "project_openings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("required_skills", sa.JSON(), nullable=True),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_project_openings_batch_id", "project_openings", ["batch_id"])

    # 3. allotment_preferences
    op.create_table(
        "allotment_preferences",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("opening_id", sa.Integer(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["opening_id"], ["project_openings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "opening_id", name="uq_allotment_preference_user_opening"),
    )
    op.create_index("ix_allotment_preferences_user_id", "allotment_preferences", ["user_id"])
    op.create_index("ix_allotment_preferences_opening_id", "allotment_preferences", ["opening_id"])

    # 4. allotment_results
    op.create_table(
        "allotment_results",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("opening_id", sa.Integer(), nullable=True),
        sa.Column("matched_preference_rank", sa.Integer(), nullable=True),
        sa.Column("skill_fit_score", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("finalized_by", sa.Integer(), nullable=True),
        sa.Column("finalized_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["opening_id"], ["project_openings.id"]),
        sa.ForeignKeyConstraint(["finalized_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", name="uq_allotment_result_user"),
    )
    op.create_index("ix_allotment_results_user_id", "allotment_results", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_allotment_results_user_id", table_name="allotment_results")
    op.drop_table("allotment_results")
    op.drop_index("ix_allotment_preferences_opening_id", table_name="allotment_preferences")
    op.drop_index("ix_allotment_preferences_user_id", table_name="allotment_preferences")
    op.drop_table("allotment_preferences")
    op.drop_index("ix_project_openings_batch_id", table_name="project_openings")
    op.drop_table("project_openings")
    op.drop_index("ix_skill_assessments_user_id", table_name="skill_assessments")
    op.drop_table("skill_assessments")
