"""
Anthropic API Tool Definitions for AI Chat Agent Mode.

Defines tools that Claude can call to query sites, devices, execute
show commands, and read cached configs. These are passed to the
Anthropic Messages API as the `tools` parameter.

Reference: platform.claude.com/docs/en/agents-and-tools/tool-use/overview

NOTE — Bedrock Gateway compatibility:
When running behind a Bedrock-backed proxy/gateway, the following
fields have been observed to be rejected (400 error):
  - input_examples (Extra inputs are not permitted)
Accepted but silently ignored (no effect):
  - cache_control (cache usage fields stay 0)
GA on Bedrock directly, but some gateway proxies add large latency when
strict: true is set (1 tool = 37s vs 3s, 4 tools = timeout):
  - strict: true（Structured Outputs）— 已移除（實測驗證，見 scripts/test_agent_api_isolate.py）
可正常使用的欄位：
  - name, description, input_schema
"""

from app.core.regions import CANONICAL_REGIONS

# Commands prefixes that are safe to execute (read-only)
ALLOWED_SHOW_PREFIXES = ("show ",)

# Pipe filter 白名單：只允許讀取用的 filter，阻止 tee/redirect/append 等可寫檔操作
ALLOWED_PIPE_FILTERS = (
    "include",
    "exclude",
    "begin",
    "section",
    "count",
    # NX-OS 變體
    "grep",
    "egrep",
)

# Shared region description — 確保 get_sites 和 get_devices 使用一致的語義說明
# Anthropic best practice: enum 的每個值都應解釋語義，並包含常見 alias 映射
REGION_DESCRIPTION = (
    "Filter by internal region code. "
    "AP = Asia-Pacific excluding China (common alias: 'APAC' minus China). "
    "CHINA = China mainland (also part of 'APAC' in common usage). "
    "NA = North America (includes Latin America). "
    "EMEA = Europe, Middle East, Africa. "
    "IMPORTANT: If user says 'APAC' or 'Asia-Pacific', you MUST query BOTH "
    "'AP' AND 'CHINA' to get complete results."
)

CVAAS_TENANT_SELECTOR_PROPERTIES = {
    "credential_id": {
        "type": "string",
        "description": (
            "Optional. Target a specific CVaaS credential UUID. "
            "Omit to query all configured CVaaS tenants."
        ),
    },
    "credential_name": {
        "type": "string",
        "description": (
            "Optional. Target a specific CVaaS credential name. "
            "Omit to query all configured CVaaS tenants."
        ),
    },
}

