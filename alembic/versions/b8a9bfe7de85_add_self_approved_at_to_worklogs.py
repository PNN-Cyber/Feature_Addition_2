"""add_self_approved_at_to_worklogs"""

import sqlalchemy as sa

from alembic import op

revision = "b8a9bfe7de85"
down_revision = "3a9717188009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("worklogs", sa.Column("self_approved_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("worklogs", "self_approved_at")
