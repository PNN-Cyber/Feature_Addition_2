"""add hackathon_locations table with PostGIS geography column

Revision ID: 20261029_000001
Revises: 20261028_000001
Create Date: 2026-10-29 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from geoalchemy2 import Geography

from alembic import op

revision = "20261029_000001"
down_revision = "20261028_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.create_table(
        "hackathon_locations",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "hackathon_id",
            sa.Integer(),
            sa.ForeignKey("hackathons.id", ondelete="CASCADE"),
            unique=True,
            nullable=False,
        ),
        sa.Column("venue_name", sa.String(), nullable=False),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("coordinates", Geography(geometry_type="POINT", srid=4326), nullable=True),
    )
    op.create_index(op.f("ix_hackathon_locations_id"), "hackathon_locations", ["id"], unique=False)
    op.create_index(op.f("ix_hackathon_locations_hackathon_id"), "hackathon_locations", ["hackathon_id"], unique=False)


def downgrade() -> None:
    op.drop_table("hackathon_locations")
