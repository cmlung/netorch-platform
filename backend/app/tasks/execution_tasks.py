"""
Execution Tasks - Refactored with ExecutionService

Celery tasks for asynchronous execution of network automation tasks.
Uses ExecutionService for database operations and notifications.
"""

import hashlib
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from celery import Task

from app.connectors.registry import ConnectorRegistry
from app.core.async_utils import run_async
from app.core.audit_context import AuditContext
from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.logging import logger
from app.executors.ansible_executor import AnsibleExecutor
from app.executors.base import ExecutionResult
from app.executors.ios_command_executor import IOSCommandExecutor
from app.executors.python_executor import PythonScriptExecutor
from app.models.credential import get_excluded_credential_ids
from app.services.audit_service import AuditService
from app.services.config_service import ConfigService
from app.services.device_lock_service import DeviceExecutionLock, DeviceLockNotAcquiredError
from app.services.execution_service import ExecutionService
from app.services.execution_timeline_service import ExecutionTimelineService
from app.services.log_service import LogService

# Executor registry
EXECUTOR_REGISTRY = {
    "ansible": AnsibleExecutor(),
    "python": PythonScriptExecutor(),
    "ios_command": IOSCommandExecutor(),
}

# Per-device lock retry policy
DEVICE_LOCK_MAX_RETRIES = 30
DEVICE_LOCK_RETRY_DELAY_SECONDS = 10


def get_executor(task_type: str):
    """Get the appropriate executor for a task type."""
    executor = EXECUTOR_REGISTRY.get(task_type.lower())
    if executor is None:
        raise ValueError(f"Unsupported task type: {task_type}")
    return executor


def classify_error(message: str | None) -> tuple[str, str]:
    text = (message or "").lower()
    if "timeout" in text:
        reason = "timeout"
    elif "auth" in text or "permission" in text or "unauthorized" in text:
        reason = "auth"
    elif "connect" in text or "connection" in text:
        reason = "connect"
    elif "script" in text or "syntax" in text:
        reason = "script"
    else:
        reason = "unknown"

    normalized = " ".join(text.split())
    fingerprint = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
    return reason, fingerprint


def is_unreachable_error(message: str | None) -> bool:
    text = (message or "").lower()
    return any(
        token in text
        for token in ("timeout", "timed out", "connection", "unreachable", "refused", "host down")
    )


def is_auth_error(message: str | None) -> bool:
    text = (message or "").lower()
    return any(
        token in text
        for token in (
            "auth",
            "unauthorized",
            "permission denied",
            "invalid credential",
        )
    )


def trim_timeline_error_message(message: str | None) -> str | None:
    """Trim very long error messages to keep timeline logs readable."""
    if message is None:
        return None

    text = str(message)
    max_length = max(settings.execution_timeline_error_message_max_length, 128)
    if len(text) <= max_length:
        return text
    return f"{text[:max_length]}...(truncated)"


def collect_all_credentials(
    device_obj: Any,
    initial_credential: Any | None,
    excluded_ids: set | None = None,
) -> list[Any]:
    """Collect all available credentials for a device, respecting exclusions.

    Priority order:
    1. Initial credential (from load_execution_context)
    2. Device direct credentials
    3. Group inherited credentials (minus excluded)

    Args:
        device_obj: Device object with credentials and groups loaded
        initial_credential: The credential selected by load_execution_context
        excluded_ids: Set of credential UUIDs excluded for this device

    Returns:
        List of credentials in priority order, without duplicates
    """
    if not device_obj:
        return [initial_credential] if initial_credential else []

    _excluded = excluded_ids or set()
    credentials = []
    seen_ids: set = set()

    # Priority 1: Initial credential (already selected by load_execution_context)
    # Skip if excluded — load_execution_context may pick a group credential
    # that the user has explicitly excluded for this device.
    # Only mark as seen when actually included; otherwise Priority 2 (direct)
    # can still pick it up if the same credential is directly associated.
    if initial_credential and hasattr(initial_credential, "id"):
        if initial_credential.id not in _excluded:
            credentials.append(initial_credential)
            seen_ids.add(initial_credential.id)

    # Priority 2: Device direct credentials
    if hasattr(device_obj, "credentials"):
        for cred in device_obj.credentials:
            if hasattr(cred, "id") and cred.id not in seen_ids:
                credentials.append(cred)
                seen_ids.add(cred.id)

    # Priority 3: Group inherited credentials (skip excluded)
    if hasattr(device_obj, "groups"):
        for group in device_obj.groups:
            if hasattr(group, "credentials"):
                for cred in group.credentials:
                    if hasattr(cred, "id") and cred.id not in seen_ids and cred.id not in _excluded:
                        credentials.append(cred)
                        seen_ids.add(cred.id)

    return credentials


def build_execution_links(
    execution_id: str,
    pre_config_id: UUID | None = None,
    post_config_id: UUID | None = None,
    rollback_config_id: UUID | None = None,
) -> dict[str, str]:
    """Build quick links for timeline log payload."""
    links = {
        "execution": f"/executions/{execution_id}",
        "system_logs": f"/logs?execution_id={execution_id}",
    }

    if pre_config_id:
        links["pre_config"] = f"/configs/{pre_config_id}"
    if post_config_id:
        links["post_config"] = f"/configs/{post_config_id}"
    if rollback_config_id:
        links["rollback_config"] = f"/configs/{rollback_config_id}"
    if pre_config_id and (post_config_id or rollback_config_id):
        links["diff"] = f"/executions/{execution_id}#diff-section"

    return links


