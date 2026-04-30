"""add_target_device_types_column

Revision ID: ca75a545833b
Revises: d8abb25b8a3d
Create Date: 2026-03-24 20:35:25.698865

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ca75a545833b'
down_revision: Union[str, Sequence[str], None] = 'd8abb25b8a3d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'tasks',
        sa.Column(
            'target_device_types',
            sa.JSON(),
            nullable=True,
            comment='Device type filter for execution targets; NULL = no filter',
        ),
    )
    op.create_index(
        op.f('ix_device_group_members_group_id'),
        'device_group_members',
        ['group_id'],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f('ix_device_group_members_group_id'),
        table_name='device_group_members',
    )
    op.drop_column('tasks', 'target_device_types')
