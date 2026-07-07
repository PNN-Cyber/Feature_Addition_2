"""add office_locations table and users.work_location_id FK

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
        "office_locations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("address", sa.String(500)),
        sa.Column("city", sa.String(100)),
        sa.Column("state", sa.String(100)),
        sa.Column("is_remote", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="true"),
    )

    op.add_column("users", sa.Column("work_location_id", sa.Integer(), nullable=True))
    op.create_index("ix_users_work_location_id", "users", ["work_location_id"])
    op.create_foreign_key(
        "fk_users_work_location_id_office_locations", "users", "office_locations", ["work_location_id"], ["id"]
    )


def downgrade() -> None:
    op.drop_constraint("fk_users_work_location_id_office_locations", "users", type_="foreignkey")
    op.drop_index("ix_users_work_location_id", "users")
    op.drop_column("users", "work_location_id")
    op.drop_table("office_locations")
