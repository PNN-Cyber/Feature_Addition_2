"""add faculty role and faculty_id to users

Revision ID: 20261201_000001
Revises: 20261026_000001
Create Date: 2026-12-01 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261201_000001"
down_revision = "20261026_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("faculty_id", sa.Integer(), nullable=True))
    op.create_index(op.f("ix_users_faculty_id"), "users", ["faculty_id"], unique=False)
    op.create_foreign_key("fk_users_faculty_id_users", "users", "users", ["faculty_id"], ["id"])


def downgrade() -> None:
    op.drop_constraint("fk_users_faculty_id_users", "users", type_="foreignkey")
    op.drop_index(op.f("ix_users_faculty_id"), table_name="users")
    op.drop_column("users", "faculty_id")
