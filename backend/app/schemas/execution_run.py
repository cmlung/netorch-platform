"""
Execution run schemas for request and response validation.
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ReasonBucket(BaseModel):
    """Aggregated failure reason bucket."""

    reason_code: str = Field(..., description="Failure reason code")
    error_fingerprint: str = Field(..., description="Normalized error fingerprint")
    count: int = Field(..., description="Number of executions in this bucket")


class ExecutionRunResponse(BaseModel):
    """Execution run summary response."""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="Run UUID")
    task_id: UUID = Field(..., description="Task UUID")
    task: Optional["TaskInfo"] = Field(None, description="Task information")
    triggered_by: UUID = Field(..., description="User UUID who triggered run")
    user: Optional["UserInfo"] = Field(None, description="User who triggered run")
    trigger_type: str = Field(..., description="Trigger type")
    schedule_id: UUID | None = Field(None, description="Schedule UUID if triggered by schedule")
    status: str = Field(..., description="Run status")
    target_total: int = Field(..., description="Total number of target executions")
    success_count: int = Field(..., description="Number of successful executions")
    failed_count: int = Field(..., description="Number of failed executions")
    running_count: int = Field(..., description="Number of running executions")
    pending_count: int = Field(..., description="Number of pending executions")
    cancelled_count: int = Field(..., description="Number of cancelled executions")
    started_at: datetime | None = Field(None, description="Start timestamp")
    ended_at: datetime | None = Field(None, description="End timestamp")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime | None = Field(None, description="Update timestamp")
    target_snapshot: dict | None = Field(None, description="Target snapshot for scope summary")


class TaskInfo(BaseModel):
    """Task information"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="Task UUID")
    name: str = Field(..., description="Task name")
    task_type: str = Field(..., description="Task type")


class UserInfo(BaseModel):
    """User information"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="User UUID")
    username: str = Field(..., description="Username")
    email: str = Field(..., description="Email address")


class ExecutionRunDetailResponse(ExecutionRunResponse):
    """Execution run detail response."""

    reason_buckets: list[ReasonBucket] = Field(default_factory=list)


class ExecutionRunListResponse(BaseModel):
    """Execution run list response."""

    success: bool = Field(True, description="Success status")
    data: list[ExecutionRunResponse] = Field(..., description="List of execution runs")
    pagination: dict = Field(..., description="Pagination information")
