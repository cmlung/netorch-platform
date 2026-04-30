"""Add pgvector extension

啟用 PostgreSQL pgvector 擴充，用於向量相似度搜尋。

Revision ID: a1b2c3d4e5f7
Revises: 0f2d6a4b1c9e
Create Date: 2026-02-13
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f7"
down_revision: str | None = "0f2d6a4b1c9e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Enable pgvector extension."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    """Disable pgvector extension."""
    op.execute("DROP EXTENSION IF EXISTS vector")
