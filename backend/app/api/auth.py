"""
Authentication API endpoints

Provides user registration, login, logout, token refresh, password reset,
and profile management endpoints.
"""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from jose.exceptions import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit_context import build_audit_context
from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_active_user
from app.core.logging import logger
from app.core.middleware import limiter
from app.models.user import User
from app.schemas.auth import (
    AuthUserResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LoginResponse,
    MessageResponse,
    RefreshTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UpdateProfileRequest,
)
from app.schemas.user import UserResponse  # non-permission version for register/update-me
from app.services.auth_service import auth_service
from app.services.user_service import UserService

router = APIRouter()


def set_session_cookie(response: Response, token: str) -> None:
    """
    Set server-trusted session cookie.

    The cookie is HttpOnly so it cannot be read by frontend JavaScript.
    """
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        path="/",
        domain=settings.session_cookie_domain,
    )


def clear_session_cookie(response: Response) -> None:
    """Clear server-trusted session cookie."""
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        domain=settings.session_cookie_domain,
    )


def get_auth_token_from_request(request: Request) -> str | None:
    """
    Extract auth token from Authorization header or session cookie.

    Header token keeps backward compatibility for API clients.
    Cookie token is used by browser session flow.
    """
    auth_header = request.headers.get("authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header.split(" ", 1)[1]

    return request.cookies.get(settings.session_cookie_name)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register new user",
    description="Create a new user account with username, email, and password",
)
async def register(
    request: RegisterRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Register a new user

    - **username**: Unique username (3-50 characters, alphanumeric with _ or -)
    - **email**: Valid email address
    - **password**: Password (minimum 8 characters)

    Returns the created user information (without password).
    """
    user_service = UserService(db)

    try:
        # Create user
        user = await user_service.create_user(
            username=request.username,
            email=request.email,
            password=request.password,
            is_active=True,
            is_superuser=False,
        )

        return UserResponse.model_validate(user)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.post(
    "/login",
    response_model=LoginResponse,
    summary="User login",
    description="Authenticate user and return JWT token",
)
@limiter.limit("5/minute")
async def login(
    request_data: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """
    Authenticate user and create session

    - **username**: Username or email address
    - **password**: User password

    Returns JWT access token and user information.

    Rate limited to 5 attempts per minute to prevent brute force attacks.
    """
    user_service = UserService(db)

    # Authenticate user
    user = await user_service.authenticate_user(
        username=request_data.username,
        password=request_data.password,
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Create JWT token
    access_token = auth_service.create_access_token(data={"sub": str(user.id), "email": user.email})

    # Calculate token expiration
    expires_in = settings.access_token_expire_minutes * 60  # Convert to seconds
    expires_at = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)

    # Build audit context
    audit = build_audit_context(request, user_id=user.id)

    # Create session
    try:
        await user_service.create_session(
            user_id=user.id,
            token=access_token,
            expires_at=expires_at,
            audit=audit,
        )
    except Exception as e:
        logger.error(
            "session_creation_failed",
            error_type=type(e).__name__,
            error_message=str(e),
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create session",
        )

    set_session_cookie(response, access_token)

    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
        user=AuthUserResponse.from_user(user),
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="User logout",
    description="Logout user and invalidate session (idempotent)",
)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """
    Logout user and invalidate current session

    Idempotent logout endpoint.

    If a session token exists (cookie or Authorization header), it attempts to
    invalidate the corresponding server-side session.
    Always clears the session cookie, even when token is missing/invalid.
    """
    user_service = UserService(db)

    token = get_auth_token_from_request(request)
    if token:
        audit = build_audit_context(request)
        await user_service.invalidate_session(token, audit=audit)

    clear_session_cookie(response)
    return MessageResponse(message="Successfully logged out")


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Refresh token",
    description="Refresh JWT token to extend session",
)
async def refresh_token(
    request: Request,
    response: Response,
    request_data: RefreshTokenRequest | None = None,
    db: AsyncSession = Depends(get_db),
):
    """
    Refresh JWT token

    - **token**: Current valid JWT token (optional if session cookie is present)

    Returns a new JWT token with extended expiration.
    The old token remains valid until it expires.
    """
    current_token = (
        request_data.token
        if request_data and request_data.token
        else get_auth_token_from_request(request)
    )
    if not current_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )

    try:
        # Decode current token
        payload = auth_service.decode_token(current_token)
        user_id = payload.get("sub")
        email = payload.get("email")

        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
            )

        user_service = UserService(db)
        active_session = await user_service.get_valid_session_by_token(current_token)
        if not active_session:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
            )

        # Verify user still exists and is active
        from uuid import UUID

        user = await user_service.get_user(UUID(user_id))

        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive",
            )

        # Create new token
        new_token = auth_service.create_access_token(data={"sub": user_id, "email": email})

        # Calculate token expiration
        expires_in = settings.access_token_expire_minutes * 60
        expires_at = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)

        # Build audit context
        audit = build_audit_context(request, user_id=user.id)

        # Rotate session token
        try:
            await user_service.invalidate_session(current_token, audit=audit)
            await user_service.create_session(
                user_id=user.id,
                token=new_token,
                expires_at=expires_at,
                audit=audit,
            )
        except Exception as e:
            logger.error(
                "session_rotation_failed",
                error_type=type(e).__name__,
                error_message=str(e),
                exc_info=True,
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to refresh session",
            )

        set_session_cookie(response, new_token)

        return TokenResponse(
            access_token=new_token,
            token_type="bearer",
            expires_in=expires_in,
        )

    except HTTPException:
        raise
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    summary="Request password reset",
    description="Request password reset link via email",
)
@limiter.limit("3/hour")
async def forgot_password(
    request_data: ForgotPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Request password reset

    - **email**: User email address

    Sends a password reset link to the user's email if the account exists.
    For security, always returns success message regardless of whether email exists.

    Rate limited to 3 requests per hour per IP.
    """
    user_service = UserService(db)

    # Request password reset
    reset_token = await user_service.request_password_reset(request_data.email)

    # TODO: Send email with reset link
    # For now, we'll just log the token (in production, send via email)
    if reset_token:
        reset_link = f"{settings.frontend_url}/reset-password?token={reset_token}"
        logger.info("password_reset_link_generated", reset_link=reset_link)
        # In production: send_email(request_data.email, reset_link)

    # Always return success for security (don't reveal if email exists)
    return MessageResponse(message="If the email exists, a password reset link has been sent")


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    summary="Reset password",
    description="Reset password using reset token",
)
async def reset_password(
    request_data: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Reset password with reset token

    - **token**: Password reset token (from email link)
    - **new_password**: New password (minimum 8 characters)

    Resets the user's password and invalidates all existing sessions.
    """
    user_service = UserService(db)

    try:
        # Reset password
        success = await user_service.reset_password(
            token=request_data.token,
            new_password=request_data.new_password,
        )

        if not success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password reset failed",
            )

        return MessageResponse(message="Password successfully reset")

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get(
    "/me",
    response_model=AuthUserResponse,
    summary="Get current user",
    description="Get current authenticated user information with permissions",
)
async def get_current_user_info(
    current_user: User = Depends(get_current_active_user),
):
    """
    Get current user information

    Requires valid session cookie or JWT token in Authorization header.
    Returns the authenticated user's profile information with permissions.
    """
    return AuthUserResponse.from_user(current_user)


@router.put(
    "/me",
    response_model=UserResponse,
    summary="Update current user",
    description="Update current user profile information",
)
async def update_current_user_info(
    request_data: UpdateProfileRequest,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Update current user profile

    - **username**: New username (optional)
    - **email**: New email address (optional)

    Requires valid session cookie or JWT token in Authorization header.
    Returns the updated user information.
    """
    user_service = UserService(db)
    audit = build_audit_context(request, user_id=current_user.id)

    try:
        # Update user
        updated_user = await user_service.update_user(
            user_id=current_user.id,
            username=request_data.username,
            email=request_data.email,
            audit=audit,
        )

        if not updated_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        return UserResponse.model_validate(updated_user)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.put(
    "/change-password",
    response_model=MessageResponse,
    summary="Change password",
    description="Change current user password",
)
async def change_password(
    request_data: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Change current user password

    - **old_password**: Current password for verification
    - **new_password**: New password (minimum 8 characters)

    Requires valid session cookie or JWT token in Authorization header.
    Verifies the old password before setting the new one.
    """
    user_service = UserService(db)

    audit = build_audit_context(request, user_id=current_user.id)

    try:
        # Change password
        success = await user_service.change_password(
            user_id=current_user.id,
            old_password=request_data.old_password,
            new_password=request_data.new_password,
            audit=audit,
        )

        if not success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password change failed",
            )

        return MessageResponse(message="Password successfully changed")

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
