"""add deadline_improvement_rewards table

Revision ID: 20261027_000002
Revises: 20261026_000001
Create Date: 2026-10-27 00:00:01
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261027_000002"
down_revision = "20261026_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "deadline_improvement_rewards",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("intern_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("deadline_type", sa.String(50), nullable=False),
        sa.Column("reward_key", sa.String(80), nullable=False),
        sa.Column("reward_label", sa.String(120), nullable=False),
        sa.Column("reward_period_start", sa.Date(), nullable=False),
        sa.Column("reward_period_end", sa.Date(), nullable=False),
        sa.Column("evidence_note", sa.Text(), nullable=True),
        sa.Column("awarded_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("awarded_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "intern_id",
            "deadline_type",
            "reward_period_start",
            "reward_period_end",
            name="uq_deadline_improvement_reward_period",
        ),
    )
    op.create_index("ix_deadline_improvement_rewards_intern_id", "deadline_improvement_rewards", ["intern_id"])
    op.create_index("ix_deadline_improvement_rewards_batch_id", "deadline_improvement_rewards", ["batch_id"])
    op.create_index("ix_deadline_improvement_rewards_deadline_type", "deadline_improvement_rewards", ["deadline_type"])
    op.create_index("ix_deadline_improvement_rewards_awarded_by", "deadline_improvement_rewards", ["awarded_by"])


def downgrade() -> None:
    op.drop_index("ix_deadline_improvement_rewards_awarded_by", "deadline_improvement_rewards")
    op.drop_index("ix_deadline_improvement_rewards_deadline_type", "deadline_improvement_rewards")
    op.drop_index("ix_deadline_improvement_rewards_batch_id", "deadline_improvement_rewards")
    op.drop_index("ix_deadline_improvement_rewards_intern_id", "deadline_improvement_rewards")
    op.drop_table("deadline_improvement_rewards")
