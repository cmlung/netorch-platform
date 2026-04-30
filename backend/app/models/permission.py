"""
Permission model for RBAC (Role-Based Access Control)
"""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Permission(Base):
    """
    Permission model for defining access rights.

    A permission defines what action can be performed on what resource.
    For example: ("device", "read"), ("task", "create"), ("user", "delete")

    Attributes:
        id: Unique identifier (UUID)
        resource: Resource type (e.g., "device", "task", "user")
        action: Action type (e.g., "create", "read", "update", "delete")
        description: Optional description of the permission

    Relationships:
        roles: Many-to-many relationship with Role
    """

    __tablename__ = "permissions"

    # Primary key
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    # Permission definition
    resource: Mapped[str] = mapped_column(String(100), nullable=False, index=True)

    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)

    description: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Relationships
    roles: Mapped[list[Role]] = relationship(
        "Role", secondary="role_permissions", back_populates="permissions", lazy="raise_on_sql"
    )

    # Unique constraint on (resource, action)
    __table_args__ = (UniqueConstraint("resource", "action", name="uq_permission_resource_action"),)

    def __repr__(self) -> str:
        return f"<Permission(id={self.id}, resource={self.resource}, action={self.action})>"
