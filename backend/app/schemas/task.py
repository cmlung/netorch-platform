"""
Task management schemas for request and response validation

Defines Pydantic models for task management API endpoints.
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.script import ScriptResponse, ScriptVersionResponse
from app.schemas.user import UserResponse


# Request Schemas
class CreateTaskRequest(BaseModel):
    """Create task request"""

    name: str = Field(..., min_length=1, max_length=255, description="Task name")
    task_type: str = Field(..., description="Task type: ansible, python, or ios_command")
    script_content: str | None = Field(None, description="Script or playbook content")
    script_id: UUID | None = Field(None, description="Script Library ID")
    parameters: dict | None = Field(None, description="Task parameters as key-value pairs")
    timeout: int = Field(
        default=3600, ge=1, le=86400, description="Execution timeout in seconds (1-86400)"
    )
    retry_policy: dict | None = Field(
        None, description="Retry configuration: max_retries, retry_interval"
    )
    rollback_script: str | None = Field(None, description="Optional rollback script content")
    device_ids: list[UUID] | None = Field(None, description="List of device UUIDs to target")
    group_ids: list[UUID] | None = Field(None, description="List of device group UUIDs to target")
    credential_id: UUID | None = Field(None, description="Default credential ID for this task")
    target_device_types: list[str] | None = Field(
        None, description="Device type filter for targets"
    )

    @field_validator("target_device_types")
    @classmethod
    def normalize_empty_device_types(cls, v: list[str] | None) -> list[str] | None:
        """Normalize empty list to None (no filter)"""
        return v or None

    @field_validator("task_type")
    @classmethod
    def validate_task_type(cls, v: str) -> str:
        """Validate task type"""
        from pydantic_core import PydanticCustomError

        valid_types = ("ansible", "python", "ios_command")
        if v.lower() not in valid_types:
            raise PydanticCustomError(
                "invalid_task_type",
                f"Task type must be one of: {', '.join(valid_types)}",
                {"valid_types": valid_types, "provided": v},
            )
        return v.lower()

    @field_validator("retry_policy")
    @classmethod
    def validate_retry_policy(cls, v: dict | None) -> dict | None:
        """Validate retry policy structure"""
        if v is None:
            return v

        if not isinstance(v, dict):
            raise ValueError("Retry policy must be a dictionary")

        # Validate max_retries
        if "max_retries" in v:
            max_retries = v["max_retries"]
            if not isinstance(max_retries, int) or max_retries < 0:
                raise ValueError("max_retries must be a non-negative integer")

        # Validate retry_interval
        if "retry_interval" in v:
            retry_interval = v["retry_interval"]
            if not isinstance(retry_interval, int | float) or retry_interval < 0:
                raise ValueError("retry_interval must be a non-negative number")

        return v

    @model_validator(mode="after")
    def validate_script_source(self) -> "CreateTaskRequest":
        """Ensure either script_content or script_id is provided"""
        if not self.script_content and not self.script_id:
            raise ValueError("Either script_content or script_id must be provided")
        return self


class UpdateTaskRequest(BaseModel):
    """Update task request"""

    name: str | None = Field(None, min_length=1, max_length=255, description="New task name")
    task_type: str | None = Field(None, description="New task type")
    script_content: str | None = Field(None, description="New script content")
    script_id: UUID | None = Field(None, description="New script ID")
    parameters: dict | None = Field(None, description="New parameters")
    timeout: int | None = Field(None, ge=1, le=86400, description="New timeout in seconds")
    retry_policy: dict | None = Field(None, description="New retry policy")
    rollback_script: str | None = Field(None, description="New rollback script")
    device_ids: list[UUID] | None = Field(None, description="New list of device UUIDs")
    group_ids: list[UUID] | None = Field(None, description="New list of group UUIDs")
    credential_id: UUID | None = Field(None, description="New default credential ID")
    target_device_types: list[str] | None = Field(
        None, description="Device type filter ([] = clear)"
    )

    @field_validator("task_type")
    @classmethod
    def validate_task_type(cls, v: str | None) -> str | None:
        """Validate task type"""
        if v is None:
            return v
        valid_types = ("ansible", "python", "ios_command")
        if v.lower() not in valid_types:
            raise ValueError(f"Task type must be one of: {', '.join(valid_types)}")
        return v.lower()

    @field_validator("retry_policy")
    @classmethod
    def validate_retry_policy(cls, v: dict | None) -> dict | None:
        """Validate retry policy structure"""
        if v is None:
            return v

        if not isinstance(v, dict):
            raise ValueError("Retry policy must be a dictionary")

        # Validate max_retries
        if "max_retries" in v:
            max_retries = v["max_retries"]
            if not isinstance(max_retries, int) or max_retries < 0:
                raise ValueError("max_retries must be a non-negative integer")

        # Validate retry_interval
        if "retry_interval" in v:
            retry_interval = v["retry_interval"]
            if not isinstance(retry_interval, int | float) or retry_interval < 0:
                raise ValueError("retry_interval must be a non-negative number")

        return v


class ExecuteTaskRequest(BaseModel):
    """Execute task request"""

    device_ids: list[UUID] | None = Field(None, description="Override device UUIDs to execute on")
    group_ids: list[UUID] | None = Field(None, description="Override group UUIDs to execute on")
    credential_id: UUID | None = Field(
        None, description="Optional credential ID to use for execution"
    )
    auto_backup: bool = Field(
        False, description="Automatically backup device configuration after execution"
    )


# Response Schemas
class SimpleDeviceResponse(BaseModel):
    """Simplified device information for task response"""

    model_config = {"from_attributes": True}

    id: UUID
    hostname: str
    ip_address: str
    device_type: str


class SimpleGroupResponse(BaseModel):
    """Simplified group information for task response"""

    model_config = {"from_attributes": True}

    id: UUID
    name: str
    description: str | None = None
    device_count: int | None = None


class SimpleCredentialResponse(BaseModel):
    """Simplified credential information for task response"""

    model_config = {"from_attributes": True}

    id: UUID
    name: str
    credential_type: str


class TaskResponse(BaseModel):
    """Task information response"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="Task UUID")
    name: str = Field(..., description="Task name")
    task_type: str = Field(..., description="Task type")
    script_content: str = Field(..., description="Script or playbook content")
    script_id: UUID | None = Field(None, description="Script Library ID")
    script: Optional["ScriptResponse"] = Field(None, description="Script details")
    parameters: dict | None = Field(None, description="Task parameters")
    timeout: int = Field(..., description="Execution timeout in seconds")
    retry_policy: dict | None = Field(None, description="Retry configuration")
    rollback_script: str | None = Field(None, description="Rollback script content")
    created_by: UUID = Field(..., description="Creator user UUID")
    created_at: datetime = Field(..., description="Task creation timestamp")
    updated_at: datetime = Field(..., description="Task last update timestamp")
    credential_id: UUID | None = Field(None, description="Default credential ID")
    credential: SimpleCredentialResponse | None = Field(
        None, description="Default credential details"
    )
    target_device_types: list[str] | None = Field(
        None, description="Device type filter"
    )

    # Target information
    devices: list[SimpleDeviceResponse] = Field(
        default_factory=list, description="List of target devices"
    )
    groups: list[SimpleGroupResponse] = Field(
        default_factory=list, description="List of target groups"
    )


