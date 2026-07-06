"""add worklogs table

Revision ID: 20261029_000001
Revises: 20261028_000002
Create Date: 2026-10-29 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261029_000001"
down_revision = "20261028_000002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "worklogs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("log_date", sa.Date(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("hours_spent", sa.Numeric(4, 2), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "log_date", name="uq_worklog_user_date"),
    )
    op.create_index("ix_worklogs_user_id", "worklogs", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_worklogs_user_id", "worklogs")
    op.drop_table("worklogs")
