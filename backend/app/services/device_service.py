"""
Device management service

Provides device CRUD operations, batch creation, CSV/JSON import,
search and filtering, and credential association management.
"""

from uuid import UUID

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import InvalidRequestError, MissingGreenlet
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit_context import AuditContext
from app.core.db_utils import escape_like_term
from app.core.logging import logger
from app.models.credential import (
    Credential,
    CredentialSource,
    device_excluded_credentials,
    get_excluded_credential_map,
)
from app.models.device import Device
from app.models.group import DeviceGroup
from app.services.audit_service import AuditService
from app.services.import_service import ImportService


class DeviceService:
    """Service for device management operations"""

    def __init__(self, db: AsyncSession):
        """
        Initialize device service

        Args:
            db: Database session
        """
        self.db = db
        self.audit_service = AuditService(db)

    async def create_device(
        self,
        hostname: str,
        ip_address: str,
        device_type: str,
        vendor: str,
        location: str | None = None,
        tags: dict | None = None,
        metadata: dict | None = None,
        is_active: bool = True,
        *,
        audit: AuditContext | None = None,
    ) -> Device:
        """
        Create a new device

        Args:
            hostname: Device hostname
            ip_address: Device IP address
            device_type: Type of device (cisco, arista, meraki, etc.)
            vendor: Device vendor name
            location: Physical location of device (optional)
            tags: JSON field for flexible tagging (optional)
            metadata: JSON field for additional device information (optional)
            is_active: Whether the device is active (default: True)

        Returns:
            Created Device object

        Raises:
            ValueError: If hostname or IP address already exists
            Exception: If device creation fails
        """
        # Check if hostname already exists
        result = await self.db.execute(select(Device).where(Device.hostname == hostname))
        if result.scalar_one_or_none():
            raise ValueError(f"Hostname '{hostname}' already exists")

        # Check if IP address already exists
        result = await self.db.execute(select(Device).where(Device.ip_address == ip_address))
        if result.scalar_one_or_none():
            raise ValueError(f"IP address '{ip_address}' already exists")

        # Create device
        device = Device(
            hostname=hostname,
            ip_address=ip_address,
            device_type=device_type,
            vendor=vendor,
            location=location,
            tags=tags,
            device_metadata=metadata,
            is_active=is_active,
        )

        self.db.add(device)
        await self.audit_service.log_action(
            action="create",
            resource="device",
            resource_id=device.id,
            details={
                "hostname": hostname,
                "ip_address": ip_address,
                "device_type": device_type,
                "vendor": vendor,
            },
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(device)

        return device

    async def get_device(self, device_id: UUID) -> Device | None:
        """
        Get device by ID

        Args:
            device_id: Device UUID

        Returns:
            Device object if found, None otherwise
        """
        result = await self.db.execute(
            select(Device)
            .options(
                selectinload(Device.credentials),
                selectinload(Device.groups).selectinload(DeviceGroup.credentials),
            )
            .where(Device.id == device_id)
        )
        return result.scalar_one_or_none()

    async def get_device_by_hostname(self, hostname: str) -> Device | None:
        """
        Get device by hostname

        Args:
            hostname: Hostname to search for

        Returns:
            Device object if found, None otherwise
        """
        result = await self.db.execute(select(Device).where(Device.hostname == hostname))
        return result.scalar_one_or_none()

    async def get_device_by_ip(self, ip_address: str) -> Device | None:
        """
        Get device by IP address

        Args:
            ip_address: IP address to search for

        Returns:
            Device object if found, None otherwise
        """
        result = await self.db.execute(select(Device).where(Device.ip_address == ip_address))
        return result.scalar_one_or_none()

    async def list_devices(
        self,
        skip: int = 0,
        limit: int = 100,
        is_active: bool | None = None,
    ) -> list[Device]:
        """
        List devices with optional filtering

        Args:
            skip: Number of records to skip (for pagination)
            limit: Maximum number of records to return
            is_active: Filter by active status (None = no filter)

        Returns:
            List of Device objects
        """
        query = select(Device).options(
            selectinload(Device.credentials),
            selectinload(Device.groups),
        )

        # Apply filters
        if is_active is not None:
            query = query.where(Device.is_active == is_active)

        # Apply pagination
        query = query.offset(skip).limit(limit)

        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def _get_distinct_column_values(self, column) -> list[str]:
        """Return sorted distinct non-empty values for a device column."""
        result = await self.db.execute(
            select(column)
            .where(column.isnot(None), column != "")
            .distinct()
            .order_by(column)
            .limit(1000)
        )
        return [row[0] for row in result.fetchall()]

    async def get_distinct_vendors(self) -> list[str]:
        """Get all distinct vendor values from devices."""
        return await self._get_distinct_column_values(Device.vendor)

    async def get_distinct_regions(self) -> list[str]:
        """Get all distinct region values from devices."""
        return await self._get_distinct_column_values(Device.region)

    async def get_distinct_device_types(self) -> list[str]:
        """Get all distinct device_type values from devices."""
        return await self._get_distinct_column_values(Device.device_type)

    async def search_devices(
        self,
        query_text: str | None = None,
        device_type: str | None = None,
        device_types: list[str] | None = None,
        vendor: str | None = None,
        location: str | None = None,
        regions: list[str] | None = None,
        tags: dict | None = None,
        is_active: bool | None = None,
        skip: int = 0,
        limit: int = 100,
        sort_by: str = "hostname",
        sort_order: str = "asc",
    ) -> tuple[list[Device], int]:
        """
        Search and filter devices

        Args:
            query_text: Search text for hostname or IP address (optional)
            device_type: Filter by device type (optional)
            vendor: Filter by vendor (optional)
            location: Filter by location (optional)
            regions: Filter by regions (list, optional)
            tags: Filter by tags (optional)
            is_active: Filter by active status (optional)
            skip: Number of records to skip (for pagination)
            limit: Maximum number of records to return
            sort_by: Field to sort by (default: hostname)
            sort_order: Sort order - 'asc' or 'desc' (default: asc)

        Returns:
            Tuple of (List of Device objects, total count)
        """
        # Base query for data
        query = select(Device).options(
            selectinload(Device.credentials),
            selectinload(Device.groups),
        )

        # Base query for count
        count_query = select(func.count(Device.id))

        # Build filter conditions
        conditions = []

        # Text search on hostname or IP address
        if query_text:
            query_escaped = escape_like_term(query_text)
            conditions.append(
                or_(
                    Device.hostname.ilike(f"%{query_escaped}%", escape="\\"),
                    Device.ip_address.ilike(f"%{query_escaped}%", escape="\\"),
                )
            )

        # Filter by device type(s) — device_types takes priority over device_type
        if device_types is not None:
            if device_types:  # non-empty list
                conditions.append(Device.device_type.in_(device_types))
            # empty list = no type filter (clear)
        elif device_type:
            conditions.append(Device.device_type == device_type)

        # Filter by vendor
        if vendor:
            conditions.append(Device.vendor == vendor)

        # Filter by location
        if location:
            location_escaped = escape_like_term(location)
            conditions.append(Device.location.ilike(f"%{location_escaped}%", escape="\\"))

        # Filter by active status
        if is_active is not None:
            conditions.append(Device.is_active == is_active)

        # Filter by regions (multiple values)
        if regions:
            conditions.append(Device.region.in_(regions))

        # Filter by tags (JSON contains)
        if tags:
            for key, value in tags.items():
                conditions.append(Device.tags.contains({key: value}))

        # Apply all conditions to both queries
        if conditions:
            combined_condition = and_(*conditions)
            query = query.where(combined_condition)
            count_query = count_query.where(combined_condition)

        # Execute count query first
        count_result = await self.db.execute(count_query)
        total_count = count_result.scalar_one()

        # Apply sorting
        allowed_sort_fields = {
            "hostname": Device.hostname,
            "ip_address": Device.ip_address,
            "vendor": Device.vendor,
            "device_type": Device.device_type,
            "site_id": Device.site_id,
            "region": Device.region,
            "is_active": Device.is_active,
            "created_at": Device.created_at,
            "updated_at": Device.updated_at,
        }
        sort_column = allowed_sort_fields.get(sort_by, Device.hostname)
        if sort_order.lower() == "desc":
            query = query.order_by(sort_column.desc().nulls_last())
        else:
            query = query.order_by(sort_column.asc().nulls_last())

        # Apply pagination to data query
        query = query.offset(skip).limit(limit)

        # Execute data query
        result = await self.db.execute(query)
        devices = list(result.scalars().all())

        return devices, total_count

    async def update_device(
        self,
        device_id: UUID,
        hostname: str | None = None,
        ip_address: str | None = None,
        device_type: str | None = None,
        vendor: str | None = None,
        location: str | None = None,
        tags: dict | None = None,
        metadata: dict | None = None,
        is_active: bool | None = None,
        *,
        audit: AuditContext | None = None,
    ) -> Device | None:
        """
        Update device information

        Args:
            device_id: Device UUID
            hostname: New hostname (optional)
            ip_address: New IP address (optional)
            device_type: New device type (optional)
            vendor: New vendor (optional)
            location: New location (optional)
            tags: New tags (optional)
            metadata: New metadata (optional)
            is_active: New active status (optional)

        Returns:
            Updated Device object if found, None otherwise

        Raises:
            ValueError: If new hostname or IP address already exists
        """
        device = await self.get_device(device_id)
        if not device:
            return None

        # Get old state
        import copy

        old_data = copy.deepcopy(self._get_device_audit_data(device))

        # Check if new hostname already exists
        if hostname and hostname != device.hostname:
            result = await self.db.execute(select(Device).where(Device.hostname == hostname))
            if result.scalar_one_or_none():
                raise ValueError(f"Hostname '{hostname}' already exists")
            device.hostname = hostname

        # Check if new IP address already exists
        if ip_address and ip_address != device.ip_address:
            result = await self.db.execute(select(Device).where(Device.ip_address == ip_address))
            if result.scalar_one_or_none():
                raise ValueError(f"IP address '{ip_address}' already exists")
            device.ip_address = ip_address

        # Update other fields
        if device_type is not None:
            device.device_type = device_type

        if vendor is not None:
            device.vendor = vendor

        if location is not None:
            device.location = location

        if tags is not None:
            device.tags = tags

        if metadata is not None:
            device.device_metadata = metadata

        if is_active is not None:
            device.is_active = is_active

        # Re-fetch with relationships for serialization and audit
        await self.db.flush()
        device = await self.get_device(device_id) or device

        # Get new state
        new_data = self._get_device_audit_data(device)

        # Log action
        await self.audit_service.log_action(
            action="update",
            resource="device",
            resource_id=device.id,
            details={
                "old": old_data,
                "new": new_data,
            },
            audit=audit,
        )
        await self.db.commit()

        return device

    async def delete_device(
        self,
        device_id: UUID,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Delete a device

        Args:
            device_id: Device UUID

        Returns:
            True if device was deleted, False if device not found
        """
        device = await self.get_device(device_id)
        if not device:
            return False

        await self.db.delete(device)
        await self.audit_service.log_action(
            action="delete",
            resource="device",
            resource_id=device_id,
            details={"hostname": device.hostname, "ip_address": device.ip_address},
            audit=audit,
        )
        await self.db.commit()

        return True

    async def batch_create(
        self,
        devices_data: list[dict],
        *,
        audit: AuditContext | None = None,
    ) -> tuple[list[Device], list[dict]]:
        """
        Batch create devices

        Args:
            devices_data: List of device data dictionaries

        Returns:
            Tuple of (created_devices, errors)
            - created_devices: List of successfully created Device objects
            - errors: List of error dictionaries with 'index', 'data', and 'error' keys

        Note:
            This method continues processing even if some devices fail.
            Check the errors list for failed devices.

        TODO: N+1 commit — each create_device() does its own commit/refresh.
            Consider batch optimization with savepoints for large imports.
        """
        created_devices = []
        errors = []

        for index, device_data in enumerate(devices_data):
            try:
                device = await self.create_device(
                    hostname=device_data.get("hostname"),
                    ip_address=device_data.get("ip_address"),
                    device_type=device_data.get("device_type"),
                    vendor=device_data.get("vendor"),
                    location=device_data.get("location"),
                    tags=device_data.get("tags"),
                    metadata=device_data.get("metadata"),
                    is_active=device_data.get("is_active", True),
                    audit=audit,
                )
                created_devices.append(device)
            except Exception as e:
                errors.append(
                    {
                        "index": index,
                        "data": device_data,
                        "error": str(e),
                    }
                )

        return created_devices, errors

    async def import_from_csv(
        self,
        csv_content: str,
        *,
        audit: AuditContext | None = None,
    ) -> tuple[list[Device], list[dict]]:
        """
        Import devices from CSV content.

        Args:
            csv_content: CSV content string

        Returns:
            Tuple of (created_devices, errors)
            - created_devices: Successfully created devices
            - errors: Combined parser errors and creation errors
        """
        devices_data, parse_errors = ImportService.parse_csv_content(csv_content)
        created_devices: list[Device] = []
        create_errors: list[dict] = []

        if devices_data:
            created_devices, create_errors = await self.batch_create(
                devices_data,
                audit=audit,
            )

        return created_devices, parse_errors + create_errors

    async def add_credential(
        self,
        device_id: UUID,
        credential_id: UUID,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Associate a credential with a device

        Args:
            device_id: Device UUID
            credential_id: Credential UUID

        Returns:
            True if credential was added, False if device or credential not found

        Raises:
            ValueError: If credential is already associated with device
        """
        # Get device
        device = await self.get_device(device_id)
        if not device:
            return False

        # Get credential
        result = await self.db.execute(select(Credential).where(Credential.id == credential_id))
        credential = result.scalar_one_or_none()
        if not credential:
            return False

        # Check if already associated
        if credential in device.credentials:
            raise ValueError(
                f"Credential '{credential.name}' is already associated with "
                f"device '{device.hostname}'"
            )

        # Add credential to device
        device.credentials.append(credential)
        await self.audit_service.log_action(
            action="associate",
            resource="device_credential",
            resource_id=device_id,
            details={
                "device_hostname": device.hostname,
                "credential_id": str(credential_id),
                "credential_name": credential.name,
                "credential_type": credential.credential_type,
                "association_type": "direct",
            },
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(device)

        return True

    async def remove_credential(
        self,
        device_id: UUID,
        credential_id: UUID,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Remove credential association from a device

        Args:
            device_id: Device UUID
            credential_id: Credential UUID

        Returns:
            True if credential was removed, False if device or credential not found

        Raises:
            ValueError: If credential is not associated with device
        """
        # Get device
        device = await self.get_device(device_id)
        if not device:
            return False

        # Get credential
        result = await self.db.execute(select(Credential).where(Credential.id == credential_id))
        credential = result.scalar_one_or_none()
        if not credential:
            return False

        # Check if associated
        if credential not in device.credentials:
            raise ValueError(
                f"Credential '{credential.name}' is not associated with device '{device.hostname}'"
            )

        # Capture info before removal for audit log
        credential_name = credential.name
        credential_type = credential.credential_type
        device_hostname = device.hostname

        # Remove credential from device
        device.credentials.remove(credential)
        await self.audit_service.log_action(
            action="disassociate",
            resource="device_credential",
            resource_id=device_id,
            details={
                "device_hostname": device_hostname,
                "credential_id": str(credential_id),
                "credential_name": credential_name,
                "credential_type": credential_type,
                "association_type": "direct",
            },
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(device)

        return True

    async def get_device_credentials(
        self,
        device_id: UUID,
    ) -> list[Credential]:
        """
        Get all credentials associated with a device

        Args:
            device_id: Device UUID

        Returns:
            List of Credential objects

        Raises:
            ValueError: If device not found
        """
        device = await self.get_device(device_id)
        if not device:
            raise ValueError(f"Device not found: {device_id}")

        return device.credentials

    async def batch_delete(
        self,
        device_ids: list[UUID],
        *,
        audit: AuditContext | None = None,
    ) -> tuple[int, list[dict]]:
        """
        Batch delete devices

        Args:
            device_ids: List of device UUIDs to delete

        Returns:
            Tuple of (deleted_count, errors)
            - deleted_count: Number of successfully deleted devices
            - errors: List of error dictionaries with 'device_id' and 'error' keys
        """
        deleted_count = 0
        errors = []

        for device_id in device_ids:
            try:
                if await self.delete_device(
                    device_id,
                    audit=audit,
                ):
                    deleted_count += 1
                else:
                    errors.append(
                        {
                            "device_id": str(device_id),
                            "error": "Device not found",
                        }
                    )
            except Exception as e:
                errors.append(
                    {
                        "device_id": str(device_id),
                        "error": str(e),
                    }
                )

        return deleted_count, errors

    def _get_device_audit_data(self, device: Device) -> dict:
        """
        Helper to get serializable device data for audit logs
        """
        return {
            "hostname": device.hostname,
            "ip_address": device.ip_address,
            "device_type": device.device_type,
            "vendor": device.vendor,
            "location": device.location,
            "tags": device.tags,
            "metadata": device.device_metadata,
            "site_id": device.site_id,
            "region": device.region,
            "solarwinds_node_id": device.solarwinds_node_id,
            "solarwinds_source_id": device.solarwinds_source_id,
            "is_active": device.is_active,
        }

    async def get_available_credentials(self, device: Device) -> list[dict]:
        """
        Get all available credentials for a device, including inherited ones.
        Respects exclusion records.

        Returns:
            List of dicts with credential info and source ("direct", "inherited", "excluded")
        """
        excluded = await get_excluded_credential_map(self.db, device.id)

        available_credentials = []
        credential_ids: set[UUID] = set()
        credential_types: set[str] = set()

        # Direct credentials (highest priority)
        for cred in device.credentials:
            available_credentials.append(
                {
                    "credential": cred,
                    "source": CredentialSource.DIRECT,
                    "source_group_id": None,
                    "source_group_name": None,
                    "override_reason": None,
                }
            )
            credential_ids.add(cred.id)
            credential_types.add(cred.credential_type)

        # Inherited credentials from groups
        for group in device.groups:
            for cred in group.credentials:
                if cred.id in credential_ids:
                    continue

                if cred.id in excluded:
                    source = CredentialSource.EXCLUDED
                else:
                    if cred.credential_type in credential_types:
                        continue
                    source = CredentialSource.INHERITED

                available_credentials.append(
                    {
                        "credential": cred,
                        "source": source,
                        "source_group_id": group.id,
                        "source_group_name": group.name,
                        "override_reason": excluded.get(cred.id),
                    }
                )
                credential_ids.add(cred.id)
                if source == CredentialSource.INHERITED:
                    credential_types.add(cred.credential_type)

        return available_credentials

    def _find_inherited_credential(
        self, device: Device, credential_id: UUID
    ) -> tuple[Credential, str]:
        """
        Find an inherited credential from device's groups.

        Precondition:
            `device.groups` and each `group.credentials` must already be eager-loaded.
            This service uses `lazy="raise_on_sql"` relationships and intentionally
            avoids implicit SQL in helper methods.

        Returns:
            Tuple of (credential, source_group_name)

        Raises:
            ValueError: If required relationships are not loaded or credential is not inherited
        """
        # Make eager-loading contract explicit to prevent brittle call paths.
        # With lazy="raise_on_sql", accessing an unloaded relationship raises
        # InvalidRequestError/MissingGreenlet. For non-ORM test objects, it
        # raises AttributeError. Both cases indicate missing eager-loading.
        try:
            _ = device.groups
        except (AttributeError, InvalidRequestError, MissingGreenlet):
            raise ValueError(
                "Device.groups must be eager-loaded before inherited credential lookup"
            )

        for group in device.groups:
            try:
                _ = group.credentials
            except (AttributeError, InvalidRequestError, MissingGreenlet):
                raise ValueError(
                    "DeviceGroup.credentials must be eager-loaded before "
                    "inherited credential lookup"
                )
            for cred in group.credentials:
                if cred.id == credential_id:
                    return cred, group.name

        raise ValueError(
            f"Credential {credential_id} is not an inherited credential "
            f"for device {device.hostname}"
        )

    async def _add_exclusion(
        self,
        device_id: UUID,
        credential_id: UUID,
        reason: str | None,
        user_id: UUID | None,
    ) -> None:
        """Add an exclusion record (idempotent via ON CONFLICT DO UPDATE)."""
        stmt = (
            pg_insert(device_excluded_credentials)
            .values(
                device_id=device_id,
                credential_id=credential_id,
                reason=reason,
                created_by=user_id,
            )
            .on_conflict_do_update(
                index_elements=["device_id", "credential_id"],
                set_={"reason": reason, "created_by": user_id},
            )
        )
        await self.db.execute(stmt)

    async def override_inherited_credential(
        self,
        device_id: UUID,
        credential_id: UUID,
        override_credential_id: UUID,
        reason: str | None = None,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Override an inherited credential: exclude it and assign a replacement as direct.

        Returns True on success. Raises ValueError if validation fails.
        """
        device = await self.get_device(device_id)
        if not device:
            raise ValueError(f"Device not found: {device_id}")

        inherited_cred, source_group_name = self._find_inherited_credential(
            device, credential_id
        )

        # Verify replacement credential exists
        result = await self.db.execute(
            select(Credential).where(Credential.id == override_credential_id)
        )
        override_cred = result.scalar_one_or_none()
        if not override_cred:
            raise ValueError(f"Override credential not found: {override_credential_id}")

        # Exclude the inherited credential
        await self._add_exclusion(
            device_id,
            credential_id,
            reason,
            audit.user_id if audit else None,
        )

        # Add the replacement as a direct association (if not already)
        if override_cred not in device.credentials:
            device.credentials.append(override_cred)

        await self.audit_service.log_action(
            action="override",
            resource="device_credential",
            resource_id=device_id,
            details={
                "device_hostname": device.hostname,
                "excluded_credential_id": str(credential_id),
                "excluded_credential_name": inherited_cred.name,
                "replacement_credential_id": str(override_credential_id),
                "replacement_credential_name": override_cred.name,
                "source_group_name": source_group_name,
                "reason": reason,
            },
            audit=audit,
        )
        await self.db.commit()

        return True

    async def exclude_inherited_credential(
        self,
        device_id: UUID,
        credential_id: UUID,
        reason: str | None = None,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Exclude an inherited credential from being used on this device.

        Returns True on success. Raises ValueError if validation fails.
        """
        device = await self.get_device(device_id)
        if not device:
            raise ValueError(f"Device not found: {device_id}")

        inherited_cred, source_group_name = self._find_inherited_credential(
            device, credential_id
        )

        await self._add_exclusion(
            device_id,
            credential_id,
            reason,
            audit.user_id if audit else None,
        )
        await self.audit_service.log_action(
            action="exclude",
            resource="device_credential",
            resource_id=device_id,
            details={
                "device_hostname": device.hostname,
                "excluded_credential_id": str(credential_id),
                "excluded_credential_name": inherited_cred.name,
                "source_group_name": source_group_name,
                "reason": reason,
            },
            audit=audit,
        )
        await self.db.commit()

        return True

    async def remove_credential_exclusion(
        self,
        device_id: UUID,
        credential_id: UUID,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Remove an exclusion, restoring inherited credential behavior.

        Only removes the exclusion record — does NOT touch direct credentials.

        Returns True if exclusion was removed, False if not found.
        Raises ValueError if device not found.
        """
        device = await self.get_device(device_id)
        if not device:
            raise ValueError(f"Device not found: {device_id}")

        # Delete the exclusion record
        result = await self.db.execute(
            delete(device_excluded_credentials).where(
                and_(
                    device_excluded_credentials.c.device_id == device_id,
                    device_excluded_credentials.c.credential_id == credential_id,
                )
            )
        )
        if result.rowcount == 0:
            return False

        # Get credential name for audit
        try:
            cred, _ = self._find_inherited_credential(device, credential_id)
            cred_name = cred.name
        except ValueError:
            cred_name = "unknown"

        await self.audit_service.log_action(
            action="unexclude",
            resource="device_credential",
            resource_id=device_id,
            details={
                "device_hostname": device.hostname,
                "credential_id": str(credential_id),
                "credential_name": cred_name,
            },
            audit=audit,
        )
        await self.db.commit()

        return True

    async def test_connection(self, device_id: UUID, credential_id: UUID | None = None) -> dict:
        """
        Test connection to a device.

        Args:
            device_id: Device UUID
            credential_id: Optional credential UUID to use

        Returns:
            Dictionary with connection test results
        """
        from app.connectors.base import DeviceNotSupportedError
        from app.connectors.registry import ConnectorRegistry

        # Get device with credentials
        device = await self.get_device(device_id)
        if not device:
            return {
                "success": False,
                "message": f"Device not found: {device_id}",
                "details": {"device_id": str(device_id)},
            }

        # Get available credentials (excluding excluded ones)
        available_credentials = [
            c
            for c in await self.get_available_credentials(device)
            if c["source"] != CredentialSource.EXCLUDED
        ]

        if not available_credentials:
            return {
                "success": False,
                "message": "No credentials associated with device or its groups",
                "details": {"device_id": str(device_id)},
            }

        # Determine which credentials to try
        credentials_to_try = []

        if credential_id:
            # User specified a credential, find it
            for cred_info in available_credentials:
                if cred_info["credential"].id == credential_id:
                    credentials_to_try = [cred_info]
                    break

            if not credentials_to_try:
                return {
                    "success": False,
                    "message": "Specified credential not found or not associated with device",
                    "details": {
                        "device_id": str(device_id),
                        "credential_id": str(credential_id),
                    },
                }
        else:
            # Try all available credentials (already sorted by priority)
            credentials_to_try = available_credentials

        # Check if device type is supported
        if not ConnectorRegistry.is_supported(device.device_type):
            return {
                "success": False,
                "message": f"Device type '{device.device_type}' is not supported",
                "details": {
                    "device_id": str(device_id),
                    "device_type": device.device_type,
                    "supported_types": ConnectorRegistry.list_supported_types(),
                },
            }

        # Try each credential until one succeeds
        connector = ConnectorRegistry.get_connector(device.device_type)
        attempted_credentials: list[dict] = []
        last_error: str | None = None

        for idx, cred_info in enumerate(credentials_to_try, 1):
            credential = cred_info["credential"]
            credential_source = cred_info["source"]

            try:
                logger.info(
                    "test_connection_credential_attempt",
                    device_id=str(device_id),
                    hostname=device.hostname,
                    credential_name=credential.name,
                    credential_id=str(credential.id),
                    username=credential.username,
                    source=credential_source,
                    attempt=idx,
                    total_credentials=len(credentials_to_try),
                )

                test_result = await connector.test_connection(device, credential)

                if test_result.success:
                    # Success! Return immediately
                    logger.info(
                        "test_connection_credential_success",
                        device_id=str(device_id),
                        hostname=device.hostname,
                        credential_name=credential.name,
                        username=credential.username,
                    )

                    details = {
                        "device_id": str(device_id),
                        "device_type": device.device_type,
                        "hostname": device.hostname,
                        "ip_address": device.ip_address,
                        "credential_used": {
                            "id": str(credential.id),
                            "name": credential.name,
                            "type": credential.credential_type,
                            "source": credential_source,
                            "source_group_name": cred_info["source_group_name"]
                            if credential_source == "inherited"
                            else None,
                        },
                        "credentials_attempted": idx,
                        "credentials_available": len(credentials_to_try),
                    }

                    return {
                        "success": True,
                        "message": (
                            f"Connection test successful using credential "
                            f"'{credential.name}' (attempt {idx}/{len(credentials_to_try)})"
                        ),
                        "latency_ms": test_result.latency_ms,
                        "device_info": test_result.device_info,
                        "warnings": test_result.warnings,
                        "details": details,
                    }
                else:
                    # Connection test returned failure (not exception)
                    last_error = test_result.error_message or "Unknown error"
                    attempted_credentials.append({
                        "name": credential.name,
                        "username": credential.username,
                        "source": credential_source,
                        "error": last_error,
                    })
                    logger.warning(
                        "test_connection_credential_failed",
                        device_id=str(device_id),
                        hostname=device.hostname,
                        credential_name=credential.name,
                        username=credential.username,
                        attempt=idx,
                        total_credentials=len(credentials_to_try),
                        error=last_error,
                    )

            except DeviceNotSupportedError as e:
                return {
                    "success": False,
                    "message": str(e),
                    "details": {
                        "device_id": str(device_id),
                        "supported_types": ConnectorRegistry.list_supported_types(),
                    },
                }
            except Exception as e:
                last_error = str(e)
                attempted_credentials.append({
                    "name": credential.name,
                    "username": credential.username,
                    "source": credential_source,
                    "error": last_error,
                })
                logger.warning(
                    "test_connection_credential_exception",
                    device_id=str(device_id),
                    hostname=device.hostname,
                    credential_name=credential.name,
                    username=credential.username,
                    attempt=idx,
                    total_credentials=len(credentials_to_try),
                    error_type=type(e).__name__,
                    error_message=last_error,
                )

        # All credentials failed
        error_summary = "; ".join([
            f"{c['name']}({c['username']}): {c['error']}"
            for c in attempted_credentials
        ])

        return {
            "success": False,
            "message": (
                f"All {len(credentials_to_try)} credentials failed. "
                f"Attempts: {error_summary}"
            ),
            "details": {
                "device_id": str(device_id),
                "hostname": device.hostname,
                "credentials_attempted": attempted_credentials,
            },
        }
