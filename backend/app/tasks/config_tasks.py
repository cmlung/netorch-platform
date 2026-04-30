"""
Configuration Tasks

Celery tasks for device configuration management.
"""

import asyncio
import random
import time
from datetime import UTC, datetime
from uuid import UUID

from celery import Task
from grpclib import GRPCError
from requests.exceptions import RequestException

from app.connectors.arista_cvaas_backup import AristaCvaasBackup
from app.connectors.base import ConnectionError as ConnectorConnectionError
from app.connectors.registry import ConnectorRegistry
from app.core.async_utils import run_async
from app.core.celery_app import celery_app
from app.core.database import AsyncSessionLocal
from app.core.logging import logger
from app.models.credential import get_excluded_credential_ids
from app.services.audit_service import AuditService
from app.services.config_service import ConfigService
from app.services.cvaas_client import CVAAS_SERVICE_NAME, CVAAS_VENDOR
from app.services.cvaas_compliance_client import CvaasComplianceError
from app.services.device_lock_service import DeviceExecutionLock, DeviceLockNotAcquiredError
from app.services.execution_service import ExecutionService

DEVICE_LOCK_MAX_RETRIES = 30
DEVICE_LOCK_RETRY_DELAY_SECONDS = 10
CVAAS_TRANSIENT_RETRY_ATTEMPTS = 3
CVAAS_TRANSIENT_RETRY_BASE_DELAY_SECONDS = 0.5
CVAAS_TRANSIENT_RETRY_JITTER_SECONDS = 0.25
CVAAS_CREDENTIAL_COOLDOWN_SECONDS = 120.0

_cvaas_credential_cooldowns: dict[str, float] = {}


def _is_cvaas_credential_in_cooldown(credential_id: str, *, now: float | None = None) -> bool:
    current = time.monotonic() if now is None else now
    expires_at = _cvaas_credential_cooldowns.get(credential_id)
    if expires_at is None:
        return False
    if expires_at <= current:
        _cvaas_credential_cooldowns.pop(credential_id, None)
        return False
    return True


def _mark_cvaas_credential_cooldown(
    credential_id: str,
    *,
    now: float | None = None,
    ttl_seconds: float = CVAAS_CREDENTIAL_COOLDOWN_SECONDS,
) -> float:
    current = time.monotonic() if now is None else now
    expires_at = current + ttl_seconds
    _cvaas_credential_cooldowns[credential_id] = expires_at
    return expires_at


# Transport-layer exception types that are always transient.
_CVAAS_TRANSIENT_TYPES: tuple[type[BaseException], ...] = (
    OSError,
    RequestException,
    GRPCError,
)
# CVaaS compliance REST errors are transient ONLY for 5xx / 429 (rate limit).
# 4xx is auth/schema errors → do not retry. Schema/parse errors have
# status_code=None → do not retry.
_CVAAS_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


def _is_retryable_compliance_error(exc: BaseException) -> bool:
    return (
        isinstance(exc, CvaasComplianceError) and exc.status_code in _CVAAS_RETRYABLE_STATUS_CODES
    )


def _is_cvaas_transient_error(exc: BaseException) -> bool:
    """Return True if ``exc`` (or its chained cause) is a transient transport error.

    `AristaCvaasBackup.connect()` / `.get_config()` wrap raw transport failures
    (GRPCError, OSError, httpx.HTTPError, CvaasComplianceError) into
    ``ConnectorConnectionError`` with ``raise ... from exc``. A direct
    isinstance check on the outer exception would miss every wrapped case, so
    the real transient errors never retry in production. We peel one layer of
    ``__cause__`` to see through that wrapper.

    Non-transient ``ConnectorConnectionError`` (e.g. "device not found /
    ambiguous in inventory") has ``__cause__ == None`` and is correctly
    rejected so we do not retry logic errors.

    ``CvaasComplianceError`` is accepted only when its ``status_code`` matches
    5xx/429; a 4xx (auth, not found) or a parse error surfaces as immediately
    non-retryable.
    """
    if isinstance(exc, _CVAAS_TRANSIENT_TYPES):
        return True
    if _is_retryable_compliance_error(exc):
        return True
    cause = exc.__cause__
    if cause is None:
        return False
    if isinstance(cause, _CVAAS_TRANSIENT_TYPES):
        return True
    if _is_retryable_compliance_error(cause):
        return True
    return False


