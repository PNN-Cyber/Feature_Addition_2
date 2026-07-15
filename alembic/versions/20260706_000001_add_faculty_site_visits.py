"""add faculty site visit records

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
    op.add_column("users", sa.Column("faculty_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_users_faculty_id_users", "users", "users", ["faculty_id"], ["id"])
    op.create_index("ix_users_faculty_id", "users", ["faculty_id"])

    op.create_table(
        "faculty_site_visits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("visited_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("visit_date", sa.Date(), nullable=False),
        sa.Column("intern_present", sa.Boolean(), nullable=False),
        sa.Column("prior_intimation_given", sa.Boolean(), nullable=True),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("flagged", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_faculty_site_visits_user_id", "faculty_site_visits", ["user_id"])
    op.create_index("ix_faculty_site_visits_visited_by", "faculty_site_visits", ["visited_by"])


def downgrade() -> None:
    op.drop_index("ix_faculty_site_visits_visited_by", "faculty_site_visits")
    op.drop_index("ix_faculty_site_visits_user_id", "faculty_site_visits")
    op.drop_table("faculty_site_visits")
    op.drop_index("ix_users_faculty_id", "users")
    op.drop_constraint("fk_users_faculty_id_users", "users", type_="foreignkey")
    op.drop_column("users", "faculty_id")
