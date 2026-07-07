"""accept demonstrates_creativity supervisor evaluation parameter

Revision ID: 20261029_000001
Revises: 20261028_000001
Create Date: 2026-10-29 00:00:00
"""

from __future__ import annotations

from alembic import op

revision = "20261029_000001"
down_revision = "20261028_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("supervisor_evaluation_ratings") as batch_op:
        batch_op.drop_constraint("ck_supervisor_evaluation_rating_parameter_key", type_="check")
        batch_op.create_check_constraint(
            "ck_supervisor_evaluation_rating_parameter_key",
            "parameter_key IN ("
            "'gives_professional_appearance', "
            "'shows_good_judgment', "
            "'demonstrates_creativity'"
            ")",
        )


def downgrade() -> None:
    with op.batch_alter_table("supervisor_evaluation_ratings") as batch_op:
        batch_op.drop_constraint("ck_supervisor_evaluation_rating_parameter_key", type_="check")
        batch_op.create_check_constraint(
            "ck_supervisor_evaluation_rating_parameter_key",
            "parameter_key IN ('gives_professional_appearance', 'shows_good_judgment')",
        )
