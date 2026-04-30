"""
Application Log Model

Stores structured application logs for distributed tracing and debugging.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ApplicationLog(Base):
    """Application log entry for distributed tracing"""

    __tablename__ = "application_logs"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)

    # Timestamp with timezone
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True
    )

    # Log level: error, warning, info, debug
    level: Mapped[str] = mapped_column(String(20), index=True)

    # Event name (e.g., "task_execution_started", "request_completed")
    event: Mapped[str] = mapped_column(String(100), index=True)

    # Message (optional detailed message)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Distributed Tracing IDs
    request_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    correlation_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)

    # Business Context (UUIDs stored as strings for flexibility)
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    task_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    execution_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    device_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)

    # HTTP Context
    path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    method: Mapped[str | None] = mapped_column(String(10), nullable=True)
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Error Context
    error_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    stack_trace: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Additional Context (flexible JSON field)
    extra: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Source
    logger_name: Mapped[str | None] = mapped_column(String(100), nullable=True)

    __table_args__ = (
        # Composite index for common query patterns
        Index("ix_app_logs_correlation_timestamp", "correlation_id", "timestamp"),
        Index("ix_app_logs_task_timestamp", "task_id", "timestamp"),
        Index("ix_app_logs_execution_timestamp", "execution_id", "timestamp"),
        Index("ix_app_logs_level_timestamp", "level", "timestamp"),
    )

    def __repr__(self) -> str:
        return f"<ApplicationLog {self.id} [{self.level}] {self.event}>"
