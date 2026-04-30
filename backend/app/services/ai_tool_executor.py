"""
Tool Executor for AI Chat Agent Mode.

Handles the actual execution of tool calls made by Claude during
the agentic tool-use loop. Each tool maps to a method that queries
the database or connects to network devices.

NOTE: 接受 session_factory（而非單一 AsyncSession），因為 agentic loop 會透過
asyncio.gather 並行執行多個 tool calls，而 AsyncSession 不支援 concurrent
coroutine 使用。每個 handler 呼叫時建立獨立 session，確保並行安全。
"""

import json
import logging
from collections.abc import Callable
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.connectors.registry import ConnectorRegistry
from app.core.config import settings
from app.core.db_utils import escape_like_term
from app.core.rbac import check_permission
from app.models.device import Device, DeviceConfig
from app.models.group import DeviceGroup
from app.models.role import Role
from app.models.site import Site
from app.models.user import User
from app.services.ai_tools import validate_show_command

logger = logging.getLogger(__name__)


class ToolExecutor:
    """Executes tool calls from Claude's agentic loop.

    接受 session_factory（async context manager factory），每個 tool call
    建立獨立的 DB session，確保 asyncio.gather 並行執行時不會共用 session。
    _ssh_devices_used 是共享狀態，但在 single-threaded asyncio 中安全。
    """

    # Max results to return per query (context efficiency)
    MAX_SITE_RESULTS = 50
    MAX_DEVICE_RESULTS = 200
    MAX_CONFIG_CHARS = 25_000
    MAX_DIFF_ENTRIES = 500  # ~50KB at ~100 bytes/entry; keeps diff payload bounded for agent use
    MAX_CVAAS_INVENTORY_RESULTS = 100
    MAX_CVAAS_CALLS_PER_ITERATION = 50
    CVAAS_NAMED_TOOL_NAMES = (
        "arista_cvaas_get_inventory",
        "arista_cvaas_get_device_by_name",
        "arista_cvaas_get_running_config",
        "arista_cvaas_get_device_health",
        "arista_cvaas_get_device_config_diff",
        "arista_cvaas_get_inventory_by_site_or_tag",
        "arista_cvaas_get_change_controls",
        "arista_cvaas_get_change_control_detail",
    )
    CVAAS_CREDENTIALS_CACHE_TTL = 60  # seconds — re-query DB for credential rotation
    _CVAAS_NOT_FOUND_MSG = (
        "Device not found in this CVaaS tenant. "
        "You can try execute_show_command (SSH) or "
        "get_cached_device_config (cached backup) instead."
    )

    # SSH device fan-out 上限：每一輪 tool_use 最多處理 30 台設備
    MAX_SSH_DEVICES_PER_SESSION = 30

    @staticmethod
    def _parse_offset(params: dict) -> int:
        """Extract and validate pagination offset from tool input."""
        try:
            return max(0, int(params.get("offset", 0)))
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _truncate_output(content: str, max_chars: int) -> tuple[str, bool]:
        """Truncate text and return (content, was_truncated)."""
        if len(content) <= max_chars:
            return content, False
        return (
            content[:max_chars] + f"\n\n... (truncated, total {len(content)} chars)",
            True,
        )

    def __init__(self, session_factory: Callable[..., Any], *, user_id: str):
        self._session_factory = session_factory
        self._user_id = user_id
        self._ssh_devices_used: set[str] = set()  # 追蹤當前 iteration 已 SSH 的 device IDs
        self._cvaas_credentials: list | None = None
        self._cvaas_credentials_loaded_at: float = 0.0
        self._cvaas_contexts: dict[str, object] = {}  # CvaasContext (lazy-imported)
        self._cvaas_calls_this_iteration: int = 0

        # NOTE: CvaasContext and CvaasToolHandler are lazy-imported to prevent
        # partial deployment crash. If Phase 2 files are deployed without Phase 1
        # (cvaas_client.py doesn't exist), a top-level import would cause ImportError
        # at module load time, breaking ALL agent tools (not just CVaaS).
        # Lazy import in __init__ ensures the error only surfaces when CVaaS
        # tool is actually dispatched.
        try:
            from app.services.cvaas_tool_handler import CvaasToolHandler

            self._cvaas_handler: CvaasToolHandler | None = CvaasToolHandler(self)
        except ModuleNotFoundError:
            self._cvaas_handler = None

    async def _require_permission(self, db: Any, resource: str, action: str) -> User:
        """Load user fresh from DB and check permission. No cache (per D-13).

        Args:
            db: AsyncSession
            resource: Resource type (e.g. "site", "device", "config")
            action: Action type (e.g. "read")

        Returns:
            User object if permission check passes

        Raises:
            PermissionError: if user not found, inactive, or lacks permission
        """
        from sqlalchemy.orm import selectinload as _selectinload

        result = await db.execute(
            select(User)
            .where(User.id == UUID(self._user_id))
            .options(_selectinload(User.roles).selectinload(Role.permissions))
        )
        user = result.scalar_one_or_none()
        if user is None or not user.is_active:
            raise PermissionError("User not found or inactive")
        if not check_permission(user, resource, action):
            raise PermissionError("Insufficient permissions")
        return user

    async def _resolve_cvaas_credential(self, tool_input: dict) -> tuple[list[Any], str | None]:
        """Resolve which CVaaS credential(s) to use.

        Returns (credentials_list, error_json_or_none). If error, list is empty.
        When user specifies credential_id or credential_name, returns a single-item list.
        When unspecified, returns ALL available credentials so the handler can
        iterate across tenants automatically — users should never be asked to
        pick a credential they don't know about.
        Caches DB query result in self._cvaas_credentials for per-run reuse.
        """
        # Lazy-load credentials from DB (once per run).
        # NOTE: Under asyncio.gather, two concurrent calls can both see
        # `is None` and both query the DB (the `await session.execute` is a
        # suspension point). This is intentionally accepted — the result is
        # idempotent (same query, same list), worst case is one extra DB query.
        #
        # Re-query credentials from DB if cache is empty or stale (>60s).
        # Prevents mid-run staleness: if operator deletes/rotates a credential
        # during an active agent run, the change takes effect within 60s.
        import time as _time

        from app.models.credential import Credential
        from app.services.cvaas_client import CVAAS_SERVICE_NAME

        credentials_stale = (
            self._cvaas_credentials is None
            or (_time.monotonic() - self._cvaas_credentials_loaded_at)
            > self.CVAAS_CREDENTIALS_CACHE_TTL
        )
        if credentials_stale:
            async with self._session_factory() as session:
                stmt = (
                    select(Credential)
                    .where(
                        Credential.credential_metadata["service_name"].as_string()
                        == CVAAS_SERVICE_NAME,
                        Credential.credential_type == "api_token",
                    )
                    .order_by(Credential.name, Credential.id)
                )
                result = await session.execute(stmt)
                self._cvaas_credentials = list(result.scalars().all())
                self._cvaas_credentials_loaded_at = _time.monotonic()
                self._cvaas_contexts.clear()  # force re-decrypt with fresh credentials

        creds = self._cvaas_credentials

        cred_id = tool_input.get("credential_id")
        if cred_id:
            match = next((c for c in creds if str(c.id) == cred_id), None)
            if not match:
                return [], json.dumps({"error": f"CVaaS credential with id '{cred_id}' not found"})
            return [match], None

        cred_name = tool_input.get("credential_name")
        if cred_name:
            matches = [c for c in creds if c.name == cred_name]
            if len(matches) == 0:
                return [], json.dumps(
                    {
                        "error": f"No CVaaS credential named '{cred_name}'",
                        "hint": f"{len(creds)} CVaaS credential(s) exist — check the name spelling",
                    }
                )
            if len(matches) > 1:
                return [], json.dumps(
                    {
                        "error": (
                            f"Multiple CVaaS credentials named '{cred_name}'"
                            f" ({len(matches)} found)"
                        ),
                        "hint": "Use credential_id to disambiguate",
                    }
                )
            return [matches[0]], None

        if len(creds) == 0:
            return [], json.dumps({"error": "No CVaaS credentials configured in the system"})
        # Return ALL credentials — handler iterates across tenants automatically
        return list(creds), None

    def start_iteration(self) -> None:
        """Reset per-iteration budgets before executing the next tool batch."""
        self._ssh_devices_used.clear()
        self._cvaas_calls_this_iteration = 0

    async def execute(self, tool_name: str, tool_input: dict[str, Any]) -> str:
        """Dispatch a tool call to the appropriate handler.

        Args:
            tool_name: Name of the tool to execute
            tool_input: Input parameters from Claude

        Returns:
            JSON string with the tool result (always a string for Anthropic API)
        """
        handlers: dict[str, Any] = {
            "get_sites": self._get_sites,
            "get_devices": self._get_devices,
            "execute_show_command": self._execute_show_command,
            "get_cached_device_config": self._get_cached_device_config,
            "get_device_config": self._get_cached_device_config,  # deprecated alias
        }
        if self._cvaas_handler is not None:
            for name in self.CVAAS_NAMED_TOOL_NAMES:
                handlers[name] = lambda payload, n=name: self._cvaas_handler.handle_named_tool(
                    n, payload
                )
        else:

            async def _cvaas_unavailable(_: dict) -> str:
                return json.dumps(
                    {
                        "error": "CVaaS tool is not available — the CVaaS module "
                        "(cvaas_client.py) is not installed. Contact your administrator."
                    }
                )

            for name in self.CVAAS_NAMED_TOOL_NAMES:
                handlers[name] = _cvaas_unavailable

        handler = handlers.get(tool_name)
        if not handler:
            return json.dumps({"error": f"Unknown tool: {tool_name}"})

        try:
            return await handler(tool_input)
        except PermissionError as e:
            logger.warning("Tool permission denied (%s): %s", tool_name, e)
            return json.dumps({"error": "Insufficient permissions"})
        except Exception as e:
            logger.error("Tool execution error (%s): %s", tool_name, e)
            return json.dumps({"error": f"Tool execution failed: {str(e)}"})

    async def _get_sites(self, params: dict) -> str:
        """Query sites by country, city, region, site_type with pagination."""
        filter_keys = ("country", "city", "region", "site_type")
        if not any(params.get(k) for k in filter_keys):
            return json.dumps(
                {
                    "error": (
                        "At least one filter parameter is required"
                        " (country, city, region, or site_type)"
                    ),
                    "hint": "Use get_sites with specific filters to narrow results",
                }
            )

        # Build base filter conditions
        conditions = [Site.is_active.is_(True)]
        if country := params.get("country"):
            conditions.append(Site.country.ilike(f"%{escape_like_term(country)}%", escape="\\"))
        if city := params.get("city"):
            conditions.append(Site.city.ilike(f"%{escape_like_term(city)}%", escape="\\"))
        if region := params.get("region"):
            conditions.append(Site.region_db == region.upper())
        if site_type := params.get("site_type"):
            conditions.append(Site.site_type.ilike(f"%{escape_like_term(site_type)}%", escape="\\"))

        async with self._session_factory() as db:
            # RBAC: require site:read permission (fresh DB query per D-13)
            await self._require_permission(db, "site", "read")
            # Count total matches (codebase convention: func.count(Model.id))
            count_query = select(func.count(Site.id)).where(*conditions)
            total = (await db.execute(count_query)).scalar_one()

            # Fetch paginated data
            offset = self._parse_offset(params)
            data_query = (
                select(Site)
                .where(*conditions)
                .order_by(Site.country, Site.city)
                .offset(offset)
                .limit(self.MAX_SITE_RESULTS)
            )
            result = await db.execute(data_query)
            sites = result.scalars().all()

        return json.dumps(
            {
                "results": [
                    {
                        "site_code": s.site_code,
                        "title": s.title,
                        "city": s.city,
                        "country": s.country,
                        "region": s.region_db,
                        "site_type": s.site_type,
                        "timezone": s.timezone,
                    }
                    for s in sites
                ],
                "total": total,
                "offset": offset,
                "limit": self.MAX_SITE_RESULTS,
                "returned": len(sites),
                "has_more": (offset + len(sites)) < total,
            }
        )

    async def _get_devices(self, params: dict) -> str:
        """Query devices with pagination."""
        filter_keys = (
            "site_ids",
            "hostnames",
            "region",
            "device_type",
            "vendor",
            "hostname_pattern",
        )
        if not any(params.get(k) for k in filter_keys):
            return json.dumps(
                {
                    "error": "At least one filter parameter is required",
                    "hint": (
                        "Use get_devices with site_ids, hostnames,"
                        " region, device_type, vendor, or hostname_pattern"
                    ),
                }
            )

        # Build base filter conditions
        conditions = []
        is_active = params.get("is_active", True)
        conditions.append(Device.is_active.is_(is_active))
        if site_ids := params.get("site_ids"):
            conditions.append(Device.site_id.in_(site_ids))
        if hostnames := params.get("hostnames"):
            conditions.append(func.lower(Device.hostname).in_([h.lower() for h in hostnames]))
        if region := params.get("region"):
            conditions.append(Device.region == region.upper())
        if device_type := params.get("device_type"):
            term = escape_like_term(device_type)
            conditions.append(Device.device_type.ilike(f"%{term}%", escape="\\"))
        if vendor := params.get("vendor"):
            conditions.append(Device.vendor.ilike(f"%{escape_like_term(vendor)}%", escape="\\"))
        if hostname_pattern := params.get("hostname_pattern"):
            term = escape_like_term(hostname_pattern)
            conditions.append(Device.hostname.ilike(f"%{term}%", escape="\\"))

        async with self._session_factory() as db:
            # RBAC: require device:read permission (fresh DB query per D-13)
            await self._require_permission(db, "device", "read")
            # Count total matches (codebase convention: func.count(Model.id))
            count_query = select(func.count(Device.id)).where(*conditions)
            total = (await db.execute(count_query)).scalar_one()

            # Fetch paginated data
            offset = self._parse_offset(params)
            data_query = (
                select(Device)
                .where(*conditions)
                .order_by(Device.hostname)
                .offset(offset)
                .limit(self.MAX_DEVICE_RESULTS)
            )
            result = await db.execute(data_query)
            devices = result.scalars().all()

        return json.dumps(
            {
                "results": [
                    {
                        "id": str(d.id),
                        "hostname": d.hostname,
                        "ip_address": str(d.ip_address) if d.ip_address else None,
                        "device_type": d.device_type,
                        "vendor": d.vendor,
                        "site_id": d.site_id,
                        "region": d.region,
                        "location": d.location,
                    }
                    for d in devices
                ],
                "total": total,
                "offset": offset,
                "limit": self.MAX_DEVICE_RESULTS,
                "returned": len(devices),
                "has_more": (offset + len(devices)) < total,
            }
        )

    async def _execute_show_command(self, params: dict) -> str:
        """SSH into a device and execute a show command."""
        command = params.get("command", "")
        device_id_str = params.get("device_id", "")

        # Validate command (security gate)
        if not validate_show_command(command):
            return json.dumps(
                {"error": f"Command rejected: only 'show' commands are allowed. Got: '{command}'"}
            )

        # Validate device_id BEFORE consuming fan-out slot
        try:
            device_id = UUID(device_id_str)
        except (ValueError, AttributeError):
            return json.dumps({"error": f"Invalid device_id: {device_id_str}"})

        # Load device with credentials (包含 group credentials 一次載入，避免 N+1)
        async with self._session_factory() as db:
            # RBAC: require device:read permission (fresh DB query per D-13)
            await self._require_permission(db, "device", "read")
            result = await db.execute(
                select(Device)
                .options(
                    selectinload(Device.credentials),
                    selectinload(Device.groups).selectinload(DeviceGroup.credentials),
                )
                .where(Device.id == device_id)
            )
            device = result.scalar_one_or_none()

        if not device:
            return json.dumps({"error": f"Device not found: {device_id_str}"})

        # Fan-out 限制：只在 device 確認存在後才消耗 slot，
        # 避免無效 UUID 或不存在的 device 佔用 fan-out quota。
        # 此限制是「單一 iteration 的批次上限」，下一輪 tool_use 會重置。
        if (
            device_id_str not in self._ssh_devices_used
            and len(self._ssh_devices_used) >= self.MAX_SSH_DEVICES_PER_SESSION
        ):
            return json.dumps(
                {
                    "error": (
                        f"SSH device limit reached ({self.MAX_SSH_DEVICES_PER_SESSION}"
                        " unique devices in a single iteration). "
                        f"Already accessed {len(self._ssh_devices_used)} devices. "
                        "This is a per-iteration safety limit, not a global system limit. "
                        "Continue the remaining devices in the next iteration of the current run."
                    ),
                }
            )
        self._ssh_devices_used.add(device_id_str)

        # Find suitable credential (device → group fallback)
        credential = None
        if device.credentials:
            credential = device.credentials[0]
        else:
            for group in device.groups:
                if group.credentials:
                    credential = group.credentials[0]
                    break

        if not credential:
            return json.dumps({"error": f"No credentials available for device {device.hostname}"})

        # Get connector and execute
        try:
            connector = ConnectorRegistry.get_connector(device.device_type)
        except Exception as e:
            return json.dumps(
                {"error": f"No connector for device type '{device.device_type}': {e}"}
            )

        try:
            await connector.connect(device, credential)
            output = await connector.execute_command(command)
        except Exception as e:
            return json.dumps(
                {
                    "device": device.hostname,
                    "device_type": device.device_type,
                    "command": command,
                    "error": f"Command execution failed: {str(e)}",
                }
            )
        finally:
            try:
                await connector.disconnect()
            except Exception:
                logger.warning(
                    "Failed to disconnect connector for device %s",
                    device.hostname,
                    exc_info=True,
                )

        output, _ = self._truncate_output(output, settings.ai_tool_max_output_chars)

        return json.dumps(
            {
                "device": device.hostname,
                "device_type": device.device_type,
                "command": command,
                "output": output,
            }
        )

    async def _get_cached_device_config(self, params: dict) -> str:
        """Read cached running config from database."""
        device_id_str = params.get("device_id", "")

        try:
            device_id = UUID(device_id_str)
        except (ValueError, AttributeError):
            return json.dumps({"error": f"Invalid device_id: {device_id_str}"})

        async with self._session_factory() as db:
            # RBAC: require device:read AND config:read (fresh DB query per D-13)
            await self._require_permission(db, "device", "read")
            await self._require_permission(db, "config", "read")
            # Get device
            result = await db.execute(select(Device).where(Device.id == device_id))
            device = result.scalar_one_or_none()
            if not device:
                return json.dumps({"error": f"Device not found: {device_id_str}"})

            # Get latest successful config
            result = await db.execute(
                select(DeviceConfig)
                .where(DeviceConfig.device_id == device_id)
                .where(DeviceConfig.status == "success")
                .order_by(DeviceConfig.created_at.desc())
                .limit(1)
            )
            config = result.scalar_one_or_none()

        if not config or not config.content:
            return json.dumps(
                {
                    "device": device.hostname,
                    "error": "No cached config found. Run 'Backup Now' to cache device configs.",
                }
            )

        content = config.content
        content, _ = self._truncate_output(content, self.MAX_CONFIG_CHARS)

        return json.dumps(
            {
                "device": device.hostname,
                "cached_at": config.created_at.isoformat(),
                "config": content,
            }
        )
