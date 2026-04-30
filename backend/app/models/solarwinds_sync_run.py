"""
SolarWinds sync run model
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SolarWindsSyncRun(Base):
    """Record a SolarWinds sync execution."""

    __tablename__ = "solarwinds_sync_runs"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    source_id: Mapped[str | None] = mapped_column(
        String(50), nullable=True, index=True, comment="SolarWinds source identifier"
    )

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, index=True, comment="queued | running | success | failed"
    )

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    summary: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    triggered_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    task_id: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
