"""add pinned_projects table

Revision ID: 20261102_000001
Revises: 20261101_000002
Create Date: 2026-11-02 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261102_000001"
down_revision = "20261101_000002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pinned_projects",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column(
            "project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
        ),
    )
    op.create_index(op.f("ix_pinned_projects_id"), "pinned_projects", ["id"], unique=False)
    op.create_index(op.f("ix_pinned_projects_user_id"), "pinned_projects", ["user_id"], unique=False)
    op.create_index(op.f("ix_pinned_projects_project_id"), "pinned_projects", ["project_id"], unique=False)
    op.create_unique_constraint("uq_pinned_project", "pinned_projects", ["user_id", "project_id"])


def downgrade() -> None:
    op.drop_constraint("uq_pinned_project", "pinned_projects")
    op.drop_index(op.f("ix_pinned_projects_project_id"), table_name="pinned_projects")
    op.drop_index(op.f("ix_pinned_projects_user_id"), table_name="pinned_projects")
    op.drop_index(op.f("ix_pinned_projects_id"), table_name="pinned_projects")
    op.drop_table("pinned_projects")
