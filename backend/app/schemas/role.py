"""
Role management schemas for request and response validation

Defines Pydantic models for role management API endpoints.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


# Request Schemas
class CreateRoleRequest(BaseModel):
    """Create role request"""

    name: str = Field(..., min_length=1, max_length=100, description="Unique role name")
    description: str | None = Field(None, max_length=500, description="Role description")


class UpdateRoleRequest(BaseModel):
    """Update role request"""

    name: str | None = Field(None, min_length=1, max_length=100, description="New role name")
    description: str | None = Field(None, max_length=500, description="New role description")


class AssignPermissionsRequest(BaseModel):
    """Assign permissions to role request"""

    permission_ids: list[UUID] = Field(..., description="List of permission UUIDs to assign")


# Response Schemas
class PermissionResponse(BaseModel):
    """Permission information response"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="Permission UUID")
    resource: str = Field(..., description="Resource type")
    action: str = Field(..., description="Action type")
    description: str | None = Field(None, description="Permission description")


class RoleResponse(BaseModel):
    """Role information response"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="Role UUID")
    name: str = Field(..., description="Role name")
    description: str | None = Field(None, description="Role description")
    created_at: datetime = Field(..., description="Role creation timestamp")


class RoleWithPermissionsResponse(BaseModel):
    """Role information with permissions"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="Role UUID")
    name: str = Field(..., description="Role name")
    description: str | None = Field(None, description="Role description")
    created_at: datetime = Field(..., description="Role creation timestamp")
    permissions: list[PermissionResponse] = Field(
        default_factory=list, description="Role permissions"
    )


class RoleListResponse(BaseModel):
    """Role list response with pagination"""

    roles: list[RoleWithPermissionsResponse] = Field(..., description="List of roles")
    total: int = Field(..., description="Total number of roles")
    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Number of items per page")
    total_pages: int = Field(..., description="Total number of pages")


class MessageResponse(BaseModel):
    """Generic message response"""

    message: str = Field(..., description="Response message")
