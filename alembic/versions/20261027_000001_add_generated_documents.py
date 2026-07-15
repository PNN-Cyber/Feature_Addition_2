"""add generated documents

Revision ID: 20261027_000001
Revises: 20261026_000001
Create Date: 2026-10-27 00:00:01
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
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("document_type", sa.String(), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("batches.id"), nullable=True),
        sa.Column("verification_code", sa.String(), nullable=True),
        sa.Column("payload_json", sa.String(), nullable=True),
        sa.Column("storage_key", sa.String(), nullable=True),
        sa.Column("storage_url", sa.String(), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
    )
    op.create_index(op.f("ix_generated_documents_id"), "generated_documents", ["id"], unique=False)
    op.create_index(
        op.f("ix_generated_documents_document_type"), "generated_documents", ["document_type"], unique=False
    )
    op.create_index(op.f("ix_generated_documents_user_id"), "generated_documents", ["user_id"], unique=False)
    op.create_index(op.f("ix_generated_documents_batch_id"), "generated_documents", ["batch_id"], unique=False)
    op.create_index(
        op.f("ix_generated_documents_created_by_id"), "generated_documents", ["created_by_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_generated_documents_created_by_id"), table_name="generated_documents")
    op.drop_index(op.f("ix_generated_documents_batch_id"), table_name="generated_documents")
    op.drop_index(op.f("ix_generated_documents_user_id"), table_name="generated_documents")
    op.drop_index(op.f("ix_generated_documents_document_type"), table_name="generated_documents")
    op.drop_index(op.f("ix_generated_documents_id"), table_name="generated_documents")
    op.drop_table("generated_documents")
