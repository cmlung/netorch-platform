"""
ExecutionRun model for batch execution tracking.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class ExecutionRun(Base):
    """
    ExecutionRun model for tracking batch execution runs.

    Attributes:
        id: Unique identifier (UUID)
        task_id: Foreign key to Task
        triggered_by: User ID who triggered the run
        trigger_type: Trigger source (manual, schedule)
        schedule_id: Optional schedule ID when triggered by schedule
        status: Run status (pending, running, completed, failed, cancelled)
        target_total: Total number of target executions
        success_count: Number of successful executions
        failed_count: Number of failed executions
        running_count: Number of running executions
        pending_count: Number of pending executions
        cancelled_count: Number of cancelled executions
        started_at: Timestamp when run started
        ended_at: Timestamp when run ended
        created_at: Timestamp when run was created
        updated_at: Timestamp when run was last updated
        target_snapshot: Optional JSON snapshot of target filters
    """

    __tablename__ = "execution_runs"

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
        index=True,
    )

    task_id: Mapped[UUID] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    triggered_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    trigger_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
        comment="Trigger type: manual, schedule",
    )

    schedule_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("schedules.id", ondelete="SET NULL"),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
        default="pending",
        comment="Run status: pending, running, completed, failed, cancelled",
    )

    target_total: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    success_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    failed_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    running_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    pending_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    cancelled_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        onupdate=func.now(),
        nullable=True,
    )

    target_snapshot: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    task: Mapped[Task] = relationship(
        "Task",
        lazy="raise_on_sql",
    )

    user: Mapped[User] = relationship(
        "User",
        foreign_keys=[triggered_by],
        lazy="raise_on_sql",
    )

    executions: Mapped[list[Execution]] = relationship(
        "Execution",
        back_populates="run",
        lazy="raise_on_sql",
    )
