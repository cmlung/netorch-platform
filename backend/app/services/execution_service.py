from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit_context import AuditContext
from app.core.logging import logger
from app.models.credential import Credential
from app.models.device import Device
from app.models.execution import Execution
from app.models.group import DeviceGroup
from app.models.script import Script
from app.models.task import Task
from app.services.audit_service import AuditService
from app.services.websocket_service import WebSocketService

TERMINAL_EXECUTION_STATUSES = {"completed", "failed", "cancelled", "skipped"}


class ExecutionService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.websocket_service = WebSocketService()
        self.audit_service = AuditService(db)

    async def list_executions(
        self,
        skip: int = 0,
        limit: int = 20,
        search: str | None = None,
        task_id: UUID | None = None,
        device_id: UUID | None = None,
        run_id: UUID | None = None,
        status: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> tuple[list[Execution], int]:
        """
        List executions with filtering and pagination.
        Returns (executions, total_count).
        """
        from sqlalchemy import func, or_

        from app.core.db_utils import escape_like_term

        # Base query
        query = select(Execution)
        count_query = select(func.count(Execution.id))

        # Apply search filter - join Task and Device if searching
        if search:
            # Join with Task and Device to search by task name or device hostname
            query = query.join(Task).outerjoin(Device)
            count_query = count_query.join(Task).outerjoin(Device)

            search_escaped = escape_like_term(search)
            search_filter = or_(
                Task.name.ilike(f"%{search_escaped}%", escape="\\"),
                Device.hostname.ilike(f"%{search_escaped}%", escape="\\"),
            )
            query = query.where(search_filter)
            count_query = count_query.where(search_filter)

        # Apply other filters
        if task_id:
            query = query.where(Execution.task_id == task_id)
            count_query = count_query.where(Execution.task_id == task_id)
        if device_id:
            query = query.where(Execution.device_id == device_id)
            count_query = count_query.where(Execution.device_id == device_id)
        if run_id:
            query = query.where(Execution.run_id == run_id)
            count_query = count_query.where(Execution.run_id == run_id)
        if status:
            query = query.where(Execution.status == status)
            count_query = count_query.where(Execution.status == status)
        if start_date:
            query = query.where(Execution.start_time >= start_date)
            count_query = count_query.where(Execution.start_time >= start_date)
        if end_date:
            query = query.where(Execution.start_time <= end_date)
            count_query = count_query.where(Execution.start_time <= end_date)

        # Get total count
        count_result = await self.db.execute(count_query)
        total = count_result.scalar_one()

        # Add eager loading and ordering
        query = query.options(
            selectinload(Execution.task),
            selectinload(Execution.device),
            selectinload(Execution.user),
        ).order_by(Execution.created_at.desc())

        # Apply pagination
        query = query.offset(skip).limit(limit)

        # Execute query
        result = await self.db.execute(query)
        executions = list(result.scalars().all())

        return executions, total

    async def create_execution(
        self,
        task_id: UUID,
        device_id: UUID | None,
        triggered_by: UUID,
        *,
        audit: AuditContext | None = None,
    ) -> UUID:
        """Create a new execution record."""
        import structlog

        # Bind task_id to logging context for traceability
        structlog.contextvars.bind_contextvars(task_id=str(task_id))

        # Fetch task to get script content
        stmt = select(Task).where(Task.id == task_id)
        result = await self.db.execute(stmt)
        task = result.scalar_one()

        script_content = task.script_content
        # If task doesn't have inline content but has a script_id, fetch from Script table
        if not script_content and task.script_id:
            script_stmt = select(Script).where(Script.id == task.script_id)
            script_result = await self.db.execute(script_stmt)
            script = script_result.scalar_one_or_none()
            if script:
                script_content = script.content

        execution = Execution(
            task_id=task_id,
            device_id=device_id,
            status="pending",
            retry_count=0,
            triggered_by=triggered_by,
            created_at=datetime.now(UTC),
            script_content=script_content,
        )
        self.db.add(execution)

        # Bind execution_id to logging context for traceability
        structlog.contextvars.bind_contextvars(execution_id=str(execution.id))

        # Log action
        details = {
            "execution_id": str(execution.id),
            "device_id": str(device_id) if device_id else None,
            "name": task.name,
        }
        logger.info(
            "execution_action_logging",
            execution_id=str(execution.id),
            device_id=str(device_id) if device_id else None,
            task_name=task.name,
        )
        await self.audit_service.log_action(
            action="execute",
            resource="task",
            resource_id=task_id,
            details=details,
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(execution)

        return execution.id

    async def get_execution(self, execution_id: UUID) -> Execution | None:
        """Get execution by ID with relationships loaded."""
        # Expire all cached objects to ensure fresh data
        self.db.expire_all()

        stmt = (
            select(Execution)
            .where(Execution.id == execution_id)
            .options(
                selectinload(Execution.task),
                selectinload(Execution.device),
                selectinload(Execution.user),
            )
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def update_execution_status(
        self,
        execution_id: UUID,
        status: str,
        logs: str | None = None,
        output: dict[str, Any] | None = None,
        error_message: str | None = None,
        status_reason_code: str | None = None,
        status_reason_text: str | None = None,
        error_fingerprint: str | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        broadcast_to_execution_ids: list[UUID] | None = None,
        celery_task_id: str | None = None,
    ) -> Execution | None:
        """Update execution status and logs."""
        execution = await self.get_execution(execution_id)
        if not execution:
            logger.error("execution_not_found_for_update", execution_id=str(execution_id))
            return None

        # Terminal statuses are immutable to avoid race conditions from async workers.
        if execution.status in TERMINAL_EXECUTION_STATUSES and status != execution.status:
            logger.warning(
                "execution_status_update_ignored",
                execution_id=str(execution_id),
                current_status=execution.status,
                attempted_status=status,
            )
            return execution

        old_status = execution.status
        execution.status = status
        if logs:
            execution.logs = logs
        if output:
            execution.output = output
        if error_message:
            execution.error_message = error_message
        if status_reason_code:
            execution.status_reason_code = status_reason_code
        if status_reason_text:
            execution.status_reason_text = status_reason_text
        if error_fingerprint:
            execution.error_fingerprint = error_fingerprint
        if start_time:
            execution.start_time = start_time
        if end_time:
            execution.end_time = end_time
            if execution.start_time:
                execution.duration = int((end_time - execution.start_time).total_seconds())
        if celery_task_id:
            execution.celery_task_id = celery_task_id

        await self.db.commit()
        await self.db.refresh(execution)

        updated_run_snapshot = None
        if execution.run_id:
            from app.services.execution_run_service import ExecutionRunService

            run_service = ExecutionRunService(self.db)
            await run_service.apply_status_transition(
                run_id=execution.run_id,
                old_status=old_status,
                new_status=execution.status,
            )
            updated_run_snapshot = await run_service.get_run_snapshot(execution.run_id)

        # Publish update via WebSocket
        await self._publish_update(
            execution,
            broadcast_to_execution_ids,
            execution_run_snapshot=updated_run_snapshot,
        )

        return execution

    async def _publish_update(
        self,
        execution: Execution,
        broadcast_to_execution_ids: list[UUID] | None = None,
        execution_run_snapshot: dict[str, Any] | None = None,
    ):
        """Publish execution update to WebSocket subscribers using legacy format."""

        # Helper to broadcast a payload to all relevant channels
        async def _broadcast_payload(payload: dict[str, Any]):
            # 1. Publish to specific execution channel
            await self.websocket_service.broadcast(f"execution:{execution.id}", payload)

            # 2. Publish to task channel
            await self.websocket_service.broadcast(f"task:{execution.task_id}", payload)

            # 3. Publish to global executions channel
            await self.websocket_service.broadcast("executions", payload)

            # 4. Proxy to additional execution channels (e.g. original execution in a retry chain)
            if broadcast_to_execution_ids:
                for extra_id in broadcast_to_execution_ids:
                    if extra_id != execution.id:
                        # Proxy the payload: change execution_id to match the channel
                        proxy_payload = payload.copy()
                        proxy_payload["execution_id"] = str(extra_id)

                        await self.websocket_service.broadcast(
                            f"execution:{extra_id}", proxy_payload
                        )

        # --- Construct Legacy Payloads ---
        device = execution.__dict__.get("device")

        run_id = str(execution.run_id) if execution.run_id else None

        # 1. Status Update (Always send)
        status_payload = {
            "type": "status",
            "execution_id": str(execution.id),
            "task_id": str(execution.task_id),
            "run_id": run_id,
            "timestamp": datetime.now(UTC).isoformat(),
            "data": {
                "status": execution.status,
                "device_id": str(execution.device_id) if execution.device_id else None,
                "device_hostname": device.hostname if device else None,
            },
        }
        await _broadcast_payload(status_payload)

        if execution_run_snapshot:
            run_payload = {
                "type": "run_status",
                "run_id": str(execution_run_snapshot["id"]),
                "timestamp": datetime.now(UTC).isoformat(),
                "data": {
                    "status": execution_run_snapshot["status"],
                    "target_total": execution_run_snapshot["target_total"],
                    "success_count": execution_run_snapshot["success_count"],
                    "failed_count": execution_run_snapshot["failed_count"],
                    "running_count": execution_run_snapshot["running_count"],
                    "pending_count": execution_run_snapshot["pending_count"],
                    "cancelled_count": execution_run_snapshot["cancelled_count"],
                    "started_at": execution_run_snapshot["started_at"].isoformat()
                    if execution_run_snapshot["started_at"]
                    else None,
                    "ended_at": execution_run_snapshot["ended_at"].isoformat()
                    if execution_run_snapshot["ended_at"]
                    else None,
                    "updated_at": execution_run_snapshot["updated_at"].isoformat()
                    if execution_run_snapshot["updated_at"]
                    else None,
                },
            }
            await self.websocket_service.broadcast(
                f"execution_run:{execution_run_snapshot['id']}",
                run_payload,
            )

        # 2. Log Update (If logs are present)
        if execution.logs:
            log_payload = {
                "type": "log",
                "execution_id": str(execution.id),
                "task_id": str(execution.task_id),
                "run_id": run_id,
                "timestamp": datetime.now(UTC).isoformat(),
                "data": {
                    "message": execution.logs,
                    "level": "info",
                },
            }
            await _broadcast_payload(log_payload)

        # 3. Complete Update (If finished)
        if execution.status in ["completed", "failed"]:
            complete_payload = {
                "type": "complete",
                "execution_id": str(execution.id),
                "task_id": str(execution.task_id),
                "run_id": run_id,
                "timestamp": datetime.now(UTC).isoformat(),
                "data": {
                    "status": execution.status,
                    "duration": execution.duration,
                    "output": execution.logs,  # Legacy frontend likely expects logs in 'output'
                    "error": execution.error_message,
                },
            }
            await _broadcast_payload(complete_payload)

    async def create_retry_execution(
        self,
        original_execution: Execution,
        *,
        audit: AuditContext | None = None,
    ) -> Execution:
        """Create a new execution record for a retry."""

        new_execution = Execution(
            task_id=original_execution.task_id,
            device_id=original_execution.device_id,
            status="pending",
            triggered_by=original_execution.triggered_by,
            retry_count=original_execution.retry_count + 1,
        )
        self.db.add(new_execution)

        # Log action
        details = {
            "execution_id": str(new_execution.id),
            "original_execution_id": str(original_execution.id),
            "retry_count": new_execution.retry_count,
            "name": original_execution.task.name if original_execution.task else None,
        }
        logger.info(
            "retry_action_logging",
            execution_id=str(new_execution.id),
            original_execution_id=str(original_execution.id),
            retry_count=new_execution.retry_count,
        )
        await self.audit_service.log_action(
            action="retry",
            resource="task",
            resource_id=original_execution.task_id,
            details=details,
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(new_execution)

        return new_execution

    async def load_execution_context(
        self,
        task_id: UUID,
        device_id: UUID | None,
        credential_id: UUID | None,
    ) -> tuple[Any, Any | None, Any | None]:
        """
        Load task, device, and credential from database and hydrate them into
        detached objects (SimpleNamespace) to prevent lazy loading issues in sync executors.
        """
        from types import SimpleNamespace

        # 1. Load Task
        stmt = select(Task).where(Task.id == task_id).options(selectinload(Task.credential))
        result = await self.db.execute(stmt)
        task_orm = result.scalar_one()

        # Hydrate Task
        task = SimpleNamespace(
            id=task_orm.id,
            name=task_orm.name,
            task_type=task_orm.task_type,
            script_content=task_orm.script_content,
            parameters=task_orm.parameters,
            timeout=task_orm.timeout,
            retry_policy=task_orm.retry_policy,
            rollback_script=task_orm.rollback_script,
            script_id=task_orm.script_id,
            credential_id=task_orm.credential_id,
            credential=None,
        )

        # Load script content if needed
        if not task.script_content and task.script_id:
            stmt = select(Script).where(Script.id == task.script_id)
            result = await self.db.execute(stmt)
            script = result.scalar_one_or_none()
            if script:
                task.script_content = script.content
                logger.info(
                    "script_content_loaded", script_name=script.name, script_id=str(task.script_id)
                )

        # Hydrate Task Credential if exists
        if task_orm.credential:
            task.credential = SimpleNamespace(
                id=task_orm.credential.id,
                name=task_orm.credential.name,
                username=task_orm.credential.username,
                encrypted_password=task_orm.credential.encrypted_password,
                encrypted_api_token=task_orm.credential.encrypted_api_token,
                encrypted_ssh_key=task_orm.credential.encrypted_ssh_key,
                credential_metadata=task_orm.credential.credential_metadata,
            )

        # 2. Load Device
        device = None
        device_orm = None
        if device_id:
            stmt = (
                select(Device)
                .where(Device.id == device_id)
                .options(
                    selectinload(Device.credentials),
                    selectinload(Device.groups).selectinload(DeviceGroup.credentials),
                )
            )
            result = await self.db.execute(stmt)
            device_orm = result.scalar_one_or_none()

            if device_orm:
                device = SimpleNamespace(
                    id=device_orm.id,
                    hostname=device_orm.hostname,
                    ip_address=device_orm.ip_address,
                    device_type=device_orm.device_type,
                    vendor=device_orm.vendor,
                    location=device_orm.location,
                    device_metadata=device_orm.device_metadata,
                    groups=[],
                    credentials=[],
                )

                # Hydrate Groups
                for group_orm in device_orm.groups:
                    group = SimpleNamespace(
                        id=group_orm.id,
                        name=group_orm.name,
                        variables=group_orm.variables,
                        credentials=[],
                    )
                    # Hydrate Group Credentials
                    for cred_orm in group_orm.credentials:
                        group.credentials.append(
                            SimpleNamespace(
                                id=cred_orm.id,
                                name=cred_orm.name,
                                username=cred_orm.username,
                                encrypted_password=cred_orm.encrypted_password,
                                encrypted_api_token=cred_orm.encrypted_api_token,
                                encrypted_ssh_key=cred_orm.encrypted_ssh_key,
                                credential_metadata=cred_orm.credential_metadata,
                            )
                        )
                    device.groups.append(group)

                # Hydrate Device Credentials
                for cred_orm in device_orm.credentials:
                    device.credentials.append(
                        SimpleNamespace(
                            id=cred_orm.id,
                            name=cred_orm.name,
                            username=cred_orm.username,
                            encrypted_password=cred_orm.encrypted_password,
                            encrypted_api_token=cred_orm.encrypted_api_token,
                            encrypted_ssh_key=cred_orm.encrypted_ssh_key,
                            credential_metadata=cred_orm.credential_metadata,
                        )
                    )

        # 3. Resolve Credential
        credential = None

        # Priority 1: Explicit Override
        if credential_id:
            stmt = select(Credential).where(Credential.id == credential_id)
            result = await self.db.execute(stmt)
            cred_orm = result.scalar_one_or_none()
            if cred_orm:
                credential = SimpleNamespace(
                    id=cred_orm.id,
                    name=cred_orm.name,
                    username=cred_orm.username,
                    encrypted_password=cred_orm.encrypted_password,
                    encrypted_api_token=cred_orm.encrypted_api_token,
                    encrypted_ssh_key=cred_orm.encrypted_ssh_key,
                    credential_metadata=cred_orm.credential_metadata,
                )
                logger.info(
                    "credential_selected_override",
                    credential_name=credential.name,
                    task_id=str(task.id),
                )

        # Priority 2: Task Default
        elif task.credential:
            credential = task.credential
            logger.info(
                "credential_selected_task_default",
                credential_name=credential.name,
                task_id=str(task.id),
            )

        # Priority 3: Device Specific
        elif device and device.credentials:
            credential = device.credentials[0]
            logger.info(
                "credential_selected_device",
                credential_name=credential.name,
                device_id=str(device.id),
            )

        # Priority 4: Group Inherited
        elif device and device.groups:
            for group in device.groups:
                if group.credentials:
                    credential = group.credentials[0]
                    logger.info(
                        "credential_selected_group",
                        credential_name=credential.name,
                        group_name=group.name,
                        device_id=str(device.id),
                    )
                    break

        return task, device, credential

    def should_retry(
        self,
        exception: Exception,
        retry_policy: dict,
        current_retries: int,
        max_retries: int,
    ) -> bool:
        """Determine if the task should be retried based on policy."""
        if current_retries >= max_retries:
            return False

        retry_on = retry_policy.get("retry_on", [])
        if not retry_on:
            return True

        error_msg = str(exception).lower()
        error_type = exception.__class__.__name__.lower()

        return any(
            pattern.lower() in error_msg or pattern.lower() in error_type for pattern in retry_on
        )

    def calculate_retry_delay(self, retry_policy: dict, current_retries: int) -> float:
        """Calculate retry delay with exponential backoff."""
        interval = retry_policy.get("interval", 60)
        backoff_factor = retry_policy.get("backoff_factor", 1.0)
        max_interval = retry_policy.get("max_interval", 3600)

        delay = interval * (backoff_factor**current_retries)
        return min(delay, max_interval)
