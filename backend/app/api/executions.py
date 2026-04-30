"""
Execution Management API endpoints

Provides execution tracking, logs retrieval, retry, and cancellation.
"""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit_context import AuditContext
from app.core.database import get_db
from app.core.deps import PermissionChecker, get_audit_context
from app.core.logging import logger
from app.models.execution import Execution
from app.models.user import User
from app.schemas.execution import (
    CancelExecutionResponse,
    ExecutionListResponse,
    ExecutionLogsResponse,
    ExecutionResponse,
    ExecutionSummary,
    MessageResponse,
    RetryExecutionRequest,
)
from app.services.audit_service import AuditService
from app.services.execution_service import ExecutionService
from app.services.log_service import LogService
from app.tasks.execution_tasks import cancel_execution, execute_task_async

router = APIRouter()


async def _log_cancellation(
    db: AsyncSession,
    execution_id: str,
    device_id: str | None,
    task_id: str,
    user_id: str,
    duration: int | None,
    message: str,
    *,
    log_service: LogService | None = None,
) -> None:
    """Helper to log execution cancellation to application logs.

    Accepts plain string values so callers can pre-extract them before
    the ORM object is deleted / detached.
    """
    try:
        svc = log_service or LogService(db)
        existing_logs, _ = await svc.list_logs(execution_id=execution_id, limit=1)
        correlation_id = existing_logs[0].correlation_id if existing_logs else None

        await svc.create_log(
            level="WARN",
            event="task_execution_cancelled",
            task_id=task_id,
            execution_id=execution_id,
            device_id=device_id,
            user_id=user_id,
            correlation_id=correlation_id,
            message=message,
            extra={"duration": duration} if duration else None,
        )
    except Exception as e:
        logger.error(
            "application_log_creation_failed",
            error_type=type(e).__name__,
            error_message=str(e),
            task_id=task_id,
            execution_id=execution_id,
        )


