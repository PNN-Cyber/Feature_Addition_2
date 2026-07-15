"""add hackathon_projects table for GitLab project links with team members

Revision ID: 20261101_000001
Revises: 20261029_000001
Create Date: 2026-11-01 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261101_000001"
down_revision = "20261029_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hackathon_projects",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("hackathon_id", sa.Integer(), sa.ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "submission_id",
            sa.Integer(),
            sa.ForeignKey("hackathon_submissions.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("gitlab_project_id", sa.Integer(), nullable=False),
        sa.Column("project_path", sa.String(), nullable=False),
        sa.Column(
            "team_members",
            sa.Text(),
            nullable=True,
            comment="JSON array of GitLab usernames validated as project members.",
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(op.f("ix_hackathon_projects_id"), "hackathon_projects", ["id"], unique=False)
    op.create_index(op.f("ix_hackathon_projects_hackathon_id"), "hackathon_projects", ["hackathon_id"], unique=False)
    op.create_index(op.f("ix_hackathon_projects_submission_id"), "hackathon_projects", ["submission_id"], unique=False)
    op.create_unique_constraint("uq_hackathon_project", "hackathon_projects", ["submission_id", "gitlab_project_id"])


def downgrade() -> None:
    op.drop_table("hackathon_projects")