def build_failure_extra(
    message: str | None,
    *,
    return_code: int | None = None,
    retry_count: int | None = None,
    max_retries: int | None = None,
    worker_hostname: str | None = None,
    reason: str | None = None,
    links: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build a compact, consistent failure context for timeline events."""
    status_reason_code, error_fingerprint = classify_error(message)
    payload = {
        "status_reason_code": reason or status_reason_code,
        "error_fingerprint": error_fingerprint,
        "return_code": return_code,
        "retry_count": retry_count,
        "max_retries": max_retries,
        "worker_hostname": worker_hostname,
        "links": links,
    }
    return {key: value for key, value in payload.items() if value is not None}


@celery_app.task(
    bind=True,
    name="app.tasks.execution_tasks.execute_task_async",
    max_retries=0,  # Default: no retry unless explicitly set in task retry_policy
    default_retry_delay=60,
)
def execute_task_async(
    self: Task,
    task_id: str,
    device_id: str | None = None,
    credential_id: str | None = None,
    triggered_by: str = None,
    execution_id: str | None = None,
    original_execution_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    auto_backup: bool = False,
    correlation_id: str | None = None,
) -> dict[str, Any]:
    """
    Execute a task asynchronously using ExecutionService.
    """
    # Bind correlation_id to structlog context for distributed tracing
    import structlog

    if correlation_id:
        structlog.contextvars.bind_contextvars(correlation_id=correlation_id)

    return run_async(
        _execute_impl(
            self,
            task_id,
            device_id,
            credential_id,
            triggered_by,
            execution_id,
            original_execution_id,
            ip_address,
            user_agent,
            auto_backup,
            correlation_id,
        )
    )


async def _handle_task_failure(
    task_id: str,
    execution_id: UUID,
    device_id: str | None,
    user_id: str | None,
    correlation_id: str | None,
    error: Exception,
    original_execution_id: UUID | None = None,
) -> None:
    """
    Unified error handler for task execution failures.
    Uses a fresh database session to ensure logs are written even if the main session is tainted.
    """
    try:
        async with AsyncSessionLocal() as session:
            service = ExecutionService(session)
            log_service = LogService(session)

            error_msg = str(error)
            error_type = type(error).__name__

            # 1. Log to database
            await log_service.create_log(
                level="ERROR",
                event="task_execution_failed",
                task_id=task_id,
                execution_id=str(execution_id),
                device_id=device_id,
                user_id=user_id,
                correlation_id=correlation_id,
                error_type=error_type,
                error_message=trim_timeline_error_message(error_msg),
                extra=build_failure_extra(
                    error_msg,
                    worker_hostname=None,
                    links=build_execution_links(str(execution_id)),
                ),
            )

            # 2. Update execution status
            broadcast_ids = (
                [original_execution_id]
                if original_execution_id and original_execution_id != execution_id
                else None
            )

            await service.update_execution_status(
                execution_id,
                status="failed",
                error_message=error_msg,
                end_time=datetime.now(UTC),
                broadcast_to_execution_ids=broadcast_ids,
            )

            logger.error(
                "task_execution_failed_handled",
                execution_id=str(execution_id),
                error_type=error_type,
                error_message=error_msg,
            )

    except Exception as e:
        # Last resort logging if even the fresh session fails
        logger.critical(
            "task_failure_handler_crashed",
            execution_id=str(execution_id),
            original_error=str(error),
            handler_error=str(e),
            exc_info=True,
        )


async def _capture_device_config(
    config_service: ConfigService,
    device_obj: Any,
    credential_obj: Any,
    audit: AuditContext | None,
    all_credentials: list[Any] | None = None,
    timeline: Any | None = None,
) -> tuple[UUID | None, str | None]:
    """Capture device config with multi-credential retry support.

    Args:
        config_service: ConfigService instance
        device_obj: Device object
        credential_obj: Primary credential (for backward compatibility)
        audit: Audit context for tracking
        all_credentials: Optional list of all credentials to try
        timeline: Optional timeline for logging to UI
    """
    if not device_obj:
        return None, None

    # Build credential list for retry
    credentials_to_try = all_credentials if all_credentials else []
    if not credentials_to_try and credential_obj:
        credentials_to_try = [credential_obj]

    if not credentials_to_try:
        return None, None

    if not ConnectorRegistry.is_supported(device_obj.device_type):
        logger.warning(
            "config_capture_unsupported_device",
            device_id=str(device_obj.id),
            device_type=device_obj.device_type,
        )
        return None, f"Unsupported device type: {device_obj.device_type}"

    connector = ConnectorRegistry.get_connector(device_obj.device_type)
    last_error: str | None = None

    for idx, cred in enumerate(credentials_to_try, 1):
        if cred is None:
            continue

        cred_name = getattr(cred, "name", "unknown")

        try:
            async with connector:
                await connector.connect(device_obj, cred)
                config_content = await connector.get_config()

            config = await config_service.create_backup(
                device_id=device_obj.id,
                content=config_content,
                status="success",
                audit=audit,
            )

            if idx > 1:
                logger.info(
                    "config_capture_credential_fallback_succeeded",
                    device_id=str(device_obj.id),
                    credential_name=cred_name,
                    attempt=idx,
                    total_credentials=len(credentials_to_try),
                )
                if timeline:
                    await timeline.log_info(
                        event="config_capture_credential_fallback_succeeded",
                        phase="config_capture",
                        extra={
                            "credential_name": cred_name,
                            "attempt": idx,
                            "total_credentials": len(credentials_to_try),
                        },
                    )

            return config.id, None

        except Exception as e:
            last_error = f"Authentication failed: {e!s}"

            # Only retry on auth errors - use unified is_auth_error() check
            if not is_auth_error(str(e)):
                logger.error(
                    "config_capture_failed",
                    device_id=str(device_obj.id),
                    device_type=device_obj.device_type,
                    error_type=type(e).__name__,
                    error_message=str(e),
                )
                return None, str(e)

            # Auth error - log and try next credential
            if idx < len(credentials_to_try):
                logger.warning(
                    "config_capture_credential_auth_failed",
                    device_id=str(device_obj.id),
                    credential_name=cred_name,
                    attempt=idx,
                    total_credentials=len(credentials_to_try),
                    remaining=len(credentials_to_try) - idx,
                )
                if timeline:
                    remaining = len(credentials_to_try) - idx
                    msg = f"Credential '{cred_name}' failed, {remaining} remaining"
                    await timeline.log_warning(
                        event="config_capture_credential_auth_failed",
                        phase="config_capture",
                        message=msg,
                        extra={
                            "credential_name": cred_name,
                            "attempt": idx,
                            "total_credentials": len(credentials_to_try),
                            "remaining": remaining,
                        },
                    )
            else:
                logger.error(
                    "config_capture_all_credentials_failed",
                    device_id=str(device_obj.id),
                    device_type=device_obj.device_type,
                    total_attempts=len(credentials_to_try),
                )

    return None, last_error


async def _execute_impl(
    celery_task: Task,
    task_id: str,
    device_id: str | None,
    credential_id: str | None,
    triggered_by: str,
    execution_id: str | None,
    original_execution_id: str | None,
    ip_address: str | None,
    user_agent: str | None,
    auto_backup: bool,
    correlation_id: str | None = None,
) -> dict[str, Any]:
    """
    Implementation of task execution logic.
    """
    async with AsyncSessionLocal() as session:
        service = ExecutionService(session)
        config_service = ConfigService(session)
        log_service = LogService(session)

        # Variable to hold task for retry logic
        task_obj = None
        execution_uuid: UUID | None = None
        original_execution_uuid: UUID | None = None
        device_lock: DeviceExecutionLock | None = None
        timeline: ExecutionTimelineService | None = None
        final_status = "failed"
        task_failure_event_emitted = False

        async def timeline_progress(payload: dict[str, Any]) -> None:
            if not timeline:
                return

            event = str(payload.get("event", "script_output_chunk"))
            if (
                event == "script_output_chunk"
                and not settings.execution_timeline_include_script_chunk
            ):
                return

            level = str(payload.get("level", "INFO")).upper()
            phase = str(payload.get("phase", "script"))
            message = trim_timeline_error_message(payload.get("message"))
            error_type = payload.get("error_type")
            error_message = trim_timeline_error_message(payload.get("error_message"))
            extra = {
                key: value
                for key, value in payload.items()
                if key
                not in {"event", "level", "phase", "message", "error_type", "error_message"}
            }

            if level == "ERROR":
                await timeline.log_error(
                    event=event,
                    phase=phase,
                    message=message,
                    error_type=error_type,
                    error_message=error_message,
                    extra=extra,
                )
            elif level in {"WARN", "WARNING"}:
                await timeline.log_warning(event=event, phase=phase, message=message, extra=extra)
            else:
                await timeline.log_info(event=event, phase=phase, message=message, extra=extra)

        try:
            # 1. Parse UUIDs
            task_uuid = UUID(task_id)
            device_uuid = UUID(device_id) if device_id else None
            credential_uuid = UUID(credential_id) if credential_id else None
            user_uuid = UUID(triggered_by) if triggered_by else None
            execution_uuid = UUID(execution_id) if execution_id else None
            original_execution_uuid = UUID(original_execution_id) if original_execution_id else None

            # Bind context for tracing
            import structlog

            structlog.contextvars.bind_contextvars(
                task_id=task_id,
                execution_id=execution_id,
                user_id=triggered_by,
                correlation_id=correlation_id,
            )

            # Build audit context once for all service calls
            audit = AuditContext(user_id=user_uuid, ip_address=ip_address, user_agent=user_agent)

            # If execution_id is not provided, create a new execution
            if not execution_uuid:
                if not user_uuid:
                    raise ValueError("triggered_by is required for new execution")
                execution_uuid = await service.create_execution(
                    task_id=task_uuid,
                    device_id=device_uuid,
                    triggered_by=user_uuid,
                    audit=audit,
                )
                # This is the first execution, so it is the original
                original_execution_uuid = execution_uuid
                # Update execution_id in context
                structlog.contextvars.bind_contextvars(execution_id=str(execution_uuid))

            if not execution_uuid:
                raise ValueError("execution_id could not be resolved")

            execution_id_str = str(execution_uuid)
            execution_links = build_execution_links(execution_id_str)
            retry_count = (
                celery_task.request.retries
                if celery_task and getattr(celery_task, "request", None)
                else 0
            )
            worker_hostname = (
                getattr(celery_task.request, "hostname", None)
                if celery_task and getattr(celery_task, "request", None)
                else None
            )
            celery_task_id = (
                celery_task.request.id
                if celery_task and getattr(celery_task, "request", None)
                else None
            )

            timeline = ExecutionTimelineService(
                log_service=log_service,
                execution_id=execution_id_str,
                task_id=task_id,
                correlation_id=correlation_id,
                user_id=triggered_by,
                device_id=device_id,
                attempt=retry_count + 1,
                worker_hostname=worker_hostname,
            )

            await timeline.log_info(
                event="celery_task_started",
                phase="celery",
                extra={
                    "celery_task_id": celery_task_id,
                    "retry_count": retry_count,
                    "links": execution_links,
                },
            )

            # Log task execution started (to file)
            logger.info(
                "task_execution_started",
                task_id=task_id,
                execution_id=execution_id_str,
                device_id=device_id,
                user_id=triggered_by,
                correlation_id=correlation_id,
            )

            # Write to database
            await log_service.create_log(
                level="INFO",
                event="task_execution_started",
                task_id=task_id,
                execution_id=execution_id_str,
                device_id=device_id,
                user_id=triggered_by,
                correlation_id=correlation_id,
            )

            await timeline.log_info(
                event="task_execution_started",
                phase="execution",
                extra={"celery_task_id": celery_task_id, "links": execution_links},
            )

            # 2. Load Context (Task, Device, Credential)
            task_obj, device_obj, credential_obj = await service.load_execution_context(
                task_uuid, device_uuid, credential_uuid
            )
            await timeline.log_info(
                event="execution_context_loaded",
                phase="context",
                extra={
                    "task_type": task_obj.task_type if task_obj else None,
                    "has_device": bool(device_obj),
                    "has_credential": bool(credential_obj),
                    "device_id": str(device_obj.id) if device_obj else None,
                    "links": execution_links,
                },
            )

            if credential_obj:
                await timeline.log_info(
                    event="execution_auth_profile_selected",
                    phase="context",
                    extra={
                        "credential_id": (
                            str(credential_obj.id) if hasattr(credential_obj, "id") else None
                        ),
                        "credential_name": getattr(credential_obj, "name", None),
                        "credential_username": getattr(credential_obj, "username", None),
                        "links": execution_links,
                    },
                )

            # Acquire per-device lock before status transition and config capture.
            # This serializes pre/execute/post flow on the same device across workers.
            if device_uuid:
                device_lock = DeviceExecutionLock(device_id=device_uuid, lock_scope="execution")
                if not await device_lock.acquire():
                    raise DeviceLockNotAcquiredError(
                        f"Device {device_uuid} is currently executing another task"
                    )

            # Bind device info to context
            if device_obj:
                structlog.contextvars.bind_contextvars(
                    device_id=str(device_obj.id),
                    device_name=device_obj.hostname,
                )

            # 3. Update Status to Running
            broadcast_ids = (
                [original_execution_uuid]
                if original_execution_uuid and original_execution_uuid != execution_uuid
                else None
            )
            await timeline.log_info(
                event="execution_status_persist_started",
                phase="persist",
                extra={"status": "running", "links": execution_links},
            )
            try:
                await service.update_execution_status(
                    execution_uuid,
                    status="running",
                    start_time=datetime.now(UTC),
                    broadcast_to_execution_ids=broadcast_ids,
                    celery_task_id=celery_task_id,
                )
                await timeline.log_info(
                    event="execution_status_persist_completed",
                    phase="persist",
                    extra={"status": "running", "links": execution_links},
                )
            except Exception as persist_error:
                await timeline.log_error(
                    event="execution_status_persist_failed",
                    phase="persist",
                    message=trim_timeline_error_message(str(persist_error)),
                    error_type=type(persist_error).__name__,
                    error_message=trim_timeline_error_message(str(persist_error)),
                    extra={
                        "status": "running",
                        **build_failure_extra(
                            str(persist_error),
                            retry_count=retry_count,
                            worker_hostname=worker_hostname,
                            links=execution_links,
                        ),
                    },
                )
                raise

            # Collect excluded credential IDs for this device
            excluded_ids: set = set()
            if device_obj:
                try:
                    excluded_ids = await get_excluded_credential_ids(session, device_obj.id)
                except Exception:
                    logger.warning(
                        "excluded_credential_ids_load_failed",
                        device_id=str(device_obj.id),
                        exc_info=True,
                    )
                    excluded_ids = set()

            # Collect all credentials for multi-credential retry
            all_credentials = collect_all_credentials(device_obj, credential_obj, excluded_ids)

            # 4. Capture pre-change config
            pre_config_id = None
            pre_config_error = None
            if device_obj and all_credentials:
                await timeline.log_info(
                    event="pre_config_capture_started",
                    phase="pre_config",
                    extra={"device_id": str(device_obj.id), "links": execution_links},
                )
                pre_config_id, pre_config_error = await _capture_device_config(
                    config_service,
                    device_obj,
                    credential_obj,
                    audit,
                    all_credentials=all_credentials,
                    timeline=timeline,
                )
                if pre_config_id:
                    await timeline.log_info(
                        event="pre_config_capture_completed",
                        phase="pre_config",
                        extra={
                            "config_id": str(pre_config_id),
                            "links": build_execution_links(
                                execution_id_str,
                                pre_config_id=pre_config_id,
                            ),
                        },
                    )
                else:
                    await timeline.log_error(
                        event="pre_config_capture_failed",
                        phase="pre_config",
                        message=trim_timeline_error_message(pre_config_error),
                        error_message=trim_timeline_error_message(pre_config_error),
                        extra=build_failure_extra(
                            pre_config_error,
                            retry_count=retry_count,
                            worker_hostname=worker_hostname,
                            links=execution_links,
                        ),
                    )

            # 5. Execute Logic
            executor = get_executor(task_obj.task_type)

            # Prepare parameters
            params = task_obj.parameters or {}
            if device_obj:
                params.update(
                    {
                        "device_id": str(device_obj.id),
                        "device_name": device_obj.hostname,
                        "device_ip": device_obj.ip_address,
                        "device_platform": device_obj.device_type,
                    }
                )

            if device_obj and credential_obj:
                await timeline.log_info(
                    event="execution_device_login_started",
                    phase="login",
                    extra={
                        "device_id": str(device_obj.id),
                        "task_type": task_obj.task_type,
                        "links": execution_links,
                    },
                )

            await timeline.log_info(
                event="script_execution_started",
                phase="script",
                extra={"executor": task_obj.task_type, "links": execution_links},
            )

            # Use already collected credentials (filter out null entries explicitly)
            credential_candidates = [
                cred for cred in (all_credentials or [credential_obj]) if cred is not None
            ]
            credentials_count = len(credential_candidates)

            if credentials_count > 1:
                await timeline.log_info(
                    event="execution_multi_credential_available",
                    phase="login",
                    extra={
                        "credentials_count": credentials_count,
                        "credential_names": [
                            getattr(c, "name", "unknown") for c in credential_candidates
                        ],
                        "links": execution_links,
                    },
                )

            # Execute with multi-credential retry on auth errors.
            # When there is no credential at all, still execute once with None
            # (e.g., Python/system tasks that don't require authentication).
            result: ExecutionResult | None = None
            attempted_credentials: list[str] = []
            used_credential = credential_obj

            if not credential_candidates:
                attempted_credentials.append("none")
                result = await executor.execute(
                    task=task_obj,
                    parameters=params,
                    device=device_obj,
                    credential=None,
                    execution_id=execution_uuid,
                    progress_callback=timeline_progress,
                )
                used_credential = None
            else:
                for cred_idx, cred in enumerate(credential_candidates, 1):
                    cred_name = getattr(cred, "name", None) or "unknown"
                    cred_username = getattr(cred, "username", None) or "unknown"
                    attempted_credentials.append(cred_name)

                    if cred_idx > 1:
                        # Log credential fallback attempt
                        await timeline.log_info(
                            event="execution_credential_fallback",
                            phase="login",
                            extra={
                                "credential_name": cred_name,
                                "credential_username": cred_username,
                                "attempt": cred_idx,
                                "total_credentials": credentials_count,
                                "links": execution_links,
                            },
                        )

                    result = await executor.execute(
                        task=task_obj,
                        parameters=params,
                        device=device_obj,
                        credential=cred,
                        execution_id=execution_uuid,
                        progress_callback=timeline_progress,
                    )
                    used_credential = cred

                    # If successful or non-auth error, stop trying
                    if result.status == "completed" or not is_auth_error(result.error):
                        if cred_idx > 1 and result.status == "completed":
                            logger.info(
                                "execution_credential_fallback_succeeded",
                                credential_name=cred_name,
                                attempt=cred_idx,
                                total_credentials=credentials_count,
                            )
                            await timeline.log_info(
                                event="execution_credential_fallback_succeeded",
                                phase="login",
                                extra={
                                    "credential_name": cred_name,
                                    "attempt": cred_idx,
                                    "total_credentials": credentials_count,
                                },
                            )
                        break

                    # Auth error - log and try next credential
                    logger.warning(
                        "execution_credential_auth_failed",
                        credential_name=cred_name,
                        credential_username=cred_username,
                        attempt=cred_idx,
                        total_credentials=credentials_count,
                        remaining=credentials_count - cred_idx,
                    )

            # Update credential_obj to the one that was actually used
            credential_obj = used_credential

            # Handle case where no credentials were available
            if result is None:
                result = ExecutionResult(
                    status="failed",
                    return_code=1,
                    error="No credentials available for execution",
                )

            final_status = result.status

            # 6. Handle Result
            status = result.status
            post_config_id = None
            post_config_error = None
            rollback_config_id = None
            rollback_error = None

            if device_obj and credential_obj:
                if status == "completed":
                    await timeline.log_info(
                        event="execution_device_login_succeeded",
                        phase="login",
                        extra={"device_id": str(device_obj.id), "links": execution_links},
                    )
                elif is_unreachable_error(result.error):
                    await timeline.log_warning(
                        event="execution_device_login_unreachable",
                        phase="login",
                        message=trim_timeline_error_message(result.error),
                        extra={
                            "device_id": str(device_obj.id),
                            **build_failure_extra(
                                result.error,
                                return_code=result.return_code,
                                retry_count=retry_count,
                                worker_hostname=worker_hostname,
                                reason="unreachable",
                                links=execution_links,
                            ),
                        },
                    )
                elif is_auth_error(result.error):
                    await timeline.log_warning(
                        event="execution_device_login_failed",
                        phase="login",
                        message=trim_timeline_error_message(result.error),
                        extra={
                            "device_id": str(device_obj.id),
                            **build_failure_extra(
                                result.error,
                                return_code=result.return_code,
                                retry_count=retry_count,
                                worker_hostname=worker_hostname,
                                reason="auth",
                                links=execution_links,
                            ),
                        },
                    )
                else:
                    await timeline.log_warning(
                        event="execution_device_login_failed",
                        phase="login",
                        message=trim_timeline_error_message(result.error),
                        extra={
                            "device_id": str(device_obj.id),
                            **build_failure_extra(
                                result.error,
                                return_code=result.return_code,
                                retry_count=retry_count,
                                worker_hostname=worker_hostname,
                                links=execution_links,
                            ),
                        },
                    )

            if status == "completed":
                await timeline.log_info(
                    event="script_execution_completed",
                    phase="script",
                    extra={
                        "duration": result.duration,
                        "return_code": result.return_code,
                        "links": execution_links,
                    },
                )
            else:
                await timeline.log_error(
                    event="script_execution_failed",
                    phase="script",
                    message=trim_timeline_error_message(result.error),
                    error_message=trim_timeline_error_message(result.error),
                    extra=build_failure_extra(
                        result.error,
                        return_code=result.return_code,
                        retry_count=retry_count,
                        worker_hostname=worker_hostname,
                        links=execution_links,
                    ),
                )

            if status == "completed" and device_obj and credential_obj:
                await timeline.log_info(
                    event="post_config_capture_started",
                    phase="post_config",
                    extra={
                        "device_id": str(device_obj.id),
                        "links": build_execution_links(
                            execution_id_str,
                            pre_config_id=pre_config_id,
                        ),
                    },
                )
                post_config_id, post_config_error = await _capture_device_config(
                    config_service,
                    device_obj,
                    credential_obj,
                    audit,
                    all_credentials=all_credentials,
                    timeline=timeline,
                )
                if post_config_id:
                    await timeline.log_info(
                        event="post_config_capture_completed",
                        phase="post_config",
                        extra={
                            "config_id": str(post_config_id),
                            "links": build_execution_links(
                                execution_id_str,
                                pre_config_id=pre_config_id,
                                post_config_id=post_config_id,
                            ),
                        },
                    )
                else:
                    await timeline.log_error(
                        event="post_config_capture_failed",
                        phase="post_config",
                        message=trim_timeline_error_message(post_config_error),
                        error_message=trim_timeline_error_message(post_config_error),
                        extra=build_failure_extra(
                            post_config_error,
                            return_code=result.return_code,
                            retry_count=retry_count,
                            worker_hostname=worker_hostname,
                            links=build_execution_links(
                                execution_id_str,
                                pre_config_id=pre_config_id,
                            ),
                        ),
                    )
            elif (
                status != "completed" and device_obj and credential_obj and task_obj.rollback_script
            ):
                try:
                    from types import SimpleNamespace

                    rollback_task = SimpleNamespace(
                        id=task_obj.id,
                        script_content=task_obj.rollback_script,
                        timeout=getattr(task_obj, "timeout", 3600),
                    )
                    rollback_result = await executor.execute(
                        task=rollback_task,
                        parameters=params,
                        device=device_obj,
                        credential=credential_obj,
                        execution_id=execution_uuid,
                    )
                    if rollback_result.status != "completed":
                        rollback_error = rollback_result.error or "Rollback execution failed"
                    rollback_config_id, rollback_capture_error = await _capture_device_config(
                        config_service,
                        device_obj,
                        credential_obj,
                        audit,
                        all_credentials=all_credentials,
                        timeline=timeline,
                    )
                    if rollback_error is None and rollback_capture_error:
                        rollback_error = rollback_capture_error
                except Exception as e:
                    rollback_error = str(e)

            diff_summary = None
            diff_target_id = post_config_id or rollback_config_id
            if pre_config_id and diff_target_id:
                await timeline.log_info(
                    event="config_diff_started",
                    phase="diff",
                    extra={
                        "left_config_id": str(pre_config_id),
                        "right_config_id": str(diff_target_id),
                        "links": build_execution_links(
                            execution_id_str,
                            pre_config_id=pre_config_id,
                            post_config_id=post_config_id,
                            rollback_config_id=rollback_config_id,
                        ),
                    },
                )
                try:
                    if pre_config_id == diff_target_id:
                        diff_summary = {
                            "added": 0,
                            "removed": 0,
                            "changed": 0,
                            "same_snapshot": True,
                        }
                    else:
                        diff_result = await config_service.get_config_diff(
                            pre_config_id, diff_target_id
                        )
                        diff_content = (
                            diff_result.get("diff_content", "")
                            if isinstance(diff_result, dict)
                            else ""
                        )
                        diff_summary = ConfigService.summarize_diff(diff_content)

                    await timeline.log_info(
                        event="config_diff_completed",
                        phase="diff",
                        extra={
                            **(diff_summary or {}),
                            "links": build_execution_links(
                                execution_id_str,
                                pre_config_id=pre_config_id,
                                post_config_id=post_config_id,
                                rollback_config_id=rollback_config_id,
                            ),
                        },
                    )
                except Exception as diff_error:
                    await timeline.log_error(
                        event="config_diff_failed",
                        phase="diff",
                        message=trim_timeline_error_message(str(diff_error)),
                        error_type=type(diff_error).__name__,
                        error_message=trim_timeline_error_message(str(diff_error)),
                        extra={
                            "left_config_id": str(pre_config_id),
                            "right_config_id": str(diff_target_id),
                            **build_failure_extra(
                                str(diff_error),
                                retry_count=retry_count,
                                worker_hostname=worker_hostname,
                                links=build_execution_links(
                                    execution_id_str,
                                    pre_config_id=pre_config_id,
                                    post_config_id=post_config_id,
                                    rollback_config_id=rollback_config_id,
                                ),
                            ),
                        },
                    )
            elif device_obj and credential_obj:
                await timeline.log_error(
                    event="config_diff_failed",
                    phase="diff",
                    message=trim_timeline_error_message(
                        "Missing pre/post config snapshots for diff"
                    ),
                    error_message=trim_timeline_error_message(
                        "Missing pre/post config snapshots for diff"
                    ),
                    extra={
                        "left_config_id": str(pre_config_id) if pre_config_id else None,
                        "right_config_id": str(diff_target_id) if diff_target_id else None,
                        **build_failure_extra(
                            "Missing pre/post config snapshots for diff",
                            retry_count=retry_count,
                            worker_hostname=worker_hostname,
                            reason="missing_snapshot",
                            links=build_execution_links(
                                execution_id_str,
                                pre_config_id=pre_config_id,
                                post_config_id=post_config_id,
                                rollback_config_id=rollback_config_id,
                            ),
                        ),
                    },
                )

            output_payload = {
                "return_code": result.return_code,
                "duration": result.duration,
                "pre_config_id": str(pre_config_id) if pre_config_id else None,
                "post_config_id": str(post_config_id) if post_config_id else None,
                "rollback_config_id": str(rollback_config_id) if rollback_config_id else None,
                "pre_config_error": pre_config_error,
                "post_config_error": post_config_error,
                "rollback_error": rollback_error,
                "diff_summary": diff_summary,
            }

            status_reason_code = None
            status_reason_text = None
            error_fingerprint = None
            if status == "failed":
                status_reason_code, error_fingerprint = classify_error(result.error)
                status_reason_text = result.error

            await timeline.log_info(
                event="execution_status_persist_started",
                phase="persist",
                extra={"status": status, "links": execution_links},
            )
            try:
                await service.update_execution_status(
                    execution_uuid,
                    status=status,
                    logs=result.output,
                    output=output_payload,
                    error_message=result.error,
                    status_reason_code=status_reason_code,
                    status_reason_text=status_reason_text,
                    error_fingerprint=error_fingerprint,
                    end_time=datetime.now(UTC),
                    broadcast_to_execution_ids=broadcast_ids,
                )
                await timeline.log_info(
                    event="execution_status_persist_completed",
                    phase="persist",
                    extra={
                        "status": status,
                        "links": build_execution_links(
                            execution_id_str,
                            pre_config_id=pre_config_id,
                            post_config_id=post_config_id,
                            rollback_config_id=rollback_config_id,
                        ),
                    },
                )
            except Exception as persist_error:
                await timeline.log_error(
                    event="execution_status_persist_failed",
                    phase="persist",
                    message=trim_timeline_error_message(str(persist_error)),
                    error_type=type(persist_error).__name__,
                    error_message=trim_timeline_error_message(str(persist_error)),
                    extra={
                        "status": status,
                        **build_failure_extra(
                            str(persist_error),
                            retry_count=retry_count,
                            worker_hostname=worker_hostname,
                            links=build_execution_links(
                                execution_id_str,
                                pre_config_id=pre_config_id,
                                post_config_id=post_config_id,
                                rollback_config_id=rollback_config_id,
                            ),
                        ),
                    },
                )
                raise

            # Log task execution completed ONLY if successful
            if status == "completed":
                logger.info(
                    "task_execution_completed",
                    task_id=task_id,
                    execution_id=str(execution_uuid),
                    device_id=device_id,
                    status=status,
                    duration=result.duration,
                    correlation_id=correlation_id,
                )
                await log_service.create_log(
                    level="INFO",
                    event="task_execution_completed",
                    task_id=task_id,
                    execution_id=str(execution_uuid),
                    device_id=device_id,
                    user_id=triggered_by,
                    correlation_id=correlation_id,
                    extra={
                        "status": status,
                        "duration": result.duration,
                        "links": build_execution_links(
                            execution_id_str,
                            pre_config_id=pre_config_id,
                            post_config_id=post_config_id,
                            rollback_config_id=rollback_config_id,
                        ),
                    },
                )
                await timeline.log_info(
                    event="task_execution_completed",
                    phase="execution",
                    extra={
                        "status": status,
                        "duration": result.duration,
                        "links": build_execution_links(
                            execution_id_str,
                            pre_config_id=pre_config_id,
                            post_config_id=post_config_id,
                            rollback_config_id=rollback_config_id,
                        ),
                    },
                )
            else:
                await timeline.log_error(
                    event="task_execution_failed",
                    phase="execution",
                    message=trim_timeline_error_message(result.error),
                    error_message=trim_timeline_error_message(result.error),
                    extra={
                        "status": status,
                        **build_failure_extra(
                            result.error,
                            return_code=result.return_code,
                            retry_count=retry_count,
                            worker_hostname=worker_hostname,
                            reason=status_reason_code,
                            links=build_execution_links(
                                execution_id_str,
                                pre_config_id=pre_config_id,
                                post_config_id=post_config_id,
                                rollback_config_id=rollback_config_id,
                            ),
                        ),
                    },
                )
                task_failure_event_emitted = True

            # Security Violation Logging
            if status == "failed" and result.error and "Security Violation" in result.error:
                audit_service = AuditService(session)
                await audit_service.log_action(
                    action="security_violation",
                    resource="execution",
                    resource_id=execution_uuid,
                    details={
                        "task_id": task_id,
                        "task_name": task_obj.name if task_obj else "Unknown Task",
                        "device_id": device_id,
                        "device_name": device_obj.hostname if device_obj else "Unknown Device",
                        "error": result.error,
                        "script_snippet": result.metadata.get("script", "")
                        if result.metadata
                        else "",
                    },
                    audit=audit,
                )
                await session.commit()

            if status != "completed":
                raise Exception(result.error or "Task execution failed")
            final_status = "completed"

            # Automatic config backup feature
            if device_obj and auto_backup:
                try:
                    from app.tasks.config_tasks import backup_device_config

                    backup_device_config.delay(
                        device_id=str(device_obj.id),
                        credential_id=str(credential_obj.id) if credential_obj else None,
                        triggered_by=str(user_uuid) if user_uuid else None,
                    )
                    logger.info(
                        "automatic_backup_triggered",
                        device_id=str(device_obj.id),
                        hostname=device_obj.hostname,
                        execution_id=str(execution_uuid),
                    )
                except Exception as e:
                    logger.error(
                        "automatic_backup_trigger_failed",
                        device_id=str(device_obj.id),
                        error_type=type(e).__name__,
                        error_message=str(e),
                    )

            return {
                "execution_id": str(execution_uuid),
                "status": status,
                "output": result.output,
                "error": result.error,
                "duration": result.duration,
                "return_code": result.return_code,
                "started_at": result.started_at,
                "ended_at": result.ended_at,
                "metadata": result.metadata,
            }

        except DeviceLockNotAcquiredError as e:
            current_retries = (
                celery_task.request.retries if celery_task and celery_task.request else 0
            )
            retry_kwargs = celery_task.request.kwargs.copy() if celery_task.request.kwargs else {}

            if execution_uuid:
                retry_kwargs["execution_id"] = str(execution_uuid)
            if original_execution_uuid:
                retry_kwargs["original_execution_id"] = str(original_execution_uuid)

            if current_retries < DEVICE_LOCK_MAX_RETRIES:
                final_status = "retry_scheduled"
                if timeline:
                    await timeline.log_warning(
                        event="celery_task_retry_scheduled",
                        phase="celery",
                        message=trim_timeline_error_message(str(e)),
                        extra={
                            "retry_attempt": current_retries + 1,
                            "max_retries": DEVICE_LOCK_MAX_RETRIES,
                            "delay_seconds": DEVICE_LOCK_RETRY_DELAY_SECONDS,
                            **build_failure_extra(
                                str(e),
                                retry_count=current_retries,
                                max_retries=DEVICE_LOCK_MAX_RETRIES,
                                reason="device_lock",
                                links=build_execution_links(str(execution_uuid))
                                if execution_uuid
                                else None,
                            ),
                        },
                    )
                logger.warning(
                    "device_execution_lock_busy_retry",
                    execution_id=str(execution_uuid) if execution_uuid else None,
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

            if execution_uuid:
                await _handle_task_failure(
                    task_id=task_id,
                    execution_id=execution_uuid,
                    device_id=device_id,
                    user_id=triggered_by,
                    correlation_id=correlation_id,
                    error=e,
                    original_execution_id=original_execution_uuid,
                )
            if timeline:
                await timeline.log_error(
                    event="task_execution_failed",
                    phase="execution",
                    message=trim_timeline_error_message(str(e)),
                    error_type=type(e).__name__,
                    error_message=trim_timeline_error_message(str(e)),
                    extra=build_failure_extra(
                        str(e),
                        retry_count=current_retries,
                        max_retries=DEVICE_LOCK_MAX_RETRIES,
                        reason="device_lock",
                        links=(
                            build_execution_links(str(execution_uuid)) if execution_uuid else None
                        ),
                    ),
                )
                task_failure_event_emitted = True
            raise

        except Exception as e:
            # Unified Error Handling
            # Catches SoftTimeLimitExceeded, AnsibleError, ScriptError, ConnectionError, etc.
            if execution_uuid:
                await _handle_task_failure(
                    task_id=task_id,
                    execution_id=execution_uuid,
                    device_id=device_id,
                    user_id=triggered_by,
                    correlation_id=correlation_id,
                    error=e,
                    original_execution_id=original_execution_uuid,
                )

            # Check if this is a Celery termination (Revoked)
            # Celery raises SystemExit or specialized exceptions on revoke
            # But typically we catch Exception.
            # If the task was revoked, we might want to ensure status is failed/cancelled

            error_msg = str(e)
            logger.error(
                "task_execution_failed",
                execution_id=str(execution_uuid) if execution_uuid else None,
                task_id=task_id,
                error_type=type(e).__name__,
                error_message=error_msg,
                exc_info=True,
            )
            if timeline:
                if not task_failure_event_emitted:
                    await timeline.log_error(
                        event="task_execution_failed",
                        phase="execution",
                        message=trim_timeline_error_message(error_msg),
                        error_type=type(e).__name__,
                        error_message=trim_timeline_error_message(error_msg),
                        extra=build_failure_extra(
                            error_msg,
                            retry_count=celery_task.request.retries if celery_task else None,
                            worker_hostname=getattr(celery_task.request, "hostname", None)
                            if celery_task and getattr(celery_task, "request", None)
                            else None,
                            links=(
                                build_execution_links(str(execution_uuid))
                                if execution_uuid
                                else None
                            ),
                        ),
                    )

            # Intelligent Retry Logic using Service
            retry_policy = {}
            if task_obj:
                retry_policy = task_obj.retry_policy or {}

            max_retries = retry_policy.get("max_retries", celery_task.max_retries)
            # Ensure max_retries is an int
            if not isinstance(max_retries, int):
                try:
                    max_retries = int(max_retries)
                except (ValueError, TypeError):
                    max_retries = celery_task.max_retries

            if service.should_retry(e, retry_policy, celery_task.request.retries, max_retries):
                delay = service.calculate_retry_delay(retry_policy, celery_task.request.retries)
                final_status = "retry_scheduled"
                logger.warning(
                    "task_retry_scheduled",
                    execution_id=str(execution_uuid) if execution_uuid else None,
                    retry_attempt=celery_task.request.retries + 1,
                    max_retries=max_retries,
                    delay_seconds=delay,
                )
                if timeline:
                    await timeline.log_warning(
                        event="celery_task_retry_scheduled",
                        phase="celery",
                        message=trim_timeline_error_message(error_msg),
                        extra={
                            "retry_attempt": celery_task.request.retries + 1,
                            "max_retries": max_retries,
                            "delay_seconds": delay,
                            **build_failure_extra(
                                error_msg,
                                retry_count=celery_task.request.retries,
                                max_retries=max_retries,
                                links=build_execution_links(str(execution_uuid))
                                if execution_uuid
                                else None,
                            ),
                        },
                    )

                # Create a new execution record for the retry
                new_execution_id = None
                if execution_uuid:
                    original_execution = await service.get_execution(execution_uuid)
                    if original_execution:
                        new_execution = await service.create_retry_execution(
                            original_execution,
                            audit=audit,
                        )
                        new_execution_id = str(new_execution.id)

                # Merge with existing kwargs to preserve task_id and other args
                retry_kwargs = (
                    celery_task.request.kwargs.copy() if celery_task.request.kwargs else {}
                )
                if new_execution_id:
                    retry_kwargs["execution_id"] = new_execution_id

                # Pass original_execution_id to the retry
                if original_execution_uuid:
                    retry_kwargs["original_execution_id"] = str(original_execution_uuid)

                raise celery_task.retry(
                    exc=e, countdown=delay, max_retries=max_retries, kwargs=retry_kwargs
                )

            final_status = "failed"
            raise
        finally:
            if device_lock:
                await device_lock.release()
            if timeline:
                current_retry = (
                    celery_task.request.retries
                    if celery_task and getattr(celery_task, "request", None)
                    else 0
                )
                await timeline.log_info(
                    event="celery_task_finished",
                    phase="celery",
                    extra={
                        "status": final_status,
                        "celery_task_id": getattr(celery_task.request, "id", None)
                        if celery_task and getattr(celery_task, "request", None)
                        else None,
                        "retry_count": current_retry,
                        "links": (
                            build_execution_links(str(execution_uuid)) if execution_uuid else None
                        ),
                    },
                )


@celery_app.task(
    name="app.tasks.execution_tasks.execute_batch_tasks",
    bind=True,
)
def execute_batch_tasks(
    self: Task,
    task_id: str,
    executions: list[dict[str, str]],
    triggered_by: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
    auto_backup: bool = False,
    correlation_id: str | None = None,
    credential_id: str | None = None,
) -> dict[str, Any]:
    """
    Execute a task on multiple devices in parallel.

    Args:
        self: Celery task instance
        task_id: Task UUID
        executions: List of dicts containing device_id and execution_id
        triggered_by: User UUID who triggered the execution
        correlation_id: Correlation ID for distributed tracing
        credential_id: Optional credential UUID override

    Returns:
        Dictionary containing submitted task information
    """
    task_ids = []

    for execution in executions:
        device_id = execution["device_id"]
        execution_id = execution["execution_id"]

        # Submit task for each device with correlation_id
        result = execute_task_async.delay(
            task_id=task_id,
            device_id=device_id,
            triggered_by=triggered_by,
            execution_id=execution_id,
            ip_address=ip_address,
            user_agent=user_agent,
            auto_backup=auto_backup,
            correlation_id=correlation_id,
            credential_id=credential_id,
        )
        task_ids.append(result.id)

    return {
        "total": len(executions),
        "submitted": len(task_ids),
        "celery_task_ids": task_ids,
    }


@celery_app.task(
    name="app.tasks.execution_tasks.cancel_execution",
    bind=True,
)
def cancel_execution(
    self: Task,
    execution_id: str,
    task_type: str,
) -> dict[str, Any]:
    """
    Cancel a running execution.

    Args:
        self: Celery task instance (bound)
        execution_id: Execution ID to cancel
        task_type: Type of task (ansible, python, ios_command)

    Returns:
        Dictionary containing:
            - success: Whether cancellation was successful
            - message: Status message
    """
    try:
        # 1. Attempt to revoke the Celery task if we can find the task ID
        # We need to look up the execution to get the celery_task_id
        # Since we are in a sync task, we use run_async to query DB

        async def _revoke_celery_task():
            async with AsyncSessionLocal() as session:
                service = ExecutionService(session)
                log_service = LogService(session)
                execution = await service.get_execution(UUID(execution_id))
                if execution and execution.celery_task_id:
                    logger.info(
                        "celery_task_revoked",
                        celery_task_id=execution.celery_task_id,
                        execution_id=execution_id,
                    )
                    celery_app.control.revoke(execution.celery_task_id, terminate=True)
                    await log_service.create_log(
                        level="WARN",
                        event="celery_task_revoked",
                        task_id=str(execution.task_id),
                        execution_id=execution_id,
                        device_id=str(execution.device_id) if execution.device_id else None,
                        user_id=str(execution.triggered_by) if execution.triggered_by else None,
                        extra={
                            "phase": "celery",
                            "celery_task_id": execution.celery_task_id,
                            "terminate": True,
                            "links": build_execution_links(execution_id),
                        },
                    )
                    return True
                return False

        revoked = run_async(_revoke_celery_task())

        # 2. Also attempt executor-level cancellation (for cleanup)
        # Get the appropriate executor
        executor = get_executor(task_type)

        # Use run_async helper
        executor_cancelled = run_async(executor.cancel(UUID(execution_id)))

        if revoked or executor_cancelled:
            return {
                "success": True,
                "message": (
                    f"Execution {execution_id} cancelled successfully "
                    f"(Revoked: {revoked}, Executor: {executor_cancelled})"
                ),
            }
        else:
            return {
                "success": False,
                "message": (
                    f"Failed to cancel execution {execution_id} "
                    "(Task ID not found or not supported)"
                ),
            }

    except Exception as e:
        return {
            "success": False,
            "message": f"Error cancelling execution: {str(e)}",
        }
