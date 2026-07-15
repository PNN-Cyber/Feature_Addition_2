"""add supervisor_evaluation_ratings table (issue #66)

Adds the ``supervisor_evaluation_ratings`` table that stores per-intern
supervisor evaluation ratings.  The table includes DB-level CHECK constraints
that enforce:

  * ``parameter_key`` must be one of the known evaluation parameter keys.
    Currently only ``"performs_dependably"`` is valid (the first parameter
    introduced in this migration).  Add new keys to the constraint AND to
    ``VALID_PARAMETER_KEYS`` in ``infrastructure/models.py`` together.

  * ``rating`` must be one of the 4-point scale values:
    ``needs_improvement``, ``satisfactory``, ``good``, ``excellent``.

Revision ID: 20261027_000001
Revises: 20261026_000001
Create Date: 2026-10-27 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261027_000001"
down_revision = "20261026_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "supervisor_evaluation_ratings",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("intern_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("evaluator_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parameter_key", sa.String(64), nullable=False),
        sa.Column("rating", sa.String(32), nullable=False),
        sa.Column("notes", sa.String(2000), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        # Only one rating per (intern, evaluator, parameter) triplet.
        sa.UniqueConstraint("intern_id", "evaluator_id", "parameter_key", name="uq_evaluation_rating"),
        # DB-level allowlist for parameter keys — update this when adding new parameters.
        sa.CheckConstraint(
            "parameter_key IN ('performs_dependably')",
            name="ck_valid_parameter_key",
        ),
        # DB-level allowlist for the 4-point rating scale.
        sa.CheckConstraint(
            "rating IN ('needs_improvement', 'satisfactory', 'good', 'excellent')",
            name="ck_valid_rating_value",
        ),
    )
    op.create_index(
        "ix_supervisor_evaluation_ratings_id",
        "supervisor_evaluation_ratings",
        ["id"],
        unique=False,
    )
    op.create_index(
        "ix_supervisor_evaluation_ratings_intern_id",
        "supervisor_evaluation_ratings",
        ["intern_id"],
        unique=False,
    )
    op.create_index(
        "ix_supervisor_evaluation_ratings_evaluator_id",
        "supervisor_evaluation_ratings",
        ["evaluator_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_supervisor_evaluation_ratings_evaluator_id", "supervisor_evaluation_ratings")
    op.drop_index("ix_supervisor_evaluation_ratings_intern_id", "supervisor_evaluation_ratings")
    op.drop_index("ix_supervisor_evaluation_ratings_id", "supervisor_evaluation_ratings")
    op.drop_table("supervisor_evaluation_ratings")
