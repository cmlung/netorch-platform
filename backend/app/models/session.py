"""
UserSession model for managing user login sessions
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class UserSession(Base):
    """
    UserSession model for tracking user login sessions.

    Each session represents a user login with a JWT token.
    Sessions are used for token validation and revocation.

    Attributes:
        id: Unique identifier (UUID)
        user_id: Foreign key to User
        token: JWT token string (unique)
        expires_at: Timestamp when token expires
        ip_address: IP address of the client
        user_agent: User agent string of the client
        created_at: Timestamp when session was created

    Relationships:
        user: Many-to-one relationship with User
    """

    __tablename__ = "user_sessions"

    # Primary key
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    # Foreign key to User
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Session information
    token: Mapped[str] = mapped_column(String(500), unique=True, nullable=False, index=True)

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )

    # Client information
    ip_address: Mapped[str | None] = mapped_column(
        String(45),  # IPv6 max length
        nullable=True,
    )

    user_agent: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    user: Mapped[User] = relationship("User", back_populates="sessions", lazy="raise_on_sql")

    def __repr__(self) -> str:
        return f"<UserSession(id={self.id}, user_id={self.user_id}, expires_at={self.expires_at})>"
