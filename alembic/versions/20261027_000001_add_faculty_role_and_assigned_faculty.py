"""add faculty role and assigned-faculty relationship

Revision ID: 20261027_000001
revision = "20261027_000003"
Create Date: 2026-10-27 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261027_000003"
down_revision = "20261027_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("faculty_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True))
    op.create_index("ix_users_faculty_id", "users", ["faculty_id"])


def downgrade() -> None:
    op.drop_index("ix_users_faculty_id", table_name="users")
    op.drop_column("users", "faculty_id")
