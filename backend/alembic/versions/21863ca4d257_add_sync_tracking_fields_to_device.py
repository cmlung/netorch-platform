"""add_sync_tracking_fields_to_device

Revision ID: 21863ca4d257
Revises: b8f2a1c3d4e6
Create Date: 2026-02-04 18:52:20.016136

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "21863ca4d257"
down_revision: str | Sequence[str] | None = "b8f2a1c3d4e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add sync tracking fields to devices table."""
    # Add sync_version with default value for existing rows
    op.add_column(
        "devices",
        sa.Column(
            "sync_version",
            sa.BigInteger(),
            nullable=False,
            server_default="0",
            comment="Incremented on each sync update for optimistic locking",
        ),
    )
    # Remove server_default after column is created
    op.alter_column("devices", "sync_version", server_default=None)

    # Add last_synced_at
    op.add_column(
        "devices",
        sa.Column(
            "last_synced_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="Timestamp of last successful sync from external source",
        ),
    )
    op.create_index(op.f("ix_devices_last_synced_at"), "devices", ["last_synced_at"], unique=False)


def downgrade() -> None:
    """Remove sync tracking fields from devices table."""
    op.drop_index(op.f("ix_devices_last_synced_at"), table_name="devices")
    op.drop_column("devices", "last_synced_at")
    op.drop_column("devices", "sync_version")
