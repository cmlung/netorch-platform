"""
Permission Management API endpoints

Provides permission CRUD operations.
Requires admin permissions for all operations.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import PermissionChecker, get_current_superuser
from app.models.permission import Permission
from app.models.user import User
from app.schemas.permission import (
    CreatePermissionRequest,
    MessageResponse,
    PermissionListResponse,
    PermissionResponse,
    UpdatePermissionRequest,
)
from app.services.permission_service import PermissionService

router = APIRouter()


@router.get(
    "",
    response_model=PermissionListResponse,
    summary="List permissions",
    description="List all permissions with pagination and filtering (admin only)",
)
async def list_permissions(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=200, description="Items per page"),
    resource: str | None = Query(None, description="Filter by resource type"),
    action: str | None = Query(None, description="Filter by action type"),
    _perm: User = Depends(PermissionChecker("permission", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    List all permissions with pagination and filtering

    - **page**: Page number (starts from 1)
    - **page_size**: Number of items per page (1-200)
    - **resource**: Filter by resource type (optional)
    - **action**: Filter by action type (optional)

    Requires admin/superuser permissions.
    Returns paginated list of permissions.
    """
    permission_service = PermissionService(db)

    # Calculate skip
    skip = (page - 1) * page_size

    # Get permissions
    permissions = await permission_service.list_permissions(
        skip=skip,
        limit=page_size,
        resource=resource,
        action=action,
    )

    # Get total count
    query = select(func.count(Permission.id))
    if resource:
        query = query.where(Permission.resource == resource)
    if action:
        query = query.where(Permission.action == action)
    result = await db.execute(query)
    total = result.scalar_one()

    # Calculate total pages
    total_pages = (total + page_size - 1) // page_size

    return PermissionListResponse(
        permissions=[PermissionResponse.model_validate(perm) for perm in permissions],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post(
    "",
    response_model=PermissionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create permission",
    description="Create a new permission (admin only)",
)
async def create_permission(
    request: CreatePermissionRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new permission

    - **resource**: Resource type (1-100 characters, e.g., 'device', 'task', 'user')
    - **action**: Action type (1-100 characters, e.g., 'create', 'read', 'update', 'delete')
    - **description**: Optional permission description (max 500 characters)

    Requires admin/superuser permissions.
    Returns the created permission information.
    """
    permission_service = PermissionService(db)

    try:
        # Create permission
        permission = await permission_service.create_permission(
            resource=request.resource,
            action=request.action,
            description=request.description,
        )

        return PermissionResponse.model_validate(permission)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get(
    "/{permission_id}",
    response_model=PermissionResponse,
    summary="Get permission details",
    description="Get detailed information about a specific permission (admin only)",
)
async def get_permission(
    permission_id: UUID,
    _perm: User = Depends(PermissionChecker("permission", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get permission details by ID

    - **permission_id**: Permission UUID

    Requires admin/superuser permissions.
    Returns permission information.
    """
    permission_service = PermissionService(db)

    permission = await permission_service.get_permission(permission_id)

    if not permission:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Permission not found: {permission_id}",
        )

    return PermissionResponse.model_validate(permission)


@router.put(
    "/{permission_id}",
    response_model=PermissionResponse,
    summary="Update permission",
    description="Update permission information (admin only)",
)
async def update_permission(
    permission_id: UUID,
    request: UpdatePermissionRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
):
    """
    Update permission information

    - **permission_id**: Permission UUID
    - **resource**: New resource type (optional)
    - **action**: New action type (optional)
    - **description**: New permission description (optional)

    Requires admin/superuser permissions.
    Returns the updated permission information.
    """
    permission_service = PermissionService(db)

    try:
        # Update permission
        updated_permission = await permission_service.update_permission(
            permission_id=permission_id,
            resource=request.resource,
            action=request.action,
            description=request.description,
        )

        if not updated_permission:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Permission not found: {permission_id}",
            )

        return PermissionResponse.model_validate(updated_permission)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.delete(
    "/{permission_id}",
    response_model=MessageResponse,
    summary="Delete permission",
    description="Delete a permission (admin only)",
)
async def delete_permission(
    permission_id: UUID,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
):
    """
    Delete a permission

    - **permission_id**: Permission UUID

    Requires admin/superuser permissions.
    Permanently deletes the permission and removes it from all roles.
    """
    permission_service = PermissionService(db)

    success = await permission_service.delete_permission(permission_id)

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Permission not found: {permission_id}",
        )

    return MessageResponse(message="Permission successfully deleted")
