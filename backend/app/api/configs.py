"""
Configuration Management API endpoints
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit_context import AuditContext
from app.core.celery_app import celery_app
from app.core.deps import PermissionChecker, get_audit_context, get_db
from app.core.logging import logger
from app.models.device import Device
from app.models.user import User
from app.services.batch_backup_redis import BatchStatus
from app.services.config_service import ConfigService
from app.services.device_service import DeviceService

router = APIRouter()


class ConfigResponse(BaseModel):
    id: UUID
    device_id: UUID
    created_at: datetime
    config_hash: str
    status: str
    error_message: str | None = None

    model_config = {"from_attributes": True}


class ConfigDetailResponse(ConfigResponse):
    content: str | None = None


class DiffResponse(BaseModel):
    diff_content: str
    left_id: str
    right_id: str
    left_date: datetime
    right_date: datetime


@router.post("/devices/{device_id}/backup", response_model=ConfigResponse)
async def create_backup(
    device_id: UUID,
    _perm: User = Depends(PermissionChecker("config", "create")),
    db: AsyncSession = Depends(get_db),
    audit: AuditContext = Depends(get_audit_context),
):
    """
    Trigger a manual configuration backup for a device
    """
    device_service = DeviceService(db)
    device = await device_service.get_device(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    # Create pending config record
    config_service = ConfigService(db)
    config = await config_service.create_backup(
        device_id=device_id,
        content=None,
        status="pending",
        audit=audit,
    )

    # Trigger Celery task
    from app.tasks.config_tasks import backup_device_config

    backup_device_config.delay(
        device_id=str(device_id), config_id=str(config.id), triggered_by=str(audit.user_id)
    )

    return config


@router.get("/devices/{device_id}/configs", response_model=list[ConfigResponse])
async def list_configs(
    device_id: UUID,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    _perm: User = Depends(PermissionChecker("config", "read")),
):
    """
    Get configuration history for a device
    """
    config_service = ConfigService(db)
    return await config_service.get_config_history(device_id, limit)


@router.get("/configs/diff", response_model=DiffResponse)
async def get_diff(
    left_id: UUID = Query(..., description="ID of the older config"),
    right_id: UUID = Query(..., description="ID of the newer config"),
    db: AsyncSession = Depends(get_db),
    _perm: User = Depends(PermissionChecker("config", "read")),
):
    """
    Get diff between two configurations
    """
    config_service = ConfigService(db)
    try:
        return await config_service.get_config_diff(left_id, right_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/configs/{config_id}", response_model=ConfigDetailResponse)
async def get_config(
    config_id: UUID,
    db: AsyncSession = Depends(get_db),
    _perm: User = Depends(PermissionChecker("config", "read")),
):
    """
    Get specific configuration backup
    """
    config_service = ConfigService(db)
    config = await config_service.get_config(config_id)
    if not config:
        raise HTTPException(status_code=404, detail="Config not found")
    return config


# ============================================================================
# Batch Backup Endpoints (for Dashboard card)
# ============================================================================


@router.post(
    "/backup-all",
    summary="Trigger config backup for all devices",
    description="Trigger config backup for all active devices, optionally filtered by site_id",
)
async def trigger_backup_all(
    site_id: str | None = Query(None, description="Filter by site_id (e.g., 'ABCD')"),
    _perm: User = Depends(PermissionChecker("config", "create")),
    db: AsyncSession = Depends(get_db),
    audit: AuditContext = Depends(get_audit_context),
) -> dict[str, Any]:
    """Trigger config backup for all active devices. Returns batch_id for progress tracking."""
    from uuid import uuid4

    from cryptography.fernet import InvalidToken
    from redis.exceptions import RedisError

    from app.core.redis import get_redis
    from app.services.batch_backup_redis import (
        adjust_batch_total,
        create_batch,
        delete_batch,
    )
    from app.services.cvaas_batch_inventory import snapshot_inventory
    from app.services.cvaas_client import build_cvaas_context
    from app.tasks.config_tasks import _get_global_cvaas_credentials, backup_device_config

    stmt = select(Device.id).where(Device.is_active)
    if site_id:
        stmt = stmt.where(Device.site_id == site_id)

    result = await db.execute(stmt)
    device_ids = [str(did) for did in result.scalars().all()]

    if not device_ids:
        filter_msg = f" for site_id='{site_id}'" if site_id else ""
        return {
            "success": True,
            "message": f"No active devices found{filter_msg}",
            "task_ids": [],
            "device_count": 0,
            "site_id": site_id,
            "batch_id": None,
        }

    # Create batch tracking (best-effort: metadata failure → fire-and-forget)
    batch_id = str(uuid4())
    redis = None
    try:
        redis = get_redis()
        await create_batch(redis, batch_id, total=len(device_ids))
    except (RedisError, OSError) as exc:
        logger.warning("batch_create_failed", batch_id=batch_id, error=str(exc))
        if redis is not None:
            try:
                await delete_batch(redis, batch_id)
            except RedisError as delete_err:
                logger.warning(
                    "batch_create_cleanup_failed",
                    batch_id=batch_id,
                    error=str(delete_err),
                )
        batch_id = None

    # Best-effort: pre-fetch CVaaS inventory once per tenant into Redis so that
    # per-device backup tasks can resolve hostname→(serial, mac) in O(1).
    # Snapshot failure only degrades latency (workers fall back to live resolver),
    # never correctness — so any exception is logged and swallowed.
    # X2: first do a cheap vendor precheck. Pulling every CVaaS tenant's
    # inventory for a Cisco-only or empty-of-Arista batch is pure overhead.
    arista_in_scope = False
    if batch_id and redis is not None:
        from sqlalchemy import func

        from app.services.cvaas_client import CVAAS_VENDOR

        count_stmt = select(func.count(Device.id)).where(
            Device.is_active, Device.vendor == CVAAS_VENDOR
        )
        if site_id:
            count_stmt = count_stmt.where(Device.site_id == site_id)
        arista_in_scope = bool((await db.execute(count_stmt)).scalar_one())

    if batch_id and redis is not None and arista_in_scope:
        try:
            cvaas_credentials = await _get_global_cvaas_credentials(db)
            contexts = []
            for cred in cvaas_credentials:
                # InvalidToken 不繼承 ValueError，必須獨立列出，否則一張壞
                # 鑰匙就會讓整個 /backup-all 直接 500。
                try:
                    contexts.append(build_cvaas_context(cred))
                except (ValueError, InvalidToken) as ctx_err:
                    logger.warning(
                        "cvaas_inventory_snapshot_context_skip",
                        batch_id=batch_id,
                        credential_name=getattr(cred, "name", None),
                        error_type=type(ctx_err).__name__,
                        error=str(ctx_err),
                    )
            if contexts:
                counts = await snapshot_inventory(redis, batch_id, contexts)
                logger.info(
                    "cvaas_inventory_snapshot_completed",
                    batch_id=batch_id,
                    tenants=len(contexts),
                    counts=counts,
                )
        except (RedisError, OSError, ValueError) as snap_err:
            logger.warning(
                "cvaas_inventory_snapshot_failed",
                batch_id=batch_id,
                error_type=type(snap_err).__name__,
                error_message=str(snap_err),
            )

    # Dispatch tasks (continue on individual failures, don't break entire batch)
    task_ids = []
    dispatch_errors = 0
    try:
        for device_id in device_ids:
            try:
                task = backup_device_config.delay(
                    device_id=device_id,
                    triggered_by=str(audit.user_id),
                    batch_id=batch_id,
                )
                task_ids.append(str(task.id))
            except Exception as exc:
                dispatch_errors += 1
                logger.warning(
                    "batch_dispatch_single_failure",
                    device_id=device_id,
                    batch_id=batch_id,
                    error=str(exc),
                    error_type=type(exc).__name__,
                )

        # Cleanup batch state for partial/total dispatch failure
        if batch_id:
            try:
                if not task_ids:
                    await delete_batch(redis, batch_id)
                    batch_id = None
                elif len(task_ids) < len(device_ids):
                    await adjust_batch_total(redis, batch_id, len(task_ids))
            except RedisError as cleanup_err:
                logger.warning("batch_cleanup_failed", batch_id=batch_id, error=str(cleanup_err))
                try:
                    await delete_batch(redis, batch_id)
                except RedisError as delete_err:
                    logger.warning(
                        "batch_delete_after_cleanup_failed",
                        batch_id=batch_id,
                        error=str(delete_err),
                    )
                batch_id = None
    finally:
        if redis:
            try:
                await redis.aclose()
            except Exception:
                pass

    # If devices existed but zero dispatched → report failure, not "no devices"
    if not task_ids and device_ids:
        raise HTTPException(
            status_code=503,
            detail=(
                f"Failed to dispatch backup tasks"
                f" ({dispatch_errors} errors). Check Celery broker."
            ),
        )

    filter_msg = f" (site_id='{site_id}')" if site_id else ""
    return {
        "success": True,
        "message": f"Triggered backup for {len(device_ids)} devices{filter_msg}",
        "task_ids": task_ids,
        "device_count": len(device_ids),
        "dispatch_errors": dispatch_errors,
        "site_id": site_id,
        "batch_id": batch_id,
    }


@router.get(
    "/backup/summary",
    summary="Get config backup summary",
    description="Get summary of config backup status across all devices",
)
async def get_backup_summary(
    db: AsyncSession = Depends(get_db),
    _perm: User = Depends(PermissionChecker("config", "read")),
) -> dict[str, Any]:
    """
    Get summary of config backup status across all active devices.
    Counts devices by their last_backup_status (success / failed / never backed up).
    """
    # Count devices grouped by last_backup_status in a single query
    status_result = await db.execute(
        select(Device.last_backup_status, func.count(Device.id))
        .where(Device.is_active)
        .group_by(Device.last_backup_status)
    )
    status_counts = dict(status_result.all())

    total_devices = sum(status_counts.values())
    success_count = status_counts.get("success", 0)
    failed_count = status_counts.get("failed", 0)
    devices_with_backup = success_count + failed_count

    # Get latest backup timestamp
    latest_result = await db.execute(
        select(Device.last_backup_at)
        .where(Device.is_active, Device.last_backup_at.isnot(None))
        .order_by(Device.last_backup_at.desc())
        .limit(1)
    )
    latest_backup = latest_result.scalar()

    return {
        "success": True,
        "data": {
            "total_devices": total_devices,
            "devices_with_backup": devices_with_backup,
            "devices_without_backup": total_devices - devices_with_backup,
            "success_count": success_count,
            "failed_count": failed_count,
            "pending_count": 0,
            "latest_backup_at": latest_backup.isoformat() if latest_backup else None,
        },
    }


@router.get(
    "/backup/status/{task_id}",
    summary="Get backup task status",
    description="Get the status of a config backup task",
)
async def get_backup_task_status(
    task_id: str,
    _perm: User = Depends(PermissionChecker("config", "read")),
) -> dict[str, Any]:
    """Get the status of a config backup task."""
    result = AsyncResult(task_id, app=celery_app)

    response: dict[str, Any] = {
        "task_id": task_id,
        "state": result.state,
        "ready": result.ready(),
        "successful": result.successful() if result.ready() else None,
    }

    if result.ready():
        if result.successful():
            response["result"] = result.result
        else:
            response["error"] = str(result.result) if result.result else "Unknown error"

    return response


class BatchStatusResponseModel(BaseModel):
    """Pydantic response model for batch backup status."""

    batch_id: str
    total: int
    success: int
    failed: int
    pending: int
    status: BatchStatus
    ready: bool
    started_at: str
    timeout_seconds: int


@router.get(
    "/backup/batch-status/{batch_id}",
    summary="Get batch backup progress",
    response_model=BatchStatusResponseModel,
)
async def get_backup_batch_status(
    batch_id: UUID = Path(..., description="Batch UUID returned by POST /backup-all"),
    _perm: User = Depends(PermissionChecker("config", "read")),
) -> BatchStatusResponseModel:
    """Get aggregated progress of a batch backup run from Redis."""
    from redis.exceptions import RedisError

    from app.core.redis import get_redis
    from app.services.batch_backup_redis import get_batch_status

    bid = str(batch_id)
    redis = None
    try:
        redis = get_redis()
        status = await get_batch_status(redis, bid)
    except RedisError as redis_err:
        logger.warning("batch_status_redis_error", batch_id=bid, error=str(redis_err))
        raise HTTPException(status_code=503, detail="Batch status temporarily unavailable")
    finally:
        if redis:
            try:
                await redis.aclose()
            except Exception:
                pass

    if status is None:
        raise HTTPException(status_code=404, detail="Batch not found or expired")

    return BatchStatusResponseModel(
        batch_id=status.batch_id,
        total=status.total,
        success=status.success,
        failed=status.failed,
        pending=status.pending,
        status=status.status,
        ready=status.ready,
        started_at=status.started_at,
        timeout_seconds=status.timeout_seconds,
    )
