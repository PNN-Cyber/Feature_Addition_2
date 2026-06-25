"""add mentor_groups and mentor_group_members tables

Revision ID: 20261026_000001
Revises: 20261025_000001
Create Date: 2026-10-26 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261026_000001"
down_revision = "20261025_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mentor_groups",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("mentor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.UniqueConstraint("mentor_id", "batch_id", "name", name="uq_mentor_group_name"),
    )
    op.create_index("ix_mentor_groups_mentor_id", "mentor_groups", ["mentor_id"])
    op.create_index("ix_mentor_groups_batch_id", "mentor_groups", ["batch_id"])

    op.create_table(
        "mentor_group_members",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("group_id", sa.Integer(), sa.ForeignKey("mentor_groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.UniqueConstraint("group_id", "user_id", name="uq_mentor_group_member"),
    )
    op.create_index("ix_mentor_group_members_group_id", "mentor_group_members", ["group_id"])
    op.create_index("ix_mentor_group_members_user_id", "mentor_group_members", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_mentor_group_members_user_id", "mentor_group_members")
    op.drop_index("ix_mentor_group_members_group_id", "mentor_group_members")
    op.drop_table("mentor_group_members")
    op.drop_index("ix_mentor_groups_batch_id", "mentor_groups")
    op.drop_index("ix_mentor_groups_mentor_id", "mentor_groups")
    op.drop_table("mentor_groups")
