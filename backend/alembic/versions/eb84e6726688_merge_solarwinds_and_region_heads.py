"""merge solarwinds and region heads

Revision ID: eb84e6726688
Revises: 9a1f3d2e4b5c, d9f3b2a1c4e7
Create Date: 2026-02-06 09:43:44.809001

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "eb84e6726688"
down_revision: str | Sequence[str] | None = ("9a1f3d2e4b5c", "d9f3b2a1c4e7")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
