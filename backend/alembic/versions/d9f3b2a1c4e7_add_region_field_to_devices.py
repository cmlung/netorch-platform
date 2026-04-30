"""add_region_field_to_devices

Revision ID: d9f3b2a1c4e7
Revises: b8f2a1c3d4e6
Create Date: 2026-02-04 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d9f3b2a1c4e7"
down_revision: str | Sequence[str] | None = "21863ca4d257"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """新增 region 欄位到 devices 表。

    用於儲存來自 SolarWinds custom property 的 Region 值。
    """
    op.add_column(
        "devices",
        sa.Column(
            "region",
            sa.String(length=50),
            nullable=True,
            comment="Region from SolarWinds custom property (e.g., AP, EMEA, CHINA)",
        ),
    )
    op.create_index("ix_devices_region", "devices", ["region"], unique=False)


def downgrade() -> None:
    """移除 region 欄位。"""
    op.drop_index("ix_devices_region", table_name="devices")
    op.drop_column("devices", "region")
