"""
Device group management service

Provides device group CRUD operations, device membership management,
and group-device relationship operations.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit_context import AuditContext
from app.core.db_utils import escape_like_term
from app.models.device import Device
from app.models.group import DeviceGroup, device_group_members
from app.services.audit_service import AuditService

if TYPE_CHECKING:
    from app.models.credential import Credential


class DeviceGroupService:
    """Service for device group management operations"""

    def __init__(self, db: AsyncSession):
        """
        Initialize device group service

        Args:
            db: Database session
        """
        self.db = db
        self.audit_service = AuditService(db)

    async def create_group(
        self,
        name: str,
        description: str | None = None,
        variables: dict | None = None,
        *,
        audit: AuditContext | None = None,
    ) -> DeviceGroup:
        """
        Create a new device group

        Args:
            name: Unique group name
            description: Optional description of the group
            variables: Optional group variables

        Returns:
            Created DeviceGroup object

        Raises:
            ValueError: If group name already exists
            Exception: If group creation fails
        """
        # Check if group name already exists
        result = await self.db.execute(select(DeviceGroup).where(DeviceGroup.name == name))
        if result.scalar_one_or_none():
            raise ValueError(f"Group name '{name}' already exists")

        # Create group
        group = DeviceGroup(
            name=name,
            description=description,
            variables=variables or {},
        )

        self.db.add(group)
        await self.audit_service.log_action(
            action="create",
            resource="group",
            resource_id=group.id,
            details={"name": name, "description": description},
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(group)

        return group

    async def get_group(self, group_id: UUID) -> DeviceGroup | None:
        """
        Get device group by ID

        Args:
            group_id: DeviceGroup UUID

        Returns:
            DeviceGroup object if found, None otherwise
        """
        result = await self.db.execute(
            select(DeviceGroup)
            .where(DeviceGroup.id == group_id)
            .options(selectinload(DeviceGroup.devices), selectinload(DeviceGroup.credentials))
        )
        return result.scalar_one_or_none()

    async def get_group_by_name(self, name: str) -> DeviceGroup | None:
        """
        Get device group by name

        Args:
            name: Group name to search for

        Returns:
            DeviceGroup object if found, None otherwise
        """
        result = await self.db.execute(select(DeviceGroup).where(DeviceGroup.name == name))
        return result.scalar_one_or_none()

    async def list_groups(
        self,
        skip: int = 0,
        limit: int = 100,
        search: str | None = None,
        group_type: str | None = None,
        sort_by: str = "name",
        sort_order: str = "asc",
        device_types: list[str] | None = None,
    ) -> tuple[list[DeviceGroup], int, dict[UUID, int] | None]:
        """
        List device groups with optional filtering

        Args:
            skip: Number of records to skip (for pagination)
            limit: Maximum number of records to return
            search: Search query for group name (optional)
            group_type: Filter by group type ('region', 'site', 'manual')
            device_types: When provided, compute filtered_device_count per group

        Returns:
            Tuple of (List[DeviceGroup], total_count, filtered_counts_or_None)
            filtered_counts is a dict[UUID, int] mapping group_id to filtered count,
            or None when device_types is not provided.
        """
        query = select(DeviceGroup)
        count_query = select(func.count(DeviceGroup.id))

        # 只搜尋 name 欄位（與 device 頁面的行為一致）
        if search:
            # Escape SQL LIKE wildcards: _ 和 % 需要被 escape
            search_escaped = escape_like_term(search)
            search_filter = f"%{search_escaped}%"
            query = query.where(DeviceGroup.name.ilike(search_filter, escape="\\"))
            count_query = count_query.where(DeviceGroup.name.ilike(search_filter, escape="\\"))

        # Filter by group_type
        # Logic:
        # - region: group_type = 'region'
        # - site: has site_id but group_type != 'region'
        # - manual: no site_id and group_type != 'region'
        if group_type:
            group_type_expr = DeviceGroup.variables.op("->>")("group_type")
            site_id_expr = DeviceGroup.variables.op("->>")("site_id")

            if group_type == "region":
                # Region groups: group_type = 'region'
                query = query.where(group_type_expr == "region")
                count_query = count_query.where(group_type_expr == "region")
            elif group_type == "site":
                # Site groups: has site_id AND group_type is NOT 'region'
                site_filter = (
                    (site_id_expr.isnot(None))
                    & (site_id_expr != "")
                    & ((group_type_expr.is_(None)) | (group_type_expr != "region"))
                )
                query = query.where(site_filter)
                count_query = count_query.where(site_filter)
            elif group_type == "manual":
                # Manual groups: no site_id AND group_type != 'region'
                manual_filter = ((site_id_expr.is_(None)) | (site_id_expr == "")) & (
                    (group_type_expr.is_(None))
                    | (group_type_expr == "")
                    | (group_type_expr == "manual")
                )
                query = query.where(manual_filter)
                count_query = count_query.where(manual_filter)

        # Get total count
        count_result = await self.db.execute(count_query)
        total = count_result.scalar_one()

        # Apply sorting
        allowed_sort_fields = {
            "name": DeviceGroup.name,
            "created_at": DeviceGroup.created_at,
            "updated_at": DeviceGroup.updated_at,
        }
        sort_column = allowed_sort_fields.get(sort_by, DeviceGroup.name)
        if sort_order.lower() == "desc":
            query = query.order_by(sort_column.desc().nulls_last())
        else:
            query = query.order_by(sort_column.asc().nulls_last())

        query = query.offset(skip).limit(limit)
        # Load devices relationship to get device_count
        query = query.options(selectinload(DeviceGroup.devices))
        result = await self.db.execute(query)
        groups = list(result.scalars().all())

        # Compute filtered device counts when device_types filter is active
        filtered_counts: dict[UUID, int] | None = None
        if device_types and groups:
            group_ids = [g.id for g in groups]
            filtered_count_query = (
                select(
                    device_group_members.c.group_id,
                    func.count(device_group_members.c.device_id),
                )
                .join(Device, Device.id == device_group_members.c.device_id)
                .where(
                    device_group_members.c.group_id.in_(group_ids),
                    Device.device_type.in_(device_types),
                )
                .group_by(device_group_members.c.group_id)
            )
            fc_result = await self.db.execute(filtered_count_query)
            filtered_counts = dict(fc_result.all())
            # Ensure all groups have an entry (0 for groups with no matching devices)
            for gid in group_ids:
                if gid not in filtered_counts:
                    filtered_counts[gid] = 0

        return groups, total, filtered_counts

    async def get_group_type_counts(self) -> dict:
        """
        Get count of groups by type.

        Group type logic:
        - region: group_type = 'region'
        - site: has site_id but group_type != 'region'
        - manual: no site_id and group_type != 'region'

        Returns:
            Dictionary with counts: {"region": N, "site": N, "manual": N, "total": N}
        """
        # Use PostgreSQL JSON operator ->> to extract text value
        group_type_expr = DeviceGroup.variables.op("->>")("group_type")
        site_id_expr = DeviceGroup.variables.op("->>")("site_id")

        # Total count
        total_result = await self.db.execute(select(func.count(DeviceGroup.id)))
        total = total_result.scalar_one()

        # Region count: group_type = 'region'
        region_result = await self.db.execute(
            select(func.count(DeviceGroup.id)).where(group_type_expr == "region")
        )
        region_count = region_result.scalar_one()

        # Site count: has site_id AND group_type != 'region'
        site_result = await self.db.execute(
            select(func.count(DeviceGroup.id)).where(
                (site_id_expr.isnot(None))
                & (site_id_expr != "")
                & ((group_type_expr.is_(None)) | (group_type_expr != "region"))
            )
        )
        site_count = site_result.scalar_one()

        # Manual count: everything else
        manual_count = total - region_count - site_count

        return {
            "region": region_count,
            "site": site_count,
            "manual": manual_count,
            "total": total,
        }

    async def update_group(
        self,
        group_id: UUID,
        name: str | None = None,
        description: str | None = None,
        variables: dict | None = None,
        *,
        audit: AuditContext | None = None,
    ) -> DeviceGroup | None:
        """
        Update device group information

        Args:
            group_id: DeviceGroup UUID
            name: New group name (optional)
            description: New description (optional)
            variables: New group variables (optional)

        Returns:
            Updated DeviceGroup object if found, None otherwise

        Raises:
            ValueError: If new group name already exists
        """
        group = await self.get_group(group_id)
        if not group:
            return None

        # Prepare old data for audit log
        old_data = {
            "name": group.name,
            "description": group.description,
            "variables": group.variables,
        }

        # Check if new name already exists
        if name and name != group.name:
            result = await self.db.execute(select(DeviceGroup).where(DeviceGroup.name == name))
            if result.scalar_one_or_none():
                raise ValueError(f"Group name '{name}' already exists")
            group.name = name

        # Update description
        if description is not None:
            group.description = description

        # Update variables
        if variables is not None:
            group.variables = variables

        # Prepare new data for audit log
        new_data = {
            "name": group.name,
            "description": group.description,
            "variables": group.variables,
        }

        # Log action with diff
        await self.audit_service.log_action(
            action="update",
            resource="group",
            resource_id=group.id,
            details={
                "old": old_data,
                "new": new_data,
            },
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(group)

        return group

    async def delete_group(
        self,
        group_id: UUID,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Delete a device group

        Args:
            group_id: DeviceGroup UUID

        Returns:
            True if group was deleted, False if group not found

        Note:
            This will remove all device associations but will not delete the devices themselves.
        """
        group = await self.get_group(group_id)
        if not group:
            return False

        await self.db.delete(group)
        await self.audit_service.log_action(
            action="delete",
            resource="group",
            resource_id=group_id,
            details={"name": group.name},
            audit=audit,
        )
        await self.db.commit()

        return True

    async def add_devices(
        self,
        group_id: UUID,
        device_ids: list[UUID],
        *,
        audit: AuditContext | None = None,
    ) -> tuple[int, list[dict]]:
        """
        Add devices to a group

        Args:
            group_id: DeviceGroup UUID
            device_ids: List of Device UUIDs to add

        Returns:
            Tuple of (added_count, errors)
            - added_count: Number of successfully added devices
            - errors: List of error dictionaries with 'device_id' and 'error' keys

        Raises:
            ValueError: If group not found
        """
        # Get group
        group = await self.get_group(group_id)
        if not group:
            raise ValueError(f"Group not found: {group_id}")

        added_count = 0
        errors = []

        for device_id in device_ids:
            try:
                # Get device
                result = await self.db.execute(select(Device).where(Device.id == device_id))
                device = result.scalar_one_or_none()

                if not device:
                    errors.append(
                        {
                            "device_id": str(device_id),
                            "error": "Device not found",
                        }
                    )
                    continue

                # Check if device is already in group
                if device in group.devices:
                    errors.append(
                        {
                            "device_id": str(device_id),
                            "error": (
                                f"Device '{device.hostname}' is already in "
                                f"group '{group.name}'"
                            ),
                        }
                    )
                    continue

                # Add device to group
                group.devices.append(device)
                added_count += 1

            except Exception as e:
                errors.append(
                    {
                        "device_id": str(device_id),
                        "error": str(e),
                    }
                )

        # Commit all changes at once
        if added_count > 0:
            await self.db.flush()
            # Re-fetch group with relationships loaded (refresh doesn't load lazy='raise_on_sql')
            group = await self.get_group(group_id) or group

            # Collect actually added device hostnames for audit log
            device_map = {d.id: d.hostname for d in group.devices}
            added_device_ids = [did for did in device_ids if did in device_map]
            added_hostnames = [device_map[did] for did in added_device_ids]

            # Audit log
            await self.audit_service.log_action(
                action="associate",
                resource="group_device",
                resource_id=group_id,
                details={
                    "group_name": group.name,
                    "added_device_ids": [str(did) for did in added_device_ids],
                    "added_device_hostnames": added_hostnames,
                    "added_count": added_count,
                },
                audit=audit,
            )
            await self.db.commit()

        return added_count, errors

    async def remove_devices(
        self,
        group_id: UUID,
        device_ids: list[UUID],
        *,
        audit: AuditContext | None = None,
    ) -> tuple[int, list[dict]]:
        """
        Remove devices from a group

        Args:
            group_id: DeviceGroup UUID
            device_ids: List of Device UUIDs to remove

        Returns:
            Tuple of (removed_count, errors)
            - removed_count: Number of successfully removed devices
            - errors: List of error dictionaries with 'device_id' and 'error' keys

        Raises:
            ValueError: If group not found
        """
        # Get group
        group = await self.get_group(group_id)
        if not group:
            raise ValueError(f"Group not found: {group_id}")

        removed_count = 0
        errors = []
        removed_hostnames = []

        for device_id in device_ids:
            try:
                # Get device
                result = await self.db.execute(select(Device).where(Device.id == device_id))
                device = result.scalar_one_or_none()

                if not device:
                    errors.append(
                        {
                            "device_id": str(device_id),
                            "error": "Device not found",
                        }
                    )
                    continue

                # Check if device is in group
                if device not in group.devices:
                    errors.append(
                        {
                            "device_id": str(device_id),
                            "error": f"Device '{device.hostname}' is not in group '{group.name}'",
                        }
                    )
                    continue

                # Capture hostname before removal
                removed_hostnames.append(device.hostname)

                # Remove device from group
                group.devices.remove(device)
                removed_count += 1

            except Exception as e:
                errors.append(
                    {
                        "device_id": str(device_id),
                        "error": str(e),
                    }
                )

        # Commit all changes at once
        if removed_count > 0:
            # Audit log
            await self.audit_service.log_action(
                action="disassociate",
                resource="group_device",
                resource_id=group_id,
                details={
                    "group_name": group.name,
                    "removed_device_hostnames": removed_hostnames,
                    "removed_count": removed_count,
                },
                audit=audit,
            )
            await self.db.commit()

        return removed_count, errors

    async def get_group_devices(
        self,
        group_id: UUID,
        skip: int = 0,
        limit: int = 100,
        is_active: bool | None = None,
    ) -> list[Device]:
        """
        Get all devices in a group with optional filtering

        Args:
            group_id: DeviceGroup UUID
            skip: Number of records to skip (for pagination)
            limit: Maximum number of records to return
            is_active: Filter by active status (None = no filter)

        Returns:
            List of Device objects in the group

        Raises:
            ValueError: If group not found
        """
        # Verify group exists (lightweight, no relationship loading)
        exists_result = await self.db.execute(
            select(DeviceGroup.id).where(DeviceGroup.id == group_id)
        )
        if not exists_result.scalar_one_or_none():
            raise ValueError(f"Group not found: {group_id}")

        # SQL-level query with JOIN, filtering, and pagination
        query = (
            select(Device)
            .join(device_group_members, Device.id == device_group_members.c.device_id)
            .where(device_group_members.c.group_id == group_id)
        )

        if is_active is not None:
            query = query.where(Device.is_active == is_active)

        query = query.options(
            selectinload(Device.groups),
            selectinload(Device.credentials),
        ).offset(skip).limit(limit)

        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def add_device(
        self,
        group_id: UUID,
        device_id: UUID,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Add a single device to a group

        Args:
            group_id: DeviceGroup UUID
            device_id: Device UUID to add

        Returns:
            True if device was added successfully

        Raises:
            ValueError: If group or device not found, or device already in group
        """
        added_count, errors = await self.add_devices(
            group_id, [device_id],
            audit=audit,
        )

        if errors:
            raise ValueError(errors[0]["error"])

        return added_count == 1

    async def remove_device(
        self,
        group_id: UUID,
        device_id: UUID,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Remove a single device from a group

        Args:
            group_id: DeviceGroup UUID
            device_id: Device UUID to remove

        Returns:
            True if device was removed successfully

        Raises:
            ValueError: If group or device not found, or device not in group
        """
        removed_count, errors = await self.remove_devices(
            group_id, [device_id],
            audit=audit,
        )

        if errors:
            raise ValueError(errors[0]["error"])

        return removed_count == 1

    async def get_device_groups(
        self,
        device_id: UUID,
    ) -> list[DeviceGroup]:
        """
        Get all groups that a device belongs to

        Args:
            device_id: Device UUID

        Returns:
            List of DeviceGroup objects

        Raises:
            ValueError: If device not found
        """
        # Get device
        result = await self.db.execute(
            select(Device).where(Device.id == device_id).options(selectinload(Device.groups))
        )
        device = result.scalar_one_or_none()

        if not device:
            raise ValueError(f"Device not found: {device_id}")

        return device.groups

    async def count_devices_in_group(
        self,
        group_id: UUID,
    ) -> int:
        """
        Count the number of devices in a group

        Args:
            group_id: DeviceGroup UUID

        Returns:
            Number of devices in the group

        Raises:
            ValueError: If group not found
        """
        # Verify group exists (lightweight, no relationship loading)
        exists_result = await self.db.execute(
            select(DeviceGroup.id).where(DeviceGroup.id == group_id)
        )
        if not exists_result.scalar_one_or_none():
            raise ValueError(f"Group not found: {group_id}")

        # SQL-level COUNT on association table
        result = await self.db.execute(
            select(func.count())
            .select_from(device_group_members)
            .where(device_group_members.c.group_id == group_id)
        )
        return result.scalar_one()

    async def get_group_credentials(
        self,
        group_id: UUID,
    ) -> list[Credential]:
        """
        Get all credentials associated with a group

        Args:
            group_id: Group UUID

        Returns:
            List of Credential objects

        Raises:
            ValueError: If group not found
        """
        group = await self.get_group(group_id)
        if not group:
            raise ValueError(f"Group not found: {group_id}")

        return group.credentials

    async def add_credential(
        self,
        group_id: UUID,
        credential_id: UUID,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Associate a credential with a group

        Args:
            group_id: Group UUID
            credential_id: Credential UUID

        Returns:
            True if credential was added, False if already associated

        Raises:
            ValueError: If group or credential not found
        """
        from app.models.credential import Credential

        # Get group
        group = await self.get_group(group_id)
        if not group:
            raise ValueError(f"Group not found: {group_id}")

        # Get credential
        result = await self.db.execute(select(Credential).where(Credential.id == credential_id))
        credential = result.scalar_one_or_none()

        if not credential:
            raise ValueError(f"Credential not found: {credential_id}")

        # Check if credential is already associated
        if credential in group.credentials:
            return False

        # Add credential to group
        group.credentials.append(credential)
        await self.audit_service.log_action(
            action="associate",
            resource="group_credential",
            resource_id=group_id,
            details={
                "group_id": str(group_id),
                "group_name": group.name,
                "credential_id": str(credential_id),
                "credential_name": credential.name,
                "credential_type": credential.credential_type,
            },
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(group)

        return True

    async def get_region_sites(
        self,
        region_group_id: UUID,
    ) -> list[dict]:
        """
        Get all site groups under a region with device counts.

        Args:
            region_group_id: Region group UUID

        Returns:
            List of dicts with site group info and device count:
            [{"group": DeviceGroup, "device_count": int}, ...]

        Raises:
            ValueError: If group not found or not a region group
        """
        # Get region group
        group = await self.get_group(region_group_id)
        if not group:
            raise ValueError(f"Group not found: {region_group_id}")

        # Verify it's a region group
        variables = group.variables or {}
        if variables.get("group_type") != "region":
            raise ValueError(f"Group is not a region group: {group.name}")

        region_name = variables.get("region")
        if not region_name:
            raise ValueError(f"Region group has no region name: {group.name}")

        # Find all site groups
        site_id_expr = DeviceGroup.variables.op("->>")("site_id")
        group_type_expr = DeviceGroup.variables.op("->>")("group_type")

        result = await self.db.execute(
            select(DeviceGroup)
            .options(selectinload(DeviceGroup.devices))
            .where(
                (site_id_expr.isnot(None))
                & (site_id_expr != "")
                & ((group_type_expr.is_(None)) | (group_type_expr != "region"))
            )
        )
        site_groups = result.scalars().all()

        # Filter to only sites that have devices in this region
        sites_with_counts = []
        for site_group in site_groups:
            devices_in_region = [d for d in site_group.devices if d.region == region_name]
            if devices_in_region:
                sites_with_counts.append(
                    {
                        "group": site_group,
                        "device_count": len(devices_in_region),
                    }
                )

        # Sort by name
        sites_with_counts.sort(key=lambda x: x["group"].name)

        return sites_with_counts

    async def remove_credential(
        self,
        group_id: UUID,
        credential_id: UUID,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Remove a credential from a group

        Args:
            group_id: Group UUID
            credential_id: Credential UUID

        Returns:
            True if credential was removed, False if not associated

        Raises:
            ValueError: If group or credential not found
        """
        from app.models.credential import Credential

        # Get group
        group = await self.get_group(group_id)
        if not group:
            raise ValueError(f"Group not found: {group_id}")

        # Get credential
        result = await self.db.execute(select(Credential).where(Credential.id == credential_id))
        credential = result.scalar_one_or_none()

        if not credential:
            raise ValueError(f"Credential not found: {credential_id}")

        # Check if credential is associated
        if credential not in group.credentials:
            return False

        # Capture info before removal for audit log
        credential_name = credential.name
        credential_type = credential.credential_type

        # Remove credential from group
        group.credentials.remove(credential)
        await self.audit_service.log_action(
            action="disassociate",
            resource="group_credential",
            resource_id=group_id,
            details={
                "group_id": str(group_id),
                "group_name": group.name,
                "credential_id": str(credential_id),
                "credential_name": credential_name,
                "credential_type": credential_type,
            },
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(group)

        return True
