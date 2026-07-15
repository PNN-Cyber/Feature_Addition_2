"""add attendance table"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "20260707_000001_add_attendance_table"
down_revision = "20261026_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "attendance",
        sa.Column("id", sa.Integer, primary_key=True, index=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("login_time", sa.DateTime, nullable=False),
        sa.Column("logout_time", sa.DateTime, nullable=True),
        sa.Column("date", sa.String, nullable=False),
    )



def downgrade() -> None:
    op.drop_index(op.f("ix_attendance_user_id"), table_name="attendance")
    op.drop_table("attendance")
