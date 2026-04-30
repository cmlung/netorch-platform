"""
Configuration management service

Provides operations for backing up device configurations, retrieving history,
and calculating diffs between versions.
"""

import difflib
import hashlib
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit_context import AuditContext
from app.models.device import DeviceConfig
from app.services.audit_service import AuditService


class ConfigService:
    """Service for device configuration management"""

    def __init__(self, db: AsyncSession):
        """
        Initialize config service

        Args:
            db: Database session
        """
        self.db = db
        self.audit_service = AuditService(db)

    async def create_backup(
        self,
        device_id: UUID,
        content: str | None = None,
        status: str = "success",
        error_message: str | None = None,
        *,
        audit: AuditContext | None = None,
    ) -> DeviceConfig:
        """
        Create a new configuration backup

        Args:
            device_id: Device UUID
            content: Configuration content (optional for pending)
            status: Backup status (pending, success, failed)
            error_message: Error message if failed
            user_id: User ID who triggered the backup (optional)

        Returns:
            Created DeviceConfig object
        """
        # Calculate hash if content is provided
        config_hash = "pending"
        if content:
            config_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()

            # Check if content has changed from latest (only for success status)
            if status == "success":
                latest = await self.get_latest_successful_config(device_id)
                if latest and latest.config_hash == config_hash:
                    return latest

        config = DeviceConfig(
            device_id=device_id,
            content=content,
            config_hash=config_hash,
            status=status,
            error_message=error_message,
        )

        self.db.add(config)
        await self.audit_service.log_action(
            action="backup",
            resource="device",
            resource_id=device_id,
            details={"config_id": str(config.id), "status": status},
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(config)

        return config

    async def get_latest_config(self, device_id: UUID) -> DeviceConfig | None:
        """
        Get the latest configuration for a device
        """
        result = await self.db.execute(
            select(DeviceConfig)
            .where(DeviceConfig.device_id == device_id)
            .order_by(DeviceConfig.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_latest_successful_config(self, device_id: UUID) -> DeviceConfig | None:
        """Get the latest config with status='success' for a device."""
        result = await self.db.execute(
            select(DeviceConfig)
            .where(DeviceConfig.device_id == device_id)
            .where(DeviceConfig.status == "success")
            .order_by(DeviceConfig.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_config_history(self, device_id: UUID, limit: int = 50) -> list[DeviceConfig]:
        """
        Get configuration history for a device
        """
        result = await self.db.execute(
            select(DeviceConfig)
            .where(DeviceConfig.device_id == device_id)
            .order_by(DeviceConfig.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_config(self, config_id: UUID) -> DeviceConfig | None:
        """
        Get a specific configuration backup
        """
        result = await self.db.execute(select(DeviceConfig).where(DeviceConfig.id == config_id))
        return result.scalar_one_or_none()

    async def get_config_diff(self, config_id_a: UUID, config_id_b: UUID) -> dict:
        """
        Calculate diff between two configurations

        Returns:
            Dictionary containing diff information
        """
        config_a = await self.get_config(config_id_a)
        config_b = await self.get_config(config_id_b)

        if not config_a or not config_b:
            raise ValueError("One or both configuration versions not found")

        # Check if configs have content (not pending/failed)
        if config_a.content is None:
            raise ValueError(
                f"Configuration {config_id_a} has no content (status: {config_a.status})"
            )
        if config_b.content is None:
            raise ValueError(
                f"Configuration {config_id_b} has no content (status: {config_b.status})"
            )

        # Use difflib to generate unified diff
        diff = difflib.unified_diff(
            config_a.content.splitlines(),
            config_b.content.splitlines(),
            fromfile=f"v{config_a.created_at.strftime('%Y-%m-%d %H:%M')}",
            tofile=f"v{config_b.created_at.strftime('%Y-%m-%d %H:%M')}",
            lineterm="",
        )

        return {
            "diff_content": "\n".join(list(diff)),
            "left_id": str(config_a.id),
            "right_id": str(config_b.id),
            "left_date": config_a.created_at,
            "right_date": config_b.created_at,
        }

    @staticmethod
    def summarize_diff(diff_content: str) -> dict[str, int]:
        """Return compact diff statistics for timeline logging."""
        added = 0
        removed = 0
        for line in diff_content.splitlines():
            if line.startswith("+++") or line.startswith("---"):
                continue
            if line.startswith("+"):
                added += 1
            elif line.startswith("-"):
                removed += 1
        return {
            "added": added,
            "removed": removed,
            "changed": added + removed,
        }
