"""merge_execution_runs_and_scripts_heads

Revision ID: bef8749567fa
Revises: 1346cf1f5988, c1a2b3c4d5e6
Create Date: 2026-02-10 06:53:03.904754

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "bef8749567fa"
down_revision: str | Sequence[str] | None = ("1346cf1f5988", "c1a2b3c4d5e6")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
