"""add metric_trends table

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
        "metric_trends",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("metric_key", sa.String(50), nullable=False),
        sa.Column("week_start_date", sa.Date(), nullable=False),
        sa.Column("value", sa.Numeric(8, 2), nullable=True),
        sa.Column("computed_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "metric_key", "week_start_date", name="uq_metric_trend_user_metric_week"),
    )
    op.create_index("ix_metric_trends_user_id", "metric_trends", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_metric_trends_user_id", "metric_trends")
    op.drop_table("metric_trends")
