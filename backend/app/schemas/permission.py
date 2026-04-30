"""
Permission management schemas for request and response validation

Defines Pydantic models for permission management API endpoints.
"""

from uuid import UUID

from pydantic import BaseModel, Field


# Request Schemas
class CreatePermissionRequest(BaseModel):
    """Create permission request"""

    resource: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Resource type (e.g., 'device', 'task', 'user')",
    )
    action: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Action type (e.g., 'create', 'read', 'update', 'delete')",
    )
    description: str | None = Field(None, max_length=500, description="Permission description")


class UpdatePermissionRequest(BaseModel):
    """Update permission request"""

    resource: str | None = Field(
        None, min_length=1, max_length=100, description="New resource type"
    )
    action: str | None = Field(None, min_length=1, max_length=100, description="New action type")
    description: str | None = Field(None, max_length=500, description="New permission description")


# Response Schemas
class PermissionResponse(BaseModel):
    """Permission information response"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="Permission UUID")
    resource: str = Field(..., description="Resource type")
    action: str = Field(..., description="Action type")
    description: str | None = Field(None, description="Permission description")


class PermissionListResponse(BaseModel):
    """Permission list response with pagination"""

    permissions: list[PermissionResponse] = Field(..., description="List of permissions")
    total: int = Field(..., description="Total number of permissions")
    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Number of items per page")
    total_pages: int = Field(..., description="Total number of pages")


class MessageResponse(BaseModel):
    """Generic message response"""

    message: str = Field(..., description="Response message")
