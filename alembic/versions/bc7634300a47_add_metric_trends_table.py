"""add metric_trends table"""

import sqlalchemy as sa

from alembic import op

revision = "bc7634300a47"
down_revision = "20261028_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "metric_trends",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("metric_key", sa.String(length=50), nullable=False),
        sa.Column("week_start_date", sa.Date(), nullable=False),
        sa.Column("value", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("computed_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "metric_key", "week_start_date", name="uq_user_metric_week"),
    )
    op.create_index(op.f("ix_metric_trends_id"), "metric_trends", ["id"], unique=False)
    op.create_index(op.f("ix_metric_trends_user_id"), "metric_trends", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_metric_trends_user_id"), table_name="metric_trends")
    op.drop_index(op.f("ix_metric_trends_id"), table_name="metric_trends")
    op.drop_table("metric_trends")
