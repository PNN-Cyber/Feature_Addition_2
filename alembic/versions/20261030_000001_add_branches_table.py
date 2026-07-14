"""add branches table

Revision ID: 20261030_000001
Revises: 20261029_000001
Create Date: 2026-10-30 00:00:01
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261030_000001"
down_revision = "20261029_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "branches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("degree_id", sa.Integer(), sa.ForeignKey("degrees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="true"),
        sa.UniqueConstraint("degree_id", "name", name="uq_branches_degree_name"),
    )
    op.create_index("ix_branches_degree_id", "branches", ["degree_id"])

    op.add_column("users", sa.Column("branch_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_users_branch_id_branches",
        "users",
        "branches",
        ["branch_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_users_branch_id_branches", "users", type_="foreignkey")
    op.drop_column("users", "branch_id")
    op.drop_table("branches")
