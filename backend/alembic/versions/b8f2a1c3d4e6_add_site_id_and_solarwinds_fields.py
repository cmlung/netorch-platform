"""add_site_id_and_solarwinds_fields

Revision ID: b8f2a1c3d4e6
Revises: cf2e01f6bdce
Create Date: 2026-02-03 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b8f2a1c3d4e6"
down_revision: str | Sequence[str] | None = "cf2e01f6bdce"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("devices", sa.Column("site_id", sa.String(length=20), nullable=True))
    op.add_column("devices", sa.Column("solarwinds_node_id", sa.Integer(), nullable=True))
    op.add_column("devices", sa.Column("solarwinds_source_id", sa.String(length=50), nullable=True))
    op.create_index("ix_devices_site_id", "devices", ["site_id"], unique=False)
    op.create_index(
        "ix_devices_solarwinds_node_id", "devices", ["solarwinds_node_id"], unique=False
    )
    op.create_index(
        "ix_devices_solarwinds_source_id", "devices", ["solarwinds_source_id"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_devices_solarwinds_source_id", table_name="devices")
    op.drop_index("ix_devices_solarwinds_node_id", table_name="devices")
    op.drop_index("ix_devices_site_id", table_name="devices")
    op.drop_column("devices", "solarwinds_source_id")
    op.drop_column("devices", "solarwinds_node_id")
    op.drop_column("devices", "site_id")
