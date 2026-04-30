"""
Script model for automation script management
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Script(Base):
    """
    Script model for managing automation scripts (Python, Ansible).

    Attributes:
        id: Unique identifier (UUID)
        name: Script name
        description: Script description
        script_type: Type of script (python, ansible, ios_command)
        content: The script content
        file_extension: File extension (.py, .yml, .yaml, .ios)
        tags: JSON field for tags
        is_public: Whether the script is public (visible to all users)
        created_by: User ID who created the script
        created_at: Timestamp when script was created
        updated_at: Timestamp when script was last updated

    Relationships:
        tasks: One-to-many relationship with Task
        creator: Many-to-one relationship with User (created_by)
    """

    __tablename__ = "scripts"

    # Primary key
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    # Script identification
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    script_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True, comment="Script type: python, ansible, ios_command"
    )

    # Script content
    content: Mapped[str] = mapped_column(Text, nullable=False, comment="The script content")

    file_extension: Mapped[str] = mapped_column(
        String(10), nullable=False, comment="File extension: .py, .yml, .yaml, .ios"
    )

    tags: Mapped[list | None] = mapped_column(
        JSON, nullable=True, default=list, comment="List of tags"
    )

    is_public: Mapped[bool] = mapped_column(
        default=False, nullable=False, comment="Whether the script is public"
    )

    # Ownership
    created_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    updated_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Optimistic locking
    version: Mapped[int] = mapped_column(
        Integer, default=1, nullable=False, comment="Optimistic locking version number"
    )

    # Relationships
    tasks: Mapped[list[Task]] = relationship("Task", back_populates="script", lazy="raise_on_sql")

    creator: Mapped[User] = relationship("User", foreign_keys=[created_by], lazy="raise_on_sql")

    updater: Mapped[User | None] = relationship(
        "User", foreign_keys=[updated_by], lazy="raise_on_sql"
    )

    versions: Mapped[list[ScriptVersion]] = relationship(
        "ScriptVersion", back_populates="script", cascade="all, delete-orphan", lazy="raise_on_sql"
    )

    def __repr__(self) -> str:
        return f"<Script(id={self.id}, name={self.name}, type={self.script_type})>"


class ScriptVersion(Base):
    """
    ScriptVersion model for tracking script history.

    Attributes:
        id: Unique identifier (UUID)
        script_id: Foreign key to Script
        version_number: Version number (incrementing)
        content: Immutable script content
        change_message: Description of changes
        created_by: User ID who created this version
        created_at: Timestamp when version was created
    """

    __tablename__ = "script_versions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    script_id: Mapped[UUID] = mapped_column(
        ForeignKey("scripts.id", ondelete="CASCADE"), nullable=False, index=True
    )

    version_number: Mapped[int] = mapped_column(Integer, nullable=False)

    content: Mapped[str] = mapped_column(
        Text, nullable=False, comment="Immutable script content snapshot"
    )

    change_message: Mapped[str | None] = mapped_column(
        String(255), nullable=True, comment="Commit message"
    )

    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    script: Mapped[Script] = relationship("Script", back_populates="versions", lazy="raise_on_sql")

    creator: Mapped[User] = relationship("User", foreign_keys=[created_by], lazy="raise_on_sql")

    __table_args__ = (UniqueConstraint("script_id", "version_number", name="uq_script_version"),)

    def __repr__(self) -> str:
        return f"<ScriptVersion(script_id={self.script_id}, version={self.version_number})>"
