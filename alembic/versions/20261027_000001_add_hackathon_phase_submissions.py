"""add hackathon phase submission tracking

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
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_hackathons_id", "hackathons", ["id"])
    op.create_index("ix_hackathons_name", "hackathons", ["name"])

    op.create_table(
        "hackathon_phases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("hackathon_id", sa.Integer(), sa.ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("hackathon_id", "name", name="uq_hackathon_phase_name"),
    )
    op.create_index("ix_hackathon_phases_id", "hackathon_phases", ["id"])
    op.create_index("ix_hackathon_phases_hackathon_id", "hackathon_phases", ["hackathon_id"])

    op.create_table(
        "hackathon_submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("hackathon_id", sa.Integer(), sa.ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("phase_id", sa.Integer(), sa.ForeignKey("hackathon_phases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("submitted_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("submitted_at", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
    )
    op.create_index("ix_hackathon_submissions_id", "hackathon_submissions", ["id"])
    op.create_index("ix_hackathon_submissions_hackathon_id", "hackathon_submissions", ["hackathon_id"])
    op.create_index("ix_hackathon_submissions_phase_id", "hackathon_submissions", ["phase_id"])
    op.create_index("ix_hackathon_submissions_status", "hackathon_submissions", ["status"])


def downgrade() -> None:
    op.drop_index("ix_hackathon_submissions_status", "hackathon_submissions")
    op.drop_index("ix_hackathon_submissions_phase_id", "hackathon_submissions")
    op.drop_index("ix_hackathon_submissions_hackathon_id", "hackathon_submissions")
    op.drop_index("ix_hackathon_submissions_id", "hackathon_submissions")
    op.drop_table("hackathon_submissions")
    op.drop_index("ix_hackathon_phases_hackathon_id", "hackathon_phases")
    op.drop_index("ix_hackathon_phases_id", "hackathon_phases")
    op.drop_table("hackathon_phases")
    op.drop_index("ix_hackathons_name", "hackathons")
    op.drop_index("ix_hackathons_id", "hackathons")
    op.drop_table("hackathons")
