"""add weekly milestones and checklist tasks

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
        "milestones",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("week_number", sa.Integer(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("batch_id", "team_id", "week_number", "title", name="uq_milestone_week_title"),
    )
    op.create_index("ix_milestones_batch_id", "milestones", ["batch_id"])
    op.create_index("ix_milestones_team_id", "milestones", ["team_id"])
    op.create_index("ix_milestones_week_number", "milestones", ["week_number"])

    op.create_table(
        "milestone_tasks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("milestone_id", sa.Integer(), sa.ForeignKey("milestones.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("assigned_to", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("estimated_hours", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_milestone_tasks_milestone_id", "milestone_tasks", ["milestone_id"])
    op.create_index("ix_milestone_tasks_assigned_to", "milestone_tasks", ["assigned_to"])


def downgrade() -> None:
    op.drop_index("ix_milestone_tasks_assigned_to", "milestone_tasks")
    op.drop_index("ix_milestone_tasks_milestone_id", "milestone_tasks")
    op.drop_table("milestone_tasks")
    op.drop_index("ix_milestones_week_number", "milestones")
    op.drop_index("ix_milestones_team_id", "milestones")
    op.drop_index("ix_milestones_batch_id", "milestones")
    op.drop_table("milestones")
