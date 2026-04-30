"""
AuditLog model for tracking system operations
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class AuditLog(Base):
    """
    AuditLog model for recording system operations.

    Tracks all significant operations including:
    - User authentication (login, logout)
    - CRUD operations on resources (devices, tasks, credentials, users)
    - Configuration changes
    - Task executions

    Attributes:
        id: Unique identifier (UUID)
        user_id: Foreign key to User who performed the action
        action: Action performed (e.g., "login", "create", "update", "delete")
        resource: Resource type affected (e.g., "device", "task", "user")
        resource_id: ID of the affected resource (optional)
        details: Additional details about the operation (JSON)
        ip_address: IP address of the client
        user_agent: User agent string of the client
        timestamp: Timestamp when action was performed

    Relationships:
        user: Many-to-one relationship with User
    """

    __tablename__ = "audit_logs"

    # Primary key
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    # Foreign key to User
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,  # Allow NULL for system actions
        index=True,
    )

    # Action information
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)

    resource: Mapped[str] = mapped_column(String(100), nullable=False, index=True)

    resource_id: Mapped[UUID | None] = mapped_column(nullable=True, index=True)

    # Additional details (JSON)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    # Client information
    ip_address: Mapped[str | None] = mapped_column(
        String(45),  # IPv6 max length
        nullable=True,
    )

    user_agent: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Timestamp
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    # Relationships
    user: Mapped[User | None] = relationship(
        "User", back_populates="audit_logs", lazy="raise_on_sql"
    )

    def __repr__(self) -> str:
        return (
            f"<AuditLog(id={self.id}, action={self.action}, "
            f"resource={self.resource}, timestamp={self.timestamp})>"
        )
