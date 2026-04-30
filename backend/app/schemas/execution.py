"""
Execution management schemas for request and response validation

Defines Pydantic models for execution management API endpoints.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


# Execution Output Schema
class ExecutionOutput(BaseModel):
    """Typed schema for execution output data.

    Contains execution result and config capture information.
    """

    return_code: int | None = Field(None, description="Process return code")
    duration: float | None = Field(None, description="Execution duration in seconds")

    # Config capture IDs (UUIDs as strings)
    pre_config_id: str | None = Field(None, description="Pre-execution config snapshot ID")
    post_config_id: str | None = Field(None, description="Post-execution config snapshot ID")
    rollback_config_id: str | None = Field(None, description="Rollback config snapshot ID")

    # Config capture errors
    pre_config_error: str | None = Field(None, description="Error during pre-config capture")
    post_config_error: str | None = Field(None, description="Error during post-config capture")
    rollback_error: str | None = Field(None, description="Error during rollback")

    model_config = {"extra": "allow"}  # Allow additional fields for backward compatibility


# Request Schemas
class RetryExecutionRequest(BaseModel):
    """Retry execution request"""

    override_timeout: int | None = Field(
        None, ge=1, le=86400, description="Override timeout in seconds (optional)"
    )


# Nested schemas for related objects
class TaskInfo(BaseModel):
    """Task information"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="Task UUID")
    name: str = Field(..., description="Task name")
    task_type: str = Field(..., description="Task type")


class DeviceInfo(BaseModel):
    """Device information"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="Device UUID")
    hostname: str = Field(..., description="Device hostname")
    ip_address: str | None = Field(None, description="Device IP address")
    device_type: str | None = Field(None, description="Device type")
    region: str | None = Field(None, description="Region for grouping")
    site_id: str | None = Field(None, description="Site ID for grouping")


class UserInfo(BaseModel):
    """User information"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="User UUID")
    username: str = Field(..., description="Username")
    email: str = Field(..., description="Email address")


# Response Schemas
class ExecutionResponse(BaseModel):
    """Execution information response"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="Execution UUID")
    task_id: UUID = Field(..., description="Task UUID")
    task: TaskInfo | None = Field(None, description="Task information")
    run_id: UUID | None = Field(None, description="Parent execution run ID")
    device_id: UUID | None = Field(None, description="Device UUID (nullable)")
    device: DeviceInfo | None = Field(None, description="Device information")
    status: str = Field(..., description="Execution status")
    start_time: datetime | None = Field(None, description="Start timestamp")
    end_time: datetime | None = Field(None, description="End timestamp")
    duration: int | None = Field(None, description="Duration in seconds")
    logs: str | None = Field(None, description="Execution logs")
    output: ExecutionOutput | None = Field(
        None, description="Execution output with config capture info"
    )
    error_message: str | None = Field(None, description="Error message")
    status_reason_code: str | None = Field(None, description="Normalized failure reason code")
    status_reason_text: str | None = Field(None, description="Failure reason text")
    error_fingerprint: str | None = Field(None, description="Normalized error fingerprint")
    retry_count: int = Field(..., description="Number of retry attempts")
    triggered_by: UUID = Field(..., description="User UUID who triggered execution")
    user: UserInfo | None = Field(None, description="User who triggered execution")
    created_at: datetime = Field(..., description="Creation timestamp")
    script_content: str | None = Field(
        None, description="Snapshot of the script content at the time of execution"
    )


class ExecutionSummary(BaseModel):
    """Execution summary for list responses."""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="Execution UUID")
    task_id: UUID = Field(..., description="Task UUID")
    task: TaskInfo | None = Field(None, description="Task information")
    run_id: UUID | None = Field(None, description="Parent execution run ID")
    device_id: UUID | None = Field(None, description="Device UUID (nullable)")
    device: DeviceInfo | None = Field(None, description="Device information")
    status: str = Field(..., description="Execution status")
    start_time: datetime | None = Field(None, description="Start timestamp")
    end_time: datetime | None = Field(None, description="End timestamp")
    duration: int | None = Field(None, description="Duration in seconds")
    error_message: str | None = Field(None, description="Error message")
    status_reason_code: str | None = Field(None, description="Normalized failure reason code")
    error_fingerprint: str | None = Field(None, description="Normalized error fingerprint")
    retry_count: int = Field(..., description="Number of retry attempts")
    triggered_by: UUID = Field(..., description="User UUID who triggered execution")
    user: UserInfo | None = Field(None, description="User who triggered execution")
    created_at: datetime = Field(..., description="Creation timestamp")


class PaginationInfo(BaseModel):
    """Pagination information"""

    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Number of items per page")
    total: int = Field(..., description="Total number of items")
    total_pages: int = Field(..., description="Total number of pages")


class ExecutionListResponse(BaseModel):
    """Execution list response with pagination"""

    success: bool = Field(True, description="Success status")
    data: list[ExecutionSummary] = Field(..., description="List of executions")
    pagination: PaginationInfo = Field(..., description="Pagination information")


class ExecutionLogsResponse(BaseModel):
    """Execution logs response"""

    execution_id: UUID = Field(..., description="Execution UUID")
    logs: str | None = Field(None, description="Execution logs")
    status: str = Field(..., description="Current execution status")
    start_time: datetime | None = Field(None, description="Start timestamp")
    end_time: datetime | None = Field(None, description="End timestamp")


class CancelExecutionResponse(BaseModel):
    """Cancel execution response"""

    execution_id: UUID = Field(..., description="Execution UUID")
    success: bool = Field(..., description="Whether cancellation was successful")
    message: str = Field(..., description="Status message")


class MessageResponse(BaseModel):
    """Generic message response"""

    message: str = Field(..., description="Response message")


class BatchDeleteRequest(BaseModel):
    """Batch delete executions request"""

    execution_ids: list[UUID] = Field(
        ..., min_length=1, description="List of execution UUIDs to delete"
    )


class DeleteExecutionResponse(BaseModel):
    """Delete execution response"""

    success: bool = Field(..., description="Whether deletion was successful")
    message: str = Field(..., description="Status message")
    deleted_count: int = Field(..., description="Number of executions deleted")
