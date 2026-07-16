"""add institution and course tables, link users.institution_id as FK

Revision ID: 20261103_000001
Revises: 20261102_000001
Create Date: 2026-11-03 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261103_000001"
down_revision = "20261102_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    district_enum = sa.Enum(
        "adilabad",
        "bhadradri_kothagudem",
        "hyderabad",
        "jagtial",
        "jangaon",
        "jayashankar_bhupalpally",
        "jogulamba_gadwal",
        "kamareddy",
        "karimnagar",
        "khammam",
        "komaram_bheem_asifabad",
        "mahabubabad",
        "mahabubnagar",
        "mancherial",
        "medak",
        "medchal_malkajgiri",
        "mulugu",
        "nagarkurnool",
        "nalgonda",
        "narayanpet",
        "nirmal",
        "nizamabad",
        "peddapalli",
        "rajanna_sircilla",
        "ranga_reddy",
        "sangareddy",
        "siddipet",
        "suryapet",
        "vikarabad",
        "wanaparthy",
        "warangal_rural",
        "warangal_urban",
        "yadadri_bhuvanagiri",
        name="district",
    )

    collegetype_enum = sa.Enum("co-ed", "women", name="collegetype")

    managementtype_enum = sa.Enum(
        "government",
        "government (autonomous)",
        "private aided",
        "private aided (autonomous)",
        "private unaided",
        "private unaided (autonomous)",
        "railway department",
        "university (autonomous)",
        "university college",
        name="managementtype",
    )

    medium_enum = sa.Enum("arabic", "english", "telugu", "urdu", name="medium")

    mode_enum = sa.Enum("regular", "restructured", "self-financed", name="mode")

    # ── institution table ──────────────────────────────────────────────────
    op.create_table(
        "institution",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("university_name", sa.String(200), nullable=False),
        sa.Column("college_name", sa.String(300), nullable=False),
        sa.Column("academic_stream", sa.String(100), nullable=True),
        sa.Column("district", district_enum, nullable=True),
        sa.Column("address", sa.String(500), nullable=True),
        sa.Column("code", sa.Integer(), nullable=True),
        sa.Column("college_type", collegetype_enum, nullable=True),
        sa.Column("management_type", managementtype_enum, nullable=True),
        sa.Column("medium", medium_enum, nullable=True),
    )

    # ── course table ───────────────────────────────────────────────────────
    op.create_table(
        "course",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "institution_id",
            sa.Uuid(),
            sa.ForeignKey("institution.id"),
            nullable=False,
        ),
        sa.Column("course_name", sa.String(200), nullable=True),
        sa.Column("option_a_bucket", sa.String(200), nullable=True),
        sa.Column("option_b_bucket", sa.String(200), nullable=True),
        sa.Column("option_c_bucket", sa.String(200), nullable=True),
        sa.Column("option_d_bucket", sa.String(200), nullable=True),
        sa.Column("cbcs", sa.Boolean(), nullable=True),
        sa.Column("revised_intake", sa.Integer(), nullable=True),
        sa.Column("mode", mode_enum, nullable=True),
    )

    # ── Migrate users.institution_id (String → UUID) ───────────────────────
    # Step 1: add a new UUID column
    op.add_column(
        "users",
        sa.Column("institution_id_new", sa.Uuid(), nullable=True),
    )

    # Preserve only IDs already backed by an institution row. In the normal
    # rollout the table is empty until the Corpus data-only dump is restored.
    op.execute(
        """
        UPDATE users
        SET institution_id_new = institution_id::uuid
        WHERE institution_id IS NOT NULL
          AND institution_id != ''
          AND institution_id ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
          AND EXISTS (
              SELECT 1 FROM institution
              WHERE institution.id = users.institution_id::uuid
          )
        """
    )

    # Step 3: drop the old string column
    op.drop_column("users", "institution_id")

    # Step 4: rename the new column
    op.alter_column("users", "institution_id_new", new_column_name="institution_id")

    # Step 5: add index and FK constraint
    op.create_index(op.f("ix_users_institution_id"), "users", ["institution_id"], unique=False)
    op.create_foreign_key(
        "fk_users_institution_id",
        "users",
        "institution",
        ["institution_id"],
        ["id"],
    )


def downgrade() -> None:
    # ── Drop FK and revert users.institution_id ────────────────────────────
    op.drop_constraint("fk_users_institution_id", "users", type_="foreignkey")
    op.drop_index(op.f("ix_users_institution_id"), table_name="users")

    op.add_column(
        "users",
        sa.Column("institution_id_old", sa.String(), nullable=True),
    )
    op.execute(
        """
        UPDATE users
        SET institution_id_old = institution_id::text
        WHERE institution_id IS NOT NULL
        """
    )
    op.drop_column("users", "institution_id")
    op.alter_column("users", "institution_id_old", new_column_name="institution_id")
    op.create_index(op.f("ix_users_institution_id"), "users", ["institution_id"], unique=False)

    # ── Drop course table ──────────────────────────────────────────────────
    op.drop_table("course")

    # ── Drop institution table ─────────────────────────────────────────────
    op.drop_table("institution")

    # ── Drop enum types ────────────────────────────────────────────────────
    op.execute("DROP TYPE IF EXISTS mode")
    op.execute("DROP TYPE IF EXISTS medium")
    op.execute("DROP TYPE IF EXISTS managementtype")
    op.execute("DROP TYPE IF EXISTS collegetype")
    op.execute("DROP TYPE IF EXISTS district")
