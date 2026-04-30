"""add_execution_runs

Revision ID: f3b6c9d1a2b3
Revises: e0df822a2ea0
Create Date: 2026-02-09 00:46:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f3b6c9d1a2b3"
down_revision: str | Sequence[str] | None = "e0df822a2ea0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "execution_runs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("task_id", sa.UUID(), nullable=False),
        sa.Column("triggered_by", sa.UUID(), nullable=False),
        sa.Column("trigger_type", sa.String(length=20), nullable=False),
        sa.Column("schedule_id", sa.UUID(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("target_total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("success_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("running_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pending_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cancelled_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("target_snapshot", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["schedule_id"], ["schedules.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["triggered_by"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="execution_runs_pkey"),
    )
    op.create_index("ix_execution_runs_created_at", "execution_runs", ["created_at"], unique=False)
    op.create_index("ix_execution_runs_status", "execution_runs", ["status"], unique=False)
    op.create_index("ix_execution_runs_task_id", "execution_runs", ["task_id"], unique=False)

    op.add_column("executions", sa.Column("run_id", sa.UUID(), nullable=True))
    op.create_index("ix_executions_run_id", "executions", ["run_id"], unique=False)
    op.create_foreign_key(
        "executions_run_id_fkey",
        "executions",
        "execution_runs",
        ["run_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("executions_run_id_fkey", "executions", type_="foreignkey")
    op.drop_index("ix_executions_run_id", table_name="executions")
    op.drop_column("executions", "run_id")

    op.drop_index("ix_execution_runs_task_id", table_name="execution_runs")
    op.drop_index("ix_execution_runs_status", table_name="execution_runs")
    op.drop_index("ix_execution_runs_created_at", table_name="execution_runs")
    op.drop_table("execution_runs")
