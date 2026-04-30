"""
Core module

Core functionality including configuration, database, and RBAC
"""

from app.core.rbac import (
    check_permission,
    check_role,
    get_user_permissions,
    get_user_roles,
    require_all_permissions,
    require_any_permission,
    require_any_role,
    require_permission,
    require_role,
)

__all__ = [
    "check_permission",
    "check_role",
    "require_permission",
    "require_role",
    "require_any_permission",
    "require_all_permissions",
    "require_any_role",
    "get_user_permissions",
    "get_user_roles",
]
