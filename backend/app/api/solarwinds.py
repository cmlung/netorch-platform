"""
SolarWinds Integration API endpoints
"""

from typing import Any

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.celery_app import celery_app
from app.core.database import get_db
from app.core.deps import PermissionChecker
from app.models.user import User
from app.services.solarwinds_service import SolarWindsService
from app.services.solarwinds_sync_run_service import SolarWindsSyncRunService
from app.tasks.solarwinds_tasks import sync_solarwinds_devices

router = APIRouter()


@router.get(
    "/sources",
    summary="List SolarWinds sources",
    description="List configured SolarWinds sources",
)
async def list_sources(
    _perm: User = Depends(PermissionChecker("solarwinds", "read")),
    db: AsyncSession = Depends(get_db),
):
    sources = await SolarWindsService.build_sources(db)
    safe_sources = []
    for source in sources:
        safe = {k: v for k, v in source.items() if k != "password"}
        safe_sources.append(safe)

    return {"success": True, "data": safe_sources}


@router.post(
    "/sync",
    summary="Trigger SolarWinds sync",
    description="Trigger a SolarWinds device sync (all sources or by source_id)",
)
async def trigger_sync(
    source_id: str | None = Query(None, description="SolarWinds source ID"),
    current_user: User = Depends(PermissionChecker("solarwinds", "execute")),
    db: AsyncSession = Depends(get_db),
):
    sources = await SolarWindsService.build_sources(db)
    if not sources:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active SolarWinds sources configured in credentials",
        )
    if source_id and source_id not in {s.get("source_id") for s in sources}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown source_id: {source_id}",
        )

    result = sync_solarwinds_devices.delay(
        source_id=source_id,
        triggered_by=str(current_user.id),
    )
    return {"success": True, "task_id": str(result.id), "source_id": source_id}


@router.get(
    "/sync/status/{task_id}",
    summary="Get SolarWinds sync task status",
    description="Get the status and result of a SolarWinds sync task",
)
async def get_sync_status(
    task_id: str,
    _perm: User = Depends(PermissionChecker("solarwinds", "read")),
) -> dict[str, Any]:
    """Get the status of a SolarWinds sync task.

    Returns:
        - state: PENDING, STARTED, SUCCESS, FAILURE, RETRY, REVOKED
        - result: The task result (summary) if completed
        - error: Error message if failed
        - progress: Progress info if available
    """
    result = AsyncResult(task_id, app=celery_app)

    response: dict[str, Any] = {
        "task_id": task_id,
        "state": result.state,
        "ready": result.ready(),
        "successful": result.successful() if result.ready() else None,
    }

    if result.ready():
        if result.successful():
            # Task completed successfully
            response["result"] = result.result
        else:
            # Task failed
            response["error"] = str(result.result) if result.result else "Unknown error"
            response["traceback"] = result.traceback
    elif result.state == "STARTED":
        # Task is running - include any meta info if available
        response["info"] = result.info if result.info else None

    return response


@router.get(
    "/sync/latest",
    summary="Get latest SolarWinds sync status",
    description="Get the latest SolarWinds sync run stored in database",
)
async def get_latest_sync(
    source_id: str | None = Query(None, description="SolarWinds source ID"),
    _perm: User = Depends(PermissionChecker("solarwinds", "read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    service = SolarWindsSyncRunService(db)
    latest = await service.get_latest(source_id=source_id)
    if latest is None:
        return {"success": True, "data": None}

    return {
        "success": True,
        "data": {
            "id": str(latest.id),
            "source_id": latest.source_id,
            "status": latest.status,
            "started_at": latest.started_at.isoformat() if latest.started_at else None,
            "finished_at": latest.finished_at.isoformat() if latest.finished_at else None,
            "summary": latest.summary,
            "error_message": latest.error_message,
            "task_id": latest.task_id,
        },
    }
