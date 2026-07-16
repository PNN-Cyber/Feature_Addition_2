"""add review reciprocity stats"""

import sqlalchemy as sa

from alembic import op

revision = "092644fb3579"
down_revision = "20261026_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "review_reciprocity_stats",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("week_start_date", sa.Date(), nullable=False),
        sa.Column(
            "reviews_given",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "reviews_received",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "reciprocity_ratio",
            sa.Numeric(5, 2),
            nullable=True,
        ),
        sa.Column(
            "computed_at",
            sa.DateTime(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "week_start_date",
            name="uq_review_reciprocity_week",
        ),
    )

    op.create_index(
        op.f("ix_review_reciprocity_stats_id"),
        "review_reciprocity_stats",
        ["id"],
        unique=False,
    )

    op.create_index(
        op.f("ix_review_reciprocity_stats_user_id"),
        "review_reciprocity_stats",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_review_reciprocity_stats_user_id"),
        table_name="review_reciprocity_stats",
    )

    op.drop_index(
        op.f("ix_review_reciprocity_stats_id"),
        table_name="review_reciprocity_stats",
    )

    op.drop_table("review_reciprocity_stats")
