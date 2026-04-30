"""
User Management API endpoints

Provides user CRUD operations, activation/deactivation, and role management.
Requires RBAC permissions with privilege escalation guards.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit_context import AuditContext
from app.core.database import get_db
from app.core.deps import PermissionChecker, get_audit_context
from app.models.user import User
from app.schemas.user import (
    AssignRolesRequest,
    CreateUserRequest,
    MessageResponse,
    RoleResponse,
    UpdateUserRequest,
    UserListResponse,
    UserResponse,
    UserWithRolesResponse,
)
from app.services.role_service import RoleService
from app.services.user_service import UserService

router = APIRouter()


@router.get(
    "",
    response_model=UserListResponse,
    summary="List users",
    description="List all users with pagination and filtering (admin only)",
)
async def list_users(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=200, description="Items per page"),
    search: str | None = Query(None, description="Search by username or email"),
    is_active: bool | None = Query(None, description="Filter by active status"),
    _perm: User = Depends(PermissionChecker("user", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    List all users with pagination

    - **page**: Page number (starts from 1)
    - **page_size**: Number of items per page (1-200)
    - **search**: Search by username or email (optional)
    - **is_active**: Filter by active status (optional)

    Requires admin/superuser permissions.
    Returns paginated list of users with their roles.
    """
    user_service = UserService(db)

    # Calculate skip
    skip = (page - 1) * page_size

    # Get users and total count from service
    users, total = await user_service.list_users(
        skip=skip,
        limit=page_size,
        search=search,
        is_active=is_active,
    )

    # Calculate total pages
    total_pages = (total + page_size - 1) // page_size

    return UserListResponse(
        users=[UserWithRolesResponse.model_validate(user) for user in users],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create user",
    description="Create a new user (admin only)",
)
async def create_user(
    request: CreateUserRequest,
    current_user: User = Depends(PermissionChecker("user", "create")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new user

    - **username**: Unique username (3-50 characters, alphanumeric with _ or -)
    - **email**: Valid email address
    - **password**: Password (minimum 8 characters)
    - **is_active**: Whether user is active (default: True)
    - **is_superuser**: Whether user is superuser (only settable by superusers)

    Requires user:create permission.
    Returns the created user information (without password).
    """
    # Guard: non-superuser cannot grant superuser status
    if request.is_superuser and not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot grant superuser status",
        )
    # Coalesce None -> False for DB column (don't mutate the Pydantic model per ADR-16)
    is_superuser = request.is_superuser or False

    user_service = UserService(db)

    try:
        # Create user
        user = await user_service.create_user(
            username=request.username,
            email=request.email,
            password=request.password,
            is_active=request.is_active,
            is_superuser=is_superuser,
            audit=audit,
        )

        return UserResponse.model_validate(user)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get(
    "/{user_id}",
    response_model=UserWithRolesResponse,
    summary="Get user details",
    description="Get detailed information about a specific user (admin only)",
)
async def get_user(
    user_id: UUID,
    _perm: User = Depends(PermissionChecker("user", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get user details by ID

    - **user_id**: User UUID

    Requires admin/superuser permissions.
    Returns user information including assigned roles.
    """
    # Query user with roles
    stmt = select(User).where(User.id == user_id).options(selectinload(User.roles))
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User not found: {user_id}",
        )

    return UserWithRolesResponse.model_validate(user)


@router.put(
    "/{user_id}",
    response_model=UserResponse,
    summary="Update user",
    description="Update user information (admin only)",
)
async def update_user(
    user_id: UUID,
    request: UpdateUserRequest,
    current_user: User = Depends(PermissionChecker("user", "update")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Update user information

    - **user_id**: User UUID
    - **username**: New username (optional)
    - **email**: New email address (optional)
    - **is_active**: New active status (optional)
    - **is_superuser**: New superuser status (optional)

    Requires user:update permission.
    Returns the updated user information.
    """
    user_service = UserService(db)

    # Fetch target user for guard checks
    target_user = await user_service.get_user(user_id)
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User not found: {user_id}",
        )

    # Guard: non-superuser cannot modify superuser accounts
    if target_user.is_superuser and not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot modify superuser accounts",
        )

    # Guard: non-superuser cannot grant superuser status
    if request.is_superuser is not None and request.is_superuser and not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot grant superuser status",
        )

    try:
        # Update user
        updated_user = await user_service.update_user(
            user_id=user_id,
            username=request.username,
            email=request.email,
            is_active=request.is_active,
            is_superuser=request.is_superuser,
            audit=audit,
        )

        if not updated_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User not found: {user_id}",
            )

        return UserResponse.model_validate(updated_user)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.delete(
    "/{user_id}",
    response_model=MessageResponse,
    summary="Delete user",
    description="Delete a user (admin only)",
)
async def delete_user(
    user_id: UUID,
    current_user: User = Depends(PermissionChecker("user", "delete")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Delete a user

    - **user_id**: User UUID

    Requires user:delete permission.
    Permanently deletes the user and all associated sessions.
    """
    # Prevent self-deletion
    if user_id == audit.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete your own account",
        )

    user_service = UserService(db)

    # Fetch target user for guard check
    target_user = await user_service.get_user(user_id)
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User not found: {user_id}",
        )

    # Guard: non-superuser cannot modify superuser accounts
    if target_user.is_superuser and not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot modify superuser accounts",
        )

    success = await user_service.delete_user(
        user_id,
        audit=audit,
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User not found: {user_id}",
        )

    return MessageResponse(message="User successfully deleted")


