"""
Device model for network device management
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Device(Base):
    """
    Device model for managing network devices.

    Attributes:
        id: Unique identifier (UUID)
        hostname: Device hostname
        ip_address: Device IP address
        device_type: Type of device (cisco, arista, meraki, etc.)
        vendor: Device vendor name
        location: Physical location of device
        tags: JSON field for flexible tagging
        metadata: JSON field for additional device information
        is_active: Whether the device is active
        created_at: Timestamp when device was created
        updated_at: Timestamp when device was last updated

    Relationships:
        credentials: Many-to-many relationship with Credential
        groups: Many-to-many relationship with DeviceGroup
        executions: One-to-many relationship with Execution
    """

    __tablename__ = "devices"

    # Primary key
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    # Device identification
    hostname: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    ip_address: Mapped[str] = mapped_column(
        String(255),  # Support IPv4, IPv6, or FQDN hostname
        nullable=False,
        index=True,
        comment="Device IP address (IPv4/IPv6) or hostname (FQDN)",
    )

    device_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Device type: cisco, arista, meraki, infoblox, mist, solarwinds, bind, etc.",
    )

    vendor: Mapped[str] = mapped_column(String(100), nullable=False, index=True)

    # Device location and metadata
    location: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)

    tags: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
        comment="Dictionary of tags for device categorization (key-value pairs)",
    )

    device_metadata: Mapped[dict | None] = mapped_column(
        "metadata",  # Column name in database
        JSONB,
        nullable=True,
        comment="Additional device information",
    )

    site_id: Mapped[str | None] = mapped_column(
        String(20), nullable=True, index=True, comment="Site ID for grouping (e.g., ABCD)"
    )

    solarwinds_node_id: Mapped[int | None] = mapped_column(
        Integer, nullable=True, index=True, comment="SolarWinds Node ID for reconciliation"
    )

    solarwinds_source_id: Mapped[str | None] = mapped_column(
        String(50), nullable=True, index=True, comment="SolarWinds Source ID"
    )

    region: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
        index=True,
        comment="Region from SolarWinds custom property (e.g., AP, EMEA, CHINA)",
    )

    # Sync tracking fields
    sync_version: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
        nullable=False,
        comment="Incremented on each sync update for optimistic locking",
    )

    last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
        comment="Timestamp of last successful sync from external source",
    )

    # Device status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Backup status tracking
    last_backup_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
        comment="Timestamp of last backup attempt",
    )

    last_backup_status: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
        index=True,
        comment="Last backup status: success, failed",
    )

    last_backup_error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Error message from last failed backup",
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships (will be fully defined after other models are created)
    credentials: Mapped[list[Credential]] = relationship(
        "Credential", secondary="device_credentials", back_populates="devices", lazy="raise_on_sql"
    )

    groups: Mapped[list[DeviceGroup]] = relationship(
        "DeviceGroup",
        secondary="device_group_members",
        back_populates="devices",
        lazy="raise_on_sql",
    )

    tasks: Mapped[list[Task]] = relationship(
        "Task", secondary="task_devices", back_populates="devices", lazy="raise_on_sql"
    )

    executions: Mapped[list[Execution]] = relationship(
        "Execution", back_populates="device", lazy="raise_on_sql"
    )

    configs: Mapped[list[DeviceConfig]] = relationship(
        "DeviceConfig", back_populates="device", cascade="all, delete-orphan", lazy="raise_on_sql"
    )

    config_chunks: Mapped[list[ConfigChunk]] = relationship(
        "ConfigChunk", back_populates="device", cascade="all, delete-orphan", lazy="raise_on_sql"
    )

    def __repr__(self) -> str:
        return (
            f"<Device(id={self.id}, hostname={self.hostname}, "
            f"ip={self.ip_address}, type={self.device_type})>"
        )


class DeviceConfig(Base):
    """
    DeviceConfig model for storing device configuration backups.

    Attributes:
        id: Unique identifier (UUID)
        device_id: Foreign key to Device
        content: Configuration content
        config_hash: Hash of content for quick comparison
        created_at: Timestamp when backup was taken
    """

    __tablename__ = "device_configs"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    device_id: Mapped[UUID] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True
    )

    content: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="Full configuration content"
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="success",  # Default to success for existing records
        nullable=False,
        comment="Backup status: pending, success, failed, unchanged",
    )

    error_message: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="Error message if backup failed"
    )

    config_hash: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True, comment="SHA256 hash of content"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    # Relationships
    device: Mapped[Device] = relationship("Device", back_populates="configs", lazy="raise_on_sql")

    chunks: Mapped[list[ConfigChunk]] = relationship(
        "ConfigChunk",
        back_populates="device_config",
        cascade="all, delete-orphan",
        lazy="raise_on_sql",
    )

    def __repr__(self) -> str:
        return f"<DeviceConfig(device_id={self.device_id}, created_at={self.created_at})>"
