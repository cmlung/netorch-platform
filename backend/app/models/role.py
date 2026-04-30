"""
Role model for RBAC (Role-Based Access Control)
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Column, DateTime, ForeignKey, String, Table, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

# Many-to-many association table for User and Role
user_roles = Table(
    "user_roles",
    Base.metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("assigned_at", DateTime(timezone=True), server_default=func.now()),
)


# Many-to-many association table for Role and Permission
role_permissions = Table(
    "role_permissions",
    Base.metadata,
    Column("role_id", ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
    Column("assigned_at", DateTime(timezone=True), server_default=func.now()),
)


class Role(Base):
    """
    Role model for grouping permissions.

    Attributes:
        id: Unique identifier (UUID)
        name: Unique role name (e.g., "admin", "operator", "viewer")
        description: Optional description of the role
        created_at: Timestamp when role was created

    Relationships:
        users: Many-to-many relationship with User
        permissions: Many-to-many relationship with Permission
    """

    __tablename__ = "roles"

    # Primary key
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    # Role information
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)

    description: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    users: Mapped[list[User]] = relationship(
        "User", secondary=user_roles, back_populates="roles", lazy="raise_on_sql"
    )

    permissions: Mapped[list[Permission]] = relationship(
        "Permission", secondary=role_permissions, back_populates="roles", lazy="raise_on_sql"
    )

    def __repr__(self) -> str:
        return f"<Role(id={self.id}, name={self.name})>"
