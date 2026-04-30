#!/usr/bin/env python3
"""
清理測試帳號並建立正式的測試使用者
"""

import asyncio
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.models.user import User
from app.services.auth_service import AuthService


async def cleanup_and_setup():
    """清理測試帳號並建立新的測試使用者"""
    engine = create_async_engine(settings.database_url)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        print("🧹 清理測試帳號...")

        # 刪除所有測試帳號（保留真實使用者）
        # 測試帳號通常以 user_, newuser_, loginuser_ 等開頭
        test_patterns = [
            "user_%",
            "newuser_%",
            "loginuser_%",
            "logoutuser_%",
            "refreshuser_%",
            "profileuser_%",
            "resetuser_%",
            "changepwuser_%",
            "wrongoldpw_%",
            "updated_%",
            "testuser%",
        ]

        total_deleted = 0
        for pattern in test_patterns:
            result = await session.execute(delete(User).where(User.username.like(pattern)))
            deleted = result.rowcount
            total_deleted += deleted
            if deleted > 0:
                print(f"  - 刪除 {deleted} 個帳號 (pattern: {pattern})")

        await session.commit()
        print(f"✅ 總共刪除 {total_deleted} 個測試帳號\n")

        # 建立測試使用者
        print("👤 建立測試使用者...")
        auth_service = AuthService()

        # 檢查是否已存在 admin
        existing_admin = await session.execute(select(User).where(User.username == "admin"))
        if existing_admin.scalar_one_or_none():
            print("  ⚠️  admin 帳號已存在，跳過建立")
        else:
            admin = User(
                id=uuid.uuid4(),
                username="admin",
                email="admin@example.com",
                hashed_password=auth_service.hash_password("admin123"),
                is_active=True,
                is_superuser=True,
                created_at=datetime.now(UTC),
            )
            session.add(admin)
            print("  ✅ 建立 admin 帳號: admin (superuser)")

        # 檢查是否已存在 testuser
        existing_testuser = await session.execute(select(User).where(User.username == "testuser"))
        if existing_testuser.scalar_one_or_none():
            print("  ⚠️  testuser 帳號已存在，跳過建立")
        else:
            testuser = User(
                id=uuid.uuid4(),
                username="testuser",
                email="testuser@example.com",
                hashed_password=auth_service.hash_password("test123"),
                is_active=True,
                is_superuser=False,
                created_at=datetime.now(UTC),
            )
            session.add(testuser)
            print("  ✅ 建立 testuser 帳號: testuser (regular user)")

        await session.commit()

        # 顯示最終使用者列表
        print("\n📋 當前使用者列表:")
        result = await session.execute(select(User))
        users = result.scalars().all()

        for user in users:
            role = "superuser" if user.is_superuser else "user"
            print(f"  - {user.username} ({user.email}) [{role}]")

        print(f"\n✨ 完成！總共 {len(users)} 個使用者")
        print("\n🔑 測試帳號資訊:")
        print("  Admin: admin / admin123")
        print("  User:  testuser / test123")


if __name__ == "__main__":
    asyncio.run(cleanup_and_setup())