@router.get(
    "",
    response_model=ExecutionListResponse,
    summary="List executions",
    description="List all execution records with pagination and filtering",
)
async def list_executions(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=200, description="Items per page"),
    search: str | None = Query(None, description="Search by task name or device hostname"),
    task_id: UUID | None = Query(None, description="Filter by task ID"),
    device_id: UUID | None = Query(None, description="Filter by device ID"),
    run_id: UUID | None = Query(None, description="Filter by run ID"),
    status: str | None = Query(
        None, description="Filter by status (pending, running, completed, failed, skipped)"
    ),
    start_date: datetime | None = Query(None, description="Filter by start date (from)"),
    end_date: datetime | None = Query(None, description="Filter by end date (to)"),
    _perm: User = Depends(PermissionChecker("execution", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    List all execution records with pagination and filtering

    - **page**: Page number (starts from 1)
    - **page_size**: Number of items per page (1-200)
    - **search**: Search by task name or device hostname (optional)
    - **task_id**: Filter by task UUID (optional)
    - **device_id**: Filter by device UUID (optional)
    - **run_id**: Filter by execution run UUID (optional)
    - **status**: Filter by execution status (optional)
    - **start_date**: Filter by start date (from) (optional)
    - **end_date**: Filter by end date (to) (optional)

    Returns paginated list of execution records.
    """
    execution_service = ExecutionService(db)

    # Calculate skip
    skip = (page - 1) * page_size

    # Get executions and total count from service
    executions, total = await execution_service.list_executions(
        skip=skip,
        limit=page_size,
        search=search,
        task_id=task_id,
        device_id=device_id,
        run_id=run_id,
        status=status,
        start_date=start_date,
        end_date=end_date,
    )

    # Calculate total pages
    total_pages = (total + page_size - 1) // page_size

    from app.schemas.execution import PaginationInfo

    return ExecutionListResponse(
        success=True,
        data=[ExecutionSummary.model_validate(execution) for execution in executions],
        pagination=PaginationInfo(
            page=page,
            page_size=page_size,
            total=total,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/{execution_id}",
    response_model=ExecutionResponse,
    summary="Get execution details",
    description="Get detailed information about a specific execution",
)
async def get_execution(
    execution_id: UUID,
    _perm: User = Depends(PermissionChecker("execution", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get execution details by ID

    - **execution_id**: Execution UUID

    Returns execution information including status, logs, and results.
    """
    # Query execution with relationships
    query = (
        select(Execution)
        .where(Execution.id == execution_id)
        .options(
            selectinload(Execution.task),
            selectinload(Execution.device),
            selectinload(Execution.user),
        )
    )

    result = await db.execute(query)
    execution = result.scalar_one_or_none()

    if not execution:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Execution not found: {execution_id}",
        )

    return ExecutionResponse.model_validate(execution)


@router.get(
    "/{execution_id}/logs",
    response_model=ExecutionLogsResponse,
    summary="Get execution logs",
    description="Get execution logs for a specific execution",
)
async def get_execution_logs(
    execution_id: UUID,
    _perm: User = Depends(PermissionChecker("execution", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get execution logs by ID

    - **execution_id**: Execution UUID

    Returns execution logs including stdout, stderr, and status information.
    """
    # Query execution
    query = select(Execution).where(Execution.id == execution_id)

    result = await db.execute(query)
    execution = result.scalar_one_or_none()

    if not execution:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Execution not found: {execution_id}",
        )

    return ExecutionLogsResponse(
        execution_id=execution.id,
        logs=execution.logs,
        status=execution.status,
        start_time=execution.start_time,
        end_time=execution.end_time,
    )


@router.post(
    "/{execution_id}/retry",
    response_model=ExecutionResponse,
    summary="Retry failed execution",
    description="Retry a failed execution",
)
async def retry_execution(
    execution_id: UUID,
    request: RetryExecutionRequest = RetryExecutionRequest(),
    current_user: User = Depends(PermissionChecker("execution", "retry")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Retry a failed execution

    - **execution_id**: Execution UUID
    - **override_timeout**: Override timeout in seconds (optional)

    Creates a new execution record and triggers the task again.
    Only failed or skipped executions can be retried.
    """
    # Query execution with relationships
    query = (
        select(Execution)
        .where(Execution.id == execution_id)
        .options(
            selectinload(Execution.task),
            selectinload(Execution.device),
        )
    )

    result = await db.execute(query)
    execution = result.scalar_one_or_none()

    if not execution:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Execution not found: {execution_id}",
        )

    # Check if execution can be retried
    if execution.status not in ("failed", "skipped"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Cannot retry execution with status: {execution.status}. "
                "Only failed or skipped executions can be retried."
            ),
        )

    # Get task
    task = execution.task
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task not found for execution: {execution_id}",
        )

    # Create new execution record
    new_execution = Execution(
        task_id=task.id,
        device_id=execution.device_id,
        status="pending",
        triggered_by=current_user.id,
        retry_count=execution.retry_count + 1,
    )

    db.add(new_execution)
    await db.commit()
    await db.refresh(new_execution)

    # Trigger execution via Celery (worker loads task/device/credential from DB)
    execute_task_async.delay(
        task_id=str(task.id),
        device_id=str(execution.device_id) if execution.device_id else None,
        triggered_by=str(current_user.id),
        execution_id=str(new_execution.id),
        original_execution_id=str(execution.id),
        ip_address=audit.ip_address,
        user_agent=audit.user_agent,
    )

    new_execution.status = "running"
    await db.commit()

    # Reload with explicit selectinload (raise_on_sql forbids db.refresh with relationship names)
    result = await db.execute(
        select(Execution)
        .where(Execution.id == new_execution.id)
        .options(
            selectinload(Execution.task),
            selectinload(Execution.device),
            selectinload(Execution.user),
        )
    )
    new_execution = result.scalar_one()

    return ExecutionResponse.model_validate(new_execution)


@router.post(
    "/{execution_id}/cancel",
    response_model=CancelExecutionResponse,
    summary="Cancel running execution",
    description="Cancel a running execution",
)
async def cancel_execution_endpoint(
    execution_id: UUID,
    current_user: User = Depends(PermissionChecker("execution", "cancel")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Cancel a running execution

    - **execution_id**: Execution UUID

    Attempts to cancel a running execution.
    Only running or pending executions can be cancelled.
    """
    # Query execution with relationships
    query = (
        select(Execution)
        .where(Execution.id == execution_id)
        .options(
            selectinload(Execution.task),
            selectinload(Execution.device),
        )
    )

    result = await db.execute(query)
    execution = result.scalar_one_or_none()

    if not execution:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Execution not found: {execution_id}",
        )

    # Check if execution can be cancelled
    if execution.status not in ("pending", "running"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Cannot cancel execution with status: {execution.status}. "
                "Only pending or running executions can be cancelled."
            ),
        )

    # Get task
    task = execution.task
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task not found for execution: {execution_id}",
        )

    # Update execution status
    execution.status = "cancelled"
    execution.error_message = "Execution cancelled by user"
    execution.end_time = datetime.now(UTC)

    if execution.start_time:
        execution.duration = int((execution.end_time - execution.start_time).total_seconds())

    # Log action in the same transaction as status update (atomic)
    audit_service = AuditService(db)
    await audit_service.log_action(
        action="cancel",
        resource="execution",
        resource_id=execution_id,
        details={
            "task_id": str(task.id),
            "task_name": task.name,
            "device_id": str(execution.device_id) if execution.device_id else None,
            "device_name": execution.device.hostname if execution.device else None,
        },
        audit=audit,
    )
    await db.commit()

    # Trigger cancellation via Celery (fire and forget) after commit
    try:
        cancel_execution.delay(
            execution_id=str(execution.id),
            task_type=task.task_type,
        )
    except Exception as celery_error:
        # Log but don't fail if Celery task submission fails
        logger.warning(
            "celery_cancel_task_submission_failed",
            error_type=type(celery_error).__name__,
            error_message=str(celery_error),
        )

    # Log application log for cancellation
    await _log_cancellation(
        db,
        execution_id=str(execution.id),
        device_id=str(execution.device_id) if execution.device_id else None,
        task_id=str(task.id),
        user_id=str(current_user.id),
        duration=execution.duration,
        message="Execution cancelled by user",
    )

    return CancelExecutionResponse(
        execution_id=execution.id,
        success=True,
        message="Execution cancelled successfully",
    )


@router.delete(
    "/{execution_id}",
    response_model=MessageResponse,
    summary="Delete execution",
    description="Delete an execution record. Running executions will be cancelled first.",
)
async def delete_execution(
    execution_id: UUID,
    current_user: User = Depends(PermissionChecker("execution", "cancel")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Delete an execution record

    - **execution_id**: Execution UUID

    If the execution is running or pending, it will be automatically cancelled first.
    This ensures no orphan processes are left running.
    """
    # Query execution with task relationship
    query = (
        select(Execution)
        .where(Execution.id == execution_id)
        .options(
            selectinload(Execution.task),
            selectinload(Execution.device),
        )
    )
    result = await db.execute(query)
    execution = result.scalar_one_or_none()

    if not execution:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Execution not found: {execution_id}",
        )

    should_log_cancellation = False
    cancellation_task_id: UUID | None = None

    # Extract plain values before delete+commit so _log_cancellation
    # doesn't depend on ORM object state (robustness / observability).
    execution_id_str = str(execution.id)
    execution_device_id_str = str(execution.device_id) if execution.device_id else None
    execution_duration = execution.duration

    # If execution is running or pending, cancel it first
    if execution.status in ("running", "pending"):
        # Update status to cancelled
        execution.status = "cancelled"
        execution.error_message = "Execution cancelled before deletion"
        execution.end_time = datetime.now(UTC)

        if execution.start_time:
            execution.duration = int((execution.end_time - execution.start_time).total_seconds())
            execution_duration = execution.duration

        # Try to cancel the Celery task (fire and forget)
        if execution.task:
            should_log_cancellation = True
            cancellation_task_id = execution.task.id
            try:
                cancel_execution.delay(
                    execution_id=execution_id_str,
                    task_type=execution.task.task_type,
                )
            except Exception as celery_error:
                # Log but don't fail
                logger.warning(
                    "celery_cancel_task_submission_failed",
                    error_type=type(celery_error).__name__,
                    error_message=str(celery_error),
                )

    audit_details = {
        "task_id": str(execution.task_id) if execution.task_id else None,
        "task_name": execution.task.name if execution.task else None,
        "device_id": execution_device_id_str,
        "device_name": execution.device.hostname if execution.device else None,
    }

    # Delete execution and audit in one transaction
    await db.delete(execution)
    audit_service = AuditService(db)
    await audit_service.log_action(
        action="delete",
        resource="execution",
        resource_id=execution_id,
        details=audit_details,
        audit=audit,
    )
    await db.commit()

    # Log application cancellation event after primary transaction commits.
    if should_log_cancellation and cancellation_task_id:
        await _log_cancellation(
            db,
            execution_id=execution_id_str,
            device_id=execution_device_id_str,
            task_id=str(cancellation_task_id),
            user_id=str(current_user.id),
            duration=execution_duration,
            message="Execution cancelled before deletion",
        )

    return MessageResponse(message=f"Execution {execution_id} deleted successfully")


@router.post(
    "/batch-delete",
    response_model=MessageResponse,
    summary="Batch delete executions",
    description="Delete multiple execution records. Running executions will be cancelled first.",
)
async def batch_delete_executions(
    request: dict,
    current_user: User = Depends(PermissionChecker("execution", "cancel")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Batch delete execution records

    - **execution_ids**: List of execution UUIDs to delete

    Running or pending executions will be automatically cancelled before deletion.
    This ensures no orphan processes are left running.
    """
    execution_ids = request.get("execution_ids", [])

    if not execution_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="execution_ids list cannot be empty",
        )

    # Convert string IDs to UUID objects
    try:
        uuid_ids = [UUID(str(id)) for id in execution_ids]
    except (ValueError, AttributeError) as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid UUID format: {str(e)}",
        )

    # Query executions with task relationship
    query = (
        select(Execution)
        .where(Execution.id.in_(uuid_ids))
        .options(
            selectinload(Execution.task),
            selectinload(Execution.device),
        )
    )
    result = await db.execute(query)
    executions = result.scalars().all()

    if not executions:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No executions found with the provided IDs",
        )

    deleted_count = 0
    cancelled_count = 0

    # Pre-extract plain values for cancellation logging after commit,
    # so we don't rely on detached ORM state (robustness / observability).
    cancellation_log_data: list[dict] = []
    execution_details = []

    for execution in executions:
        # If execution is running or pending, cancel it first
        if execution.status in ("running", "pending"):
            execution.status = "cancelled"
            execution.error_message = "Execution cancelled before deletion"
            execution.end_time = datetime.now(UTC)

            if execution.start_time:
                execution.duration = int(
                    (execution.end_time - execution.start_time).total_seconds()
                )

            cancelled_count += 1

            # Try to cancel the Celery task (fire and forget)
            if execution.task:
                try:
                    cancel_execution.delay(
                        execution_id=str(execution.id),
                        task_type=execution.task.task_type,
                    )
                except Exception as celery_error:
                    logger.warning(
                        "celery_cancel_task_submission_failed",
                        error_type=type(celery_error).__name__,
                        error_message=str(celery_error),
                    )

            if execution.task:
                cancellation_log_data.append({
                    "execution_id": str(execution.id),
                    "device_id": str(execution.device_id) if execution.device_id else None,
                    "task_id": str(execution.task.id),
                    "duration": execution.duration,
                })

        execution_details.append(
            {
                "id": str(execution.id),
                "task_name": execution.task.name if execution.task else "Unknown Task",
                "device": execution.device.hostname if execution.device else "Unknown Device",
                "status": execution.status,
            }
        )

        # Delete execution
        await db.delete(execution)
        deleted_count += 1

    # Log action for batch delete
    audit_service = AuditService(db)
    await audit_service.log_action(
        action="batch_delete",
        resource="execution",
        details={
            "count": deleted_count,
            "cancelled_count": cancelled_count,
            "executions": execution_details,
        },
        audit=audit,
    )
    await db.commit()

    # Log cancellation events using pre-extracted plain values
    log_service = LogService(db)
    for log_data in cancellation_log_data:
        await _log_cancellation(
            db,
            execution_id=log_data["execution_id"],
            device_id=log_data["device_id"],
            task_id=log_data["task_id"],
            user_id=str(current_user.id),
            duration=log_data["duration"],
            message="Execution cancelled before deletion",
            log_service=log_service,
        )

    message = f"Successfully deleted {deleted_count} execution(s)"
    if cancelled_count > 0:
        message += f" ({cancelled_count} were cancelled first)"

    return MessageResponse(message=message)
