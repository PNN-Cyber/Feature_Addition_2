"""add institutions table and users.institution_id FK

Revision ID: 20261102_000002
Revises: 20261102_000001
Create Date: 2026-11-02 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261102_000002"
down_revision = "20261102_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "institutions",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("university_name", sa.String(200), nullable=False),
        sa.Column("college_name", sa.String(300), nullable=False),
        sa.Column("academic_stream", sa.String(100)),
        sa.Column("district", sa.String(50)),
        sa.Column("address", sa.String(500)),
        sa.Column("code", sa.Integer()),
        sa.Column("college_type", sa.String(20)),
        sa.Column("management_type", sa.String(50)),
        sa.Column("medium", sa.String(20)),
        sa.Column("synced_at", sa.DateTime(), nullable=False),
    )

    # The institutions table starts empty, so any pre-existing users.institution_id
    # values are necessarily orphaned. Null them out rather than fabricating
    # placeholder institution rows — institution_name (the display string) is left
    # untouched, and the next login re-syncs the structured row properly.
    op.execute("UPDATE users SET institution_id = NULL WHERE institution_id IS NOT NULL")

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
