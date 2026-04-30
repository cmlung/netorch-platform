"""
Audit Log Schemas

Pydantic schemas for audit log API requests and responses.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


# Response Schemas
class AuditLogResponse(BaseModel):
    """Audit log information response"""

    id: UUID
    user_id: UUID | None = None
    username: str | None = None
    action: str
    resource: str
    resource_id: UUID | None = None
    details: dict[str, Any] | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    timestamp: datetime

    model_config = {"from_attributes": True}


class AuditLogListResponse(BaseModel):
    """Audit log list response with pagination"""

    logs: list[AuditLogResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class MessageResponse(BaseModel):
    """Generic message response"""

    message: str
