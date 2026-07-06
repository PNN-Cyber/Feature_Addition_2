import sqlalchemy as sa

from alembic import op

revision = "20261028_000001"
down_revision = "20261026_000001_add_mentor_groups"
branch_labels = None
depends_on = None


def upgrade():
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

    op.create_foreign_key(
        "fk_users_institution_id",
        "users",
        "institutions",
        ["institution_id"],
        ["id"],
    )


def downgrade():
    op.drop_constraint(
        "fk_users_institution_id",
        "users",
        type_="foreignkey",
    )

    op.drop_table("institutions")
