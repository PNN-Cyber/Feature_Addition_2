"""add activity point entries and NBA graduate attributes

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
        "nba_graduate_attributes",
        sa.Column("id", sa.Integer(), primary_key=True, index=True),
        sa.Column("code", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.UniqueConstraint("code", name="uq_nba_graduate_attribute_code"),
    )

    op.create_table(
        "activity_point_entries",
        sa.Column("id", sa.Integer(), primary_key=True, index=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("activity_key", sa.String(length=150), nullable=False),
        sa.Column("duration_hours", sa.Numeric(5, 2), nullable=True),
        sa.Column("evidence_description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default=sa.text("'draft'")),
        sa.Column("points_awarded", sa.Integer(), nullable=True),
        sa.Column("evaluated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True, index=True),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("points_awarded >= 0", name="ck_activity_point_entries_points_nonnegative"),
        sa.CheckConstraint("points_awarded <= 20", name="ck_activity_point_entries_points_max_20"),
    )

    op.create_table(
        "activity_attribute_tags",
        sa.Column("id", sa.Integer(), primary_key=True, index=True),
        sa.Column(
            "activity_point_entry_id",
            sa.Integer(),
            sa.ForeignKey("activity_point_entries.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "attribute_id", sa.Integer(), sa.ForeignKey("nba_graduate_attributes.id"), nullable=False, index=True
        ),
        sa.UniqueConstraint("activity_point_entry_id", "attribute_id", name="uq_activity_attribute_tag"),
    )

    attributes_table = sa.table(
        "nba_graduate_attributes",
        sa.column("code", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
    )
    op.bulk_insert(
        attributes_table,
        [
            {
                "code": "GA1",
                "name": "Engineering Knowledge",
                "description": "Apply engineering fundamentals, mathematics, and science to solve practical problems.",
            },
            {
                "code": "GA2",
                "name": "Problem Analysis",
                "description": "Identify, formulate, and analyze complex engineering problems using appropriate tools and techniques.",
            },
            {
                "code": "GA3",
                "name": "Design and Development",
                "description": "Design solutions, systems, and components to meet specified requirements under realistic constraints.",
            },
            {
                "code": "GA4",
                "name": "Investigation of Complex Problems",
                "description": "Investigate complex problems using research, experimentation, and data analysis methods.",
            },
            {
                "code": "GA5",
                "name": "Modern Tool Usage",
                "description": "Use current engineering tools, software, and technologies effectively and responsibly.",
            },
            {
                "code": "GA6",
                "name": "Engineer and Society",
                "description": "Understand the impact of engineering solutions on society, culture, and public welfare.",
            },
            {
                "code": "GA7",
                "name": "Environment and Sustainability",
                "description": "Apply environmental and sustainability principles to engineering practice.",
            },
            {
                "code": "GA8",
                "name": "Ethics",
                "description": "Demonstrate professional ethics, integrity, and accountability in engineering decisions.",
            },
            {
                "code": "GA9",
                "name": "Individual and Team Work",
                "description": "Work effectively as an individual and in multidisciplinary teams to accomplish common goals.",
            },
            {
                "code": "GA10",
                "name": "Communication",
                "description": "Communicate engineering ideas clearly and effectively through oral, written, and visual means.",
            },
            {
                "code": "GA11",
                "name": "Project Management",
                "description": "Plan, manage, and execute projects using appropriate management methods and tools.",
            },
            {
                "code": "GA12",
                "name": "Life-long Learning",
                "description": "Recognize the need for continuous learning and adapt to evolving technologies and industry practices.",
            },
        ],
    )


def downgrade() -> None:
    op.drop_table("activity_attribute_tags")
    op.drop_table("activity_point_entries")
    op.drop_table("nba_graduate_attributes")
