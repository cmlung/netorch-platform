"""擴展 device ip_address 欄位以支援 hostname

Revision ID: 186e1b65019f
Revises: 07ee217507f8
Create Date: 2025-11-13 11:53:59.049902

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "186e1b65019f"
down_revision: str | Sequence[str] | None = "07ee217507f8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Extend ip_address column length from 45 to 255 to support hostnames
    op.alter_column(
        "devices",
        "ip_address",
        existing_type=sa.String(45),
        type_=sa.String(255),
        existing_nullable=False,
        comment="Device IP address (IPv4/IPv6) or hostname (FQDN)",
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Revert ip_address column length back to 45
    op.alter_column(
        "devices",
        "ip_address",
        existing_type=sa.String(255),
        type_=sa.String(45),
        existing_nullable=False,
        comment=None,
    )
