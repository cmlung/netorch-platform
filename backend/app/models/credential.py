"""
Credential model for storing device authentication credentials
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    ForeignKey,
    LargeBinary,
    String,
    Table,
    func,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class CredentialSource(StrEnum):
    """Credential source types for get_available_credentials."""

    DIRECT = "direct"
    INHERITED = "inherited"
    EXCLUDED = "excluded"


# Association table for Device-Credential many-to-many relationship
device_credentials = Table(
    "device_credentials",
    Base.metadata,
    Column("device_id", ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True),
    Column("credential_id", ForeignKey("credentials.id", ondelete="CASCADE"), primary_key=True),
)

# Association table for excluded inherited credentials per device
device_excluded_credentials = Table(
    "device_excluded_credentials",
    Base.metadata,
    Column("device_id", ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True),
    Column("credential_id", ForeignKey("credentials.id", ondelete="CASCADE"), primary_key=True),
    Column("reason", String(500), nullable=True),
    Column("created_by", ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)


async def get_excluded_credential_map(
    session: AsyncSession, device_id: UUID
) -> dict[UUID, str | None]:
    """Get excluded credential IDs with reasons for a device.

    Shared utility used by DeviceService, execution_tasks, and config_tasks
    to avoid duplicating the same query in multiple places.

    Returns:
        Dict mapping credential_id → reason (or None).
        Use .keys() when only IDs are needed.
    """
    result = await session.execute(
        select(
            device_excluded_credentials.c.credential_id,
            device_excluded_credentials.c.reason,
        ).where(device_excluded_credentials.c.device_id == device_id)
    )
    rows = result.fetchall()
    return {row.credential_id: row.reason for row in rows}


async def get_excluded_credential_ids(session: AsyncSession, device_id: UUID) -> set[UUID]:
    """Get the set of excluded credential IDs for a device.

    Convenience wrapper around get_excluded_credential_map().
    """
    return set((await get_excluded_credential_map(session, device_id)).keys())


class Credential(Base):
    """
    Credential model for storing encrypted device authentication credentials.

    Supports multiple credential types:
    - ssh_password: SSH username/password authentication
    - ssh_key: SSH key-based authentication
    - api_token: API token authentication
    - username_password: Generic username/password pairs

    All sensitive data (passwords, keys, tokens) are encrypted using Fernet
    symmetric encryption before storage.

    Attributes:
        id: Unique identifier (UUID)
        name: Descriptive name for the credential
        credential_type: Type of credential (ssh_password, ssh_key, api_token, etc.)
        username: Username for authentication (optional)
        encrypted_password: Fernet-encrypted password (optional)
        encrypted_ssh_key: Fernet-encrypted SSH private key (optional)
        encrypted_api_token: Fernet-encrypted API token (optional)
        metadata: JSON field for additional credential information
        created_at: Timestamp when credential was created
        updated_at: Timestamp when credential was last updated

    Relationships:
        devices: Many-to-many relationship with Device
    """

    __tablename__ = "credentials"

    # Primary key
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    # Credential identification
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    credential_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Type: ssh_password, ssh_key, api_token, username_password, etc.",
    )

    # Authentication data
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Encrypted sensitive data (stored as bytes)
    encrypted_password: Mapped[bytes | None] = mapped_column(
        LargeBinary, nullable=True, comment="Fernet-encrypted password"
    )

    encrypted_ssh_key: Mapped[bytes | None] = mapped_column(
        LargeBinary, nullable=True, comment="Fernet-encrypted SSH private key"
    )

    encrypted_api_token: Mapped[bytes | None] = mapped_column(
        LargeBinary, nullable=True, comment="Fernet-encrypted API token"
    )

    # Additional metadata
    credential_metadata: Mapped[dict | None] = mapped_column(
        "metadata",  # Column name in database
        JSON,
        nullable=True,
        comment="Additional credential information",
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
        "Device", secondary="device_credentials", back_populates="credentials", lazy="raise_on_sql"
    )

    groups: Mapped[list[DeviceGroup]] = relationship(
        "DeviceGroup",
        secondary="group_credentials",
        back_populates="credentials",
        lazy="raise_on_sql",
    )

    def __repr__(self) -> str:
        return f"<Credential(id={self.id}, name={self.name}, type={self.credential_type})>"
