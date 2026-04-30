"""
FastAPI dependencies for authentication and authorization

Provides dependency functions for extracting and validating current user
from JWT tokens in request headers.
"""

from uuid import UUID

import structlog
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit_context import AuditContext, extract_client_info
from app.core.config import settings
from app.core.database import get_db
from app.core.rbac import check_permission
from app.models.role import Role
from app.models.user import User
from app.services.auth_service import auth_service
from app.services.user_service import UserService

# Optional HTTP Bearer token scheme for JWT authentication
security = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Get current authenticated user from JWT token

    Args:
        credentials: HTTP Bearer credentials containing JWT token
        db: Database session

    Returns:
        User object for the authenticated user

    Raises:
        HTTPException: 401 if token is invalid or user not found
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    not_authenticated_exception = HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Not authenticated",
    )

    token = (
        credentials.credentials
        if credentials
        else request.cookies.get(settings.session_cookie_name)
    )
    if not token:
        raise not_authenticated_exception

    try:
        # Decode JWT token
        payload = auth_service.decode_token(token)

        # Extract user ID from token
        user_id_str: str | None = payload.get("sub")
        if user_id_str is None:
            raise credentials_exception

        # Convert to UUID
        try:
            user_id = UUID(user_id_str)
        except ValueError:
            raise credentials_exception

    except JWTError:
        raise credentials_exception

    # Enforce server-side session validation
    user_service = UserService(db)
    session = await user_service.get_valid_session_by_token(token)
    if session is None:
        raise credentials_exception

    # Query user from database
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    stmt = (
        select(User)
        .where(User.id == user_id)
        .options(
            selectinload(User.roles).selectinload(Role.permissions)
        )
    )
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None:
        raise credentials_exception

    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """
    Get current active user

    Args:
        current_user: Current authenticated user

    Returns:
        User object if user is active

    Raises:
        HTTPException: 400 if user is inactive
    """
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user",
        )
    return current_user


async def get_current_superuser(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """
    Get current superuser

    Args:
        current_user: Current active user

    Returns:
        User object if user is superuser

    Raises:
        HTTPException: 403 if user is not superuser
    """
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions. Superuser access required.",
        )
    return current_user


# ---------------------------------------------------------------------------
# Audit context dependencies
# ---------------------------------------------------------------------------


async def get_audit_context(
    request: Request,
    current_user: User = Depends(get_current_active_user),
) -> AuditContext:
    """FastAPI Depends — for authenticated endpoints."""
    ip, ua = extract_client_info(request)
    return AuditContext(user_id=current_user.id, ip_address=ip, user_agent=ua)


async def get_superuser_audit_context(
    request: Request,
    current_user: User = Depends(get_current_superuser),
) -> AuditContext:
    """FastAPI Depends — for superuser-only endpoints."""
    ip, ua = extract_client_info(request)
    return AuditContext(user_id=current_user.id, ip_address=ip, user_agent=ua)


# ---------------------------------------------------------------------------
# RBAC: PermissionChecker dependency
# ---------------------------------------------------------------------------

logger = structlog.get_logger(__name__)


class PermissionChecker:
    """FastAPI dependency that checks a single resource:action permission.

    Usage in endpoint signatures:
        _user: User = Depends(PermissionChecker("device", "read"))

    Multiple checkers on the same endpoint share one DB query per request
    because they all depend on get_current_active_user, which FastAPI caches.
    """

    def __init__(self, resource: str, action: str) -> None:
        self.resource = resource
        self.action = action

    def __repr__(self) -> str:
        return f"PermissionChecker({self.resource!r}, {self.action!r})"

    async def __call__(
        self,
        current_user: User = Depends(get_current_active_user),
    ) -> User:
        if not settings.rbac_enforcement_enabled:
            return current_user
        if not check_permission(current_user, self.resource, self.action):
            logger.warning(
                "permission_denied",
                user=current_user.username,
                resource=self.resource,
                action=self.action,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user


# Optional: Get current user without raising exception if not authenticated
async def get_current_user_optional(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """
    Get current user if authenticated, None otherwise

    This is useful for endpoints that have different behavior for
    authenticated vs unauthenticated users, but don't require authentication.

    Args:
        credentials: Optional HTTP Bearer credentials
        db: Database session

    Returns:
        User object if authenticated, None otherwise
    """
    token = (
        credentials.credentials
        if credentials
        else request.cookies.get(settings.session_cookie_name)
    )
    if token is None:
        return None

    try:
        # Decode JWT token
        payload = auth_service.decode_token(token)

        # Extract user ID from token
        user_id_str: str | None = payload.get("sub")
        if user_id_str is None:
            return None

        # Convert to UUID
        try:
            user_id = UUID(user_id_str)
        except ValueError:
            return None

        # Enforce server-side session validation
        user_service = UserService(db)
        session = await user_service.get_valid_session_by_token(token)
        if session is None:
            return None

        # Query user from database
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        stmt = (
            select(User)
            .where(User.id == user_id)
            .options(
                selectinload(User.roles).selectinload(Role.permissions)
            )
        )
        result = await db.execute(stmt)
        user = result.scalar_one_or_none()

        return user

    except (JWTError, Exception):
        return None


async def get_current_user_ws(
    token: str,
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Get current authenticated user from JWT token for WebSocket connections

    WebSocket connections cannot use HTTPBearer, so we extract the token
    from query parameters or headers manually.

    Args:
        token: JWT token string
        db: Database session

    Returns:
        User object for the authenticated user

    Raises:
        Exception: If token is invalid or user not found
    """
    try:
        # Decode JWT token
        payload = auth_service.decode_token(token)

        # Extract user ID from token
        user_id_str: str | None = payload.get("sub")
        if user_id_str is None:
            raise Exception("Invalid token: missing user ID")

        # Convert to UUID
        try:
            user_id = UUID(user_id_str)
        except ValueError:
            raise Exception("Invalid token: invalid user ID format")

    except JWTError as e:
        raise Exception(f"Invalid token: {str(e)}")

    # Enforce server-side session validation
    user_service = UserService(db)
    session = await user_service.get_valid_session_by_token(token)
    if session is None:
        raise Exception("Session not found or expired")

    # Query user from database
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    stmt = (
        select(User)
        .where(User.id == user_id)
        .options(
            selectinload(User.roles).selectinload(Role.permissions)
        )
    )
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None:
        raise Exception("User not found")

    if not user.is_active:
        raise Exception("User is inactive")

    return user
