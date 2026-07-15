"""add review_reciprocity_stats table

Revision ID: 20261027_000001
Revises: 20261026_000001
Create Date: 2026-10-27 00:00:01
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
        "review_reciprocity_stats",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("reciprocity_ratio", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("reviews_given", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reviews_received", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("calculated_at", sa.String(), nullable=False),
    )
    op.create_index(op.f("ix_review_reciprocity_stats_id"), "review_reciprocity_stats", ["id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_review_reciprocity_stats_id"), table_name="review_reciprocity_stats")
    op.drop_table("review_reciprocity_stats")
