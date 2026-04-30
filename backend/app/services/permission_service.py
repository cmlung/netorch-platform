"""
Permission management service

Provides permission CRUD operations and permission queries.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.permission import Permission


class PermissionService:
    """Service for permission management operations"""

    def __init__(self, db: AsyncSession):
        """
        Initialize permission service

        Args:
            db: Database session
        """
        self.db = db

    async def create_permission(
        self,
        resource: str,
        action: str,
        description: str | None = None,
    ) -> Permission:
        """
        Create a new permission

        Args:
            resource: Resource type (e.g., "device", "task", "user")
            action: Action type (e.g., "create", "read", "update", "delete")
            description: Optional permission description

        Returns:
            Created Permission object

        Raises:
            ValueError: If permission (resource, action) already exists
        """
        # Check if permission already exists
        result = await self.db.execute(
            select(Permission).where(
                Permission.resource == resource,
                Permission.action == action,
            )
        )
        if result.scalar_one_or_none():
            raise ValueError(f"Permission '{resource}:{action}' already exists")

        # Create permission
        permission = Permission(
            resource=resource,
            action=action,
            description=description,
        )

        self.db.add(permission)
        await self.db.commit()
        await self.db.refresh(permission)

        return permission

    async def get_permission(self, permission_id: UUID) -> Permission | None:
        """
        Get permission by ID

        Args:
            permission_id: Permission UUID

        Returns:
            Permission object if found, None otherwise
        """
        result = await self.db.execute(select(Permission).where(Permission.id == permission_id))
        return result.scalar_one_or_none()

    async def get_permission_by_resource_action(
        self,
        resource: str,
        action: str,
    ) -> Permission | None:
        """
        Get permission by resource and action

        Args:
            resource: Resource type
            action: Action type

        Returns:
            Permission object if found, None otherwise
        """
        result = await self.db.execute(
            select(Permission).where(
                Permission.resource == resource,
                Permission.action == action,
            )
        )
        return result.scalar_one_or_none()

    async def list_permissions(
        self,
        skip: int = 0,
        limit: int = 100,
        resource: str | None = None,
        action: str | None = None,
    ) -> list[Permission]:
        """
        List permissions with optional filtering

        Args:
            skip: Number of records to skip (for pagination)
            limit: Maximum number of records to return
            resource: Filter by resource type (optional)
            action: Filter by action type (optional)

        Returns:
            List of Permission objects
        """
        query = select(Permission)

        # Apply filters
        if resource:
            query = query.where(Permission.resource == resource)
        if action:
            query = query.where(Permission.action == action)

        # Apply pagination
        query = query.offset(skip).limit(limit)

        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def update_permission(
        self,
        permission_id: UUID,
        resource: str | None = None,
        action: str | None = None,
        description: str | None = None,
    ) -> Permission | None:
        """
        Update permission information

        Args:
            permission_id: Permission UUID
            resource: New resource type (optional)
            action: New action type (optional)
            description: New description (optional)

        Returns:
            Updated Permission object if found, None otherwise

        Raises:
            ValueError: If new (resource, action) combination already exists
        """
        permission = await self.get_permission(permission_id)
        if not permission:
            return None

        # Check if new (resource, action) already exists
        if (resource or action) and (
            resource != permission.resource or action != permission.action
        ):
            new_resource = resource if resource else permission.resource
            new_action = action if action else permission.action

            result = await self.db.execute(
                select(Permission).where(
                    Permission.resource == new_resource,
                    Permission.action == new_action,
                )
            )
            if result.scalar_one_or_none():
                raise ValueError(f"Permission '{new_resource}:{new_action}' already exists")

            if resource:
                permission.resource = resource
            if action:
                permission.action = action

        # Update description
        if description is not None:
            permission.description = description

        await self.db.commit()
        await self.db.refresh(permission)

        return permission

    async def delete_permission(self, permission_id: UUID) -> bool:
        """
        Delete a permission

        Args:
            permission_id: Permission UUID

        Returns:
            True if permission was deleted, False if permission not found
        """
        permission = await self.get_permission(permission_id)
        if not permission:
            return False

        await self.db.delete(permission)
        await self.db.commit()

        return True

    async def get_permissions_by_resource(self, resource: str) -> list[Permission]:
        """
        Get all permissions for a specific resource

        Args:
            resource: Resource type

        Returns:
            List of Permission objects
        """
        result = await self.db.execute(select(Permission).where(Permission.resource == resource))
        return list(result.scalars().all())

    async def get_permissions_by_action(self, action: str) -> list[Permission]:
        """
        Get all permissions for a specific action

        Args:
            action: Action type

        Returns:
            List of Permission objects
        """
        result = await self.db.execute(select(Permission).where(Permission.action == action))
        return list(result.scalars().all())

    async def batch_create_permissions(
        self,
        permissions: list[tuple[str, str, str | None]],
    ) -> list[Permission]:
        """
        Create multiple permissions at once

        Args:
            permissions: List of tuples (resource, action, description)

        Returns:
            List of created Permission objects

        Raises:
            ValueError: If any permission already exists
        """
        created_permissions = []

        for resource, action, description in permissions:
            # Check if permission already exists
            result = await self.db.execute(
                select(Permission).where(
                    Permission.resource == resource,
                    Permission.action == action,
                )
            )
            if result.scalar_one_or_none():
                raise ValueError(f"Permission '{resource}:{action}' already exists")

            # Create permission
            permission = Permission(
                resource=resource,
                action=action,
                description=description,
            )
            self.db.add(permission)
            created_permissions.append(permission)

        await self.db.commit()

        # Refresh all created permissions
        for permission in created_permissions:
            await self.db.refresh(permission)

        return created_permissions

    async def get_all_resources(self) -> list[str]:
        """
        Get all unique resource types

        Returns:
            List of unique resource type strings
        """
        result = await self.db.execute(select(Permission.resource).distinct())
        return list(result.scalars().all())

    async def get_all_actions(self) -> list[str]:
        """
        Get all unique action types

        Returns:
            List of unique action type strings
        """
        result = await self.db.execute(select(Permission.action).distinct())
        return list(result.scalars().all())
