"""
Audit context for centralized audit parameter passing.

Provides AuditContext frozen dataclass and helper functions.

The FastAPI dependency functions (get_audit_context, get_superuser_audit_context)
live in app.core.deps to avoid circular imports:
  audit_context -> deps -> user_service -> audit_service -> audit_context
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from fastapi import Request


@dataclass(frozen=True, slots=True)
class AuditContext:
    """Immutable audit metadata bundle for passing through service layers."""

    user_id: UUID | None = None
    ip_address: str | None = None
    user_agent: str | None = None


def extract_client_info(request: Request) -> tuple[str | None, str | None]:
    """Extract client IP (with proxy header support) and User-Agent from request."""
    ip_address = request.client.host if request.client else None
    if "x-forwarded-for" in request.headers:
        ip_address = request.headers["x-forwarded-for"].split(",")[0].strip()
    elif "x-real-ip" in request.headers:
        ip_address = request.headers["x-real-ip"]
    user_agent = request.headers.get("user-agent")
    return ip_address, user_agent


def build_audit_context(
    request: Request, user_id: UUID | None = None
) -> AuditContext:
    """Manual construction — for unauthenticated endpoints (login, logout, refresh)."""
    ip, ua = extract_client_info(request)
    return AuditContext(user_id=user_id, ip_address=ip, user_agent=ua)
