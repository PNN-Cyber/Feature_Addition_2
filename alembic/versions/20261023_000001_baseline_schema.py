"""baseline schema

Revision ID: 20261023_000001
Revises:
Create Date: 2026-10-23 00:00:01
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261023_000001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "batches",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("date", sa.String(), nullable=True),
        sa.Column("start_date", sa.String(), nullable=True),
        sa.Column("end_date", sa.String(), nullable=True),
    )
    op.create_index(op.f("ix_batches_id"), "batches", ["id"], unique=False)
    op.create_index(op.f("ix_batches_name"), "batches", ["name"], unique=True)

    op.create_table(
        "teams",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id"), nullable=False),
        sa.Column("start_date", sa.String(), nullable=False),
        sa.Column("end_date", sa.String(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
    )
    op.create_index(op.f("ix_teams_id"), "teams", ["id"], unique=False)
    op.create_index(op.f("ix_teams_name"), "teams", ["name"], unique=True)

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("corpus_username", sa.String(), nullable=False),
        sa.Column("email", sa.String(), nullable=True),
        sa.Column("institution_id", sa.String(), nullable=True),
        sa.Column("institution_name", sa.String(), nullable=True),
        sa.Column("gitlab_username", sa.String(), nullable=True),
        sa.Column("global_username", sa.String(), nullable=True),
        sa.Column("global_email", sa.String(), nullable=True),
        sa.Column("date_of_joining", sa.String(), nullable=True),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id"), nullable=True),
        sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id"), nullable=True),
    )
    op.create_index(op.f("ix_users_id"), "users", ["id"], unique=False)
    op.create_index(op.f("ix_users_corpus_username"), "users", ["corpus_username"], unique=True)
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)
    op.create_index(op.f("ix_users_gitlab_username"), "users", ["gitlab_username"], unique=True)
    op.create_index(op.f("ix_users_global_email"), "users", ["global_email"], unique=False)
    op.create_index(op.f("ix_users_global_username"), "users", ["global_username"], unique=False)
    op.create_index(op.f("ix_users_institution_id"), "users", ["institution_id"], unique=False)

    op.create_table(
        "team_memberships",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id"), nullable=False),
        sa.Column("joined_at", sa.String(), nullable=False),
        sa.Column("left_at", sa.String(), nullable=True),
    )
    op.create_index(op.f("ix_team_memberships_id"), "team_memberships", ["id"], unique=False)
    op.create_index(op.f("ix_team_memberships_team_id"), "team_memberships", ["team_id"], unique=False)
    op.create_index(op.f("ix_team_memberships_user_id"), "team_memberships", ["user_id"], unique=False)

    op.create_table(
        "mentor_batches",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("mentor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id"), nullable=False),
    )
    op.create_index(op.f("ix_mentor_batches_id"), "mentor_batches", ["id"], unique=False)
    op.create_index(op.f("ix_mentor_batches_batch_id"), "mentor_batches", ["batch_id"], unique=False)
    op.create_index(op.f("ix_mentor_batches_mentor_id"), "mentor_batches", ["mentor_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_mentor_batches_mentor_id"), table_name="mentor_batches")
    op.drop_index(op.f("ix_mentor_batches_batch_id"), table_name="mentor_batches")
    op.drop_index(op.f("ix_mentor_batches_id"), table_name="mentor_batches")
    op.drop_table("mentor_batches")

    op.drop_index(op.f("ix_team_memberships_user_id"), table_name="team_memberships")
    op.drop_index(op.f("ix_team_memberships_team_id"), table_name="team_memberships")
    op.drop_index(op.f("ix_team_memberships_id"), table_name="team_memberships")
    op.drop_table("team_memberships")

    op.drop_index(op.f("ix_users_institution_id"), table_name="users")
    op.drop_index(op.f("ix_users_global_username"), table_name="users")
    op.drop_index(op.f("ix_users_global_email"), table_name="users")
    op.drop_index(op.f("ix_users_gitlab_username"), table_name="users")
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_index(op.f("ix_users_corpus_username"), table_name="users")
    op.drop_index(op.f("ix_users_id"), table_name="users")
    op.drop_table("users")

    op.drop_index(op.f("ix_teams_name"), table_name="teams")
    op.drop_index(op.f("ix_teams_id"), table_name="teams")
    op.drop_table("teams")

    op.drop_index(op.f("ix_batches_name"), table_name="batches")
    op.drop_index(op.f("ix_batches_id"), table_name="batches")
    op.drop_table("batches")
