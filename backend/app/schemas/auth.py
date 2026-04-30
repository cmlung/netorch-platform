"""
Authentication schemas for request and response validation

Defines Pydantic models for authentication-related API endpoints.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator


# Request Schemas
class RegisterRequest(BaseModel):
    """User registration request"""

    username: str = Field(..., min_length=3, max_length=50, description="Unique username")
    email: EmailStr = Field(..., description="User email address")
    password: str = Field(..., min_length=8, max_length=100, description="User password")

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        """Validate username format"""
        if not v.isalnum() and "_" not in v and "-" not in v:
            raise ValueError(
                "Username must contain only alphanumeric characters, underscores, or hyphens"
            )
        return v


class LoginRequest(BaseModel):
    """User login request"""

    username: str = Field(..., description="Username or email")
    password: str = Field(..., description="User password")


class RefreshTokenRequest(BaseModel):
    """Token refresh request"""

    token: str | None = Field(None, description="Current JWT token to refresh")


class ForgotPasswordRequest(BaseModel):
    """Forgot password request"""

    email: EmailStr = Field(..., description="User email address")


class ResetPasswordRequest(BaseModel):
    """Reset password request"""

    token: str = Field(..., description="Password reset token")
    new_password: str = Field(..., min_length=8, max_length=100, description="New password")


class ChangePasswordRequest(BaseModel):
    """Change password request"""

    old_password: str = Field(..., description="Current password")
    new_password: str = Field(..., min_length=8, max_length=100, description="New password")


class UpdateProfileRequest(BaseModel):
    """Update user profile request"""

    username: str | None = Field(None, min_length=3, max_length=50, description="New username")
    email: EmailStr | None = Field(None, description="New email address")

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


# Response Schemas
class TokenResponse(BaseModel):
    """JWT token response"""

    access_token: str = Field(..., description="JWT access token")
    token_type: str = Field(default="bearer", description="Token type")
    expires_in: int = Field(..., description="Token expiration time in seconds")


class AuthUserResponse(BaseModel):
    """Auth user response with permissions — always use from_user() to construct."""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="User UUID")
    username: str = Field(..., description="Username")
    email: str = Field(..., description="Email address")
    is_active: bool = Field(..., description="Whether user is active")
    is_superuser: bool = Field(..., description="Whether user is superuser")
    created_at: datetime = Field(..., description="Account creation timestamp")
    last_login: datetime | None = Field(None, description="Last login timestamp")
    permissions: list[str] = Field(..., description="Flat permission strings (e.g., 'device:read')")

    @classmethod
    def from_user(cls, user) -> "AuthUserResponse":
        """Construct from a User ORM object with eager-loaded roles.permissions.

        Superusers get ["*"] sentinel; frontend interprets this as full access.
        """
        from app.core.rbac import get_user_permissions

        if user.is_superuser:
            permissions = ["*"]
        else:
            permissions = sorted(f"{r}:{a}" for r, a in get_user_permissions(user))

        return cls(
            id=user.id,
            username=user.username,
            email=user.email,
            is_active=user.is_active,
            is_superuser=user.is_superuser,
            created_at=user.created_at,
            last_login=user.last_login,
            permissions=permissions,
        )


class LoginResponse(BaseModel):
    """Login response with token and user info"""

    access_token: str = Field(..., description="JWT access token")
    token_type: str = Field(default="bearer", description="Token type")
    expires_in: int = Field(..., description="Token expiration time in seconds")
    user: AuthUserResponse = Field(..., description="User information with permissions")


class MessageResponse(BaseModel):
    """Generic message response"""

    message: str = Field(..., description="Response message")


# API Response Wrappers
class SuccessResponse(BaseModel):
    """Standard success response wrapper"""

    success: bool = Field(default=True, description="Operation success status")
    data: dict | None = Field(None, description="Response data")
    message: str | None = Field(None, description="Response message")


class ErrorResponse(BaseModel):
    """Standard error response wrapper"""

    success: bool = Field(default=False, description="Operation success status")
    error: dict = Field(..., description="Error details")
