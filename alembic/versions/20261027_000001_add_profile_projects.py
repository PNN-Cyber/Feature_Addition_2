"""add profile_projects table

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
        "profile_projects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("tech_stack", sa.ARRAY(sa.String()), nullable=True),
        sa.Column("project_url", sa.String(500), nullable=True),
        sa.Column("repo_url", sa.String(500), nullable=True),
        sa.Column("gitlab_project_path", sa.String(255), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
    )
    op.create_index("ix_profile_projects_user_id", "profile_projects", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_profile_projects_user_id", "profile_projects")
    op.drop_table("profile_projects")
