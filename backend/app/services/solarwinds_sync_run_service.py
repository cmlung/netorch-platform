"""
SolarWinds sync run persistence service
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.solarwinds_sync_run import SolarWindsSyncRun


class SolarWindsSyncRunService:
    """Service for managing SolarWinds sync run records."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_run(
        self,
        source_id: str | None,
        status: str,
        task_id: str | None = None,
        triggered_by: str | None = None,
    ) -> SolarWindsSyncRun:
        user_uuid = UUID(triggered_by) if triggered_by else None
        run = SolarWindsSyncRun(
            source_id=source_id,
            status=status,
            task_id=task_id,
            triggered_by=user_uuid,
        )
        self.db.add(run)
        await self.db.commit()
        await self.db.refresh(run)
        return run

    async def get_latest(self, source_id: str | None = None) -> SolarWindsSyncRun | None:
        stmt = select(SolarWindsSyncRun).order_by(SolarWindsSyncRun.started_at.desc())
        if source_id:
            stmt = stmt.where(SolarWindsSyncRun.source_id == source_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def mark_success(
        self,
        run: SolarWindsSyncRun,
        summary: dict | None = None,
    ) -> SolarWindsSyncRun:
        run.status = "success"
        run.summary = summary
        run.finished_at = datetime.now(UTC)
        await self.db.commit()
        await self.db.refresh(run)
        return run

    async def mark_failed(
        self,
        run: SolarWindsSyncRun,
        error_message: str,
        summary: dict | None = None,
    ) -> SolarWindsSyncRun:
        run.status = "failed"
        run.error_message = error_message
        run.summary = summary
        run.finished_at = datetime.now(UTC)
        await self.db.commit()
        await self.db.refresh(run)
        return run
