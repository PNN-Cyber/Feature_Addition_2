"""add institutions table

Revision ID: 20261028_000001
Revises: 20261027_000001
Create Date: 2026-10-28 00:00:01
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261028_000001"
down_revision = "20261027_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "institutions",
        sa.Column("id", sa.String(), primary_key=True, nullable=False),
        sa.Column("university_name", sa.String(), nullable=True),
        sa.Column("college_name", sa.String(), nullable=True),
        sa.Column("academic_stream", sa.String(), nullable=True),
        sa.Column("district", sa.String(), nullable=True),
        sa.Column("address", sa.String(), nullable=True),
        sa.Column("code", sa.String(), nullable=True),
        sa.Column("college_type", sa.String(), nullable=True),
        sa.Column("management_type", sa.String(), nullable=True),
        sa.Column("medium", sa.String(), nullable=True),
        sa.Column("synced_at", sa.DateTime(), nullable=False),
    )

    op.execute(
        """
        INSERT INTO institutions (id, college_name, synced_at)
        SELECT users.institution_id, MAX(users.institution_name), CURRENT_TIMESTAMP
        FROM users
        WHERE users.institution_id IS NOT NULL
          AND users.institution_id != ''
        GROUP BY users.institution_id
        """
    )
    op.create_foreign_key(
        "fk_users_institution_id_institutions",
        "users",
        "institutions",
        ["institution_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_users_institution_id_institutions", "users", type_="foreignkey")
    op.drop_table("institutions")
