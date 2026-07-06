"""add departmental_coordinators table

Revision ID: 20261027_000001
Revises: 20261026_000001
Create Date: 2026-10-27
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "20261027_000001"
down_revision: Union[str, None] = "20261026_000001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "departmental_coordinators",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("assigned_by", sa.Integer(), nullable=True),
        sa.Column("assigned_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assigned_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "batch_id", name="uq_departmental_coordinator_user_batch"),
    )
    op.create_index("ix_departmental_coordinators_user_id", "departmental_coordinators", ["user_id"])
    op.create_index("ix_departmental_coordinators_batch_id", "departmental_coordinators", ["batch_id"])


def downgrade() -> None:
    op.drop_index("ix_departmental_coordinators_batch_id", table_name="departmental_coordinators")
    op.drop_index("ix_departmental_coordinators_user_id", table_name="departmental_coordinators")
    op.drop_table("departmental_coordinators")