class PaginationInfo(BaseModel):
    """Pagination information"""

    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Number of items per page")
    total: int = Field(..., description="Total number of items")
    total_pages: int = Field(..., description="Total number of pages")


class TaskListResponse(BaseModel):
    """Task list response with pagination"""

    success: bool = Field(True, description="Success status")
    data: list[TaskResponse] = Field(..., description="List of tasks")
    pagination: PaginationInfo = Field(..., description="Pagination information")


class DeviceTargetResponse(BaseModel):
    """Device target information"""

    id: UUID = Field(..., description="Device UUID")
    hostname: str = Field(..., description="Device hostname")
    ip_address: str = Field(..., description="Device IP address")
    device_type: str = Field(..., description="Device type")
    source: str = Field(..., description="Source: 'direct' or group name")


class TaskTargetsResponse(BaseModel):
    """Task targets response"""

    task_id: UUID = Field(..., description="Task UUID")
    task_name: str = Field(..., description="Task name")
    direct_devices: list[DeviceTargetResponse] = Field(..., description="Directly assigned devices")
    group_devices: list[DeviceTargetResponse] = Field(..., description="Devices from groups")
    total_devices: int = Field(..., description="Total number of target devices")


class ExecuteTaskResponse(BaseModel):
    """Execute task response"""

    task_id: UUID = Field(..., description="Task UUID")
    execution_count: int = Field(..., description="Number of executions created")
    execution_ids: list[str] = Field(..., description="Execution IDs for tracking status")
    celery_task_ids: list[str] = Field(..., description="Celery task IDs for tracking")
    run_id: UUID = Field(..., description="Execution run UUID")
    message: str = Field(..., description="Execution status message")
    resolved_devices: list[SimpleDeviceResponse] = Field(
        default_factory=list,
        description="Resolved target devices used for this execution",
    )


class MessageResponse(BaseModel):
    """Generic message response"""

    message: str = Field(..., description="Response message")


class TaskVersionResponse(BaseModel):
    """Schema for task version response"""

    id: UUID
    task_id: UUID
    version_number: int
    configuration: dict
    script_version_id: UUID | None = None
    script_version: ScriptVersionResponse | None = None
    created_by: UUID | None = None
    created_at: datetime
    creator: UserResponse | None = None


# Resolve Preview schemas
class ResolvePreviewRequest(BaseModel):
    """Stateless resolve-preview request (PRD design)"""

    device_ids: list[str] = []
    group_ids: list[str] = []
    device_types: list[str] = []
    include_devices: bool = False
    page: int = 1
    page_size: int = 50


class ResolvedExecutionDevice(BaseModel):
    """A single resolved execution target device"""

    id: UUID
    hostname: str
    ip_address: str
    device_type: str
    source: str


class ResolvePreviewResponse(BaseModel):
    """Stateless resolve-preview response (PRD design)"""

    total: int
    vendor_breakdown: dict[str, int]
    devices: list[ResolvedExecutionDevice] = []
    page: int = 1
    page_size: int = 50