async def _sleep_before_cvaas_retry(attempt: int) -> None:
    delay = CVAAS_TRANSIENT_RETRY_BASE_DELAY_SECONDS * (2 ** (attempt - 1))
    delay += random.uniform(0.0, CVAAS_TRANSIENT_RETRY_JITTER_SECONDS)
    await asyncio.sleep(delay)


async def _get_global_cvaas_credentials(session) -> list:
    """Fetch all CVaaS credentials from DB (global, not per-device).

    CVaaS credentials are tenant-level, not device-level.
    Each credential represents one CVaaS tenant (e.g., acme-us, acme-jpn).
    The inventory query in _try_cvaas_backup determines which tenant owns
    which device — no per-device credential association needed.
    """
    from sqlalchemy import select

    from app.models.credential import Credential

    stmt = select(Credential).where(
        Credential.credential_type == "api_token",
        Credential.credential_metadata["service_name"].as_string() == CVAAS_SERVICE_NAME,
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def _try_cvaas_backup(
    device,
    cvaas_credentials: list,
    *,
    batch_id: str | None = None,
) -> tuple[str | None, object | None]:
    """Try each CVaaS credential with AristaCvaasBackup.

    When ``batch_id`` is provided, the connector consults the
    ``cvaas_batch_inventory`` Redis snapshot for O(1) hostname resolution;
    on snapshot miss it falls back to the live cloudvision stream (see
    ``AristaCvaasBackup.connect``). ``batch_id=None`` preserves the
    zero-regression single-device path.

    Returns (config_content, successful_credential) or (None, None) if all fail.
    """
    for idx, cred in enumerate(cvaas_credentials, 1):
        cred_id = str(cred.id)
        if _is_cvaas_credential_in_cooldown(cred_id):
            logger.info(
                "config_backup_cvaas_skipped_cooldown",
                device_id=str(device.id),
                hostname=device.hostname,
                credential_name=cred.name,
                credential_id=cred_id,
                attempt=idx,
                total_credentials=len(cvaas_credentials),
            )
            continue

        try:
            logger.info(
                "config_backup_cvaas_attempt",
                device_id=str(device.id),
                hostname=device.hostname,
                credential_name=cred.name,
                credential_id=cred_id,
                attempt=idx,
                total_credentials=len(cvaas_credentials),
            )

            config_content = None
            last_retry_exc: Exception | None = None
            for attempt_no in range(1, CVAAS_TRANSIENT_RETRY_ATTEMPTS + 1):
                backup = AristaCvaasBackup()
                try:
                    async with backup:
                        await backup.connect(device, cred, batch_id=batch_id)
                        config_content = await backup.get_config()
                    break
                except Exception as retry_exc:
                    if not _is_cvaas_transient_error(retry_exc):
                        raise
                    last_retry_exc = retry_exc
                    if attempt_no >= CVAAS_TRANSIENT_RETRY_ATTEMPTS:
                        _mark_cvaas_credential_cooldown(cred_id)
                        break
                    logger.info(
                        "config_backup_cvaas_retrying_transient_error",
                        device_id=str(device.id),
                        hostname=device.hostname,
                        credential_name=cred.name,
                        credential_id=cred_id,
                        retry_attempt=attempt_no,
                        retry_total=CVAAS_TRANSIENT_RETRY_ATTEMPTS,
                        error_type=type(retry_exc).__name__,
                        error_message=str(retry_exc),
                    )
                    await _sleep_before_cvaas_retry(attempt_no)

            if config_content is None:
                if last_retry_exc is not None:
                    raise ConnectorConnectionError(str(last_retry_exc))
                raise ValueError(
                    f"CVaaS backup attempt for credential '{cred.name}' produced no config"
                )
            logger.info(
                "config_backup_cvaas_success",
                device_id=str(device.id),
                hostname=device.hostname,
                credential_name=cred.name,
            )
            return config_content, cred
        except (
            ValueError,
            RequestException,
            ConnectorConnectionError,
        ) as e:
            logger.warning(
                "config_backup_cvaas_failed",
                device_id=str(device.id),
                hostname=device.hostname,
                credential_name=cred.name,
                credential_id=cred_id,
                attempt=idx,
                total_credentials=len(cvaas_credentials),
                error_type=type(e).__name__,
                error_message=str(e),
            )
            continue

    return None, None


async def _try_ssh_backup(
    device,
    ssh_credentials: list,
    *,
    had_cvaas: bool = False,
) -> tuple[str, object]:
    """Try each SSH credential using ConnectorRegistry.

    Returns (config_content, successful_credential).
    Raises ValueError if all credentials fail.
    """
    if not ConnectorRegistry.is_supported(device.device_type):
        raise ValueError(f"Device type {device.device_type} not supported")

    connector = ConnectorRegistry.get_connector(device.device_type)

    logger.info(
        "config_backup_ssh_started",
        device_id=str(device.id),
        hostname=device.hostname,
        device_type=device.device_type,
        credentials_available=len(ssh_credentials),
        had_cvaas=had_cvaas,
    )

    successful_credential = None
    attempted_credentials: list[dict] = []

    async with connector:
        for idx, cred in enumerate(ssh_credentials, 1):
            try:
                logger.info(
                    "config_backup_credential_attempt",
                    device_id=str(device.id),
                    hostname=device.hostname,
                    credential_name=cred.name,
                    credential_id=str(cred.id),
                    username=cred.username,
                    attempt=idx,
                    total_credentials=len(ssh_credentials),
                )
                await connector.connect(device, cred)
                successful_credential = cred
                logger.info(
                    "config_backup_credential_success",
                    device_id=str(device.id),
                    hostname=device.hostname,
                    credential_name=cred.name,
                    username=cred.username,
                )
                break
            except Exception as conn_err:
                attempted_credentials.append(
                    {
                        "name": cred.name,
                        "username": cred.username,
                        "error": str(conn_err),
                    }
                )
                logger.warning(
                    "config_backup_credential_failed",
                    device_id=str(device.id),
                    hostname=device.hostname,
                    credential_name=cred.name,
                    credential_id=str(cred.id),
                    username=cred.username,
                    attempt=idx,
                    total_credentials=len(ssh_credentials),
                    error_type=type(conn_err).__name__,
                    error_message=str(conn_err),
                )
                # Reset connection state for next attempt
                try:
                    await connector.disconnect()
                except Exception:
                    pass  # Ignore disconnect errors
                continue

        if not successful_credential:
            error_details = "; ".join(
                [f"{c['name']}({c['username']}): {c['error']}" for c in attempted_credentials]
            )
            cvaas_note = " (CVaaS credentials also failed earlier)" if had_cvaas else ""
            raise ValueError(
                f"All {len(ssh_credentials)} credentials failed for device "
                f"{device.hostname}{cvaas_note}. Attempts: {error_details}"
            )

        config_content = await connector.get_config()

    return config_content, successful_credential


@celery_app.task(
    bind=True,
    name="app.tasks.config_tasks.backup_device_config",
    max_retries=0,  # Default: no retry unless explicitly configured
    default_retry_delay=60,
)
def backup_device_config(
    self: Task,
    device_id: str,
    credential_id: str | None = None,
    triggered_by: str | None = None,
    config_id: str | None = None,
    batch_id: str | None = None,
) -> dict:
    """
    Backup device configuration.

    Args:
        device_id: Device UUID
        credential_id: Credential UUID (optional, will try to resolve if None)
        triggered_by: User UUID who triggered the backup (optional)
        config_id: DeviceConfig UUID (optional, if provided, updates this record)
        batch_id: Batch UUID for progress tracking (optional, used by backup-all)
    """
    return run_async(
        _backup_impl(
            self,
            device_id,
            credential_id=credential_id,
            triggered_by=triggered_by,
            config_id=config_id,
            batch_id=batch_id,
        )
    )


async def _backup_impl(
    celery_task: Task,
    device_id: str,
    credential_id: str | None,
    triggered_by: str | None,
    config_id: str | None = None,
    batch_id: str | None = None,
) -> dict:
    async with AsyncSessionLocal() as session:
        ExecutionService(session)
        config_service = ConfigService(session)
        device_lock: DeviceExecutionLock | None = None

        # --- Batch tracking setup (graceful: Redis failure never blocks backup) ---
        from redis.exceptions import RedisError

        from app.services.batch_backup_redis import BatchCounterField, increment_batch_counter

        batch_redis = None
        if batch_id:
            try:
                from app.core.redis import get_task_redis

                batch_redis = get_task_redis()
            except (RedisError, OSError) as batch_err:
                logger.warning(
                    "batch_redis_connect_failed",
                    batch_id=batch_id,
                    error=str(batch_err),
                )

        async def _update_batch(field: BatchCounterField) -> None:
            if not batch_id or not batch_redis:
                return
            try:
                await increment_batch_counter(batch_redis, batch_id, field)
            except RedisError as batch_err:
                logger.warning(
                    "batch_counter_update_failed",
                    batch_id=batch_id,
                    field=field,
                    error=str(batch_err),
                )

        try:
            # 1. Load Context
            # We could reuse load_execution_context, but that requires a dummy task_id.
            # Let's load manually to avoid needing a task
            import hashlib

            from sqlalchemy import select
            from sqlalchemy.orm import selectinload

            from app.core.audit_context import AuditContext
            from app.models.credential import Credential
            from app.models.device import Device, DeviceConfig
            from app.models.group import DeviceGroup

            device_uuid = UUID(device_id)
            credential_uuid = UUID(credential_id) if credential_id else None
            user_uuid = UUID(triggered_by) if triggered_by else None
            config_uuid = UUID(config_id) if config_id else None
            audit = AuditContext(user_id=user_uuid)

            # Load device
            stmt = (
                select(Device)
                .where(Device.id == device_uuid)
                .options(
                    selectinload(Device.credentials),
                    selectinload(Device.groups).selectinload(DeviceGroup.credentials),
                )
            )
            result = await session.execute(stmt)
            device = result.scalar_one_or_none()

            if not device:
                raise ValueError(f"Device {device_id} not found")

            # Load excluded credential IDs for this device
            excluded_ids = await get_excluded_credential_ids(session, device_uuid)

            # Resolve credentials - collect all available credentials
            credentials_to_try: list[Credential] = []
            if credential_uuid:
                # If specific credential is provided, only use that one
                stmt = select(Credential).where(Credential.id == credential_uuid)
                result = await session.execute(stmt)
                credential = result.scalar_one_or_none()
                if credential:
                    credentials_to_try.append(credential)
            else:
                from app.tasks.execution_tasks import collect_all_credentials

                credentials_to_try = collect_all_credentials(
                    device,
                    initial_credential=None,
                    excluded_ids=excluded_ids,
                )

            if not credentials_to_try:
                raise ValueError(f"No credential found for device {device.hostname}")

            device_lock = DeviceExecutionLock(device_id=device_uuid, lock_scope="execution")
            if not await device_lock.acquire():
                raise DeviceLockNotAcquiredError(
                    f"Device {device_uuid} is currently executing another task"
                )

            # 2. Connect and Fetch Config
            # CVaaS routing: vendor-based global credential lookup.
            # If device.vendor is Arista, fetch ALL CVaaS credentials (tenant-level)
            # and try each. CVaaS inventory query resolves which tenant owns the device.
            cvaas_creds: list = []
            if device.vendor == CVAAS_VENDOR:
                cvaas_creds = await _get_global_cvaas_credentials(session)
            ssh_creds = credentials_to_try  # SSH always uses device-associated credentials

            config_content: str | None = None
            successful_credential = None

            logger.info(
                "config_backup_started",
                device_id=str(device.id),
                hostname=device.hostname,
                device_type=device.device_type,
                vendor=device.vendor,
                credentials_available=len(credentials_to_try),
                cvaas_credentials=len(cvaas_creds),
                ssh_credentials=len(ssh_creds),
            )

            if cvaas_creds:
                config_content, successful_credential = await _try_cvaas_backup(
                    device, cvaas_creds, batch_id=batch_id
                )

            if config_content is None and ssh_creds:
                config_content, successful_credential = await _try_ssh_backup(
                    device,
                    ssh_creds,
                    had_cvaas=bool(cvaas_creds),
                )

            if config_content is None:
                cvaas_hint = ""
                if cvaas_creds and not ssh_creds:
                    cvaas_hint = (
                        " (CVaaS credentials present but all failed or circuit-breaker"
                        " skipped; no SSH fallback available)"
                    )
                raise ValueError(
                    f"No backup strategy succeeded for device {device.hostname}{cvaas_hint}"
                )

            # 3. Save Config
            config_hash = hashlib.sha256(config_content.encode("utf-8")).hexdigest()
            _content_changed = True  # Internal flag — not exposed in return dict

            if config_uuid:
                # Update existing pending record (single device backup)
                stmt = select(DeviceConfig).where(DeviceConfig.id == config_uuid)
                result = await session.execute(stmt)
                config = result.scalar_one_or_none()

                if config:
                    # Dedup: compare with latest successful config
                    latest_success = await config_service.get_latest_successful_config(device_uuid)
                    if latest_success and latest_success.config_hash == config_hash:
                        # Content unchanged — mark as "unchanged", don't store content
                        config.status = "unchanged"
                        config.config_hash = config_hash
                        config.content = None  # Explicit: guarantee no content stored
                        config.error_message = None
                        await session.commit()
                        await session.refresh(config)
                        _content_changed = False
                    else:
                        # Content changed — update normally
                        config.content = config_content
                        config.config_hash = config_hash
                        config.status = "success"
                        config.error_message = None
                        await session.commit()
                        await session.refresh(config)
                else:
                    # Fallback if record not found (shouldn't happen)
                    logger.warning(
                        "config_record_not_found",
                        config_id=str(config_uuid),
                        device_id=str(device.id),
                    )
                    config = await config_service.create_backup(
                        device_id=device_uuid,
                        content=config_content,
                        status="success",
                        audit=audit,
                    )
            else:
                # Create new record (e.g. scheduled/batch backup)
                latest_before = await config_service.get_latest_successful_config(device_uuid)
                config = await config_service.create_backup(
                    device_id=device_uuid,
                    content=config_content,
                    status="success",
                    audit=audit,
                )
                # Detect dedup internally for skip-indexing optimization
                if latest_before and config.id == latest_before.id:
                    _content_changed = False

            # Log success (for both changed and unchanged)
            audit_service = AuditService(session)
            await audit_service.log_action(
                action="backup_success",
                resource="device",
                resource_id=device_uuid,
                details={
                    "config_id": str(config.id),
                    "status": "success",
                    "hostname": device.hostname,
                },
                audit=audit,
            )
            await session.commit()

            logger.info(
                "config_backup_completed",
                device_id=str(device.id),
                hostname=device.hostname,
                config_id=str(config.id),
                changed=_content_changed,
            )

            # Update device backup status
            device.last_backup_at = datetime.now(UTC)
            device.last_backup_status = "success"
            device.last_backup_error = None
            await session.commit()

            # Trigger RAG indexing only if content changed
            if _content_changed:
                try:
                    from app.tasks.embedding_tasks import index_device_config

                    index_device_config.delay(str(config.id))
                    logger.info(
                        "config_indexing_triggered",
                        device_id=str(device.id),
                        config_id=str(config.id),
                    )
                except Exception as index_err:
                    # Don't fail backup if indexing trigger fails
                    logger.warning(
                        "config_indexing_trigger_failed",
                        device_id=str(device.id),
                        config_id=str(config.id),
                        error=str(index_err),
                    )

            # Return dict — no "changed" field to avoid API surface expansion
            # (visible via /backup/status/{task_id} endpoint)
            await _update_batch("success")
            return {
                "status": "success",
                "config_id": str(config.id),
                "device_id": str(device.id),
                "timestamp": config.created_at.isoformat(),
            }

        except Exception as e:
            if isinstance(e, DeviceLockNotAcquiredError):
                current_retries = (
                    celery_task.request.retries if celery_task and celery_task.request else 0
                )
                retry_kwargs = (
                    celery_task.request.kwargs.copy() if celery_task.request.kwargs else {}
                )
                retry_kwargs["device_id"] = device_id
                if credential_id:
                    retry_kwargs["credential_id"] = credential_id
                if triggered_by:
                    retry_kwargs["triggered_by"] = triggered_by
                if config_id:
                    retry_kwargs["config_id"] = config_id
                if batch_id:
                    retry_kwargs["batch_id"] = batch_id

                if current_retries < DEVICE_LOCK_MAX_RETRIES:
                    logger.warning(
                        "config_backup_lock_busy_retry",
                        device_id=device_id,
                        retry_attempt=current_retries + 1,
                        max_retries=DEVICE_LOCK_MAX_RETRIES,
                        delay_seconds=DEVICE_LOCK_RETRY_DELAY_SECONDS,
                    )
                    raise celery_task.retry(
                        exc=e,
                        countdown=DEVICE_LOCK_RETRY_DELAY_SECONDS,
                        max_retries=DEVICE_LOCK_MAX_RETRIES,
                        kwargs=retry_kwargs,
                    )

            logger.error(
                "config_backup_failed",
                device_id=device_id,
                error_type=type(e).__name__,
                error_message=str(e),
                exc_info=True,
            )

            # Update device backup status
            try:
                stmt = select(Device).where(Device.id == device_uuid)
                result = await session.execute(stmt)
                device_for_update = result.scalar_one_or_none()
                if device_for_update:
                    device_for_update.last_backup_at = datetime.now(UTC)
                    device_for_update.last_backup_status = "failed"
                    device_for_update.last_backup_error = str(e)[:500]  # Truncate error message
                    await session.commit()
            except Exception as device_update_err:
                logger.warning(
                    "device_backup_status_update_failed",
                    device_id=device_id,
                    error=str(device_update_err),
                )

            # Update status to failed if we have a config record
            if config_id:
                try:
                    config_uuid = UUID(config_id)
                    stmt = select(DeviceConfig).where(DeviceConfig.id == config_uuid)
                    result = await session.execute(stmt)
                    config = result.scalar_one_or_none()
                    if config:
                        config.status = "failed"
                        config.error_message = str(e)
                        await session.commit()

                        # Log failure
                        audit_service = AuditService(session)
                        await audit_service.log_action(
                            action="backup_failed",
                            resource="device",
                            resource_id=UUID(device_id),
                            details={
                                "config_id": str(config.id),
                                "status": "failed",
                                "error": str(e),
                            },
                            audit=audit,
                        )
                        await session.commit()
                except Exception as db_err:
                    logger.error(
                        "config_status_update_failed",
                        device_id=device_id,
                        error_type=type(db_err).__name__,
                        error_message=str(db_err),
                    )

            await _update_batch("failed")
            raise
        finally:
            if device_lock:
                await device_lock.release()
            if batch_redis:
                try:
                    await batch_redis.aclose()
                except Exception:
                    logger.warning("batch_redis_close_failed", batch_id=batch_id)
