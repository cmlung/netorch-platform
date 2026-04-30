"""
Device-level distributed lock service.

Uses PostgreSQL advisory locks to prevent concurrent execution on the same device
across multiple Celery workers/processes.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.core.database import engine
from app.core.logging import logger


class DeviceLockError(RuntimeError):
    """Base exception for device lock failures."""


class DeviceLockNotAcquiredError(DeviceLockError):
    """Raised when a device lock cannot be acquired."""


class DeviceExecutionLock:
    """
    PostgreSQL advisory lock for serializing execution per device.

    Lock key is namespaced by `lock_scope` and `device_id` to avoid collisions
    with other advisory lock usages.
    """

    def __init__(
        self,
        device_id: UUID,
        lock_scope: str = "execution",
        db_engine: AsyncEngine | None = None,
    ):
        self.device_id = device_id
        self.lock_scope = lock_scope
        self.db_engine = db_engine or engine
        self._connection: AsyncConnection | None = None
        self._acquired = False

    @property
    def lock_key(self) -> str:
        return f"netorch:{self.lock_scope}:{self.device_id}"

    async def acquire(self) -> bool:
        """Attempt to acquire lock without blocking."""
        if self._acquired:
            return True

        if self._connection is None:
            self._connection = await self.db_engine.connect()

        if self._connection.dialect.name != "postgresql":
            # Tests and production use PostgreSQL. For other dialects we degrade
            # gracefully to avoid hard-failing unrelated flows.
            logger.warning(
                "device_lock_non_postgresql_fallback",
                dialect=self._connection.dialect.name,
                device_id=str(self.device_id),
                lock_scope=self.lock_scope,
            )
            self._acquired = True
            return True

        result = await self._connection.execute(
            text("SELECT pg_try_advisory_lock(hashtextextended(:lock_key, 0))"),
            {"lock_key": self.lock_key},
        )
        acquired = bool(result.scalar())
        self._acquired = acquired

        if not acquired:
            await self._connection.close()
            self._connection = None

        return acquired

    async def release(self) -> None:
        """Release lock if held and close dedicated connection."""
        if self._connection is None:
            self._acquired = False
            return

        try:
            if self._acquired and self._connection.dialect.name == "postgresql":
                await self._connection.execute(
                    text("SELECT pg_advisory_unlock(hashtextextended(:lock_key, 0))"),
                    {"lock_key": self.lock_key},
                )
        finally:
            await self._connection.close()
            self._connection = None
            self._acquired = False

    async def __aenter__(self):
        acquired = await self.acquire()
        if not acquired:
            raise DeviceLockNotAcquiredError(
                f"Device lock busy for {self.device_id} ({self.lock_scope})"
            )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.release()
