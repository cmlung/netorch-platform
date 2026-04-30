"""
Schedule Management API endpoints
"""

from datetime import datetime
from uuid import UUID

from croniter import croniter
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import PermissionChecker, get_db
from app.models.user import User
from app.services.scheduler_service import SchedulerService

router = APIRouter()


# Schemas
class ScheduleBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    cron_expression: str = Field(..., description="Cron expression (e.g., '0 0 * * *')")
    is_active: bool = True

    @field_validator("cron_expression")
    @classmethod
    def validate_cron(cls, v):
        if not croniter.is_valid(v):
            raise ValueError("Invalid cron expression")
        return v


class CreateScheduleRequest(ScheduleBase):
    task_id: UUID


class UpdateScheduleRequest(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    cron_expression: str | None = None
    is_active: bool | None = None

    @field_validator("cron_expression")
    @classmethod
    def validate_cron(cls, v):
        if v is not None and not croniter.is_valid(v):
            raise ValueError("Invalid cron expression")
        return v


class ScheduleResponse(ScheduleBase):
    id: UUID
    task_id: UUID
    last_run_at: datetime | None
    next_run_at: datetime | None
    created_at: datetime
    updated_at: datetime
    created_by: UUID

    model_config = ConfigDict(from_attributes=True)


# Endpoints
@router.post("/", response_model=ScheduleResponse, status_code=status.HTTP_201_CREATED)
async def create_schedule(
    request: CreateScheduleRequest,
    current_user: User = Depends(PermissionChecker("schedule", "create")),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new schedule
    """
    service = SchedulerService(db)
    try:
        return await service.create_schedule(
            task_id=request.task_id,
            name=request.name,
            cron_expression=request.cron_expression,
            user_id=current_user.id,
            is_active=request.is_active,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/", response_model=list[ScheduleResponse])
async def list_schedules(
    task_id: UUID | None = None,
    _perm: User = Depends(PermissionChecker("schedule", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    List schedules
    """
    service = SchedulerService(db)
    return await service.list_schedules(task_id=task_id)


@router.get("/{schedule_id}", response_model=ScheduleResponse)
async def get_schedule(
    schedule_id: UUID,
    _perm: User = Depends(PermissionChecker("schedule", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get a specific schedule
    """
    service = SchedulerService(db)
    schedule = await service.get_schedule(schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    return schedule


@router.put("/{schedule_id}", response_model=ScheduleResponse)
async def update_schedule(
    schedule_id: UUID,
    request: UpdateScheduleRequest,
    current_user: User = Depends(PermissionChecker("schedule", "update")),
    db: AsyncSession = Depends(get_db),
):
    """
    Update a schedule
    """
    service = SchedulerService(db)
    try:
        schedule = await service.update_schedule(
            schedule_id=schedule_id,
            user_id=current_user.id,
            name=request.name,
            cron_expression=request.cron_expression,
            is_active=request.is_active,
        )
        if not schedule:
            raise HTTPException(status_code=404, detail="Schedule not found")
        return schedule
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_schedule(
    schedule_id: UUID,
    current_user: User = Depends(PermissionChecker("schedule", "delete")),
    db: AsyncSession = Depends(get_db),
):
    """
    Delete a schedule
    """
    service = SchedulerService(db)
    success = await service.delete_schedule(schedule_id, current_user.id)
    if not success:
        raise HTTPException(status_code=404, detail="Schedule not found")
