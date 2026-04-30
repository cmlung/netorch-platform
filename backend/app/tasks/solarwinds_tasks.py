"""SolarWinds synchronization tasks.

This module provides Celery tasks for synchronizing devices from SolarWinds.
All sync events (start, success, failure) are logged to both:
- System Log (structlog) - for operational monitoring
- Audit Log (database) - for compliance and user tracking
"""

from uuid import UUID

from celery import Task

from app.core.async_utils import run_async
from app.core.celery_app import celery_app
from app.core.database import AsyncSessionLocal
from app.core.logging import logger
from app.services.audit_service import AuditService
from app.services.log_service import LogService
from app.services.solarwinds_service import SolarWindsService
from app.services.solarwinds_sync_run_service import SolarWindsSyncRunService
from app.services.solarwinds_sync_service import SolarWindsSyncService


@celery_app.task(
    bind=True,
    name="app.tasks.solarwinds_tasks.sync_solarwinds_devices",
    max_retries=0,
    default_retry_delay=60,
)
def sync_solarwinds_devices(
    self: Task,
    source_id: str | None = None,
    triggered_by: str | None = None,
) -> dict:
    """Celery task to sync devices from SolarWinds.

    Args:
        source_id: Optional source ID to sync (None = all sources)
        triggered_by: UUID of user who triggered the sync (for audit log)

    Returns:
        Dict with sync summary/summaries
    """
    return run_async(_sync_impl(self.request.id, source_id, triggered_by))


async def _sync_impl(
    task_id: str,
    source_id: str | None,
    triggered_by: str | None,
) -> dict:
    """Internal implementation of SolarWinds sync.

    Logs all events to both System Log and Audit Log.
    """
    async with AsyncSessionLocal() as session:
        from app.core.audit_context import AuditContext

        sync_service = SolarWindsSyncService(session)
        audit_service = AuditService(session)
        log_service = LogService(session)
        sync_run_service = SolarWindsSyncRunService(session)
        user_id = UUID(triggered_by) if triggered_by else None
        audit = AuditContext(user_id=user_id)
        sync_run = None

        try:
            sync_run = await sync_run_service.create_run(
                source_id=source_id or "all",
                status="running",
                task_id=task_id,
                triggered_by=triggered_by,
            )
            # === SYNC STARTED ===
            logger.info(
                "solarwinds_sync_task_started",
                task_id=task_id,
                source_id=source_id or "all",
                triggered_by=triggered_by,
            )
            # Write to application_logs table for System Log UI
            await log_service.create_log(
                level="INFO",
                event="solarwinds_sync_started",
                message=f"SolarWinds sync started for source: {source_id or 'all'}",
                task_id=task_id,
                user_id=triggered_by,
                extra={"source_id": source_id or "all"},
            )
            await audit_service.log_action(
                action="sync_started",
                resource="solarwinds",
                audit=audit,
                details={
                    "task_id": task_id,
                    "source_id": source_id or "all",
                },
            )
            await session.commit()

            # === EXECUTE SYNC ===
            if source_id:
                sources = await SolarWindsService.build_sources(session)
                source = next((s for s in sources if s.get("source_id") == source_id), None)
                if not source:
                    raise ValueError(f"Unknown source_id: {source_id}")

                with SolarWindsService(source) as service:
                    nodes = service.fetch_nodes()

                summary = await sync_service.sync(source_id, nodes)
                result = {"summary": summary}
            else:
                summaries = await sync_service.sync_all_sources()
                result = {"summaries": summaries}

            # === SYNC COMPLETED ===
            logger.info(
                "solarwinds_sync_task_completed",
                task_id=task_id,
                source_id=source_id or "all",
                result=result,
            )
            if sync_run is not None:
                await sync_run_service.mark_success(sync_run, summary=result)
            # Write to application_logs table for System Log UI
            await log_service.create_log(
                level="INFO",
                event="solarwinds_sync_completed",
                message=f"SolarWinds sync completed for source: {source_id or 'all'}",
                task_id=task_id,
                user_id=triggered_by,
                extra={"source_id": source_id or "all", **result},
            )
            await audit_service.log_action(
                action="sync_completed",
                resource="solarwinds",
                audit=audit,
                details={
                    "task_id": task_id,
                    "source_id": source_id or "all",
                    **result,
                },
            )
            await session.commit()

            return result

        except Exception as e:
            # === SYNC FAILED ===
            import traceback

            logger.error(
                "solarwinds_sync_task_failed",
                task_id=task_id,
                source_id=source_id or "all",
                triggered_by=triggered_by,
                error_type=type(e).__name__,
                error_message=str(e),
                exc_info=True,
            )
            if sync_run is not None:
                await sync_run_service.mark_failed(sync_run, error_message=str(e))
            # Write to application_logs table for System Log UI
            await log_service.create_log(
                level="ERROR",
                event="solarwinds_sync_failed",
                message=f"SolarWinds sync failed for source: {source_id or 'all'}",
                task_id=task_id,
                user_id=triggered_by,
                error_type=type(e).__name__,
                error_message=str(e),
                stack_trace=traceback.format_exc(),
                extra={"source_id": source_id or "all"},
            )
            await audit_service.log_action(
                action="sync_failed",
                resource="solarwinds",
                audit=audit,
                details={
                    "task_id": task_id,
                    "source_id": source_id or "all",
                    "error_type": type(e).__name__,
                    "error_message": str(e),
                },
            )
            await session.commit()
            raise
