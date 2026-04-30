"""
Migrate existing users to default Viewer role.

Finds all non-superuser users who have no roles assigned and assigns them
the Viewer role. Safe to run multiple times (idempotent).

Usage:
    cd backend
    uv run python scripts/migrate_users_to_default_role.py
"""

import asyncio
import sys
from pathlib import Path

# Add backend to path for imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.models.role import Role, user_roles
from app.models.user import User


async def migrate_users_to_default_role(
    default_role_name: str = "Viewer",
) -> None:
    """Assign default role to users who have no roles."""
    engine = create_async_engine(settings.database_url, echo=False)

    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            # Find the default role
            result = await session.execute(
                select(Role).where(Role.name == default_role_name)
            )
            default_role = result.scalar_one_or_none()
            if not default_role:
                print(f"ERROR: Role '{default_role_name}' not found. Run init_default_roles.py first.")
                return

            # Find all non-superuser users with their roles loaded
            result = await session.execute(
                select(User)
                .where(User.is_superuser.is_(False))
                .options(selectinload(User.roles))
            )
            users = result.scalars().all()

            assigned_count = 0
            skipped_count = 0

            for user in users:
                if user.roles:
                    skipped_count += 1
                    continue

                # Assign default role
                await session.execute(
                    user_roles.insert().values(
                        user_id=user.id, role_id=default_role.id
                    )
                )
                assigned_count += 1
                print(f"  Assigned {default_role_name} to: {user.username} ({user.email})")

            await session.commit()

            print(f"\nMigration complete:")
            print(f"  Assigned: {assigned_count} users")
            print(f"  Skipped (already have roles): {skipped_count} users")
            print(f"  Superusers: excluded from migration")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(migrate_users_to_default_role())
