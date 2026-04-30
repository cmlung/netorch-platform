"""
AIReview model for storing AI-generated execution run reviews.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class AIReview(Base):
    """
    AIReview model for storing AI-generated execution run reviews.

    Attributes:
        id: Unique identifier (UUID)
        run_id: Foreign key to ExecutionRun
        generated_by: User ID who triggered the review
        verdict: Review verdict (PASS, PARTIAL, FAIL)
        confidence: AI confidence score (0-100)
        report: Full JSON report
        tokens_used: Number of tokens used for generation
        duration_ms: Time taken to generate review in milliseconds
        model_used: AI model used for generation
        created_at: Timestamp when review was created
    """

    __tablename__ = "ai_reviews"

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
        index=True,
    )

    run_id: Mapped[UUID] = mapped_column(
        ForeignKey("execution_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        unique=True,  # 每個 run 只能有一個 review
    )

    generated_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    verdict: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
        comment="Review verdict: PASS, PARTIAL, FAIL",
    )

    confidence: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="AI confidence score 0-100",
    )

    report: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        comment="Full AI review report as JSON",
    )

    tokens_used: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    duration_ms: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    model_used: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    # Relationships
    run: Mapped[ExecutionRun] = relationship(
        "ExecutionRun",
        lazy="raise_on_sql",
    )

    user: Mapped[User] = relationship(
        "User",
        foreign_keys=[generated_by],
        lazy="raise_on_sql",
    )

    def __repr__(self) -> str:
        return f"<AIReview(id={self.id}, run_id={self.run_id}, verdict={self.verdict})>"
