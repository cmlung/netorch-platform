"""add_solarwinds_sync_runs

Revision ID: 9a1f3d2e4b5c
Revises: 21863ca4d257
Create Date: 2026-02-05 19:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9a1f3d2e4b5c"
down_revision: str | Sequence[str] | None = "21863ca4d257"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "solarwinds_sync_runs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("source_id", sa.String(length=50), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("summary", sa.dialects.postgresql.JSONB(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("triggered_by", sa.UUID(), nullable=True),
        sa.Column("task_id", sa.String(length=50), nullable=True),
        sa.ForeignKeyConstraint(["triggered_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="solarwinds_sync_runs_pkey"),
    )
    op.create_index("ix_solarwinds_sync_runs_id", "solarwinds_sync_runs", ["id"], unique=False)
    op.create_index(
        "ix_solarwinds_sync_runs_source_id", "solarwinds_sync_runs", ["source_id"], unique=False
    )
    op.create_index(
        "ix_solarwinds_sync_runs_status", "solarwinds_sync_runs", ["status"], unique=False
    )
    op.create_index(
        "ix_solarwinds_sync_runs_task_id", "solarwinds_sync_runs", ["task_id"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_solarwinds_sync_runs_task_id", table_name="solarwinds_sync_runs")
    op.drop_index("ix_solarwinds_sync_runs_status", table_name="solarwinds_sync_runs")
    op.drop_index("ix_solarwinds_sync_runs_source_id", table_name="solarwinds_sync_runs")
    op.drop_index("ix_solarwinds_sync_runs_id", table_name="solarwinds_sync_runs")
    op.drop_table("solarwinds_sync_runs")
