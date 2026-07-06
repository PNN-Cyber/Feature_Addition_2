"""add knowledge_sharing_events table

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
        "knowledge_sharing_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("helper_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recipient_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("source_type", sa.String(30), nullable=False),
        sa.Column("reference", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("detected_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("helper_user_id", "source_type", "reference", name="uq_knowledge_sharing_event"),
    )
    op.create_index("ix_knowledge_sharing_events_helper_user_id", "knowledge_sharing_events", ["helper_user_id"])


def downgrade() -> None:
    op.drop_index("ix_knowledge_sharing_events_helper_user_id", "knowledge_sharing_events")
    op.drop_table("knowledge_sharing_events")
