"""
Task Management API endpoints

Provides task CRUD operations, execution triggering, and target device management.
"""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit_context import AuditContext
from app.core.database import get_db
from app.core.deps import PermissionChecker, get_audit_context
from app.core.logging import logger
from app.models.execution import Execution
from app.models.group import device_group_members
from app.models.user import User
from app.schemas.task import (
    CreateTaskRequest,
    DeviceTargetResponse,
    ExecuteTaskRequest,
    ExecuteTaskResponse,
    MessageResponse,
    PaginationInfo,
    ResolvedExecutionDevice,
    ResolvePreviewRequest,
    ResolvePreviewResponse,
    SimpleDeviceResponse,
    TaskListResponse,
    TaskResponse,
    TaskTargetsResponse,
    TaskVersionResponse,
    UpdateTaskRequest,
)
from app.services.audit_service import AuditService
from app.services.log_service import LogService
from app.services.task_service import NoExecutableTargetsError, TaskService
from app.tasks.execution_tasks import execute_batch_tasks

router = APIRouter()


@router.get(
    "",
    response_model=TaskListResponse,
    summary="List tasks",
    description="List all tasks with pagination and filtering",
)
async def list_tasks(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=200, description="Items per page"),
    task_type: str | None = Query(None, description="Filter by task type"),
    created_by_me: bool = Query(False, description="Filter by current user's tasks"),
    search: str | None = Query(None, description="Search tasks by name"),
    current_user: User = Depends(PermissionChecker("task", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    List all tasks with pagination

    - **page**: Page number (starts from 1)
    - **page_size**: Number of items per page (1-200)
    - **task_type**: Filter by task type (ansible, python, ios_command) (optional)
    - **created_by_me**: Filter by current user's tasks (optional)
    - **search**: Search tasks by name (optional)

    Returns paginated list of tasks.
    """
    task_service = TaskService(db)

    # Calculate skip
    skip = (page - 1) * page_size

    # Determine created_by filter
    created_by = current_user.id if created_by_me else None

    # Get tasks with filters
    tasks, total = await task_service.list_tasks(
        skip=skip,
        limit=page_size,
        task_type=task_type,
        created_by=created_by,
        search=search,
    )

    # Calculate total pages
    total_pages = (total + page_size - 1) // page_size

    # Batch COUNT for group device counts (avoids loading all device ORM objects)
    all_group_ids = list({g.id for task in tasks for g in task.groups})
    group_device_counts: dict = {}
    if all_group_ids:
        count_query = (
            select(
                device_group_members.c.group_id,
                func.count(device_group_members.c.device_id),
            )
            .where(device_group_members.c.group_id.in_(all_group_ids))
            .group_by(device_group_members.c.group_id)
        )
        count_result = await db.execute(count_query)
        group_device_counts = dict(count_result.all())

    # Explicitly serialize tasks with relationships
    task_responses = []
    for task in tasks:
        response_data = {
            **task.__dict__,
            "devices": [
                {
                    "id": d.id,
                    "hostname": d.hostname,
                    "ip_address": d.ip_address,
                    "device_type": d.device_type,
                }
                for d in task.devices
            ],
            "groups": [
                {
                    "id": g.id,
                    "name": g.name,
                    "description": g.description,
                    "device_count": group_device_counts.get(g.id, 0),
                }
                for g in task.groups
            ],
        }
        task_responses.append(TaskResponse.model_validate(response_data))

    return TaskListResponse(
        success=True,
        data=task_responses,
        pagination=PaginationInfo(
            page=page,
            page_size=page_size,
            total=total,
            total_pages=total_pages,
        ),
    )


@router.post(
    "",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create task",
    description="Create a new automation task",
)
async def create_task(
    request: CreateTaskRequest,
    _perm: User = Depends(PermissionChecker("task", "create")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new task

    - **name**: Task name (unique)
    - **task_type**: Type of task (ansible, python, ios_command)
    - **script_content**: Script or playbook content
    - **parameters**: Task parameters as key-value pairs (optional)
    - **timeout**: Execution timeout in seconds (default: 3600)
    - **retry_policy**: Retry configuration (optional)
    - **rollback_script**: Rollback script content (optional)
    - **device_ids**: List of device UUIDs to target (optional)
    - **group_ids**: List of device group UUIDs to target (optional)

    Returns the created task information.
    """
    task_service = TaskService(db)

    try:
        task = await task_service.create_task(
            name=request.name,
            task_type=request.task_type,
            script_content=request.script_content,
            script_id=request.script_id,
            created_by=audit.user_id,
            parameters=request.parameters,
            timeout=request.timeout,
            retry_policy=request.retry_policy,
            rollback_script=request.rollback_script,
            device_ids=request.device_ids,
            group_ids=request.group_ids,
            credential_id=request.credential_id,
            target_device_types=request.target_device_types,
            audit=audit,
        )

        # Return task response directly - Pydantic will handle serialization
        return TaskResponse.model_validate(task)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get(
    "/{task_id}",
    response_model=TaskResponse,
    summary="Get task details",
    description="Get detailed information about a specific task",
)
async def get_task(
    task_id: UUID,
    _perm: User = Depends(PermissionChecker("task", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get task details by ID

    - **task_id**: Task UUID

    Returns task information including script content and configuration.
    """
    task_service = TaskService(db)

    task = await task_service.get_task(task_id)

    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task not found: {task_id}",
        )

    # Debug: Print task relationships
    logger.debug(
        "get_task_relationships",
        device_count=len(task.devices) if task.devices else 0,
        group_count=len(task.groups) if task.groups else 0,
    )

    # Explicitly create response with relationships
    response_data = {
        **task.__dict__,
        "devices": [
            {
                "id": d.id,
                "hostname": d.hostname,
                "ip_address": d.ip_address,
                "device_type": d.device_type,
            }
            for d in task.devices
        ],
        "groups": [
            {
                "id": g.id,
                "name": g.name,
                "description": g.description,
                "device_count": len(g.devices) if g.devices else 0,
            }
            for g in task.groups
        ],
        "credential": (
            {
                "id": task.credential.id,
                "name": task.credential.name,
                "credential_type": task.credential.credential_type,
            }
            if task.credential
            else None
        ),
    }

    return TaskResponse.model_validate(response_data)


@router.put(
    "/{task_id}",
    response_model=TaskResponse,
    summary="Update task",
    description="Update task information",
)
async def update_task(
    task_id: UUID,
    request: UpdateTaskRequest,
    _perm: User = Depends(PermissionChecker("task", "update")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Update task information

    - **task_id**: Task UUID
    - **name**: New task name (optional)
    - **task_type**: New task type (optional)
    - **script_content**: New script content (optional)
    - **parameters**: New parameters (optional)
    - **timeout**: New timeout (optional)
    - **retry_policy**: New retry policy (optional)
    - **rollback_script**: New rollback script (optional)
    - **device_ids**: New list of device UUIDs (optional)
    - **group_ids**: New list of group UUIDs (optional)
    - **credential_id**: New default credential ID (optional)

    Returns the updated task information.
    """
    task_service = TaskService(db)

    try:
        updated_task = await task_service.update_task(
            task_id=task_id,
            name=request.name,
            task_type=request.task_type,
            script_content=request.script_content,
            script_id=request.script_id,
            parameters=request.parameters,
            timeout=request.timeout,
            retry_policy=request.retry_policy,
            rollback_script=request.rollback_script,
            device_ids=request.device_ids,
            group_ids=request.group_ids,
            credential_id=request.credential_id,
            target_device_types=request.target_device_types,
            audit=audit,
        )

        if not updated_task:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Task not found: {task_id}",
            )

        # Debug: Print task relationships
        logger.debug(
            "update_task_relationships",
            device_count=len(updated_task.devices) if updated_task.devices else 0,
            group_count=len(updated_task.groups) if updated_task.groups else 0,
        )

        # Explicitly create response with relationships
        response_data = {
            **updated_task.__dict__,
            "devices": [
                {
                    "id": d.id,
                    "hostname": d.hostname,
                    "ip_address": d.ip_address,
                    "device_type": d.device_type,
                }
                for d in updated_task.devices
            ],
            "groups": [
                {
                    "id": g.id,
                    "name": g.name,
                    "description": g.description,
                    "device_count": len(g.devices) if g.devices else 0,
                }
                for g in updated_task.groups
            ],
        }

        return TaskResponse.model_validate(response_data)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.delete(
    "/{task_id}",
    response_model=MessageResponse,
    summary="Delete task",
    description="Delete a task",
)
async def delete_task(
    task_id: UUID,
    _perm: User = Depends(PermissionChecker("task", "delete")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Delete a task

    - **task_id**: Task UUID

    Permanently deletes the task and all associated execution records.
    """
    task_service = TaskService(db)

    success = await task_service.delete_task(
        task_id,
        audit=audit,
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task not found: {task_id}",
        )

    return MessageResponse(message="Task successfully deleted")


@router.post(
    "/{task_id}/execute",
    response_model=ExecuteTaskResponse,
    summary="Execute task",
    description="Execute a task on target devices (triggers Celery task)",
)
async def execute_task(
    request_obj: Request,
    task_id: UUID,
    request: ExecuteTaskRequest = ExecuteTaskRequest(),
    current_user: User = Depends(PermissionChecker("task", "execute")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Execute a task on target devices

    - **task_id**: Task UUID
    - **device_ids**: Override device UUIDs to execute on (optional)
    - **group_ids**: Override group UUIDs to execute on (optional)

    Triggers asynchronous execution via Celery.
    Returns execution information including Celery task IDs for tracking.
    """
    task_service = TaskService(db)
    audit_service = AuditService(db)

    try:
        # Get task
        task = await task_service.get_task(task_id)
        if not task:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Task not found: {task_id}",
            )

        # Determine target devices
        all_devices = await task_service.resolve_execution_targets(
            task_id=task_id,
            override_device_ids=request.device_ids,
            override_group_ids=request.group_ids,
        )

        # Create execution run
        from app.models.execution_run import ExecutionRun

        target_total = 1 if not all_devices else len(all_devices)
        has_overrides = bool(request.device_ids or request.group_ids)
        target_snapshot = await task_service.build_target_snapshot(
            task=task,
            target_devices=all_devices,
            target_total=target_total,
            override_group_ids=request.group_ids,
            include_task_groups=not has_overrides,
        )
        run = ExecutionRun(
            task_id=task.id,
            triggered_by=current_user.id,
            trigger_type="manual",
            target_total=target_total,
            pending_count=target_total,
            target_snapshot=target_snapshot,
        )
        db.add(run)
        await db.commit()
        await db.refresh(run)

        # Create execution records synchronously
        executions_data = []
        execution_ids = []

        if not all_devices:
            # System Task Execution (No specific target devices)
            # Create a single execution record with device_id=None
            execution_id = uuid4()
            execution = Execution(
                id=execution_id,
                task_id=task.id,
                run_id=run.id,
                device_id=None,
                status="pending",
                retry_count=0,
                triggered_by=current_user.id,
                created_at=datetime.now(UTC),
                script_content=task.script_content,
            )
            db.add(execution)
            executions_data.append({"device_id": None, "execution_id": str(execution_id)})
            execution_ids.append(str(execution_id))
        else:
            # Device Task Execution
            for device in all_devices:
                execution_id = uuid4()
                execution = Execution(
                    id=execution_id,
                    task_id=task.id,
                    run_id=run.id,
                    device_id=device.id,
                    status="pending",
                    retry_count=0,
                    triggered_by=current_user.id,
                    created_at=datetime.now(UTC),
                    script_content=task.script_content,
                )
                db.add(execution)
                executions_data.append(
                    {"device_id": str(device.id), "execution_id": str(execution_id)}
                )
                execution_ids.append(str(execution_id))

        await db.commit()
        execution_count = len(execution_ids)

        # Trigger batch execution via Celery with correlation_id
        correlation_id = getattr(request_obj.state, "correlation_id", None)
        result = execute_batch_tasks.delay(
            task_id=str(task.id),
            executions=executions_data,
            triggered_by=str(current_user.id),
            ip_address=audit.ip_address,
            user_agent=audit.user_agent,
            auto_backup=request.auto_backup,
            correlation_id=correlation_id,
            credential_id=str(request.credential_id) if request.credential_id else None,
        )

        # Celery lifecycle: dispatched
        try:
            log_service = LogService(db)
            dispatched_logs = []
            for execution_data in executions_data:
                dispatched_logs.append(
                    {
                        "level": "INFO",
                        "event": "celery_task_dispatched",
                        "task_id": str(task.id),
                        "execution_id": execution_data["execution_id"],
                        "device_id": execution_data.get("device_id"),
                        "user_id": str(current_user.id),
                        "correlation_id": correlation_id,
                        "extra": {
                            "phase": "celery",
                            "sequence": 0,
                            "attempt": 1,
                            "celery_task_id": result.id,
                            "queue": "default",
                            "links": {
                                "execution": f"/executions/{execution_data['execution_id']}",
                                "system_logs": (
                                    f"/logs?execution_id={execution_data['execution_id']}"
                                ),
                            },
                        },
                    }
                )
            await log_service.create_logs_batch(dispatched_logs)
        except Exception as log_error:
            logger.warning(
                "celery_dispatched_log_failed",
                error_type=type(log_error).__name__,
                error_message=str(log_error),
                task_id=str(task.id),
            )

        # Log action
        await audit_service.log_action(
            action="execute",
            resource="task",
            resource_id=task.id,
            details={
                "name": task.name,
                "execution_count": execution_count,
                "devices": [
                    {"hostname": d.hostname, "ip_address": d.ip_address} for d in all_devices
                ],
                "celery_task_id": result.id,
            },
            audit=audit,
        )
        await db.commit()

        return ExecuteTaskResponse(
            task_id=task.id,
            execution_count=execution_count,
            execution_ids=execution_ids,
            celery_task_ids=[result.id],
            run_id=run.id,
            message=f"Task execution started for {execution_count} execution(s)",
            resolved_devices=[
                SimpleDeviceResponse.model_validate(device) for device in all_devices
            ],
        )

    except HTTPException:
        raise
    except NoExecutableTargetsError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get(
    "/{task_id}/targets",
    response_model=TaskTargetsResponse,
    summary="Get task targets",
    description="Get all target devices for a task",
)
async def get_task_targets(
    task_id: UUID,
    _perm: User = Depends(PermissionChecker("task", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get all target devices for a task

    - **task_id**: Task UUID

    Returns list of target devices including:
    - Directly assigned devices
    - Devices from assigned groups
    - Total count of unique devices
    """
    task_service = TaskService(db)

    try:
        # Get task
        task = await task_service.get_task(task_id)
        if not task:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Task not found: {task_id}",
            )

        # Get target devices
        direct_devices, group_devices = await task_service.get_task_targets(task_id)

        # Build response
        direct_device_responses = [
            DeviceTargetResponse(
                id=device.id,
                hostname=device.hostname,
                ip_address=device.ip_address,
                device_type=device.device_type,
                source="direct",
            )
            for device in direct_devices
        ]

        # Track which group each device comes from
        group_device_responses = []
        device_to_groups = {}

        for group in task.groups:
            for device in group.devices:
                if device.id not in device_to_groups:
                    device_to_groups[device.id] = []
                device_to_groups[device.id].append(group.name)

        for device in group_devices:
            group_names = device_to_groups.get(device.id, [])
            source = ", ".join(group_names) if group_names else "unknown"

            group_device_responses.append(
                DeviceTargetResponse(
                    id=device.id,
                    hostname=device.hostname,
                    ip_address=device.ip_address,
                    device_type=device.device_type,
                    source=source,
                )
            )

        # Calculate total unique devices
        all_device_ids = set(d.id for d in direct_devices) | set(d.id for d in group_devices)
        total_devices = len(all_device_ids)

        return TaskTargetsResponse(
            task_id=task.id,
            task_name=task.name,
            direct_devices=direct_device_responses,
            group_devices=group_device_responses,
            total_devices=total_devices,
        )

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get(
    "/{task_id}/history",
    response_model=list[TaskVersionResponse],
    summary="Get task history",
    description="Get version history of task configuration",
)
async def get_task_history(
    task_id: UUID,
    _perm: User = Depends(PermissionChecker("task", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get task version history
    """
    task_service = TaskService(db)

    task = await task_service.get_task(task_id)
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task not found: {task_id}",
        )

    return await task_service.get_task_history(task_id)


@router.post(
    "/resolve-preview",
    response_model=ResolvePreviewResponse,
    summary="Preview resolved execution targets",
    description="Stateless preview: pass device_ids/group_ids/device_types,"
    " get resolved device list",
)
async def resolve_preview(
    request: ResolvePreviewRequest,
    current_user: User = Depends(PermissionChecker("task", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Stateless resolve-preview endpoint (PRD design).

    Accepts device_ids, group_ids, device_types in request body.
    Returns summary (total + vendor_breakdown) and optionally paginated device list.

    Does not require a task_id — works for both create and edit task scenarios.
    """
    task_service = TaskService(db)

    try:
        preview = await task_service.resolve_preview_stateless(
            device_ids=[str(d) for d in request.device_ids],
            group_ids=[str(g) for g in request.group_ids],
            device_types=request.device_types or [],
            include_devices=request.include_devices,
            offset=((request.page - 1) * request.page_size) if request.page else 0,
            limit=request.page_size,
        )

        return ResolvePreviewResponse(
            total=preview["total"],
            vendor_breakdown=preview["vendor_breakdown"],
            devices=[ResolvedExecutionDevice(**d) for d in preview.get("devices", [])],
            page=request.page,
            page_size=request.page_size,
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
