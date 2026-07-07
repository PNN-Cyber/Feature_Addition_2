"""add generated_documents table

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
        "generated_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id", ondelete="CASCADE"), nullable=True),
        sa.Column("document_type", sa.String(length=30), nullable=False),
        sa.Column("verification_code", sa.String(length=20), unique=True, nullable=False),
        sa.Column("source_snapshot", sa.JSON(), nullable=False),
        sa.Column("corpus_file_id", sa.String(), nullable=True),
        sa.Column("generated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_generated_documents_user_id", "generated_documents", ["user_id"])
    op.create_index("ix_generated_documents_batch_id", "generated_documents", ["batch_id"])


def downgrade() -> None:
    op.drop_index("ix_generated_documents_batch_id", "generated_documents")
    op.drop_index("ix_generated_documents_user_id", "generated_documents")
    op.drop_table("generated_documents")
