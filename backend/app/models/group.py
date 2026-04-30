"""
DeviceGroup model for grouping network devices
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, Column, DateTime, ForeignKey, String, Table, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

# Association table for Device-DeviceGroup many-to-many relationship
device_group_members = Table(
    "device_group_members",
    Base.metadata,
    Column("device_id", ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True),
    Column("group_id", ForeignKey("device_groups.id", ondelete="CASCADE"), primary_key=True),
)

# Association table for DeviceGroup-Credential many-to-many relationship
group_credentials = Table(
    "group_credentials",
    Base.metadata,
    Column("group_id", ForeignKey("device_groups.id", ondelete="CASCADE"), primary_key=True),
    Column("credential_id", ForeignKey("credentials.id", ondelete="CASCADE"), primary_key=True),
)


class DeviceGroup(Base):
    """
    DeviceGroup model for organizing devices into logical groups.

    Attributes:
        id: Unique identifier (UUID)
        name: Unique group name
        description: Optional description of the group
        created_at: Timestamp when group was created
        updated_at: Timestamp when group was last updated

    Relationships:
        devices: Many-to-many relationship with Device
        tasks: Many-to-many relationship with Task (will be added when Task model is created)
    """

    __tablename__ = "device_groups"

    # Primary key
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    # Group information
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)

    description: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    variables: Mapped[dict | None] = mapped_column(
        JSON, default={}, nullable=True, server_default=text("'{}'::json")
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    devices: Mapped[list[Device]] = relationship(
        "Device", secondary="device_group_members", back_populates="groups", lazy="raise_on_sql"
    )

    credentials: Mapped[list[Credential]] = relationship(
        "Credential", secondary="group_credentials", back_populates="groups", lazy="raise_on_sql"
    )

    tasks: Mapped[list[Task]] = relationship(
        "Task", secondary="task_groups", back_populates="groups", lazy="raise_on_sql"
    )

    def __repr__(self) -> str:
        return f"<DeviceGroup(id={self.id}, name={self.name})>"
