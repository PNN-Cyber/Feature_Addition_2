"""add hackathon, phases, registrations, submissions, and submission files tables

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
        "hackathons",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("start_date", sa.DateTime(), nullable=False),
        sa.Column("end_date", sa.DateTime(), nullable=False),
        sa.Column("max_team_size", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(), nullable=False, server_default="draft"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index(op.f("ix_hackathons_id"), "hackathons", ["id"], unique=False)
    op.create_index(op.f("ix_hackathons_status"), "hackathons", ["status"], unique=False)

    op.create_table(
        "hackathon_phases",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("hackathon_id", sa.Integer(), sa.ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("submission_deadline", sa.DateTime(), nullable=False),
        sa.Column("max_score", sa.Float(), nullable=False, server_default="100.0"),
    )
    op.create_index(op.f("ix_hackathon_phases_id"), "hackathon_phases", ["id"], unique=False)
    op.create_index(op.f("ix_hackathon_phases_hackathon_id"), "hackathon_phases", ["hackathon_id"], unique=False)

    op.create_table(
        "hackathon_registrations",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("hackathon_id", sa.Integer(), sa.ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id", ondelete="SET NULL"), nullable=True),
        sa.Column("registered_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(op.f("ix_hackathon_registrations_id"), "hackathon_registrations", ["id"], unique=False)
    op.create_index(
        op.f("ix_hackathon_registrations_hackathon_id"), "hackathon_registrations", ["hackathon_id"], unique=False
    )
    op.create_index(op.f("ix_hackathon_registrations_user_id"), "hackathon_registrations", ["user_id"], unique=False)
    op.create_unique_constraint("uq_hackathon_registration", "hackathon_registrations", ["hackathon_id", "user_id"])

    op.create_table(
        "hackathon_submissions",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("hackathon_id", sa.Integer(), sa.ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("phase_id", sa.Integer(), sa.ForeignKey("hackathon_phases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id", ondelete="SET NULL"), nullable=True),
        sa.Column("submitted_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("evaluator_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("evaluated_at", sa.DateTime(), nullable=True),
    )
    op.create_index(op.f("ix_hackathon_submissions_id"), "hackathon_submissions", ["id"], unique=False)
    op.create_index(
        op.f("ix_hackathon_submissions_hackathon_id"), "hackathon_submissions", ["hackathon_id"], unique=False
    )
    op.create_index(op.f("ix_hackathon_submissions_phase_id"), "hackathon_submissions", ["phase_id"], unique=False)
    op.create_index(op.f("ix_hackathon_submissions_user_id"), "hackathon_submissions", ["user_id"], unique=False)
    op.create_unique_constraint("uq_hackathon_phase_submission", "hackathon_submissions", ["phase_id", "user_id"])

    op.create_table(
        "hackathon_submission_files",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "submission_id",
            sa.Integer(),
            sa.ForeignKey("hackathon_submissions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("file_url", sa.String(), nullable=False),
        sa.Column("order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index(op.f("ix_hackathon_submission_files_id"), "hackathon_submission_files", ["id"], unique=False)
    op.create_index(
        op.f("ix_hackathon_submission_files_submission_id"),
        "hackathon_submission_files",
        ["submission_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("hackathon_submission_files")
    op.drop_table("hackathon_submissions")
    op.drop_table("hackathon_registrations")
    op.drop_table("hackathon_phases")
    op.drop_table("hackathons")
