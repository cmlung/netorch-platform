"""
SolarWinds device synchronization service.

SSoT (Single Source of Truth) Strategy:
- SolarWinds is the authoritative source for device inventory
- All fields are fully overwritten on each sync (no fallback to old values)
- DNS is the authoritative source for IP address resolution (hostname→IP)
- Database stores ip_address as metadata/reference only, not for connection

Sync Behavior:
- INSERT: New devices from SolarWinds
- UPDATE: Complete overwrite of all SolarWinds-managed fields
- REMOVE: Devices not in SolarWinds response get is_active=False (soft delete)

Credential Preservation (IMPORTANT):
- Group credentials (group_credentials table) are NEVER modified during sync
- Only device-group membership (device_group_members table) is updated
- This allows users to associate credential profiles with Region/Site groups
  and those associations will persist across all subsequent syncs

Detailed Logging:
- All changes (created, updated, removed devices/groups) are logged with specific names
- Logs are stored in ApplicationLog.extra for audit and troubleshooting
"""

from datetime import UTC, datetime

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import logger
from app.core.regions import normalize_region
from app.models.application_log import ApplicationLog
from app.models.device import Device
from app.models.group import DeviceGroup
from app.services.solarwinds_service import SolarWindsService


class SolarWindsSyncService:
    """Service for syncing SolarWinds devices and groups.

    Design Principles:
    1. SolarWinds is SSOT - always trust and overwrite with SolarWinds data
    2. No fallback values - if SolarWinds has empty data, that's intentional
    3. Atomic sync - all changes in single transaction
    4. Soft delete - never hard delete, mark is_active=False
    5. Version tracking - increment sync_version for optimistic locking
    """

    # Valid Catagory values for sync (only Router and Switch)
    VALID_CATAGORY_VALUES = frozenset({"router", "switch"})

    # Vendor name (from SolarWinds) → device_type (ConnectorRegistry key) mapping.
    # SolarWinds Vendor field comes from SNMP sysObjectID enterprise OID resolution.
    # Unknown vendors fall through to lowercase(vendor) as fallback.
    VENDOR_TO_DEVICE_TYPE: dict[str, str] = {
        "Cisco": "cisco",
        "Arista Networks": "arista",
    }

    def __init__(self, db: AsyncSession):
        self.db = db

    def _is_valid_device(self, node: dict) -> bool:
        """Check if device should be synced based on Catagory.

        Only 'Router' and 'Switch' devices are synced.
        Devices without Catagory or with other values are skipped.
        """
        catagory = node.get("Catagory")
        if not catagory:
            return False
        return catagory.lower().strip() in self.VALID_CATAGORY_VALUES

    def _log_anomalous_skip(
        self,
        source_id: str,
        node: dict,
        reason: str,
        **extra: object,
    ) -> None:
        """Log only unexpected skipped devices with full context."""
        logger.warning(
            "solarwinds_anomalous_device_skipped",
            source_id=source_id,
            reason=reason,
            node_id=node.get("NodeID"),
            hostname=node.get("Caption"),
            ip_address=node.get("IPAddress"),
            vendor=node.get("Vendor"),
            catagory=node.get("Catagory"),
            status=node.get("Status"),
            **extra,
        )

    def _resolve_device_type(self, node: dict) -> str:
        """Resolve device_type from Vendor using explicit mapping.

        Known vendors map to ConnectorRegistry keys (e.g., 'Cisco' → 'cisco').
        Unknown vendors fall back to lowercase vendor string.
        """
        vendor = (node.get("Vendor") or "").strip()
        if not vendor:
            return "unknown"
        return self.VENDOR_TO_DEVICE_TYPE.get(vendor, vendor.lower())

    def _resolve_site_id(self, node: dict) -> str | None:
        """Resolve site_id, preferring SiteIDNew over SiteID."""
        site_id_new = node.get("SiteIDNew")
        site_id = node.get("SiteID")
        if site_id_new and site_id and site_id_new != site_id:
            logger.warning(
                "solarwinds_site_id_conflict",
                site_id_new=site_id_new,
                site_id=site_id,
                resolution="using SiteIDNew",
            )
        return site_id_new or site_id

    def _resolve_region(self, node: dict) -> str | None:
        """Resolve region from SolarWinds node custom properties."""
        return normalize_region(node.get("Region"))

    def _build_device_metadata(self, node: dict) -> dict:
        """Build metadata dict from SolarWinds node data."""
        return {
            "object_subtype": node.get("ObjectSubType"),
            "machine_type": node.get("MachineType"),
            "node_description": node.get("NodeDescription"),
            "catagory": node.get("Catagory"),
            "status": node.get("Status"),
        }

    async def sync(self, source_id: str, nodes: list[dict]) -> dict:
        """Sync devices from SolarWinds to database.

        SSOT Strategy - SolarWinds data always wins:
        - New devices: INSERT with all SolarWinds fields
        - Existing devices: Complete OVERWRITE (no fallback to old values)
        - Missing devices: Soft delete (is_active=False)

        Args:
            source_id: SolarWinds source identifier
            nodes: List of node data from SolarWinds API

        Returns:
            Summary dict with sync statistics
        """
        sync_time = datetime.now(UTC)
        summary = {
            "source_id": source_id,
            "total_nodes": len(nodes),
            "devices_created": 0,
            "devices_updated": 0,
            "devices_removed": 0,
            "devices_unchanged": 0,
            "groups_created": 0,
            "groups_updated": 0,
            "sync_started_at": sync_time.isoformat(),
        }
        # Detailed change tracking for audit logs
        details: dict[str, list[str]] = {
            "created_devices": [],
            "updated_devices": [],
            "removed_devices": [],
            "created_groups": [],
            "updated_groups": [],
        }

        # Phase 1: Filter valid devices
        node_map = self._filter_valid_nodes(source_id, nodes)

        logger.info(
            "solarwinds_sync_started",
            source_id=source_id,
            total_nodes=len(nodes),
            valid_devices=len(node_map),
        )

        # Phase 2: Load existing devices (pass node_ids for orphan claiming)
        node_ids = list(node_map.keys())
        existing_by_node_id, existing_devices = await self._load_existing_devices(
            source_id, node_ids
        )

        # Phase 3: Upsert devices
        synced_devices = await self._upsert_devices(
            node_map, existing_by_node_id, source_id, sync_time, summary, details
        )

        # Phase 4: Flush to get IDs for new devices
        await self.db.flush()

        # Phase 5: Sync groups
        await self._sync_groups(source_id, synced_devices, summary, details)

        # Phase 6: Remove missing devices (soft delete)
        self._remove_missing_devices(existing_devices, set(node_map.keys()), summary, details)

        # Phase 7: Commit transaction
        await self.db.commit()

        # Phase 8: Log detailed changes to ApplicationLog
        await self._log_sync_details(source_id, summary, details)

        summary["sync_completed_at"] = datetime.now(UTC).isoformat()
        logger.info("solarwinds_sync_completed", **summary)

        return summary

    def _filter_valid_nodes(self, source_id: str, nodes: list[dict]) -> dict[int, dict]:
        """Filter nodes to only include valid Router/Switch devices.

        Normal filtering is silent. We only log anomalous skips.
        """
        node_map = {}
        for node in nodes:
            is_valid_device = self._is_valid_device(node)

            node_id_raw = node.get("NodeID")
            if node_id_raw is None:
                if is_valid_device:
                    self._log_anomalous_skip(
                        source_id=source_id,
                        node=node,
                        reason="missing_node_id",
                    )
                continue

            try:
                node_id = int(node_id_raw)
            except (TypeError, ValueError):
                if is_valid_device:
                    self._log_anomalous_skip(
                        source_id=source_id,
                        node=node,
                        reason="invalid_node_id",
                        node_id_raw=node_id_raw,
                    )
                continue

            if not is_valid_device:
                continue

            if node_id in node_map:
                self._log_anomalous_skip(
                    source_id=source_id,
                    node=node,
                    reason="duplicate_node_id",
                    duplicate_node_id=node_id,
                    previous_hostname=node_map[node_id].get("Caption"),
                )
                continue

            node_map[node_id] = node
        return node_map

    async def _load_existing_devices(
        self, source_id: str, node_ids: list[int]
    ) -> tuple[dict[int, Device], list[Device]]:
        """Load existing devices for this source.

        Query logic (allows "claiming" orphan devices):
        - Devices already belonging to this source_id, OR
        - Devices with matching node_id but NULL source_id (orphans from old sync)
        """
        result = await self.db.execute(
            select(Device).where(
                or_(
                    Device.solarwinds_source_id == source_id,
                    and_(
                        Device.solarwinds_node_id.in_(node_ids) if node_ids else False,
                        Device.solarwinds_source_id.is_(None),
                    ),
                )
            )
        )
        existing_devices = list(result.scalars().all())
        existing_by_node_id = {
            d.solarwinds_node_id: d for d in existing_devices if d.solarwinds_node_id is not None
        }
        return existing_by_node_id, existing_devices

    async def _upsert_devices(
        self,
        node_map: dict[int, dict],
        existing_by_node_id: dict[int, Device],
        source_id: str,
        sync_time: datetime,
        summary: dict,
        details: dict[str, list[str]],
    ) -> list[Device]:
        """Insert or update devices from SolarWinds data."""
        synced_devices: list[Device] = []

        for node_id, node in node_map.items():
            # Try to find existing device
            device = existing_by_node_id.get(node_id)
            if device is None:
                device = await self._find_device_by_hostname(node, source_id)

            hostname = node.get("Caption") or f"node_{node_id}"

            if device is None:
                # INSERT: New device
                device = self._create_device(node, node_id, source_id, sync_time)
                self.db.add(device)
                summary["devices_created"] += 1
                details["created_devices"].append(hostname)
            else:
                # UPDATE: Complete overwrite (SSOT principle)
                changed = self._update_device(device, node, node_id, source_id, sync_time)
                if changed:
                    summary["devices_updated"] += 1
                    details["updated_devices"].append(hostname)
                else:
                    summary["devices_unchanged"] += 1

            synced_devices.append(device)

        return synced_devices

    def _create_device(
        self, node: dict, node_id: int, source_id: str, sync_time: datetime
    ) -> Device:
        """Create a new Device from SolarWinds node data."""
        return Device(
            # Core identification - from SolarWinds (SSOT)
            hostname=node.get("Caption"),  # No fallback - SSOT
            ip_address=node.get("IPAddress"),  # Reference only, DNS resolves actual IP
            device_type=self._resolve_device_type(node),
            vendor=node.get("Vendor"),
            site_id=self._resolve_site_id(node),
            region=self._resolve_region(node),
            # SolarWinds tracking
            solarwinds_node_id=node_id,
            solarwinds_source_id=source_id,
            # Sync tracking
            sync_version=1,
            last_synced_at=sync_time,
            # Status
            is_active=True,
            # Metadata
            device_metadata=self._build_device_metadata(node),
        )

    def _update_device(
        self,
        device: Device,
        node: dict,
        node_id: int,
        source_id: str,
        sync_time: datetime,
    ) -> bool:
        """Update device with SolarWinds data (complete overwrite).

        Returns True if any field changed.
        """
        # Capture old values for change detection
        old_values = (
            device.hostname,
            device.ip_address,
            device.device_type,
            device.vendor,
            device.site_id,
            device.region,
            device.is_active,
        )

        # SSOT: Complete overwrite - no fallback to old values
        device.hostname = node.get("Caption")
        device.ip_address = node.get("IPAddress")  # Reference only
        device.device_type = self._resolve_device_type(node)
        device.vendor = node.get("Vendor")
        device.site_id = self._resolve_site_id(node)
        device.region = self._resolve_region(node)
        device.solarwinds_node_id = node_id
        device.solarwinds_source_id = source_id
        device.is_active = True
        device.last_synced_at = sync_time
        device.device_metadata = self._build_device_metadata(node)

        # Check if anything changed
        new_values = (
            device.hostname,
            device.ip_address,
            device.device_type,
            device.vendor,
            device.site_id,
            device.region,
            device.is_active,
        )

        changed = old_values != new_values
        if changed:
            device.sync_version += 1

        return changed

    async def _find_device_by_hostname(self, node: dict, source_id: str) -> Device | None:
        """Find existing device by hostname for initial adoption.

        This handles the case where a device exists in the database
        but hasn't been linked to SolarWinds yet.
        """
        hostname = node.get("Caption")
        if not hostname:
            return None

        result = await self.db.execute(select(Device).where(Device.hostname == hostname))
        device = result.scalar_one_or_none()

        # Check for source conflict
        if device and device.solarwinds_source_id not in (None, source_id):
            logger.warning(
                "solarwinds_device_source_conflict",
                hostname=hostname,
                existing_source_id=device.solarwinds_source_id,
                new_source_id=source_id,
            )
            return None

        return device

    def _remove_missing_devices(
        self,
        existing_devices: list[Device],
        active_node_ids: set[int],
        summary: dict,
        details: dict[str, list[str]],
    ) -> None:
        """Soft delete devices no longer in SolarWinds sync response.

        These devices are marked as removed because they are not present
        in the current sync. SolarWinds is SSOT - if it's not in the response,
        it should not be active in NetOrch.
        """
        for device in existing_devices:
            if device.solarwinds_node_id not in active_node_ids:
                if device.is_active:
                    device.is_active = False
                    device.sync_version += 1
                    summary["devices_removed"] += 1
                    details["removed_devices"].append(
                        device.hostname or f"node_{device.solarwinds_node_id}"
                    )

    async def sync_all_sources(self) -> list[dict]:
        """Sync from all configured SolarWinds sources."""
        summaries = []
        sources = await SolarWindsService.build_sources(self.db)
        if not sources:
            raise ValueError("No active SolarWinds sources configured in credentials")
        for source in sources:
            with SolarWindsService(source) as service:
                nodes = service.fetch_nodes()
                summary = await self.sync(source["source_id"], nodes)
                summaries.append(summary)
        return summaries

    async def _sync_groups(
        self,
        source_id: str,
        devices: list[Device],
        summary: dict,
        details: dict[str, list[str]],
    ) -> None:
        """Sync device groups based on site_id and region.

        Creates/updates two types of groups:
        1. Site Groups: Named by site_id (e.g., 'SITE-001')
        2. Region Groups: Named as 'Region: {region}' (e.g., 'Region: CHINA')

        Groups are automatically maintained on each sync:
        - Devices are added to their corresponding groups
        - Devices removed from SolarWinds are removed from groups
        """
        # === Phase 1: Sync Site Groups ===
        await self._sync_site_groups(source_id, devices, summary, details)

        # === Phase 2: Sync Region Groups ===
        await self._sync_region_groups(source_id, devices, summary, details)

    async def _sync_site_groups(
        self,
        source_id: str,
        devices: list[Device],
        summary: dict,
        details: dict[str, list[str]],
    ) -> None:
        """Sync site-based device groups.

        IMPORTANT: Only updates device membership (device_group_members table).
        Group credentials (group_credentials table) are preserved.
        """
        site_map: dict[str, list[Device]] = {}
        for device in devices:
            if not device.site_id:
                continue
            site_map.setdefault(device.site_id, []).append(device)

        for site_id, site_devices in site_map.items():
            group = await self._get_or_create_site_group(site_id, source_id, summary, details)
            # Reload only "devices" relationship via selectinload (not "credentials")
            # This ensures credential associations are preserved across syncs
            result = await self.db.execute(
                select(DeviceGroup)
                .where(DeviceGroup.id == group.id)
                .options(selectinload(DeviceGroup.devices))
            )
            group = result.scalar_one()
            group.devices = site_devices

    async def _sync_region_groups(
        self,
        source_id: str,
        devices: list[Device],
        summary: dict,
        details: dict[str, list[str]],
    ) -> None:
        """Sync region-based device groups.

        Creates groups named 'Region: {region}' for each unique region.
        Devices are assigned to their corresponding region group.

        IMPORTANT: Only updates device membership (device_group_members table).
        Group credentials (group_credentials table) are preserved.
        This allows users to set up credential profiles once per region,
        and those associations will persist across all subsequent syncs.
        """
        # Build region -> devices mapping
        region_map: dict[str, list[Device]] = {}
        for device in devices:
            if not device.region:
                continue
            region_map.setdefault(device.region, []).append(device)

        # Sync each region group
        for region, region_devices in region_map.items():
            group = await self._get_or_create_region_group(region, source_id, summary, details)
            # Reload only "devices" relationship via selectinload (not "credentials")
            # This ensures credential associations are preserved across syncs
            result = await self.db.execute(
                select(DeviceGroup)
                .where(DeviceGroup.id == group.id)
                .options(selectinload(DeviceGroup.devices))
            )
            group = result.scalar_one()

            # Keep devices from OTHER sources, replace only THIS source's devices
            other_source_devices = [d for d in group.devices if d.solarwinds_source_id != source_id]
            group.devices = other_source_devices + region_devices

        # NOTE: We do NOT clean up region groups from other sources.
        # Regions can span multiple SolarWinds servers, so we only manage
        # devices from the current source. Other sources' devices are preserved.

    async def _get_or_create_site_group(
        self,
        site_id: str,
        source_id: str,
        summary: dict,
        details: dict[str, list[str]],
    ) -> DeviceGroup:
        """Get or create a site-based device group.

        Site group name is always the site_id without any suffix.
        Since site_ids don't overlap between SolarWinds servers,
        no source_id suffix is needed.
        """
        group = await self._get_group_by_name(site_id)

        if group is None:
            group = DeviceGroup(
                name=site_id,
                description=f"SolarWinds Site {site_id}",
                variables={"source_id": source_id, "site_id": site_id, "group_type": "site"},
            )
            self.db.add(group)
            summary["groups_created"] += 1
            details["created_groups"].append(site_id)
            await self.db.flush()
            return group

        # Update variables to current source_id (claim existing group)
        # IMPORTANT: Create a new dict to ensure SQLAlchemy detects the JSONB change
        variables = dict(group.variables) if group.variables else {}
        if variables.get("site_id") != site_id or variables.get("group_type") != "site":
            variables.update({"source_id": source_id, "site_id": site_id, "group_type": "site"})
            group.variables = variables
            summary["groups_updated"] += 1
            details["updated_groups"].append(site_id)

        return group

    async def _get_or_create_region_group(
        self,
        region: str,
        source_id: str,
        summary: dict,
        details: dict[str, list[str]],
    ) -> DeviceGroup:
        """Get or create a region-based device group."""
        group_name = f"Region: {region}"
        group = await self._get_group_by_name(group_name)

        if group is None:
            group = DeviceGroup(
                name=group_name,
                description=f"Devices in {region} region (auto-synced from SolarWinds)",
                variables={
                    "source_id": source_id,
                    "region": region,
                    "group_type": "region",
                    "auto_managed": True,
                },
            )
            self.db.add(group)
            summary["groups_created"] += 1
            details["created_groups"].append(group_name)
            logger.info(
                "solarwinds_region_group_created",
                group_name=group_name,
                region=region,
                source_id=source_id,
            )
            await self.db.flush()
            return group

        # Update variables if needed
        # IMPORTANT: Create a new dict to ensure SQLAlchemy detects the JSONB change
        variables = dict(group.variables) if group.variables else {}
        needs_update = (
            variables.get("region") != region
            or variables.get("group_type") != "region"
            or not variables.get("auto_managed")
        )
        if needs_update:
            variables.update(
                {
                    "source_id": source_id,
                    "region": region,
                    "group_type": "region",
                    "auto_managed": True,
                }
            )
            group.variables = variables
            summary["groups_updated"] += 1
            details["updated_groups"].append(group_name)

        return group

    async def _get_region_groups(self, source_id: str) -> list[DeviceGroup]:
        """Get all region groups for a source."""
        result = await self.db.execute(
            select(DeviceGroup)
            .options(selectinload(DeviceGroup.devices))
            .where(DeviceGroup.name.like("Region: %"))
        )
        return list(result.scalars().all())

    async def _get_group_by_name(self, name: str) -> DeviceGroup | None:
        result = await self.db.execute(
            select(DeviceGroup)
            .options(selectinload(DeviceGroup.devices))
            .where(DeviceGroup.name == name)
        )
        return result.scalar_one_or_none()

    async def _log_sync_details(
        self,
        source_id: str,
        summary: dict,
        details: dict[str, list[str]],
    ) -> None:
        """Log detailed sync changes to ApplicationLog for audit trail.

        This creates a structured log entry with all device/group changes,
        allowing operators to see exactly what was created, updated, or removed.
        """
        # Build human-readable message
        parts = []
        if summary["devices_created"]:
            parts.append(f"{summary['devices_created']} created")
        if summary["devices_updated"]:
            parts.append(f"{summary['devices_updated']} updated")
        if summary["devices_unchanged"]:
            parts.append(f"{summary['devices_unchanged']} unchanged")
        if summary["devices_removed"]:
            parts.append(f"{summary['devices_removed']} removed")

        message = f"SolarWinds sync [{source_id}]: {' • '.join(parts)}"

        # Only log if there were any changes
        has_changes = (
            details["created_devices"]
            or details["updated_devices"]
            or details["removed_devices"]
            or details["created_groups"]
            or details["updated_groups"]
        )

        if not has_changes:
            # Still log a summary even if no changes
            logger.info(
                "solarwinds_sync_no_changes",
                source_id=source_id,
                devices_unchanged=summary["devices_unchanged"],
            )
            return

        # Create ApplicationLog entry with detailed changes
        log_entry = ApplicationLog(
            level="INFO",
            event="solarwinds_sync_completed",
            message=message,
            logger_name="solarwinds_sync_service",
            extra={
                "source_id": source_id,
                "summary": {
                    "devices_created": summary["devices_created"],
                    "devices_updated": summary["devices_updated"],
                    "devices_removed": summary["devices_removed"],
                    "devices_unchanged": summary["devices_unchanged"],
                    "groups_created": summary["groups_created"],
                    "groups_updated": summary["groups_updated"],
                },
                "details": {
                    "created_devices": details["created_devices"],
                    "updated_devices": details["updated_devices"],
                    "removed_devices": details["removed_devices"],
                    "created_groups": details["created_groups"],
                    "updated_groups": details["updated_groups"],
                },
            },
        )
        self.db.add(log_entry)
        await self.db.commit()
