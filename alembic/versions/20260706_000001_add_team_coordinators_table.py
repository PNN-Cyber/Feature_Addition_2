"""add team_coordinators table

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
        "team_coordinators",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("assigned_by", sa.Integer(), nullable=True),
        sa.Column("assigned_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assigned_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "team_id", name="uq_team_coordinator_user_team"),
    )
    op.create_index("ix_team_coordinators_user_id", "team_coordinators", ["user_id"])
    op.create_index("ix_team_coordinators_team_id", "team_coordinators", ["team_id"])
    op.create_index("ix_team_coordinators_assigned_by", "team_coordinators", ["assigned_by"])


def downgrade() -> None:
    op.drop_index("ix_team_coordinators_assigned_by", table_name="team_coordinators")
    op.drop_index("ix_team_coordinators_team_id", table_name="team_coordinators")
    op.drop_index("ix_team_coordinators_user_id", table_name="team_coordinators")
    op.drop_table("team_coordinators")