@router.put(
    "/{user_id}/activate",
    response_model=MessageResponse,
    summary="Activate user",
    description="Activate a user account (admin only)",
)
async def activate_user(
    user_id: UUID,
    current_user: User = Depends(PermissionChecker("user", "update")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Activate a user account

    - **user_id**: User UUID

    Requires user:update permission.
    Sets the user's is_active flag to True.
    """
    user_service = UserService(db)

    # Fetch target user for guard check
    target_user = await user_service.get_user(user_id)
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User not found: {user_id}",
        )

    # Guard: non-superuser cannot modify superuser accounts
    if target_user.is_superuser and not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot modify superuser accounts",
        )

    success = await user_service.activate_user(user_id)

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User not found: {user_id}",
        )

    return MessageResponse(message="User successfully activated")


@router.put(
    "/{user_id}/deactivate",
    response_model=MessageResponse,
    summary="Deactivate user",
    description="Deactivate a user account (admin only)",
)
async def deactivate_user(
    user_id: UUID,
    current_user: User = Depends(PermissionChecker("user", "update")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Deactivate a user account

    - **user_id**: User UUID

    Requires user:update permission.
    Sets the user's is_active flag to False and invalidates all sessions.
    """
    # Prevent self-deactivation
    if user_id == audit.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot deactivate your own account",
        )

    user_service = UserService(db)

    # Fetch target user for guard check
    target_user = await user_service.get_user(user_id)
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User not found: {user_id}",
        )

    # Guard: non-superuser cannot modify superuser accounts
    if target_user.is_superuser and not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot modify superuser accounts",
        )

    success = await user_service.deactivate_user(user_id)

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User not found: {user_id}",
        )

    return MessageResponse(message="User successfully deactivated")


@router.get(
    "/{user_id}/roles",
    response_model=list[RoleResponse],
    summary="Get user roles",
    description="Get all roles assigned to a user (admin only)",
)
async def get_user_roles(
    user_id: UUID,
    _perm: User = Depends(PermissionChecker("user", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get user roles

    - **user_id**: User UUID

    Requires admin/superuser permissions.
    Returns list of roles assigned to the user.
    """
    role_service = RoleService(db)

    roles = await role_service.get_user_roles(user_id)

    return [RoleResponse.model_validate(role) for role in roles]


@router.post(
    "/{user_id}/roles",
    response_model=MessageResponse,
    summary="Assign roles to user",
    description="Assign roles to a user (admin only)",
)
async def assign_roles_to_user(
    user_id: UUID,
    request: AssignRolesRequest,
    current_user: User = Depends(PermissionChecker("user", "update")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Assign roles to a user

    - **user_id**: User UUID
    - **role_ids**: List of role UUIDs to assign

    Requires user:update permission.
    Replaces all existing roles with the provided roles.
    """
    user_service = UserService(db)

    # Fetch target user for guard checks
    target_user = await user_service.get_user(user_id)
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User not found: {user_id}",
        )

    # Guard: non-superuser cannot modify superuser accounts
    if target_user.is_superuser and not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot modify superuser accounts",
        )

    # Guard: cannot modify your own roles (privilege escalation)
    if target_user.id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot modify your own roles",
        )

    role_service = RoleService(db)

    try:
        success = await role_service.set_user_roles(
            user_id=user_id,
            role_ids=request.role_ids,
        )

        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User not found: {user_id}",
            )

        return MessageResponse(message="Roles successfully assigned to user")

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
