"""
Execution model for task execution tracking
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Execution(Base):
    """
    Execution model for tracking task execution instances.

    Attributes:
        id: Unique identifier (UUID)
        task_id: Foreign key to Task
        run_id: Foreign key to ExecutionRun (nullable)
        device_id: Foreign key to Device (nullable for non-device tasks)
        status: Execution status (pending, running, completed, failed, skipped)
        start_time: Timestamp when execution started
        end_time: Timestamp when execution ended
        duration: Execution duration in seconds
        logs: Execution logs (stdout, stderr)
        output: Execution output as JSON
        error_message: Error message if execution failed
        status_reason_code: Normalized failure reason code
        status_reason_text: Failure reason text
        error_fingerprint: Normalized error fingerprint
        retry_count: Number of retry attempts
        triggered_by: User ID who triggered the execution
        created_at: Timestamp when execution record was created

    Relationships:
        task: Many-to-one relationship with Task
        device: Many-to-one relationship with Device (nullable)
        user: Many-to-one relationship with User (triggered_by)
    """

    __tablename__ = "executions"

    # Primary key
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    # Foreign keys
    task_id: Mapped[UUID] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )

    run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("execution_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Execution run ID for batch tracking",
    )

    device_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("devices.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Device on which task was executed (nullable for non-device tasks)",
    )

    # Execution status
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        default="pending",
        comment="Execution status: pending, running, completed, failed, skipped, cancelled",
    )

    # Execution timing
    start_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="Timestamp when execution started"
    )

    end_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="Timestamp when execution ended"
    )

    duration: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="Execution duration in seconds"
    )

    # Execution results
    logs: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="Execution logs including stdout and stderr"
    )

    output: Mapped[dict | None] = mapped_column(
        JSON, nullable=True, comment="Execution output as JSON"
    )

    error_message: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="Error message if execution failed"
    )

    status_reason_code: Mapped[str | None] = mapped_column(
        String(50), nullable=True, index=True, comment="Normalized failure reason code"
    )

    status_reason_text: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="Failure reason text"
    )

    error_fingerprint: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True, comment="Normalized error fingerprint"
    )

    script_content: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="Snapshot of the script content at the time of execution"
    )

    # Celery task tracking
    celery_task_id: Mapped[str | None] = mapped_column(
        String(50), nullable=True, index=True, comment="Celery task ID for process control"
    )

    # Retry tracking
    retry_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, comment="Number of retry attempts"
    )

    # Execution ownership
    triggered_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="User who triggered the execution",
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    task: Mapped[Task] = relationship("Task", back_populates="executions", lazy="raise_on_sql")

    run: Mapped[ExecutionRun | None] = relationship(
        "ExecutionRun", back_populates="executions", lazy="raise_on_sql"
    )

    device: Mapped[Device | None] = relationship(
        "Device", back_populates="executions", lazy="raise_on_sql"
    )

    user: Mapped[User] = relationship("User", foreign_keys=[triggered_by], lazy="raise_on_sql")

    def __repr__(self) -> str:
        return f"<Execution(id={self.id}, task_id={self.task_id}, status={self.status})>"
