"""add_execution_runs_created_at_index

Revision ID: 0f2d6a4b1c9e
Revises: bc7e62806da5
Create Date: 2026-02-10 16:30:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0f2d6a4b1c9e"
down_revision: str | Sequence[str] | None = "bc7e62806da5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index(
        op.f("ix_execution_runs_created_at"),
        "execution_runs",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_execution_runs_created_at"), table_name="execution_runs")
