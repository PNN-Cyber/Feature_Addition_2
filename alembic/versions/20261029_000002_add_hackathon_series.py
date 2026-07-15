"""add hackathon_series table and series_id to hackathons

Revision ID: 20261029_000002
Revises: 20261029_000001
Create Date: 2026-10-29 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261029_000002"
down_revision = "20261029_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hackathon_series",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id"), nullable=True),
        sa.Column("frequency", sa.String(), nullable=False),
        sa.Column("interval", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "custom_dates", sa.Text(), nullable=True, comment="JSON array of ISO datetime strings for custom frequency."
        ),
        sa.Column("start_date", sa.DateTime(), nullable=False),
        sa.Column("end_date", sa.DateTime(), nullable=False),
        sa.Column("duration_hours", sa.Integer(), nullable=False, server_default="24"),
        sa.Column("max_team_size", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(op.f("ix_hackathon_series_id"), "hackathon_series", ["id"], unique=False)
    op.create_index(op.f("ix_hackathon_series_batch_id"), "hackathon_series", ["batch_id"], unique=False)

    op.add_column(
        "hackathons",
        sa.Column("series_id", sa.Integer(), sa.ForeignKey("hackathon_series.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index(op.f("ix_hackathons_series_id"), "hackathons", ["series_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_hackathons_series_id"), table_name="hackathons")
    op.drop_column("hackathons", "series_id")
    op.drop_table("hackathon_series")
