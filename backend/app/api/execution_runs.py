"""
Execution run API endpoints

提供 execution run 清單、詳情與重試操作。
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import PermissionChecker
from app.models.user import User
from app.schemas.ai_review import AIReviewResponse
from app.schemas.execution import MessageResponse
from app.schemas.execution_run import (
    ExecutionRunDetailResponse,
    ExecutionRunListResponse,
    ExecutionRunResponse,
)
from app.services.ai_review_service import AIReviewService
from app.services.execution_run_service import ExecutionRunService

router = APIRouter()


@router.get(
    "",
    response_model=ExecutionRunListResponse,
    summary="List execution runs",
    description="List execution runs with pagination and filtering",
)
async def list_execution_runs(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=200, description="Items per page"),
    status: str | None = Query(None, description="Filter by status"),
    task_id: UUID | None = Query(None, description="Filter by task ID"),
    trigger_type: str | None = Query(None, description="Filter by trigger type"),
    current_user: User = Depends(PermissionChecker("execution_run", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    取得 execution run 清單

    - **page**: 頁碼（從 1 開始）
    - **page_size**: 單頁筆數 (1-200)
    - **status**: 狀態篩選（optional）
    - **task_id**: Task UUID 篩選（optional）
    - **trigger_type**: 觸發來源篩選（optional）
    """
    service = ExecutionRunService(db)
    skip = (page - 1) * page_size

    runs, total = await service.list_runs(
        skip=skip,
        limit=page_size,
        status=status,
        task_id=task_id,
        trigger_type=trigger_type,
    )

    total_pages = (total + page_size - 1) // page_size

    return ExecutionRunListResponse(
        success=True,
        data=[ExecutionRunResponse.model_validate(run) for run in runs],
        pagination={
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
        },
    )


@router.get(
    "/{run_id}",
    response_model=ExecutionRunDetailResponse,
    summary="Get execution run detail",
    description="Get execution run detail by ID",
)
async def get_execution_run(
    run_id: UUID,
    current_user: User = Depends(PermissionChecker("execution_run", "read")),
    db: AsyncSession = Depends(get_db),
):
    """取得 execution run 詳情"""
    service = ExecutionRunService(db)
    run = await service.get_run_detail(run_id)

    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Execution run not found: {run_id}",
        )

    buckets = await service.get_reason_buckets(run_id)
    run_payload = ExecutionRunResponse.model_validate(run).model_dump()
    return ExecutionRunDetailResponse(
        **run_payload,
        reason_buckets=buckets,
    )


@router.post(
    "/{run_id}/retry-failed",
    response_model=ExecutionRunResponse,
    summary="Retry failed executions",
    description="Retry failed executions within a run",
)
async def retry_failed_executions(
    run_id: UUID,
    current_user: User = Depends(PermissionChecker("execution", "retry")),
    db: AsyncSession = Depends(get_db),
):
    """重新執行指定 run 的失敗項目"""
    service = ExecutionRunService(db)

    try:
        new_run = await service.retry_failed(run_id=run_id, user_id=current_user.id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    if not new_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Execution run not found: {run_id}",
        )

    return ExecutionRunResponse.model_validate(new_run)


@router.post(
    "/{run_id}/cancel-running",
    response_model=MessageResponse,
    summary="Cancel running executions in a run",
    description="Cancel pending/running executions within a run",
)
async def cancel_running_executions(
    run_id: UUID,
    current_user: User = Depends(PermissionChecker("execution", "cancel")),
    db: AsyncSession = Depends(get_db),
):
    """取消 run 內尚未完成的 execution"""
    service = ExecutionRunService(db)
    cancelled_count = await service.cancel_running(run_id=run_id, user_id=current_user.id)

    if cancelled_count is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Execution run not found: {run_id}",
        )

    if cancelled_count == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No running or pending executions to cancel",
        )

    return MessageResponse(
        message=f"Cancelled {cancelled_count} execution(s)",
    )


@router.post(
    "/{run_id}/ai-review",
    response_model=AIReviewResponse,
    summary="Generate AI review for execution run",
    description="Use AI to analyze execution results and generate a review report",
)
async def generate_ai_review(
    run_id: UUID,
    force_regenerate: bool = False,
    current_user: User = Depends(PermissionChecker("execution_run", "read")),
    _perm_ai: User = Depends(PermissionChecker("ai", "execute")),
    db: AsyncSession = Depends(get_db),
):
    """
    使用 AI 分析執行結果並生成報告

    - **run_id**: Execution Run UUID

    Returns AI review report including:
    - Summary with verdict (PASS/PARTIAL/FAIL)
    - Script analysis and expected changes
    - Per-device results and diff analysis
    - Recommendations for issues found
    """
    service = ExecutionRunService(db)
    run = await service.get_run_detail(run_id)

    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Execution run not found: {run_id}",
        )

    # 檢查 run 是否已完成
    if run.status not in ("completed", "failed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot review run with status '{run.status}'. "
            "Run must be completed or failed.",
        )

    try:
        ai_service = AIReviewService(db)
        report = await ai_service.generate_review(
            run_id=run_id,
            user_id=current_user.id,
            force_regenerate=force_regenerate,
        )

        return AIReviewResponse(
            success=True,
            report=report,
            message="AI review generated successfully",
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"AI review failed: {str(exc)}",
        ) from exc


@router.get(
    "/{run_id}/ai-review",
    response_model=AIReviewResponse,
    summary="Get existing AI review for execution run",
    description="Retrieve a previously generated AI review report",
)
async def get_ai_review(
    run_id: UUID,
    _perm: User = Depends(PermissionChecker("execution_run", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    取得已存在的 AI Review 報告

    - **run_id**: Execution Run UUID

    Returns the existing AI review report or 404 if not found.
    """
    ai_service = AIReviewService(db)
    report = await ai_service.get_existing_review(run_id)

    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No AI review found for this run",
        )

    return AIReviewResponse(
        success=True,
        report=report,
        message="AI review retrieved successfully",
    )
