"""
Role management service

Provides role CRUD operations, role-permission management,
and user-role management.
"""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit_context import AuditContext
from app.core.db_utils import escape_like_term
from app.models.permission import Permission
from app.models.role import Role
from app.models.user import User
from app.services.audit_service import AuditService


class RoleService:
    """Service for role management operations"""

    def __init__(self, db: AsyncSession):
        """
        Initialize role service

        Args:
            db: Database session
        """
        self.db = db
        self.audit_service = AuditService(db)

    async def create_role(
        self,
        name: str,
        description: str | None = None,
        *,
        audit: AuditContext | None = None,
    ) -> Role:
        """
        Create a new role

        Args:
            name: Unique role name
            description: Optional role description

        Returns:
            Created Role object

        Raises:
            ValueError: If role name already exists
        """
        # Check if role name already exists
        result = await self.db.execute(select(Role).where(Role.name == name))
        if result.scalar_one_or_none():
            raise ValueError(f"Role '{name}' already exists")

        # Create role
        role = Role(
            name=name,
            description=description,
        )

        self.db.add(role)
        await self.audit_service.log_action(
            action="create",
            resource="role",
            resource_id=role.id,
            details={"name": name, "description": description},
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(role)

        return role

    async def get_role(self, role_id: UUID) -> Role | None:
        """
        Get role by ID

        Args:
            role_id: Role UUID

        Returns:
            Role object if found, None otherwise
        """
        result = await self.db.execute(
            select(Role).where(Role.id == role_id).options(selectinload(Role.permissions))
        )
        return result.scalar_one_or_none()

    async def get_role_by_name(self, name: str) -> Role | None:
        """
        Get role by name

        Args:
            name: Role name to search for

        Returns:
            Role object if found, None otherwise
        """
        result = await self.db.execute(select(Role).where(Role.name == name))
        return result.scalar_one_or_none()

    @staticmethod
    def _apply_search_filter(query, search: str | None):
        """Apply search filter to a role query (shared between list and count)."""
        if search:
            escaped = escape_like_term(search)
            pattern = f"%{escaped}%"
            query = query.where(
                Role.name.ilike(pattern, escape="\\")
                | Role.description.ilike(pattern, escape="\\")
            )
        return query

    async def list_roles(
        self,
        skip: int = 0,
        limit: int = 100,
        search: str | None = None,
    ) -> list[Role]:
        """
        List all roles with pagination and optional search

        Args:
            skip: Number of records to skip (for pagination)
            limit: Maximum number of records to return
            search: Optional search term to filter by name or description

        Returns:
            List of Role objects
        """
        query = select(Role).options(selectinload(Role.permissions))
        query = self._apply_search_filter(query, search)
        query = query.order_by(Role.name.asc(), Role.id.asc())
        query = query.offset(skip).limit(limit)
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def count_roles(self, search: str | None = None) -> int:
        """Return total role count, optionally filtered by search."""
        query = select(func.count(Role.id))
        query = self._apply_search_filter(query, search)
        result = await self.db.execute(query)
        return result.scalar_one()

    async def update_role(
        self,
        role_id: UUID,
        name: str | None = None,
        description: str | None = None,
        *,
        audit: AuditContext | None = None,
    ) -> Role | None:
        """
        Update role information

        Args:
            role_id: Role UUID
            name: New role name (optional)
            description: New description (optional)

        Returns:
            Updated Role object if found, None otherwise

        Raises:
            ValueError: If new role name already exists
        """
        role = await self.get_role(role_id)
        if not role:
            return None

        # Check if new name already exists
        if name and name != role.name:
            result = await self.db.execute(select(Role).where(Role.name == name))
            if result.scalar_one_or_none():
                raise ValueError(f"Role '{name}' already exists")
            role.name = name

        # Update description
        if description is not None:
            role.description = description

        # Log action
        await self.audit_service.log_action(
            action="update",
            resource="role",
            resource_id=role.id,
            details={"name": name, "description": description},
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(role)

        return role

    async def delete_role(
        self,
        role_id: UUID,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Delete a role

        Args:
            role_id: Role UUID

        Returns:
            True if role was deleted, False if role not found
        """
        role = await self.get_role(role_id)
        if not role:
            return False

        await self.db.delete(role)
        await self.audit_service.log_action(
            action="delete",
            resource="role",
            resource_id=role_id,
            details={"name": role.name},
            audit=audit,
        )
        await self.db.commit()

        return True

    # Role-Permission Management

    async def add_permission_to_role(
        self,
        role_id: UUID,
        permission_id: UUID,
    ) -> bool:
        """
        Add a permission to a role

        Args:
            role_id: Role UUID
            permission_id: Permission UUID

        Returns:
            True if permission was added, False if role or permission not found

        Raises:
            ValueError: If permission is already assigned to role
        """
        role = await self.get_role(role_id)
        if not role:
            return False

        # Get permission
        result = await self.db.execute(select(Permission).where(Permission.id == permission_id))
        permission = result.scalar_one_or_none()
        if not permission:
            return False

        # Check if permission is already assigned
        if permission in role.permissions:
            raise ValueError(
                f"Permission '{permission.resource}:{permission.action}' "
                f"is already assigned to role '{role.name}'"
            )

        # Add permission to role
        role.permissions.append(permission)
        await self.db.commit()
        await self.db.refresh(role)

        return True

    async def remove_permission_from_role(
        self,
        role_id: UUID,
        permission_id: UUID,
    ) -> bool:
        """
        Remove a permission from a role

        Args:
            role_id: Role UUID
            permission_id: Permission UUID

        Returns:
            True if permission was removed, False if role or permission not found
        """
        role = await self.get_role(role_id)
        if not role:
            return False

        # Get permission
        result = await self.db.execute(select(Permission).where(Permission.id == permission_id))
        permission = result.scalar_one_or_none()
        if not permission:
            return False

        # Remove permission from role if it exists
        if permission in role.permissions:
            role.permissions.remove(permission)
            await self.db.commit()
            await self.db.refresh(role)

        return True

    async def get_role_permissions(self, role_id: UUID) -> list[Permission]:
        """
        Get all permissions for a role

        Args:
            role_id: Role UUID

        Returns:
            List of Permission objects, empty list if role not found
        """
        role = await self.get_role(role_id)
        if not role:
            return []

        return role.permissions

    async def set_role_permissions(
        self,
        role_id: UUID,
        permission_ids: list[UUID],
    ) -> bool:
        """
        Set all permissions for a role (replaces existing permissions)

        Args:
            role_id: Role UUID
            permission_ids: List of Permission UUIDs

        Returns:
            True if permissions were set, False if role not found

        Raises:
            ValueError: If any permission ID is invalid
        """
        role = await self.get_role(role_id)
        if not role:
            return False

        # Get all permissions
        result = await self.db.execute(select(Permission).where(Permission.id.in_(permission_ids)))
        permissions = list(result.scalars().all())

        # Verify all permission IDs are valid
        if len(permissions) != len(permission_ids):
            raise ValueError("One or more permission IDs are invalid")

        # Replace permissions
        role.permissions = permissions
        await self.db.commit()
        await self.db.refresh(role)

        return True

    # User-Role Management

    async def add_role_to_user(
        self,
        user_id: UUID,
        role_id: UUID,
    ) -> bool:
        """
        Assign a role to a user

        Args:
            user_id: User UUID
            role_id: Role UUID

        Returns:
            True if role was assigned, False if user or role not found

        Raises:
            ValueError: If role is already assigned to user
        """
        # Get user
        result = await self.db.execute(
            select(User).where(User.id == user_id).options(selectinload(User.roles))
        )
        user = result.scalar_one_or_none()
        if not user:
            return False

        # Get role
        role = await self.get_role(role_id)
        if not role:
            return False

        # Check if role is already assigned
        if role in user.roles:
            raise ValueError(f"Role '{role.name}' is already assigned to user '{user.username}'")

        # Add role to user
        user.roles.append(role)
        await self.db.commit()
        await self.db.refresh(user)

        return True

    async def remove_role_from_user(
        self,
        user_id: UUID,
        role_id: UUID,
    ) -> bool:
        """
        Remove a role from a user

        Args:
            user_id: User UUID
            role_id: Role UUID

        Returns:
            True if role was removed, False if user or role not found
        """
        # Get user
        result = await self.db.execute(
            select(User).where(User.id == user_id).options(selectinload(User.roles))
        )
        user = result.scalar_one_or_none()
        if not user:
            return False

        # Get role
        role = await self.get_role(role_id)
        if not role:
            return False

        # Remove role from user if it exists
        if role in user.roles:
            user.roles.remove(role)
            await self.db.commit()
            await self.db.refresh(user)

        return True

    async def get_user_roles(self, user_id: UUID) -> list[Role]:
        """
        Get all roles for a user

        Args:
            user_id: User UUID

        Returns:
            List of Role objects, empty list if user not found
        """
        result = await self.db.execute(
            select(User).where(User.id == user_id).options(selectinload(User.roles))
        )
        user = result.scalar_one_or_none()
        if not user:
            return []

        return user.roles

    async def set_user_roles(
        self,
        user_id: UUID,
        role_ids: list[UUID],
    ) -> bool:
        """
        Set all roles for a user (replaces existing roles)

        Args:
            user_id: User UUID
            role_ids: List of Role UUIDs

        Returns:
            True if roles were set, False if user not found

        Raises:
            ValueError: If any role ID is invalid
        """
        # Get user
        result = await self.db.execute(
            select(User).where(User.id == user_id).options(selectinload(User.roles))
        )
        user = result.scalar_one_or_none()
        if not user:
            return False

        # Get all roles
        result = await self.db.execute(select(Role).where(Role.id.in_(role_ids)))
        roles = list(result.scalars().all())

        # Verify all role IDs are valid
        if len(roles) != len(role_ids):
            raise ValueError("One or more role IDs are invalid")

        # Replace roles
        user.roles = roles
        await self.db.commit()
        await self.db.refresh(user)

        return True

    async def get_users_with_role(self, role_id: UUID) -> list[User]:
        """
        Get all users with a specific role

        Args:
            role_id: Role UUID

        Returns:
            List of User objects, empty list if role not found
        """
        result = await self.db.execute(
            select(Role).where(Role.id == role_id).options(selectinload(Role.users))
        )
        role = result.scalar_one_or_none()
        if not role:
            return []

        return role.users
