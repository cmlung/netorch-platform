"""
RBAC (Role-Based Access Control) utilities

Provides permission checking functions and decorators for authorization.
"""

from collections.abc import Callable
from functools import wraps

from fastapi import HTTPException, status

from app.models.user import User


def check_permission(user: User, resource: str, action: str) -> bool:
    """
    Check if user has permission for resource:action

    Args:
        user: User object to check permissions for
        resource: Resource type (e.g., "device", "task", "user")
        action: Action type (e.g., "create", "read", "update", "delete")

    Returns:
        True if user has permission, False otherwise

    Note:
        Superusers always have all permissions
    """
    # Superusers have all permissions
    if user.is_superuser:
        return True

    # Check if user has the permission through any of their roles
    for role in user.roles:
        for permission in role.permissions:
            if permission.resource == resource and permission.action == action:
                return True

    return False


def check_role(user: User, role_name: str) -> bool:
    """
    Check if user has a specific role

    Args:
        user: User object to check roles for
        role_name: Name of the role to check

    Returns:
        True if user has the role, False otherwise

    Note:
        Superusers are considered to have all roles
    """
    # Superusers have all roles
    if user.is_superuser:
        return True

    # Check if user has the role
    for role in user.roles:
        if role.name == role_name:
            return True

    return False


def require_permission(resource: str, action: str):
    """
    Decorator to require specific permission for an endpoint

    Args:
        resource: Resource type (e.g., "device", "task", "user")
        action: Action type (e.g., "create", "read", "update", "delete")

    Returns:
        Decorator function

    Raises:
        HTTPException: 403 Forbidden if user lacks permission

    Example:
        @app.get("/devices")
        @require_permission("device", "read")
        async def get_devices(current_user: User = Depends(get_current_user)):
            # Only users with "device:read" permission can access
            pass
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract current_user from kwargs
            current_user = kwargs.get("current_user")

            if not current_user:
                # Try to find current_user in args (for positional arguments)
                for arg in args:
                    if isinstance(arg, User):
                        current_user = arg
                        break

            if not current_user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required",
                )

            # Check permission
            if not check_permission(current_user, resource, action):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Permission denied: {resource}:{action}",
                )

            # Call the original function
            return await func(*args, **kwargs)

        return wrapper

    return decorator


def require_role(role_name: str):
    """
    Decorator to require specific role for an endpoint

    Args:
        role_name: Name of the required role (e.g., "admin", "operator")

    Returns:
        Decorator function

    Raises:
        HTTPException: 403 Forbidden if user lacks role

    Example:
        @app.delete("/users/{user_id}")
        @require_role("admin")
        async def delete_user(
            user_id: UUID,
            current_user: User = Depends(get_current_user)
        ):
            # Only admins can access
            pass
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract current_user from kwargs
            current_user = kwargs.get("current_user")

            if not current_user:
                # Try to find current_user in args (for positional arguments)
                for arg in args:
                    if isinstance(arg, User):
                        current_user = arg
                        break

            if not current_user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required",
                )

            # Check role
            if not check_role(current_user, role_name):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Role required: {role_name}",
                )

            # Call the original function
            return await func(*args, **kwargs)

        return wrapper

    return decorator


def require_any_permission(permissions: list[tuple[str, str]]):
    """
    Decorator to require any one of multiple permissions for an endpoint

    Args:
        permissions: List of (resource, action) tuples

    Returns:
        Decorator function

    Raises:
        HTTPException: 403 Forbidden if user lacks all permissions

    Example:
        @app.get("/devices")
        @require_any_permission([("device", "read"), ("device", "admin")])
        async def get_devices(current_user: User = Depends(get_current_user)):
            # Users with either "device:read" or "device:admin" can access
            pass
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract current_user from kwargs
            current_user = kwargs.get("current_user")

            if not current_user:
                # Try to find current_user in args (for positional arguments)
                for arg in args:
                    if isinstance(arg, User):
                        current_user = arg
                        break

            if not current_user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required",
                )

            # Check if user has any of the permissions
            has_permission = False
            for resource, action in permissions:
                if check_permission(current_user, resource, action):
                    has_permission = True
                    break

            if not has_permission:
                permission_str = ", ".join([f"{r}:{a}" for r, a in permissions])
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"One of these permissions required: {permission_str}",
                )

            # Call the original function
            return await func(*args, **kwargs)

        return wrapper

    return decorator


def require_all_permissions(permissions: list[tuple[str, str]]):
    """
    Decorator to require all of multiple permissions for an endpoint

    Args:
        permissions: List of (resource, action) tuples

    Returns:
        Decorator function

    Raises:
        HTTPException: 403 Forbidden if user lacks any permission

    Example:
        @app.post("/devices/{device_id}/execute")
        @require_all_permissions([("device", "read"), ("task", "execute")])
        async def execute_task(current_user: User = Depends(get_current_user)):
            # Users must have both "device:read" and "task:execute"
            pass
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract current_user from kwargs
            current_user = kwargs.get("current_user")

            if not current_user:
                # Try to find current_user in args (for positional arguments)
                for arg in args:
                    if isinstance(arg, User):
                        current_user = arg
                        break

            if not current_user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required",
                )

            # Check if user has all permissions
            missing_permissions = []
            for resource, action in permissions:
                if not check_permission(current_user, resource, action):
                    missing_permissions.append(f"{resource}:{action}")

            if missing_permissions:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Missing permissions: {', '.join(missing_permissions)}",
                )

            # Call the original function
            return await func(*args, **kwargs)

        return wrapper

    return decorator


def require_any_role(role_names: list[str]):
    """
    Decorator to require any one of multiple roles for an endpoint

    Args:
        role_names: List of role names

    Returns:
        Decorator function

    Raises:
        HTTPException: 403 Forbidden if user lacks all roles

    Example:
        @app.get("/admin/dashboard")
        @require_any_role(["admin", "superadmin"])
        async def admin_dashboard(current_user: User = Depends(get_current_user)):
            # Users with either "admin" or "superadmin" role can access
            pass
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract current_user from kwargs
            current_user = kwargs.get("current_user")

            if not current_user:
                # Try to find current_user in args (for positional arguments)
                for arg in args:
                    if isinstance(arg, User):
                        current_user = arg
                        break

            if not current_user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required",
                )

            # Check if user has any of the roles
            has_role = False
            for role_name in role_names:
                if check_role(current_user, role_name):
                    has_role = True
                    break

            if not has_role:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"One of these roles required: {', '.join(role_names)}",
                )

            # Call the original function
            return await func(*args, **kwargs)

        return wrapper

    return decorator


def get_user_permissions(user: User) -> set[tuple[str, str]]:
    """
    Get all permissions for a user

    Args:
        user: User object

    Returns:
        Set of (resource, action) tuples representing all user permissions

    Note:
        This function returns an empty set for superusers since they
        implicitly have all permissions. Use check_permission() instead
        for actual permission checking.
    """
    if user.is_superuser:
        # Superusers have all permissions, but we return empty set
        # to avoid enumerating all possible permissions
        return set()

    permissions = set()
    for role in user.roles:
        for permission in role.permissions:
            permissions.add((permission.resource, permission.action))

    return permissions


def get_user_roles(user: User) -> set[str]:
    """
    Get all role names for a user

    Args:
        user: User object

    Returns:
        Set of role name strings
    """
    return {role.name for role in user.roles}
