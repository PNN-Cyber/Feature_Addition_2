"""add_extension_requests"""

import sqlalchemy as sa

from alembic import op

revision = "dae560db969c"
down_revision = "20261026_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "extension_requests",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("requested_weeks", sa.Integer(), nullable=False),
        sa.Column("current_end_date", sa.String(), nullable=False),
        sa.Column("requested_end_date", sa.String(), nullable=False),
        sa.Column("summary_document_id", sa.Integer(), nullable=False),
        sa.Column("sop", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("reviewed_at", sa.String(), nullable=True),
        sa.Column("comments", sa.String(), nullable=True),
        sa.Column("submitted_at", sa.String(), nullable=False),
    )
    op.create_index(op.f("ix_extension_requests_id"), "extension_requests", ["id"], unique=False)
    op.create_index(op.f("ix_extension_requests_user_id"), "extension_requests", ["user_id"], unique=False)

    op.add_column("users", sa.Column("extended_until", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "extended_until")
    op.drop_index(op.f("ix_extension_requests_user_id"), table_name="extension_requests")
    op.drop_index(op.f("ix_extension_requests_id"), table_name="extension_requests")
    op.drop_table("extension_requests")
