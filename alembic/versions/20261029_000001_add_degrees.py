"""add degrees table

Revision ID: 20261029_000001
Revises: 20261028_000001
Create Date: 2026-10-29 00:00:01
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261029_000001"
down_revision = "20261028_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "degrees",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("level", sa.String(20), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="true"),
        sa.UniqueConstraint("name", name="uq_degrees_name"),
    )
    op.create_index(op.f("ix_degrees_id"), "degrees", ["id"], unique=False)
    op.add_column("users", sa.Column("degree_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_users_degree_id_degrees", "users", "degrees", ["degree_id"], ["id"])


def downgrade() -> None:
    op.drop_constraint("fk_users_degree_id_degrees", "users", type_="foreignkey")
    op.drop_column("users", "degree_id")
    op.drop_index(op.f("ix_degrees_id"), table_name="degrees")
    op.drop_table("degrees")
