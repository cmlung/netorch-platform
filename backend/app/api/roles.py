"""
Role Management API endpoints

Provides role CRUD operations and role-permission management.
RBAC-protected with protected role guards.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit_context import AuditContext
from app.core.database import get_db
from app.core.deps import (
    PermissionChecker,
    get_audit_context,
    get_superuser_audit_context,
)
from app.models.role import Role
from app.models.user import User
from app.schemas.role import (
    AssignPermissionsRequest,
    CreateRoleRequest,
    MessageResponse,
    PermissionResponse,
    RoleListResponse,
    RoleResponse,
    RoleWithPermissionsResponse,
    UpdateRoleRequest,
)
from app.services.role_service import RoleService

router = APIRouter()

# Protected role names that cannot be deleted or renamed (ADR-8, guard #3 + #6)
_PROTECTED_ROLE_NAMES = frozenset({"Admin", "Developer", "Operator", "Viewer"})


@router.get(
    "",
    response_model=RoleListResponse,
    summary="List roles",
    description="List all roles with pagination (admin only)",
)
async def list_roles(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=200, description="Items per page"),
    search: str | None = Query(None, description="Search by role name or description"),
    _perm: User = Depends(PermissionChecker("role", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    List all roles with pagination

    - **page**: Page number (starts from 1)
    - **page_size**: Number of items per page (1-200)
    - **search**: Filter by role name or description (optional)

    Requires admin/superuser permissions.
    Returns paginated list of roles with their permissions.
    """
    role_service = RoleService(db)

    # Calculate skip
    skip = (page - 1) * page_size

    # Get roles and total count (search filter applied in service layer)
    roles = await role_service.list_roles(
        skip=skip,
        limit=page_size,
        search=search,
    )
    total = await role_service.count_roles(search=search)

    # Calculate total pages
    total_pages = (total + page_size - 1) // page_size

    return RoleListResponse(
        roles=[RoleWithPermissionsResponse.model_validate(role) for role in roles],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post(
    "",
    response_model=RoleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create role",
    description="Create a new role (admin only)",
)
async def create_role(
    request: CreateRoleRequest,
    _perm: User = Depends(PermissionChecker("role", "create")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new role

    - **name**: Unique role name (1-100 characters)
    - **description**: Optional role description (max 500 characters)

    Requires admin/superuser permissions.
    Returns the created role information.
    """
    role_service = RoleService(db)

    try:
        # Create role
        role = await role_service.create_role(
            name=request.name,
            description=request.description,
            audit=audit,
        )

        return RoleResponse.model_validate(role)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get(
    "/{role_id}",
    response_model=RoleWithPermissionsResponse,
    summary="Get role details",
    description="Get detailed information about a specific role (admin only)",
)
async def get_role(
    role_id: UUID,
    _perm: User = Depends(PermissionChecker("role", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get role details by ID

    - **role_id**: Role UUID

    Requires admin/superuser permissions.
    Returns role information including assigned permissions.
    """
    # Query role with permissions
    stmt = select(Role).where(Role.id == role_id).options(selectinload(Role.permissions))
    result = await db.execute(stmt)
    role = result.scalar_one_or_none()

    if not role:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Role not found: {role_id}",
        )

    return RoleWithPermissionsResponse.model_validate(role)


@router.put(
    "/{role_id}",
    response_model=RoleResponse,
    summary="Update role",
    description="Update role information (admin only)",
)
async def update_role(
    role_id: UUID,
    request: UpdateRoleRequest,
    _perm: User = Depends(PermissionChecker("role", "update")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Update role information

    - **role_id**: Role UUID
    - **name**: New role name (optional)
    - **description**: New role description (optional)

    Requires role:update permission.
    Returns the updated role information.
    """
    # Fetch role for guard checks
    stmt = select(Role).where(Role.id == role_id)
    result = await db.execute(stmt)
    role = result.scalar_one_or_none()

    if not role:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Role not found: {role_id}",
        )

    # Guard: cannot rename protected roles
    if role.name in _PROTECTED_ROLE_NAMES and request.name and request.name != role.name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot rename default roles",
        )

    # Guard: cannot rename TO a protected name (prevent bypassing delete guard)
    renaming_to_protected = (
        request.name
        and request.name in _PROTECTED_ROLE_NAMES
        and role.name not in _PROTECTED_ROLE_NAMES
    )
    if renaming_to_protected:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot use reserved role names",
        )

    role_service = RoleService(db)

    try:
        # Update role
        updated_role = await role_service.update_role(
            role_id=role_id,
            name=request.name,
            description=request.description,
            audit=audit,
        )

        if not updated_role:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Role not found: {role_id}",
            )

        return RoleResponse.model_validate(updated_role)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.delete(
    "/{role_id}",
    response_model=MessageResponse,
    summary="Delete role",
    description="Delete a role (admin only)",
)
async def delete_role(
    role_id: UUID,
    _perm: User = Depends(PermissionChecker("role", "delete")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Delete a role

    - **role_id**: Role UUID

    Requires role:delete permission.
    Permanently deletes the role and removes it from all users.
    Cannot delete protected roles (Admin, Developer, Operator, Viewer).
    """
    # Fetch role for guard check
    stmt = select(Role).where(Role.id == role_id)
    result = await db.execute(stmt)
    role = result.scalar_one_or_none()

    if not role:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Role not found: {role_id}",
        )

    # Guard: cannot delete protected roles
    if role.name in _PROTECTED_ROLE_NAMES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete default roles",
        )

    role_service = RoleService(db)

    success = await role_service.delete_role(
        role_id,
        audit=audit,
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Role not found: {role_id}",
        )

    return MessageResponse(message="Role successfully deleted")


@router.get(
    "/{role_id}/permissions",
    response_model=list[PermissionResponse],
    summary="Get role permissions",
    description="Get all permissions assigned to a role (admin only)",
)
async def get_role_permissions(
    role_id: UUID,
    _perm: User = Depends(PermissionChecker("role", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get role permissions

    - **role_id**: Role UUID

    Requires admin/superuser permissions.
    Returns list of permissions assigned to the role.
    """
    role_service = RoleService(db)

    permissions = await role_service.get_role_permissions(role_id)

    return [PermissionResponse.model_validate(perm) for perm in permissions]


@router.post(
    "/{role_id}/permissions",
    response_model=MessageResponse,
    summary="Assign permissions to role",
    description="Assign permissions to a role (admin only)",
)
async def assign_permissions_to_role(
    role_id: UUID,
    request: AssignPermissionsRequest,
    audit: AuditContext = Depends(get_superuser_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Assign permissions to a role

    - **role_id**: Role UUID
    - **permission_ids**: List of permission UUIDs to assign

    Requires admin/superuser permissions.
    Replaces all existing permissions with the provided permissions.
    """
    role_service = RoleService(db)

    try:
        success = await role_service.set_role_permissions(
            role_id=role_id,
            permission_ids=request.permission_ids,
        )

        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Role not found: {role_id}",
            )

        return MessageResponse(message="Permissions successfully assigned to role")

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.delete(
    "/{role_id}/permissions/{permission_id}",
    response_model=MessageResponse,
    summary="Remove permission from role",
    description="Remove a permission from a role (admin only)",
)
async def remove_permission_from_role(
    role_id: UUID,
    permission_id: UUID,
    audit: AuditContext = Depends(get_superuser_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Remove a permission from a role

    - **role_id**: Role UUID
    - **permission_id**: Permission UUID to remove

    Requires admin/superuser permissions.
    Removes the specified permission from the role.
    """
    role_service = RoleService(db)

    success = await role_service.remove_permission_from_role(
        role_id=role_id,
        permission_id=permission_id,
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Role or permission not found",
        )

    return MessageResponse(message="Permission successfully removed from role")
