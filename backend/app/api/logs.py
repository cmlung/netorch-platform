"""
Logs API endpoints

Provides access to structured application logs from database.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import PermissionChecker
from app.models.user import User
from app.services.log_service import LogService

router = APIRouter()


class LogEntryResponse(BaseModel):
    """Log entry response schema"""

    id: UUID
    timestamp: str
    level: str
    event: str
    message: str | None = None
    request_id: str | None = None
    correlation_id: str | None = None
    user_id: str | None = None
    task_id: str | None = None
    execution_id: str | None = None
    device_id: str | None = None
    path: str | None = None
    method: str | None = None
    status_code: int | None = None
    duration_ms: int | None = None
    error_type: str | None = None
    error_message: str | None = None
    stack_trace: str | None = None
    logger_name: str | None = None
    extra: dict | None = None

    # Enriched fields
    user_name: str | None = None
    task_name: str | None = None
    device_name: str | None = None

    model_config = ConfigDict(from_attributes=True)


@router.get("/logs")
async def get_logs(
    level: str | None = Query(None, description="Log level filter (error, warning, info, debug)"),
    request_id: str | None = Query(None, description="Request ID filter"),
    correlation_id: str | None = Query(
        None, description="Correlation ID filter for distributed tracing"
    ),
    task_id: str | None = Query(None, description="Task ID filter"),
    execution_id: str | None = Query(None, description="Execution ID filter"),
    user_id: str | None = Query(None, description="User ID filter"),
    device_id: str | None = Query(None, description="Device ID filter"),
    search: str | None = Query(None, description="Search term (message or IDs)"),
    limit: int = Query(100, le=500, description="Maximum number of logs to return"),
    db: AsyncSession = Depends(get_db),
    _perm: User = Depends(PermissionChecker("system_log", "read")),
):
    """Get structured logs with filtering from database

    Returns the most recent logs matching the filters, up to the specified limit.
    Logs are returned in reverse chronological order (newest first).
    """
    log_service = LogService(db)

    logs, total = await log_service.list_logs(
        level=level,
        request_id=request_id,
        correlation_id=correlation_id,
        task_id=task_id,
        execution_id=execution_id,
        user_id=user_id,
        device_id=device_id,
        search=search,
        limit=limit,
    )

    # Enrich logs with names
    enriched_logs = await log_service.enrich_logs(logs)

    # Convert to response format
    items = []
    for log in enriched_logs:
        items.append(
            {
                "id": str(log["id"]),
                "timestamp": log["timestamp"].isoformat() if log["timestamp"] else None,
                "level": log["level"],
                "event": log["event"],
                "message": log["message"],
                "request_id": log["request_id"],
                "correlation_id": log["correlation_id"],
                "user_id": log["user_id"],
                "task_id": log["task_id"],
                "execution_id": log["execution_id"],
                "device_id": log["device_id"],
                "path": log["path"],
                "method": log["method"],
                "status_code": log["status_code"],
                "duration_ms": log["duration_ms"],
                "error_type": log["error_type"],
                "error_message": log["error_message"],
                "stack_trace": log["stack_trace"],
                "logger_name": log["logger_name"],
                "extra": log["extra"],
                "user_name": log.get("user_name"),
                "task_name": log.get("task_name"),
                "device_name": log.get("device_name"),
            }
        )

    return {
        "success": True,
        "data": {
            "items": items,
            "total": total,
        },
    }


@router.get("/logs/{log_id}")
async def get_log(
    log_id: UUID,
    db: AsyncSession = Depends(get_db),
    _perm: User = Depends(PermissionChecker("system_log", "read")),
):
    """Get a single log entry by ID"""
    log_service = LogService(db)
    log = await log_service.get_log(log_id)

    if not log:
        return {
            "success": False,
            "error": {"code": "NOT_FOUND", "message": "Log not found"},
        }

    return {
        "success": True,
        "data": {
            "id": str(log.id),
            "timestamp": log.timestamp.isoformat() if log.timestamp else None,
            "level": log.level,
            "event": log.event,
            "message": log.message,
            "request_id": log.request_id,
            "correlation_id": log.correlation_id,
            "user_id": log.user_id,
            "task_id": log.task_id,
            "execution_id": log.execution_id,
            "device_id": log.device_id,
            "path": log.path,
            "method": log.method,
            "status_code": log.status_code,
            "duration_ms": log.duration_ms,
            "error_type": log.error_type,
            "error_message": log.error_message,
            "stack_trace": log.stack_trace,
            "logger_name": log.logger_name,
            "extra": log.extra,
        },
    }
