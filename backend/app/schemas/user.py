"""
User management schemas for request and response validation

Defines Pydantic models for user management API endpoints.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator


# Request Schemas
class CreateUserRequest(BaseModel):
    """Create user request"""

    username: str = Field(..., min_length=3, max_length=50, description="Unique username")
    email: EmailStr = Field(..., description="User email address")
    password: str = Field(..., min_length=8, max_length=100, description="User password")
    is_active: bool = Field(default=True, description="Whether user is active")
    is_superuser: bool | None = Field(
        default=None, description="Whether user is superuser (only settable by superusers)"
    )

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        """Validate username format"""
        if not v.isalnum() and "_" not in v and "-" not in v:
            raise ValueError(
                "Username must contain only alphanumeric characters, underscores, or hyphens"
            )
        return v


class UpdateUserRequest(BaseModel):
    """Update user request"""

    username: str | None = Field(None, min_length=3, max_length=50, description="New username")
    email: EmailStr | None = Field(None, description="New email address")
    is_active: bool | None = Field(None, description="Whether user is active")
    is_superuser: bool | None = Field(None, description="Whether user is superuser")

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str | None) -> str | None:
        """Validate username format"""
        if v is not None:
            if not v.isalnum() and "_" not in v and "-" not in v:
                raise ValueError(
                    "Username must contain only alphanumeric characters, underscores, or hyphens"
                )
        return v


class AssignRolesRequest(BaseModel):
    """Assign roles to user request"""

    role_ids: list[UUID] = Field(..., description="List of role UUIDs to assign")


# Response Schemas
class UserResponse(BaseModel):
    """User information response"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="User UUID")
    username: str = Field(..., description="Username")
    email: str = Field(..., description="Email address")
    is_active: bool = Field(..., description="Whether user is active")
    is_superuser: bool = Field(..., description="Whether user is superuser")
    created_at: datetime = Field(..., description="Account creation timestamp")
    last_login: datetime | None = Field(None, description="Last login timestamp")


class RoleResponse(BaseModel):
    """Role information response"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="Role UUID")
    name: str = Field(..., description="Role name")
    description: str | None = Field(None, description="Role description")
    created_at: datetime = Field(..., description="Role creation timestamp")


class UserWithRolesResponse(BaseModel):
    """User information with roles"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="User UUID")
    username: str = Field(..., description="Username")
    email: str = Field(..., description="Email address")
    is_active: bool = Field(..., description="Whether user is active")
    is_superuser: bool = Field(..., description="Whether user is superuser")
    created_at: datetime = Field(..., description="Account creation timestamp")
    last_login: datetime | None = Field(None, description="Last login timestamp")
    roles: list[RoleResponse] = Field(default_factory=list, description="User roles")


class UserListResponse(BaseModel):
    """User list response with pagination"""

    users: list[UserWithRolesResponse] = Field(..., description="List of users")
    total: int = Field(..., description="Total number of users")
    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Number of items per page")
    total_pages: int = Field(..., description="Total number of pages")


class MessageResponse(BaseModel):
    """Generic message response"""

    message: str = Field(..., description="Response message")
