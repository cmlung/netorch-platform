"""add_execution_error_fields

Revision ID: c1a2b3c4d5e6
Revises: f3b6c9d1a2b3
Create Date: 2026-02-09 01:06:30.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c1a2b3c4d5e6"
down_revision: str | Sequence[str] | None = "f3b6c9d1a2b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "executions",
        sa.Column("status_reason_code", sa.String(length=50), nullable=True),
    )
    op.add_column(
        "executions",
        sa.Column("status_reason_text", sa.Text(), nullable=True),
    )
    op.add_column(
        "executions",
        sa.Column("error_fingerprint", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_executions_status_reason_code", "executions", ["status_reason_code"], unique=False
    )
    op.create_index(
        "ix_executions_error_fingerprint", "executions", ["error_fingerprint"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_executions_error_fingerprint", table_name="executions")
    op.drop_index("ix_executions_status_reason_code", table_name="executions")
    op.drop_column("executions", "error_fingerprint")
    op.drop_column("executions", "status_reason_text")
    op.drop_column("executions", "status_reason_code")
