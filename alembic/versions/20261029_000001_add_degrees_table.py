import sqlalchemy as sa

from alembic import op

revision = "20261029_000001"
down_revision = "20261026_000001_add_mentor_groups"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "degrees",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(50), nullable=False, unique=True),
        sa.Column("level", sa.String(20), nullable=True),
        sa.Column(
            "active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )

    op.add_column(
        "users",
        sa.Column(
            "degree_id",
            sa.Integer(),
            nullable=True,
        ),
    )

    op.create_foreign_key(
        "fk_users_degree_id",
        "users",
        "degrees",
        ["degree_id"],
        ["id"],
    )


def downgrade():
    op.drop_constraint(
        "fk_users_degree_id",
        "users",
        type_="foreignkey",
    )
    op.drop_column(
        "users",
        "degree_id",
    )
    op.drop_table("degrees")
