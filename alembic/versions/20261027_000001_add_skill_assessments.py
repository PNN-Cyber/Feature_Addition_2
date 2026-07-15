"""add skill_assessments table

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
        "skill_assessments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("skill_name", sa.String(), nullable=False),
        sa.Column("phase", sa.String(), nullable=False),
        sa.Column("proficiency", sa.Integer(), nullable=False),
        sa.Column("assessed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "skill_name", "phase", name="uq_skill_assessment_per_phase"),
    )
    op.create_index("ix_skill_assessments_user_id", "skill_assessments", ["user_id"])
    op.create_index("ix_skill_assessments_skill_name", "skill_assessments", ["skill_name"])
    op.create_index("ix_skill_assessments_phase", "skill_assessments", ["phase"])


def downgrade() -> None:
    op.drop_index("ix_skill_assessments_phase", "skill_assessments")
    op.drop_index("ix_skill_assessments_skill_name", "skill_assessments")
    op.drop_index("ix_skill_assessments_user_id", "skill_assessments")
    op.drop_table("skill_assessments")
