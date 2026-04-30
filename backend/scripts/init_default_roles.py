"""
Initialize default roles with appropriate permissions

This script creates standard roles that can be assigned to users:
- Admin: Full access to all resources
- Developer: Development and testing access
- Operator: Operational tasks access
- Viewer: Read-only access

Run this script after init_permissions.py to set up the role-based access control system.
Idempotent: re-running diffs current permissions vs desired and resyncs (add missing, remove extra).
"""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.models.permission import Permission
from app.models.role import Role, role_permissions

# Define default roles and their permission patterns
DEFAULT_ROLES = {
    "Admin": {
        "description": "System Administrator - Full access to all resources",
        "permissions": ["*:*"],
    },
    "Developer": {
        "description": "Developer - Full CRUD on operational resources, read-only on admin resources",
        "permissions": [
            "device:*",
            "group:*",
            "credential:*",
            "site:read",
            "task:*",
            "execution:*",
            "execution_run:read",
            "script:*",
            "config:*",
            "schedule:*",
            "solarwinds:*",
            "ai:*",
            "system_log:read",
        ],
    },
    "Operator": {
        "description": "Operator - Execute tasks, view resources, read-only on most resources",
        "permissions": [
            "device:read",
            "group:read",
            "credential:read",
            "site:read",
            "task:read",
            "task:execute",
            "execution:read",
            "execution:cancel",
            "execution:retry",
            "execution_run:read",
            "script:read",
            "config:read",
            "schedule:read",
            "solarwinds:read",
            "ai:read",
            "system_log:read",
        ],
    },
    "Viewer": {
        "description": "Viewer - Read-only access to operational resources",
        "permissions": [
            "device:read",
            "group:read",
            "credential:read",
            "site:read",
            "task:read",
            "execution:read",
            "execution_run:read",
            "script:read",
            "config:read",
            "schedule:read",
            "solarwinds:read",
            "ai:read",
            "system_log:read",
        ],
    },
}


def match_permission(permission: Permission, pattern: str) -> bool:
    """
    Check if a permission matches a pattern.

    Patterns:
    - "*:*" matches all permissions
    - "device:*" matches all device permissions
    - "device:read" matches exact permission

    Uses split(":", 1) for forward-compatibility with namespaced patterns.
    """
    if pattern == "*:*":
        return True

    resource, action = pattern.split(":", 1)

    if action == "*":
        return permission.resource == resource

    return permission.resource == resource and permission.action == action


async def init_default_roles():
    """Initialize or resync default roles with permissions."""
    engine = create_async_engine(settings.database_url)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        result = await session.execute(select(Permission))
        all_permissions = result.scalars().all()
        if not all_permissions:
            print("No permissions found. Run init_permissions.py first.")
            sys.exit(1)

        print(f"Found {len(all_permissions)} permissions")

        for role_name, role_config in DEFAULT_ROLES.items():
            # Resolve desired permission set
            desired = {
                p.id
                for p in all_permissions
                if any(match_permission(p, pat) for pat in role_config["permissions"])
            }

            result = await session.execute(select(Role).where(Role.name == role_name))
            existing_role = result.scalar_one_or_none()

            if existing_role:
                # Diff and resync
                result = await session.execute(
                    select(role_permissions.c.permission_id).where(
                        role_permissions.c.role_id == existing_role.id
                    )
                )
                current = {row[0] for row in result.all()}
                to_add = desired - current
                to_remove = current - desired

                if to_add:
                    for pid in to_add:
                        await session.execute(
                            role_permissions.insert().values(
                                role_id=existing_role.id, permission_id=pid
                            )
                        )
                if to_remove:
                    for pid in to_remove:
                        await session.execute(
                            role_permissions.delete().where(
                                role_permissions.c.role_id == existing_role.id,
                                role_permissions.c.permission_id == pid,
                            )
                        )
                print(
                    f"  Resynced '{role_name}': "
                    f"+{len(to_add)} -{len(to_remove)} (total {len(desired)})"
                )
            else:
                # Create new role
                role = Role(name=role_name, description=role_config["description"])
                session.add(role)
                await session.flush()
                for pid in desired:
                    await session.execute(
                        role_permissions.insert().values(role_id=role.id, permission_id=pid)
                    )
                print(f"  Created '{role_name}' with {len(desired)} permissions")

        await session.commit()
        print("\nRole initialization complete!")

    await engine.dispose()


if __name__ == "__main__":
    print("Initializing default roles...")
    print("=" * 60)
    asyncio.run(init_default_roles())