ARISTA_CVAAS_EXPLICIT_TOOLS = [
    {
        "name": "arista_cvaas_get_inventory",
        "description": (
            "List Arista devices from CVaaS inventory across all configured tenants. "
            "Use 'search' for case-insensitive hostname/FQDN/IP/MAC/serial substring matching. "
            "Returns per-tenant result blocks with shared pagination. "
            "When has_more_any=true, call again with offset += limit_per_tenant. "
            "Prefer this over get_devices when querying Arista CVaaS-managed devices."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                **CVAAS_TENANT_SELECTOR_PROPERTIES,
                "search": {
                    "type": "string",
                    "description": (
                        "Case-insensitive substring match against hostname, FQDN, "
                        "IP address, MAC address, and serial number within each tenant."
                    ),
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "description": "Pagination offset (0-based). Use when has_more_any=true.",
                },
                "limit_per_tenant": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "description": "Per-tenant page size (default 100, max 100).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "arista_cvaas_get_device_by_name",
        "description": "Find one CVaaS device by hostname/FQDN.",
        "input_schema": {
            "type": "object",
            "properties": {
                **CVAAS_TENANT_SELECTOR_PROPERTIES,
                "device_name": {
                    "type": "string",
                    "description": "Device hostname or FQDN to look up.",
                },
            },
            "required": ["device_name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "arista_cvaas_get_running_config",
        "description": (
            "Fetch running config for an Arista device via CVaaS, by device MAC or hostname. "
            "Provide at least one of device_mac or device_name. "
            "Do not call with both empty."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                **CVAAS_TENANT_SELECTOR_PROPERTIES,
                "device_mac": {
                    "type": "string",
                    "description": "Device system MAC address. Use device_name if MAC is unknown.",
                },
                "device_name": {
                    "type": "string",
                    "description": "Device hostname or FQDN.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "arista_cvaas_get_device_health",
        "description": (
            "Get health summary for an Arista device via CVaaS, including streaming status, "
            "software version, last-seen time, and connectivity monitor probe stats "
            "(latency/jitter/packet loss). "
            "Provide at least one of device_mac or device_name. "
            "Do not call with both empty."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                **CVAAS_TENANT_SELECTOR_PROPERTIES,
                "device_mac": {
                    "type": "string",
                    "description": "Device system MAC address. Use device_name if MAC is unknown.",
                },
                "device_name": {
                    "type": "string",
                    "description": "Device hostname or FQDN.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "arista_cvaas_get_device_config_diff",
        "description": (
            "Compare an Arista device's designed configuration (intended state built from "
            "Studios) against its running configuration via CVaaS. Returns a structured diff "
            "of ADD / DELETE / CHANGE entries with line numbers and text. "
            "Provide at least one of device_mac or device_name. Do not call with both empty. "
            "Use when the user asks 'what drifted', 'show config diff', or needs to verify "
            "compliance before a change window."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                **CVAAS_TENANT_SELECTOR_PROPERTIES,
                "device_mac": {
                    "type": "string",
                    "description": "Device system MAC address. Use device_name if MAC is unknown.",
                },
                "device_name": {
                    "type": "string",
                    "description": "Device hostname or FQDN.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "arista_cvaas_get_inventory_by_site_or_tag",
        "description": (
            "Query CVaaS inventory filtered by site or tag expression (per-tenant pagination). "
            "Provide at least one of site or tag_query. "
            "Uses structured CVaaS tag-expression evaluation (ElementService) when available; "
            "falls back to tag-assignment lookup or substring search for older tenants. "
            "Response includes filter_mode metadata ('structured', 'tag_assignment_filter', "
            "or 'search_alias') indicating which path was used, plus "
            "tag_query_normalized/tag_resolution_source/fallback_reason for observability. "
            "Returns per-tenant result blocks; when has_more_any=true, paginate with offset."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                **CVAAS_TENANT_SELECTOR_PROPERTIES,
                "site": {
                    "type": "string",
                    "description": (
                        "CVaaS site/container name (not NetOrch site_code). "
                        "When site and tag_query are both provided, this is normalized into "
                        "'(Site:<value>) AND (<tag_query>)'."
                    ),
                },
                "tag_query": {
                    "type": "string",
                    "description": (
                        "Tag expression query using CloudVision syntax. "
                        "Examples: 'Site:NYC', 'Role:Leaf', 'Site:NYC AND Role:Spine', 'Campus:*'. "
                        "Supports AND/OR operators and wildcard matching. "
                        "Malformed syntax returns INVALID_INPUT (no silent search-alias fallback)."
                    ),
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "description": "Pagination offset (0-based). Use when has_more_any=true.",
                },
                "limit_per_tenant": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 500,
                    "description": "Per-tenant page size (default 100, max 500).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "arista_cvaas_get_change_controls",
        "description": (
            "Change control query endpoint. "
            "Use mode='list' for records (supports per-tenant pagination), "
            "mode='count' for exact per-tenant counts within the queried scope. "
            "List mode supports keyset pagination via cursor/tenant_cursors. "
            "Optional time_start/time_end (ISO-8601 or YYYY-MM-DD) support strict created-time "
            "filtering by default (time_semantics='created_in_range'). "
            "For 'are there any currently running / scheduled / not-started change controls' "
            "style questions, pass status_in WITHOUT time_start/time_end — the tool will "
            "automatically restrict the server-side scan to the last 7 days of created "
            "change controls (reported back as auto_time_window_applied='last_7d_created') "
            "to keep the query fast on large tenants. If you need a wider look-back window, "
            "pass an explicit time_start. "
            "List mode rows carry these fields in both summary and detail levels: "
            "`id` (CloudVision UUID), `name`, `status`, `error`, `created_time`, "
            "`created_by`, `approved_by`, `device_count`. "
            "Always include `id` in user-facing output (e.g. as an 'ID' column in tables) "
            "and render it VERBATIM — never truncate, abbreviate, or replace any part "
            "with an ellipsis ('...'). This applies even when ids share a common prefix "
            "(e.g. multiple 'Workspace-<uuid>' rows) or the table becomes wide. Users "
            "copy the id directly into follow-up arista_cvaas_get_change_control_detail "
            "calls, so any truncation breaks the flow and forces them to re-query. "
            "Present the other fields naturally — render whichever columns match the "
            "user's question (a table with id/name/status/created_time/created_by/"
            "approved_by/device_count/error is a reasonable default for 'list' queries)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                **CVAAS_TENANT_SELECTOR_PROPERTIES,
                "mode": {
                    "type": "string",
                    "enum": ["list", "count"],
                    "description": (
                        "Query mode. "
                        "'list' returns per-tenant records (default). "
                        "'count' returns per-tenant counts only."
                    ),
                },
                "time_semantics": {
                    "type": "string",
                    "enum": ["created_in_range", "started_in_range", "window_overlap"],
                    "description": (
                        "Time filter semantics. "
                        "'created_in_range' (default) strictly filters by "
                        "change.time creation timestamp. "
                        "'started_in_range' strictly filters by "
                        "start.time execution timestamp. "
                        "'window_overlap' follows CloudVision TimeBounds overlap semantics."
                    ),
                },
                "status_in": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": ["RUNNING", "COMPLETED", "SCHEDULED", "NOT_STARTED", "UNSPECIFIED"],
                    },
                    "description": (
                        "Optional status filter. Applied after the freshness refresh pass. "
                        "When provided without time_start/time_end, the tool auto-applies "
                        "a 7-day created-time window and reports the narrowed scope in the "
                        "response. Pass an explicit time_start if you need a wider "
                        "look-back window."
                    ),
                },
                "include_breakdown": {
                    "type": "boolean",
                    "description": (
                        "Optional. When true (count mode), include explainability fields: "
                        "count before/after status filter, status histogram, "
                        "success/failed/in_progress "
                        "breakdown, and failure reason/user samples."
                    ),
                },
                "failure_examples_limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "description": (
                        "Optional. Maximum number of failed change samples to include when "
                        "include_breakdown=true (default 20, max 100)."
                    ),
                },
                "time_start": {
                    "type": "string",
                    "description": (
                        "Optional inclusive lower bound for change control time range. "
                        "Accepts ISO-8601 datetime (e.g., 2026-04-01T00:00:00Z) "
                        "or date (YYYY-MM-DD, interpreted as 00:00:00Z)."
                    ),
                },
                "time_end": {
                    "type": "string",
                    "description": (
                        "Optional inclusive upper bound for change control time range. "
                        "Accepts ISO-8601 datetime (e.g., 2026-04-30T23:59:59Z) "
                        "or date (YYYY-MM-DD, interpreted as 23:59:59Z)."
                    ),
                },
                "detail_level": {
                    "type": "string",
                    "enum": ["summary", "detail"],
                    "description": (
                        "For mode='list' only. "
                        "'summary' returns lightweight rows; "
                        "'detail' returns expanded change control payload per row."
                    ),
                },
                "cursor": {
                    "type": "object",
                    "description": (
                        "For mode='list'. Optional keyset cursor from previous response "
                        "(next_cursor). Prefer this over offset for stable pagination."
                    ),
                    "properties": {
                        "id": {
                            "type": "string",
                            "description": "Change control ID from previous page cursor.",
                        },
                        "created_time": {
                            "type": "string",
                            "description": "Created-time ISO timestamp from previous page cursor.",
                        },
                    },
                    "required": ["id", "created_time"],
                    "additionalProperties": False,
                },
                "tenant_cursors": {
                    "type": "object",
                    "description": (
                        "For mode='list' multi-tenant pagination. Map each credential_id "
                        "to its own cursor object to avoid cross-tenant cursor mixing. "
                        "Backward compatibility: tenant-name keys are still accepted."
                    ),
                    "additionalProperties": {
                        "type": "object",
                        "properties": {
                            "id": {
                                "type": "string",
                                "description": "Change control ID from tenant-specific cursor.",
                            },
                            "created_time": {
                                "type": "string",
                                "description": "Created-time ISO timestamp from tenant cursor.",
                            },
                        },
                        "required": ["id", "created_time"],
                        "additionalProperties": False,
                    },
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "description": "Pagination offset (0-based). Use when has_more_any=true.",
                },
                "limit_per_tenant": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 50,
                    "description": "Maximum rows per tenant to return (default 20, max 50).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "arista_cvaas_get_change_control_detail",
        "description": (
            "Fetch detailed information for a specific Arista CVaaS change control by ID. "
            "Returns the full payload including stages, execution status, errors, "
            "and affected device IDs."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                **CVAAS_TENANT_SELECTOR_PROPERTIES,
                "change_control_id": {
                    "type": "string",
                    "description": (
                        "The change control ID from " "arista_cvaas_get_change_controls results."
                    ),
                },
            },
            "required": ["change_control_id"],
            "additionalProperties": False,
        },
    },
]


def validate_show_command(command: str) -> bool:
    """Validate that a command is a safe read-only show command.

    Only 'show' commands are allowed, with optional safe pipe filters.
    Dangerous pipe operations (tee, redirect, append) are rejected to
    prevent file writes on network devices.
    """
    normalized = command.strip().lower()
    if not normalized:
        return False
    # 拒絕包含換行符的指令：SSH connector 會將換行符解讀為多個獨立指令，
    # 攻擊者可藉此繞過 show-only 限制執行 configuration 變更。
    if "\n" in normalized or "\r" in normalized:
        return False
    if not normalized.startswith(ALLOWED_SHOW_PREFIXES):
        return False

    # 檢查所有 pipe filter（支援 chained pipes，如 `| include x | section y`）
    if "|" in normalized:
        segments = normalized.split("|")[1:]  # 跳過 base command
        for segment in segments:
            segment = segment.strip()
            if not segment:
                return False
            pipe_cmd = segment.split()[0]
            if pipe_cmd not in ALLOWED_PIPE_FILTERS:
                return False

    return True


AGENT_TOOLS = [
    {
        "name": "get_sites",
        "description": (
            "Query the sites database for geographic site information. "
            "Use this to find which Acme sites exist in a given country, city, or region. "
            "Each site has a unique site_code (e.g., 'ABCD', 'EFGH') that can be used "
            "with get_devices to find network devices at that site. "
            "At least one filter parameter should be provided. "
            "Returns up to 50 results per call in a paginated response: "
            "{results: [...], total, offset, limit, has_more}. "
            "If has_more is true, call again with offset = previous offset + returned count."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "country": {
                    "type": "string",
                    "description": (
                        "Filter by country name (case-insensitive partial match). "
                        "Examples: 'Taiwan', 'China', 'USA', 'Germany', 'Mexico'"
                    ),
                },
                "city": {
                    "type": "string",
                    "description": (
                        "Filter by city name (case-insensitive partial match). "
                        "Examples: 'Taipei', 'Beijing', 'Charlotte'"
                    ),
                },
                "region": {
                    "type": "string",
                    "description": REGION_DESCRIPTION,
                    "enum": list(CANONICAL_REGIONS),
                },
                "site_type": {
                    "type": "string",
                    "description": (
                        "Filter by site type. Known values: Office, Manufacturing, "
                        "Research Lab, Warehouse, Mini Office (<20), Distribution Center"
                    ),
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "description": (
                        "Pagination offset (0-based, must be >= 0). Default 0. "
                        "Use when previous call returned has_more=true to fetch next page."
                    ),
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_devices",
        "description": (
            "Query the device database to find network devices (switches, routers, firewalls). "
            "Can filter by site_id (site code from get_sites), region, device_type, vendor, "
            "hostname pattern, or exact hostnames. "
            "For geographic queries (country/city), use get_sites first to get site_codes, "
            "then pass them as site_ids. "
            "For vendor/platform queries (e.g., 'Arista devices', 'Cisco switches'), "
            "use device_type or vendor parameter — do NOT guess hostname patterns. "
            "Use 'hostnames' for exact hostname match when user specifies specific devices. "
            "Use 'hostname_pattern' only for substring matching on hostnames. "
            "Returns up to 200 results per call in a paginated response: "
            "{results: [...], total, offset, limit, has_more}. "
            "If has_more is true, call again with offset = previous offset + returned count. "
            "NOTE: If a hostname search returns total=0, try "
            "arista_cvaas_get_device_by_name(device_name=...) — many Arista "
            "devices exist in CVaaS but are not yet in the local database."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "site_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Filter by site codes (from get_sites results). "
                        "Example: ['ABCD', 'EFGH']. Strongly recommended to always provide."
                    ),
                },
                "hostnames": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Filter by exact hostnames (case-insensitive exact match). "
                        "Use this when the user specifies one or more specific device hostnames. "
                        "Example: ['SW-TP-RH-01', 'SW-TP-RH-02']. "
                        "For substring matching on hostnames, "
                        "use hostname_pattern instead."
                    ),
                },
                "region": {
                    "type": "string",
                    "description": REGION_DESCRIPTION,
                    "enum": list(CANONICAL_REGIONS),
                },
                "device_type": {
                    "type": "string",
                    "description": (
                        "Filter by device type / platform stored in the database "
                        "(case-insensitive partial match). "
                        "Known values: 'cisco', 'arista'. "
                        "Use this when the user asks about a specific vendor or platform — "
                        "e.g., 'Arista switches' → device_type='arista', "
                        "'Cisco routers' → device_type='cisco'. "
                        "This is the preferred filter for platform-specific queries."
                    ),
                },
                "vendor": {
                    "type": "string",
                    "description": (
                        "Filter by vendor name (case-insensitive partial match). "
                        "Known values: 'Cisco', 'Arista Networks'. "
                        "Use this when the user asks about devices from a specific vendor. "
                        "Prefer device_type for platform filtering; use vendor when "
                        "device_type is unknown or when the user refers to a brand name."
                    ),
                },
                "hostname_pattern": {
                    "type": "string",
                    "description": (
                        "Filter by hostname pattern (case-insensitive partial match). "
                        "Matches any device whose hostname contains this substring. "
                        "Example: 'RH' matches 'SW-TP-RH-01', 'FW-TP-RH-01', etc. "
                        "Do NOT use hostname_pattern to filter by vendor or device type — "
                        "use device_type or vendor parameters instead. "
                        "For exact hostnames, use 'hostnames' array instead."
                    ),
                },
                "is_active": {
                    "type": "boolean",
                    "description": "Filter by active status. Default: true (only active devices)",
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "description": (
                        "Pagination offset (0-based, must be >= 0). Default 0. "
                        "Use when previous call returned has_more=true to fetch next page."
                    ),
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "execute_show_command",
        "description": (
            "Connect to a network device via SSH and execute a single read-only 'show' command. "
            "ONLY commands starting with 'show ' are allowed — configuration or write commands "
            "will be rejected. The device must have SSH credentials configured in the system. "
            "This connects via SSH and takes 5-30 seconds per device. For large-scale queries "
            "(>5 devices), warn the user about expected execution time. "
            "IMPORTANT: Maximum 30 unique devices can be accessed via SSH in a single iteration. "
            "This is a per-iteration safety limit, not a global system limit. If you need to "
            "query more than 30 devices, continue with the next batch automatically in the next "
            "iteration of the same run. "
            "The system auto-selects the SSH connector based on device_type from get_devices. "
            "Prefer get_cached_device_config for reading cached configs "
            "(instant, from DB). "
            "Returns JSON with device hostname, device_type, command, and raw output text."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "device_id": {
                    "type": "string",
                    "description": (
                        "The device UUID (from get_devices results)." " Must be a valid UUID."
                    ),
                },
                "command": {
                    "type": "string",
                    "description": (
                        "The show command to execute. MUST start with 'show '. "
                        "Pipe filters are allowed (e.g., '| include', '| begin', '| section'). "
                        "Examples: 'show interfaces status', 'show ip route', "
                        "'show running-config | section interface', 'show mac address-table'"
                    ),
                },
            },
            "required": ["device_id", "command"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_cached_device_config",
        "description": (
            "Read the cached running configuration of a device from the database. "
            "This is MUCH faster than execute_show_command (instant vs 5-30s) because it reads "
            "from the last backup stored in the DB. Use this when you need the full running-config "
            "and don't need real-time data. If the device has no backup, the result will indicate "
            "that a backup should be run first. Returns JSON with device hostname, "
            "cached_at timestamp, and the config text "
            "(very long configs may be truncated to ~25K characters)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "device_id": {
                    "type": "string",
                    "description": (
                        "The device UUID (from get_devices results)." " Must be a valid UUID."
                    ),
                },
            },
            "required": ["device_id"],
            "additionalProperties": False,
        },
    },
    *ARISTA_CVAAS_EXPLICIT_TOOLS,
]
