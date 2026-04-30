"""
Initialize basic permissions in the database

This script creates the standard permissions for the NetOrch system.
Run this after database migration to set up the initial permissions.
"""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.services.permission_service import PermissionService

# Define standard permissions
STANDARD_PERMISSIONS = [
    # Device permissions
    {"resource": "device", "action": "create", "description": "Create new devices"},
    {"resource": "device", "action": "read", "description": "View device information"},
    {"resource": "device", "action": "update", "description": "Update device information"},
    {"resource": "device", "action": "delete", "description": "Delete devices"},
    # Group permissions
    {"resource": "group", "action": "create", "description": "Create device groups"},
    {"resource": "group", "action": "read", "description": "View device groups"},
    {"resource": "group", "action": "update", "description": "Update device groups"},
    {"resource": "group", "action": "delete", "description": "Delete device groups"},
    # Credential permissions
    {"resource": "credential", "action": "create", "description": "Create credentials"},
    {"resource": "credential", "action": "read", "description": "View credentials"},
    {"resource": "credential", "action": "update", "description": "Update credentials"},
    {"resource": "credential", "action": "delete", "description": "Delete credentials"},
    # API Key permissions
    {"resource": "apikey", "action": "create", "description": "Create API keys"},
    {"resource": "apikey", "action": "read", "description": "View API keys"},
    {"resource": "apikey", "action": "update", "description": "Update API keys"},
    {"resource": "apikey", "action": "delete", "description": "Delete API keys"},
    # Task permissions
    {"resource": "task", "action": "create", "description": "Create tasks"},
    {"resource": "task", "action": "read", "description": "View tasks"},
    {"resource": "task", "action": "update", "description": "Update tasks"},
    {"resource": "task", "action": "delete", "description": "Delete tasks"},
    {"resource": "task", "action": "execute", "description": "Execute tasks"},
    # Execution permissions
    {"resource": "execution", "action": "read", "description": "View task executions"},
    {"resource": "execution", "action": "cancel", "description": "Cancel running executions"},
    {"resource": "execution", "action": "retry", "description": "Retry failed executions"},
    # User permissions
    {"resource": "user", "action": "create", "description": "Create users"},
    {"resource": "user", "action": "read", "description": "View user information"},
    {"resource": "user", "action": "update", "description": "Update user information"},
    {"resource": "user", "action": "delete", "description": "Delete users"},
    # Role permissions
    {"resource": "role", "action": "create", "description": "Create roles"},
    {"resource": "role", "action": "read", "description": "View roles"},
    {"resource": "role", "action": "update", "description": "Update roles"},
    {"resource": "role", "action": "delete", "description": "Delete roles"},
    # Permission permissions
    {"resource": "permission", "action": "create", "description": "Create permissions"},
    {"resource": "permission", "action": "read", "description": "View permissions"},
    {"resource": "permission", "action": "update", "description": "Update permissions"},
    {"resource": "permission", "action": "delete", "description": "Delete permissions"},
    # Audit log permissions
    {"resource": "audit_log", "action": "read", "description": "View audit logs"},
    {"resource": "audit_log", "action": "export", "description": "Export audit logs"},
    # System log permissions
    {"resource": "system_log", "action": "read", "description": "View system logs"},
    {"resource": "system_log", "action": "export", "description": "Export system logs"},
    # Execution Run permissions
    {"resource": "execution_run", "action": "read", "description": "View execution run details"},
    # Site permissions
    {"resource": "site", "action": "read", "description": "View site information"},
    # Script permissions
    {"resource": "script", "action": "create", "description": "Create scripts"},
    {"resource": "script", "action": "read", "description": "View scripts"},
    {"resource": "script", "action": "update", "description": "Update scripts"},
    {"resource": "script", "action": "delete", "description": "Delete scripts"},
    {"resource": "script", "action": "execute", "description": "Execute scripts"},
    # Config permissions
    {"resource": "config", "action": "create", "description": "Create configurations"},
    {"resource": "config", "action": "read", "description": "View configurations"},
    {"resource": "config", "action": "update", "description": "Update configurations"},
    {"resource": "config", "action": "delete", "description": "Delete configurations"},
    # Schedule permissions
    {"resource": "schedule", "action": "create", "description": "Create schedules"},
    {"resource": "schedule", "action": "read", "description": "View schedules"},
    {"resource": "schedule", "action": "update", "description": "Update schedules"},
    {"resource": "schedule", "action": "delete", "description": "Delete schedules"},
    # SolarWinds permissions
    {"resource": "solarwinds", "action": "read", "description": "View SolarWinds data"},
    {"resource": "solarwinds", "action": "execute", "description": "Execute SolarWinds operations"},
    # AI permissions
    {"resource": "ai", "action": "read", "description": "Use AI chat and view AI results"},
    {"resource": "ai", "action": "execute", "description": "Execute AI reviews and agent chat"},
]


async def init_permissions():
    """Initialize standard permissions in the database"""
    print("Initializing permissions...")

    # Create engine and session
    engine = create_async_engine(settings.database_url)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        permission_service = PermissionService(session)

        created_count = 0
        skipped_count = 0

        for perm_data in STANDARD_PERMISSIONS:
            try:
                # Check if permission already exists
                existing = await permission_service.get_permission_by_resource_action(
                    resource=perm_data["resource"], action=perm_data["action"]
                )

                if existing:
                    print(
                        f"  ⏭️  Skipped: {perm_data['resource']}:{perm_data['action']} (already exists)"
                    )
                    skipped_count += 1
                    continue

                # Create permission
                permission = await permission_service.create_permission(
                    resource=perm_data["resource"],
                    action=perm_data["action"],
                    description=perm_data["description"],
                )

                print(f"  ✅ Created: {permission.resource}:{permission.action}")
                created_count += 1

            except Exception as e:
                print(f"  ❌ Error creating {perm_data['resource']}:{perm_data['action']}: {e}")

    await engine.dispose()

    print("\n✨ Initialization complete!")
    print(f"   Created: {created_count} permissions")
    print(f"   Skipped: {skipped_count} permissions (already existed)")
    print(f"   Total: {len(STANDARD_PERMISSIONS)} permissions")


if __name__ == "__main__":
    asyncio.run(init_permissions())
