"""add device_excluded_credentials table

Revision ID: 26f7661efbee
Revises: f79b8b7b7eed
Create Date: 2026-03-04 12:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '26f7661efbee'
down_revision: str | Sequence[str] | None = 'f79b8b7b7eed'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create device_excluded_credentials table."""
    op.create_table(
        'device_excluded_credentials',
        sa.Column('device_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('devices.id', ondelete='CASCADE'),
                  primary_key=True),
        sa.Column('credential_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('credentials.id', ondelete='CASCADE'),
                  primary_key=True),
        sa.Column('reason', sa.String(length=500), nullable=True),
        sa.Column('created_by', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    """Drop device_excluded_credentials table."""
    op.drop_table('device_excluded_credentials')
