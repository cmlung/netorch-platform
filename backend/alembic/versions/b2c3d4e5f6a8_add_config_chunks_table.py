"""Add config_chunks table

建立 config_chunks 表用於儲存設備配置切分片段及向量嵌入。
包含 HNSW index 以支援高效能向量搜尋。

Revision ID: b2c3d4e5f6a8
Revises: a1b2c3d4e5f7
Create Date: 2026-02-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a8"
down_revision: str | None = "a1b2c3d4e5f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create config_chunks table with HNSW index."""
    op.create_table(
        "config_chunks",
        sa.Column("id", sa.UUID(), primary_key=True, index=True),
        sa.Column(
            "device_config_id",
            sa.UUID(),
            sa.ForeignKey("device_configs.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "device_id",
            sa.UUID(),
            sa.ForeignKey("devices.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("section_type", sa.String(50), nullable=False, index=True),
        sa.Column("section_name", sa.String(255), nullable=True, index=True),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False, index=True),
        sa.Column("embedding", Vector(1024), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
            index=True,
        ),
    )

    # Create HNSW index for vector similarity search
    # Using cosine distance (vector_cosine_ops) for text embeddings
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_config_chunks_embedding_hnsw
        ON config_chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)


def downgrade() -> None:
    """Drop config_chunks table and HNSW index."""
    op.execute("DROP INDEX IF EXISTS ix_config_chunks_embedding_hnsw")
    op.drop_table("config_chunks")
