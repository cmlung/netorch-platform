"""
Script schemas
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.user import UserResponse


class ScriptBase(BaseModel):
    """Base script schema"""

    name: str = Field(..., min_length=1, max_length=255, description="Script name")
    description: str | None = Field(None, description="Script description")
    script_type: str = Field(
        ...,
        pattern="^(python|ansible|ios_command)$",
        description="Script type (python/ansible/ios_command)",
    )
    content: str = Field(..., min_length=1, description="Script content")
    # For creation: only allow new extensions (.conf, .cfg, .txt for ios_command)
    file_extension: str = Field(
        ..., pattern=r"^(\.py|\.yml|\.yaml|\.conf|\.cfg|\.txt)$", description="File extension"
    )
    tags: list[str] = Field(default_factory=list, description="List of tags")
    is_public: bool = Field(True, description="Whether the script is public")


class ScriptResponseBase(BaseModel):
    """Base schema for script responses - allows legacy .ios extension for backward compatibility"""

    name: str = Field(..., min_length=1, max_length=255, description="Script name")
    description: str | None = Field(None, description="Script description")
    script_type: str = Field(
        ..., pattern="^(python|ansible|ios_command)$", description="Script type"
    )
    content: str = Field(..., min_length=1, description="Script content")
    # For responses: also allow legacy .ios extension for backward compatibility
    file_extension: str = Field(
        ..., pattern=r"^(\.py|\.yml|\.yaml|\.conf|\.cfg|\.txt|\.ios)$", description="File extension"
    )
    tags: list[str] = Field(default_factory=list, description="List of tags")
    is_public: bool = Field(True, description="Whether the script is public")


class ScriptCreate(ScriptBase):
    """Schema for creating a script"""

    pass


class ScriptUpdate(BaseModel):
    """Schema for updating a script"""

    name: str | None = Field(None, min_length=1, max_length=255)
    description: str | None = None
    content: str | None = Field(None, min_length=1)
    tags: list[str] | None = None
    is_public: bool | None = None
    change_message: str | None = Field(None, description="Commit message for version tracking")
    expected_version: int = Field(..., description="Expected version for optimistic locking")


class ScriptResponse(ScriptResponseBase):
    """Schema for script response - uses ScriptResponseBase for backward compatibility with .ios"""

    id: UUID
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    version: int = Field(default=1, description="Optimistic locking version number")
    creator: UserResponse | None = None
    updater: UserResponse | None = None

    model_config = ConfigDict(from_attributes=True)


class Pagination(BaseModel):
    """Pagination info"""

    page: int
    page_size: int
    total: int
    total_pages: int


class ScriptListResponse(BaseModel):
    """Schema for paginated script list response"""

    success: bool = True
    data: list[ScriptResponse]
    pagination: Pagination


class ScriptVersionResponse(BaseModel):
    """Schema for script version response"""

    id: UUID
    script_id: UUID
    version_number: int
    content: str
    change_message: str | None
    created_by: UUID | None
    created_at: datetime
    creator: UserResponse | None = None

    model_config = ConfigDict(from_attributes=True)
