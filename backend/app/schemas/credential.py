"""
Credential schemas for API requests and responses
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


# Request Schemas
class CreateCredentialRequest(BaseModel):
    """Create credential request"""

    name: str = Field(..., description="Descriptive name for the credential")
    credential_type: str = Field(
        ..., description="Type of credential (ssh_password, ssh_key, api_token, username_password)"
    )
    username: str | None = Field(None, description="Username for authentication")
    password: str | None = Field(None, description="Plain text password (will be encrypted)")
    ssh_key: str | None = Field(None, description="Plain text SSH private key (will be encrypted)")
    api_token: str | None = Field(None, description="Plain text API token (will be encrypted)")
    metadata: dict | None = Field(None, description="Additional credential information")


class UpdateCredentialRequest(BaseModel):
    """Update credential request"""

    name: str | None = Field(None, description="New name")
    credential_type: str | None = Field(None, description="New credential type")
    username: str | None = Field(None, description="New username")
    password: str | None = Field(None, description="New plain text password (will be encrypted)")
    ssh_key: str | None = Field(None, description="New plain text SSH key (will be encrypted)")
    api_token: str | None = Field(None, description="New plain text API token (will be encrypted)")
    metadata: dict | None = Field(None, description="New metadata")


# Response Schemas
class CredentialResponse(BaseModel):
    """Credential information response with masked sensitive data"""

    id: UUID
    name: str
    credential_type: str
    username: str | None = None
    password: str | None = None  # Will be masked as "********"
    ssh_key: str | None = None  # Will be masked as "********"
    api_token: str | None = None  # Will be masked as "********"
    metadata: dict | None = Field(None, validation_alias="credential_metadata")
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True, "populate_by_name": True}


class CredentialListResponse(BaseModel):
    """Credential list response with pagination"""

    credentials: list[CredentialResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class MessageResponse(BaseModel):
    """Generic message response"""

    message: str
