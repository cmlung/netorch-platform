"""Site model for geographic site information."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.regions import CANONICAL_REGIONS


class Site(Base):
    """Geographic site information imported from Global IT site list."""

    __tablename__ = "sites"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4()), index=True
    )
    site_code: Mapped[str] = mapped_column(
        String(20), unique=True, nullable=False, index=True,
        comment="Site code without hyphens (e.g., ABCD), matches Device.site_id",
    )
    site_code_csv: Mapped[str] = mapped_column(
        String(20), nullable=False,
        comment="Original site code from CSV with hyphens (e.g., TP-RH), for traceability",
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    country: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    region_csv: Mapped[str] = mapped_column(
        String(20), nullable=False, index=True,
        comment="Original region from CSV: EMEA, APAC, NA, LATAM",
    )
    region_db: Mapped[str] = mapped_column(
        String(20), nullable=False, index=True,
        comment=f"Mapped region for DB: {', '.join(CANONICAL_REGIONS)}",
    )
    site_type: Mapped[str | None] = mapped_column(
        String(100), nullable=True,
        comment="Site type: Office, Manufacturing, Research Lab, etc.",
    )
    timezone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
