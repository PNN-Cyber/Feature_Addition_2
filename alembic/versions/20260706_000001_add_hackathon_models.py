"""add hackathon and hackathon_submission tables

Revision ID: 20260706_000001
Revises: 20261026_000001
Create Date: 2026-07-06 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20260706_000001"
down_revision = "20261026_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hackathons",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("start_date", sa.String(), nullable=True),
        sa.Column("end_date", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="draft"),
    )
    op.create_index(op.f("ix_hackathons_id"), "hackathons", ["id"], unique=False)
    op.create_index(op.f("ix_hackathons_name"), "hackathons", ["name"], unique=False)

    op.create_table(
        "hackathon_submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("hackathon_id", sa.Integer(), sa.ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("team_name", sa.String(), nullable=False),
        sa.Column("submission_title", sa.String(), nullable=False),
        sa.Column("submission_link", sa.String(), nullable=False),
        sa.Column("submitted_at", sa.String(), nullable=True),
        sa.Column("innovation", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("impact", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("feasibility", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("presentation", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_score", sa.Integer(), nullable=True),
    )
    op.create_index(op.f("ix_hackathon_submissions_id"), "hackathon_submissions", ["id"], unique=False)
    op.create_index(
        op.f("ix_hackathon_submissions_hackathon_id"), "hackathon_submissions", ["hackathon_id"], unique=False
    )
    op.create_index(op.f("ix_hackathon_submissions_team_name"), "hackathon_submissions", ["team_name"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_hackathon_submissions_team_name"), table_name="hackathon_submissions")
    op.drop_index(op.f("ix_hackathon_submissions_hackathon_id"), table_name="hackathon_submissions")
    op.drop_index(op.f("ix_hackathon_submissions_id"), table_name="hackathon_submissions")
    op.drop_table("hackathon_submissions")
    op.drop_index(op.f("ix_hackathons_name"), table_name="hackathons")
    op.drop_index(op.f("ix_hackathons_id"), table_name="hackathons")
    op.drop_table("hackathons")
