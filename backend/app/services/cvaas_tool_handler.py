"""
CVaaS Tool Handler — named-tool handlers for arista_cvaas_* agent tools.

Extracted from ai_tool_executor.py to prevent god file (420+ lines).
Accesses ToolExecutor state explicitly via self._executor.* (no __getattr__ magic).

Dispatch is driven by `CVAAS_TOOL_POLICIES` and `_named_handlers()`. The legacy
`arista_cvaas_query` action-based surface was retired 2026-04-23 — only the
named tool path (compliancecheck REST + cloudvision-python gRPC) remains.

See docs/plans/2026-04-23-cvprac-retirement-*.md for the retirement history.

/provisioning/ Endpoint Dependency:
  - get_device_by_name → client.api.search_topology() → /provisioning/v3/searchTopology.do
"""

from __future__ import annotations

import asyncio
import copy
import heapq
import json
import os
import re
import time
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from datetime import time as dt_time
from typing import TYPE_CHECKING

import httpx
from cloudvision.api.arista.changecontrol import v1 as cc
from cloudvision.api.arista.connectivitymonitor import v1 as cm
from cloudvision.api.arista.inventory import v1 as inv
from cloudvision.api.arista.tag import v2 as tagv2
from cloudvision.api.arista.time import TimeBounds
from grpclib import GRPCError, Status

from app.core.logging import logger
from app.services.cvaas_client import (
    SEARCH_TOPOLOGY_FIELD_MAP,
    CvaasContext,
    build_cvaas_context,
    open_cv_channel,
)
from app.services.cvaas_compliance_client import (
    CvaasComplianceClient,
    CvaasComplianceError,
)

if TYPE_CHECKING:
    from app.services.ai_tool_executor import ToolExecutor

CHANGE_CONTROL_STATUS_VALUES = frozenset(cc.ChangeControlStatus.__members__.keys())
_TAG_ASSIGNMENT_CANONICAL_RE = re.compile(r"^[A-Za-z0-9_.-]+:[^:()]+$")

# Proto requires max_messages >= 1 (server returns INVALID_ARGUMENT if unset).
# 200 is an empirically tested value (probe covered {50, 200}); the server's
# INTERNAL_BATCH_LIMIT (~173 on acme-us) dominates anyway.
_BATCHED_MAX_MESSAGES = 200
# gRPC fan-out bound for parallel get_one refresh calls.
#
# Arista publishes no client-side concurrency guidance for CVaaS v2 APIs
# (confirmed: arista.com, cloudvision-python/cloudvision-apis repos, CVaaS
# whitepapers — none document a limit). The relevant physical ceiling is
# therefore HTTP/2's SETTINGS_MAX_CONCURRENT_STREAMS: RFC 9113 recommends
# peers advertise at least 100, and the gRPC ecosystem default is ~100
# streams per connection. Microsoft's gRPC performance guide explicitly
# warns against pushing beyond that on a single channel due to TCP
# head-of-line blocking.
#
# 32 sits well under the ~100 HTTP/2 ceiling, leaves headroom for future
# retry/timeout layers that may share the channel, and matches the
# conservative range used by production gRPC clients calling external
# APIs with undocumented SLAs. Raising this value is rarely the right
# answer — if refresh throughput becomes the bottleneck, the standard
# remedy is multiple channels, each getting its own ~100-stream budget.
_REFRESH_CONCURRENCY_LIMIT = 32

# Auto time-window fallback for "is anything running/scheduled/..." style
# queries. Empirically, Arista's ChangeControlService does NOT server-side
# push down partial_eq_filter (status or otherwise) — GetAll/GetMeta always
# iterate the full tenant. TimeBounds IS indexed. So when the agent asks a
# status-only question on a large tenant (e.g. acme-us with 7,635 CCs),
# we automatically narrow the server-side scan to the recent 7 days of
# created CCs, then refresh each one via get_one and apply the status
# filter client-side. Result: ~5-7s instead of 50-120s (which exceeds
# production's 30s gRPC budget and surfaces as UNAVAILABLE). 7 days covers
# all actually-in-flight CCs with generous margin (CCs normally complete
# in <1h; anything RUNNING >7d is a stuck-state anomaly users still want
# to see). If the agent needs a wider window they can pass an explicit
# time_start. See scripts/diagnostics/probe_time_window_fallback.py for
# the measurements that justify this constant.
_STATUS_ONLY_AUTO_TIME_WINDOW_DAYS = 7
_STATUS_ONLY_AUTO_TIME_WINDOW_LABEL = "last_7d_created"


CVAAS_TOOL_POLICIES = {
    "arista_cvaas_get_inventory": {
        "kind": "list_per_tenant",
        "need_config_read": False,
        "default_limit": 100,
        "max_limit": 100,
    },
    "arista_cvaas_get_inventory_by_site_or_tag": {
        "kind": "list_per_tenant",
        "need_config_read": False,
        "default_limit": 100,
        "max_limit": 500,
    },
    "arista_cvaas_get_change_controls": {
        "kind": "change_controls",
        "need_config_read": False,
        "default_limit": 20,
        "max_limit": 50,
    },
    "arista_cvaas_get_device_by_name": {"kind": "device", "need_config_read": False},
    "arista_cvaas_get_change_control_detail": {
        "kind": "device",
        "need_config_read": False,
    },
    "arista_cvaas_get_running_config": {"kind": "device", "need_config_read": True},
    "arista_cvaas_get_device_health": {"kind": "device", "need_config_read": False},
    "arista_cvaas_get_device_config_diff": {"kind": "device", "need_config_read": True},
}


class CvaasToolHandler:
    """Named-tool dispatch for arista_cvaas_* agent tools.

    Accesses ToolExecutor state explicitly via self._executor.* — no __getattr__
    magic. All dependencies on ToolExecutor are visible in the code.
    """

    def __init__(self, executor: ToolExecutor) -> None:
        self._executor = executor

    async def handle_named_tool(self, tool_name: str, tool_input: dict) -> str:
        """Policy-driven entrypoint for explicit CVaaS tools."""
        started = time.perf_counter()

        policy = CVAAS_TOOL_POLICIES.get(tool_name)
        handler = self._named_handlers().get(tool_name)
        if policy is None or handler is None:
            raw = self._named_error(f"Unknown CVaaS tool: {tool_name}", "UNKNOWN_TOOL")
            self._emit_named_tool_observability(
                tool_name=tool_name,
                tool_input=tool_input,
                raw_result=raw,
                started=started,
            )
            return raw

        input_err = self._validate_named_tool_input(tool_name, tool_input)
        if input_err is not None:
            raw = self._named_error(input_err, "INVALID_INPUT")
            self._emit_named_tool_observability(
                tool_name=tool_name,
                tool_input=tool_input,
                raw_result=raw,
                started=started,
            )
            return raw

        usable, err = await self._resolve_named_contexts(
            tool_input,
            need_config_read=bool(policy.get("need_config_read")),
        )
        if err:
            raw = err
        elif policy["kind"] == "list_per_tenant":
            raw = await self._execute_list_multi_named(
                handler,
                tool_input,
                usable,
                default_limit=int(policy["default_limit"]),
                max_limit=int(policy["max_limit"]),
            )
        elif policy["kind"] == "change_controls":
            raw = await self._execute_change_controls_multi_named(
                handler,
                tool_input,
                usable,
                default_limit=int(policy["default_limit"]),
                max_limit=int(policy["max_limit"]),
            )
        elif policy["kind"] == "device":
            raw = await self._execute_device_multi_named(handler, tool_input, usable)
        else:
            raw = self._named_error(
                f"Unsupported CVaaS tool policy kind: {policy['kind']}",
                "TOOL_POLICY_ERROR",
            )

        self._emit_named_tool_observability(
            tool_name=tool_name,
            tool_input=tool_input,
            raw_result=raw,
            started=started,
        )
        return raw

    @staticmethod
    def _validate_named_tool_input(tool_name: str, tool_input: dict) -> str | None:
        if tool_name == "arista_cvaas_get_device_by_name":
            if not (tool_input.get("device_name") or "").strip():
                return "Missing required parameter: device_name"
        elif tool_name in {
            "arista_cvaas_get_running_config",
            "arista_cvaas_get_device_health",
            "arista_cvaas_get_device_config_diff",
        }:
            if (
                not (tool_input.get("device_name") or "").strip()
                and not (tool_input.get("device_mac") or "").strip()
            ):
                return "Missing required parameter: device_mac or device_name"
        elif tool_name == "arista_cvaas_get_inventory_by_site_or_tag":
            if (
                not (tool_input.get("tag_query") or "").strip()
                and not (tool_input.get("site") or "").strip()
            ):
                return "Missing required parameter: tag_query or site"
        elif tool_name == "arista_cvaas_get_change_control_detail":
            if not (tool_input.get("change_control_id") or "").strip():
                return "Missing required parameter: change_control_id"
        return None

    @staticmethod
    def _named_handlers() -> dict[str, Callable]:
        return {
            "arista_cvaas_get_inventory": CvaasToolHandler._handle_named_get_inventory,
            "arista_cvaas_get_device_by_name": CvaasToolHandler._handle_named_get_device_by_name,
            "arista_cvaas_get_running_config": CvaasToolHandler._handle_named_get_running_config,
            "arista_cvaas_get_device_health": CvaasToolHandler._handle_named_get_device_health,
            "arista_cvaas_get_inventory_by_site_or_tag": (
                CvaasToolHandler._handle_named_get_inventory_by_site_or_tag
            ),
            "arista_cvaas_get_change_controls": CvaasToolHandler._handle_named_get_change_controls,
            "arista_cvaas_get_change_control_detail": (
                CvaasToolHandler._handle_named_get_change_control_detail
            ),
            "arista_cvaas_get_device_config_diff": (
                CvaasToolHandler._handle_named_get_device_config_diff
            ),
        }

    def _use_tag_filter_named_tools(self) -> bool:
        return os.getenv("CVAAS_NAMED_TOOLS_USE_TAG_FILTER", "true").lower() == "true"

    def _backend_label_for_tool(self, tool_name: str) -> str:
        if tool_name in (
            "arista_cvaas_get_device_config_diff",
            "arista_cvaas_get_running_config",
        ):
            return "compliancecheck_rest"
        return "cloudvision"

    @staticmethod
    def _extract_named_tenant_count(result_data: dict) -> int:
        if isinstance(result_data.get("tenants_queried"), int):
            return int(result_data["tenants_queried"])
        tenant_results = result_data.get("tenant_results")
        if isinstance(tenant_results, list):
            return len(tenant_results)
        if "tenant" in result_data:
            return 1
        return 0

    def _emit_named_tool_observability(
        self,
        *,
        tool_name: str,
        tool_input: dict,
        raw_result: str,
        started: float,
    ) -> None:
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        data: dict = {}
        try:
            parsed = json.loads(raw_result)
            if isinstance(parsed, dict):
                data = parsed
        except Exception:
            pass

        err = data.get("error")
        err_obj = self._parse_error_object(err) if err is not None else None
        timed_out = False
        if err_obj:
            timed_out = err_obj["code"] == "UPSTREAM_TIMEOUT" or (
                "timeout" in err_obj["message"].lower()
            )

        logger.info(
            "cvaas_named_tool_observability",
            tool_name=tool_name,
            credential_id=tool_input.get("credential_id"),
            credential_name=tool_input.get("credential_name"),
            tenant_count=self._extract_named_tenant_count(data),
            backend_path=self._backend_label_for_tool(tool_name),
            retry_count=0,
            timed_out=timed_out,
            cache_hit=False,
            latency_ms=latency_ms,
        )

    async def _resolve_device_for_config_tools(
        self, tool_input: dict, ctx: CvaasContext
    ) -> tuple[dict | None, str | None, str | None]:
        """Resolve device row + serial for config-oriented named tools."""
        device_name = (tool_input.get("device_name") or "").strip()
        device_mac = (tool_input.get("device_mac") or "").strip()
        if not device_name and not device_mac:
            return (
                None,
                None,
                self._named_error(
                    "Missing required parameter: device_mac or device_name",
                    "INVALID_INPUT",
                ),
            )

        row, run_err = await self._run_async_with_cvaas_budget(
            self._cloudvision_find_device(ctx, device_name=device_name, device_mac=device_mac)
        )
        if run_err:
            return None, None, run_err
        if row and row.get("_ambiguous"):
            return (
                None,
                None,
                json.dumps(
                    {
                        "error": {
                            "code": "AMBIGUOUS_DEVICE",
                            "message": (
                                "Multiple devices matched the provided identifier in this tenant. "
                                "Please provide a full FQDN or device MAC."
                            ),
                            "retryable": False,
                        },
                        "match_type": row.get("match_type"),
                        "candidates": row.get("candidates", []),
                    }
                ),
            )
        if not row:
            return (
                None,
                None,
                self._named_error("Device not found in this tenant", "DEVICE_NOT_FOUND"),
            )

        device_id = row.get("serial_number") or ""
        if not device_id:
            return (
                None,
                None,
                self._named_error(
                    "Device resolved but serial number unavailable",
                    "DEVICE_ID_MISSING",
                ),
            )

        return row, str(device_id), None

    @staticmethod
    def _named_error(message: str, code: str = "CVAAS_ERROR", retryable: bool = False) -> str:
        return json.dumps({"error": {"code": code, "message": message, "retryable": retryable}})

    @staticmethod
    def _parse_error_object(raw_error: str | dict | None) -> dict:
        """Normalize error payload into a stable object shape."""
        if isinstance(raw_error, dict):
            return {
                "code": str(raw_error.get("code", "UNKNOWN_ERROR")),
                "message": str(raw_error.get("message", "Unknown error")),
                "retryable": bool(raw_error.get("retryable", False)),
            }
        if isinstance(raw_error, str):
            try:
                data = json.loads(raw_error)
                if isinstance(data, dict):
                    nested = data.get("error")
                    if isinstance(nested, dict):
                        return {
                            "code": str(nested.get("code", "UNKNOWN_ERROR")),
                            "message": str(nested.get("message", "Unknown error")),
                            "retryable": bool(nested.get("retryable", False)),
                        }
                    if isinstance(nested, str):
                        return {
                            "code": "UNSTRUCTURED_ERROR",
                            "message": nested,
                            "retryable": False,
                        }
            except Exception:
                pass
            return {
                "code": "UNSTRUCTURED_ERROR",
                "message": raw_error,
                "retryable": False,
            }
        return {
            "code": "UNKNOWN_ERROR",
            "message": "Unknown error",
            "retryable": False,
        }

    @staticmethod
    def _normalize_list_window(
        tool_input: dict,
        *,
        default_limit: int,
        max_limit: int,
    ) -> tuple[int, int, str | None]:
        try:
            offset = max(0, int(tool_input.get("offset", 0) or 0))
        except (TypeError, ValueError):
            return 0, default_limit, "offset must be an integer >= 0"

        requested = tool_input.get("limit_per_tenant")
        if requested is None:
            requested = tool_input.get("limit", default_limit)

        try:
            limit_per_tenant = max(1, min(int(requested), max_limit))
        except (TypeError, ValueError):
            return 0, default_limit, "limit_per_tenant must be an integer"

        return offset, limit_per_tenant, None

    @staticmethod
    def _normalize_change_controls_mode(tool_input: dict) -> tuple[str, str | None]:
        mode = str(tool_input.get("mode", "list") or "list").strip().lower()
        if mode not in {"list", "count"}:
            return "", "mode must be one of: list, count"
        return mode, None

    @staticmethod
    def _normalize_change_controls_time_semantics(tool_input: dict) -> tuple[str, str | None]:
        semantics = (
            str(tool_input.get("time_semantics", "created_in_range") or "created_in_range")
            .strip()
            .lower()
        )
        if semantics not in {"created_in_range", "started_in_range", "window_overlap"}:
            return "", (
                "time_semantics must be one of: "
                "created_in_range, started_in_range, window_overlap"
            )
        return semantics, None

    @staticmethod
    def _normalize_change_controls_status_filter(
        tool_input: dict,
    ) -> tuple[list[str] | None, str | None]:
        raw_statuses = tool_input.get("status_in")
        if raw_statuses is None:
            return None, None

        if isinstance(raw_statuses, str):
            candidates = [raw_statuses]
        elif isinstance(raw_statuses, list):
            candidates = raw_statuses
        else:
            return None, "status_in must be an array of status strings"

        statuses: list[str] = []
        for raw in candidates:
            if not isinstance(raw, str):
                return None, "status_in must be an array of status strings"
            normalized = raw.strip().upper()
            if not normalized:
                continue
            if normalized not in CHANGE_CONTROL_STATUS_VALUES:
                allowed = ", ".join(sorted(CHANGE_CONTROL_STATUS_VALUES))
                return None, f"status_in contains invalid status '{raw}'. Allowed: {allowed}"
            if normalized not in statuses:
                statuses.append(normalized)

        if not statuses:
            return None, "status_in must include at least one valid status"
        return statuses, None

    @staticmethod
    def _normalize_include_breakdown(tool_input: dict) -> tuple[bool, str | None]:
        raw = tool_input.get("include_breakdown", False)
        if isinstance(raw, bool):
            return raw, None
        if isinstance(raw, str):
            normalized = raw.strip().lower()
            if normalized in {"true", "1", "yes"}:
                return True, None
            if normalized in {"false", "0", "no", ""}:
                return False, None
        return False, "include_breakdown must be a boolean"

    @staticmethod
    def _normalize_failure_examples_limit(tool_input: dict) -> tuple[int, str | None]:
        raw = tool_input.get("failure_examples_limit", 20)
        try:
            value = int(raw)
        except (TypeError, ValueError):
            return 20, "failure_examples_limit must be an integer"
        return max(1, min(value, 100)), None

    @staticmethod
    def _parse_iso_datetime(
        raw: str, *, field_name: str, end_of_day: bool
    ) -> tuple[datetime, str | None]:
        value = raw.strip()
        if not value:
            return (
                datetime.min.replace(tzinfo=UTC),
                f"{field_name} must be a non-empty ISO-8601 string",
            )

        try:
            if len(value) == 10:
                day = datetime.strptime(value, "%Y-%m-%d").date()
                ts = datetime.combine(day, dt_time.max if end_of_day else dt_time.min, tzinfo=UTC)
                return ts, None

            norm = value.replace("Z", "+00:00")
            ts = datetime.fromisoformat(norm)
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=UTC)
            else:
                ts = ts.astimezone(UTC)
            return ts, None
        except ValueError:
            return datetime.min.replace(tzinfo=UTC), (
                f"{field_name} must be ISO-8601 datetime "
                "(example: 2026-04-17T00:00:00Z) or date (YYYY-MM-DD)"
            )

    def _parse_change_controls_time_range(
        self, tool_input: dict
    ) -> tuple[datetime | None, datetime | None, str | None]:
        raw_start = str(tool_input.get("time_start", "") or "").strip()
        raw_end = str(tool_input.get("time_end", "") or "").strip()

        if not raw_start and not raw_end:
            return None, None, None

        start_ts: datetime | None = None
        end_ts: datetime | None = None
        if raw_start:
            parsed, err = self._parse_iso_datetime(
                raw_start,
                field_name="time_start",
                end_of_day=False,
            )
            if err:
                return None, None, err
            start_ts = parsed
        if raw_end:
            parsed, err = self._parse_iso_datetime(
                raw_end,
                field_name="time_end",
                end_of_day=True,
            )
            if err:
                return None, None, err
            end_ts = parsed

        if start_ts and end_ts and start_ts > end_ts:
            return None, None, "time_start must be <= time_end"

        return start_ts, end_ts, None

    def _parse_change_controls_cursor(
        self,
        tool_input: dict,
    ) -> tuple[tuple[datetime, str] | None, dict | None, str | None]:
        raw = tool_input.get("cursor")
        if raw is None:
            return None, None, None
        if not isinstance(raw, dict):
            return None, None, "cursor must be an object with fields: id, created_time"

        cursor_id = str(raw.get("id") or "").strip()
        cursor_created = str(raw.get("created_time") or "").strip()
        if not cursor_id or not cursor_created:
            return None, None, "cursor must include non-empty id and created_time"

        created_ts, err = self._parse_iso_datetime(
            cursor_created,
            field_name="cursor.created_time",
            end_of_day=False,
        )
        if err:
            return None, None, err

        cursor_obj = {"id": cursor_id, "created_time": created_ts.isoformat()}
        return (created_ts, cursor_id), cursor_obj, None

    @staticmethod
    def _build_change_controls_batched_stream_request(
        *,
        start_ts: datetime | None,
        end_ts: datetime | None,
    ) -> cc.ChangeControlBatchedStreamRequest:
        req = cc.ChangeControlBatchedStreamRequest(max_messages=_BATCHED_MAX_MESSAGES)

        if start_ts and end_ts:
            req.time = TimeBounds(start=start_ts, end=end_ts)
        elif start_ts:
            req.time = TimeBounds(start=start_ts)
        elif end_ts:
            req.time = TimeBounds(end=end_ts)

        return req

    async def _execute_change_controls_multi_named(
        self,
        handler,
        tool_input: dict,
        usable: list[tuple[str, CvaasContext]],
        *,
        default_limit: int,
        max_limit: int,
    ) -> str:
        mode, mode_err = self._normalize_change_controls_mode(tool_input)
        if mode_err:
            return self._named_error(mode_err, "INVALID_INPUT")
        time_semantics, semantics_err = self._normalize_change_controls_time_semantics(tool_input)
        if semantics_err:
            return self._named_error(semantics_err, "INVALID_INPUT")
        status_filter, status_err = self._normalize_change_controls_status_filter(tool_input)
        if status_err:
            return self._named_error(status_err, "INVALID_INPUT")
        include_breakdown, breakdown_err = self._normalize_include_breakdown(tool_input)
        if breakdown_err:
            return self._named_error(breakdown_err, "INVALID_INPUT")
        failure_examples_limit, failure_limit_err = self._normalize_failure_examples_limit(
            tool_input
        )
        if failure_limit_err:
            return self._named_error(failure_limit_err, "INVALID_INPUT")
        _, _, time_err = self._parse_change_controls_time_range(tool_input)
        if time_err:
            return self._named_error(time_err, "INVALID_INPUT")
        detail_level = str(tool_input.get("detail_level", "summary") or "summary").strip().lower()
        if detail_level not in {"summary", "detail"}:
            return self._named_error(
                "detail_level must be one of: summary, detail", "INVALID_INPUT"
            )

        normalized_input = dict(tool_input)
        normalized_input["time_semantics"] = time_semantics
        if status_filter is not None:
            normalized_input["status_in"] = status_filter
        normalized_input["include_breakdown"] = include_breakdown
        normalized_input["failure_examples_limit"] = failure_examples_limit
        tenant_cursors = normalized_input.get("tenant_cursors")
        if tenant_cursors is not None and not isinstance(tenant_cursors, dict):
            return self._named_error(
                (
                    "tenant_cursors must be an object keyed by credential_id "
                    "(tenant-name keys are also accepted for backward compatibility)"
                ),
                "INVALID_INPUT",
            )
        time_start = str(normalized_input.get("time_start") or "").strip() or None
        time_end = str(normalized_input.get("time_end") or "").strip() or None

        if mode == "list":
            raw = await self._execute_list_multi_named(
                handler,
                normalized_input,
                usable,
                default_limit=default_limit,
                max_limit=max_limit,
            )
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                return raw
            if isinstance(data, dict) and "error" not in data:
                data["time_start"] = time_start
                data["time_end"] = time_end
                data["time_semantics_applied"] = time_semantics
                data["status_filter_applied"] = status_filter or []
                data["include_breakdown_applied"] = include_breakdown
                return json.dumps(data)
            return raw

        async def _run_single(
            index: int,
            cred_name: str,
            ctx: CvaasContext,
            sem: asyncio.Semaphore,
        ) -> tuple[int, dict]:
            async with sem:
                try:
                    raw = await handler(self, {**normalized_input, "mode": "count"}, ctx)
                    data = json.loads(raw)
                    if not isinstance(data, dict):
                        raise ValueError("count tool must return an object")
                except Exception as exc:
                    return (
                        index,
                        {
                            "kind": "error",
                            "payload": {
                                "tenant": cred_name,
                                "tenant_id": ctx.credential_id,
                                "error": {
                                    "code": "TENANT_QUERY_FAILED",
                                    "message": f"{type(exc).__name__}: {str(exc)[:120]}",
                                    "retryable": True,
                                },
                            },
                        },
                    )

                if "error" in data:
                    return (
                        index,
                        {
                            "kind": "error",
                            "payload": {
                                "tenant": cred_name,
                                "tenant_id": ctx.credential_id,
                                "error": self._parse_error_object(data["error"]),
                            },
                        },
                    )

                return (
                    index,
                    {
                        "kind": "success",
                        "payload": {
                            "tenant": cred_name,
                            "tenant_id": ctx.credential_id,
                            "count": int(data.get("count", 0)),
                            "count_is_estimate": bool(data.get("count_is_estimate", False)),
                            "scope_limited": bool(data.get("scope_limited", False)),
                            "complete_result": bool(data.get("complete_result", True)),
                            "scope_reason": data.get("scope_reason"),
                        },
                        "source": data.get("source"),
                        "breakdown": (
                            {
                                "count_before_status_filter": int(
                                    data.get("count_before_status_filter", data.get("count", 0))
                                ),
                                "count_after_status_filter": int(data.get("count", 0)),
                                "status_histogram_before_status_filter": data.get(
                                    "status_histogram_before_status_filter", {}
                                ),
                                "execution_result_counts_before_status_filter": data.get(
                                    "execution_result_counts_before_status_filter", {}
                                ),
                                "failure_reasons_before_status_filter": data.get(
                                    "failure_reasons_before_status_filter", []
                                ),
                                "failed_changes_before_status_filter": data.get(
                                    "failed_changes_before_status_filter", []
                                ),
                            }
                            if include_breakdown
                            else None
                        ),
                    },
                )

        semaphore = asyncio.Semaphore(self.LIST_TOOL_MAX_TENANT_CONCURRENCY)
        tasks = [
            _run_single(i, cred_name, ctx, semaphore) for i, (cred_name, ctx) in enumerate(usable)
        ]
        results = await asyncio.gather(*tasks)
        results.sort(key=lambda x: x[0])

        tenant_counts: list[dict] = []
        tenant_errors: list[dict] = []
        tenant_breakdowns: list[dict] = []
        source = ""
        for _, item in results:
            if item["kind"] == "error":
                tenant_errors.append(item["payload"])
                continue
            tenant_counts.append(item["payload"])
            if include_breakdown and item.get("breakdown") is not None:
                tenant_breakdowns.append(
                    {
                        "tenant": item["payload"]["tenant"],
                        "tenant_id": item["payload"]["tenant_id"],
                        **item["breakdown"],
                    }
                )
            candidate_source = item.get("source")
            if not source and isinstance(candidate_source, str):
                source = candidate_source

        total_count = sum(int(row.get("count", 0)) for row in tenant_counts)
        aggregate: dict | None = None
        if include_breakdown:
            total_before = sum(
                int(row.get("count_before_status_filter", 0)) for row in tenant_breakdowns
            )
            status_hist = Counter()
            outcome_hist = Counter()
            reason_hist = Counter()
            failure_examples: list[dict] = []
            for row in tenant_breakdowns:
                for st, c in (row.get("status_histogram_before_status_filter") or {}).items():
                    status_hist[str(st)] += int(c)
                for outcome, c in (
                    row.get("execution_result_counts_before_status_filter") or {}
                ).items():
                    outcome_hist[str(outcome)] += int(c)
                for rr in row.get("failure_reasons_before_status_filter") or []:
                    reason = str(rr.get("reason", "")).strip()
                    if not reason:
                        continue
                    reason_hist[reason] += int(rr.get("count", 0))
                for ex in row.get("failed_changes_before_status_filter") or []:
                    if len(failure_examples) >= failure_examples_limit:
                        break
                    failure_examples.append(ex)
            aggregate = {
                "count_before_status_filter": total_before,
                "count_after_status_filter": total_count,
                "status_histogram_before_status_filter": dict(status_hist),
                "execution_result_counts_before_status_filter": dict(outcome_hist),
                "failure_reasons_before_status_filter": [
                    {"reason": reason, "count": count}
                    for reason, count in reason_hist.most_common(20)
                ],
                "failed_changes_before_status_filter": failure_examples,
            }

        return json.dumps(
            {
                "source": source or "cloudvision.changecontrol.v1",
                "mode": "per_tenant_count",
                "time_start": time_start,
                "time_end": time_end,
                "time_semantics_applied": time_semantics,
                "status_filter_applied": status_filter or [],
                "include_breakdown_applied": include_breakdown,
                "tenant_counts": tenant_counts,
                "tenant_breakdowns": tenant_breakdowns if include_breakdown else [],
                "tenant_errors": tenant_errors,
                "tenants_queried": len(tenant_counts) + len(tenant_errors),
                "total_count": total_count,
                "total_count_before_status_filter": (
                    aggregate["count_before_status_filter"]
                    if aggregate is not None
                    else total_count
                ),
                "total_is_estimate": any(
                    bool(row.get("count_is_estimate")) for row in tenant_counts
                ),
                "scope_limited": any(bool(row.get("scope_limited")) for row in tenant_counts),
                "complete_result": not any(bool(row.get("scope_limited")) for row in tenant_counts),
                "scope_reason": next(
                    (row.get("scope_reason") for row in tenant_counts if row.get("scope_reason")),
                    None,
                ),
                "aggregate_breakdown": aggregate or {},
            }
        )

    @staticmethod
    def _build_list_per_tenant_response(
        *,
        source: str,
        offset: int,
        limit_per_tenant: int,
        tenant_results: list[dict],
        tenant_errors: list[dict],
        next_tenant_cursors: dict[str, dict],
        next_tenant_cursors_legacy: dict[str, dict] | None = None,
    ) -> str:
        has_more_any = any(bool(item.get("has_more")) for item in tenant_results)
        scope_limited = any(bool(item.get("scope_limited")) for item in tenant_results)
        notice = next(
            (item.get("notice") for item in tenant_results if item.get("notice")),
            None,
        )
        auto_time_window_applied = next(
            (
                item.get("auto_time_window_applied")
                for item in tenant_results
                if item.get("auto_time_window_applied")
            ),
            None,
        )
        scope_reason = next(
            (item.get("scope_reason") for item in tenant_results if item.get("scope_reason")),
            None,
        )
        tenants_succeeded = len(tenant_results)
        tenants_failed = len(tenant_errors)
        tenants_fell_back = sum(
            1
            for item in tenant_results
            if (item.get("meta", {}) or {}).get("filter_mode")
            in {"tag_assignment_filter", "search_alias"}
        )
        response = {
            "source": source,
            "mode": "per_tenant",
            "offset": offset,
            "limit_per_tenant": limit_per_tenant,
            "tenant_results": tenant_results,
            "tenant_errors": tenant_errors,
            "tenants_queried": tenants_succeeded + tenants_failed,
            "tenants_succeeded": tenants_succeeded,
            "tenants_failed": tenants_failed,
            "tenants_fell_back": tenants_fell_back,
            "partial_failure": tenants_failed > 0,
            "has_more_any": has_more_any,
            "scope_limited": scope_limited,
            "complete_result": not scope_limited,
            "scope_reason": scope_reason,
            # Canonical key: credential_id (stable/unique).
            "next_tenant_cursors": next_tenant_cursors,
        }
        if notice:
            response["notice"] = notice
        if auto_time_window_applied:
            response["auto_time_window_applied"] = auto_time_window_applied
        # Backward-compatibility bridge for older clients that keyed by tenant name.
        if next_tenant_cursors_legacy:
            response["next_tenant_cursors_legacy"] = next_tenant_cursors_legacy
        return json.dumps(response)

    async def _execute_list_multi_named(
        self,
        handler,
        tool_input: dict,
        usable: list[tuple[str, CvaasContext]],
        *,
        default_limit: int,
        max_limit: int,
    ) -> str:
        offset, limit_per_tenant, err_msg = self._normalize_list_window(
            tool_input,
            default_limit=default_limit,
            max_limit=max_limit,
        )
        if err_msg:
            return self._named_error(err_msg, "INVALID_INPUT")

        normalized_input = dict(tool_input)
        normalized_input["offset"] = offset
        normalized_input["limit"] = limit_per_tenant
        normalized_input["limit_per_tenant"] = limit_per_tenant
        tenant_cursors = normalized_input.get("tenant_cursors")
        if not isinstance(tenant_cursors, dict):
            tenant_cursors = {}
        global_cursor = normalized_input.get("cursor")

        async def _run_single(
            index: int,
            cred_name: str,
            ctx: CvaasContext,
            sem: asyncio.Semaphore,
        ) -> tuple[int, dict]:
            async with sem:
                try:
                    tenant_input = dict(normalized_input)
                    tenant_id = ctx.credential_id
                    # Canonical key is credential_id; keep tenant-name fallback for compatibility.
                    if tenant_id in tenant_cursors:
                        tenant_input["cursor"] = tenant_cursors[tenant_id]
                    elif cred_name in tenant_cursors:
                        tenant_input["cursor"] = tenant_cursors[cred_name]
                    elif global_cursor is not None:
                        tenant_input["cursor"] = global_cursor
                    else:
                        tenant_input.pop("cursor", None)
                    raw = await handler(self, tenant_input, ctx)
                    data = json.loads(raw)
                    if not isinstance(data, dict):
                        raise ValueError("list tool must return an object")
                except Exception as exc:
                    return (
                        index,
                        {
                            "kind": "error",
                            "payload": {
                                "tenant": cred_name,
                                "tenant_id": ctx.credential_id,
                                "error": {
                                    "code": "TENANT_QUERY_FAILED",
                                    "message": f"{type(exc).__name__}: {str(exc)[:120]}",
                                    "retryable": True,
                                },
                            },
                        },
                    )

                if "error" in data:
                    return (
                        index,
                        {
                            "kind": "error",
                            "payload": {
                                "tenant": cred_name,
                                "tenant_id": ctx.credential_id,
                                "error": self._parse_error_object(data["error"]),
                            },
                        },
                    )

                rows = data.get("results")
                if not isinstance(rows, list):
                    rows = [data]

                payload = {
                    "tenant": cred_name,
                    "tenant_id": ctx.credential_id,
                    "results": rows,
                    "total": int(data.get("total", len(rows))),
                    "returned": int(data.get("returned", len(rows))),
                    "offset": int(data.get("offset", offset)),
                    "limit": int(data.get("limit", limit_per_tenant)),
                    "has_more": bool(data.get("has_more", False)),
                    "next_offset": int(data.get("next_offset", offset + len(rows))),
                }
                if "total_is_estimate" in data:
                    payload["total_is_estimate"] = bool(data["total_is_estimate"])
                if "next_cursor" in data:
                    payload["next_cursor"] = data["next_cursor"]
                if "cursor_applied" in data:
                    payload["cursor_applied"] = data["cursor_applied"]
                for key in (
                    "scope_limited",
                    "complete_result",
                    "scope_reason",
                    "notice",
                    "auto_time_window_applied",
                ):
                    if key in data:
                        payload[key] = data[key]
                meta = {
                    key: data[key]
                    for key in (
                        "query",
                        "filter_mode",
                        "structured_filtering_supported",
                        "applied_filter",
                        "tag_query_normalized",
                        "tag_resolution_source",
                        "fallback_reason",
                        "warning",
                        "tag_matched_device_count",
                        "ip_data_source",
                        "ip_data_available",
                        "ip_data_warning",
                    )
                    if key in data
                }
                if meta:
                    payload["meta"] = meta

                return (
                    index,
                    {
                        "kind": "success",
                        "payload": payload,
                        "source": data.get("source"),
                    },
                )

        semaphore = asyncio.Semaphore(self.LIST_TOOL_MAX_TENANT_CONCURRENCY)
        tasks = [
            _run_single(i, cred_name, ctx, semaphore) for i, (cred_name, ctx) in enumerate(usable)
        ]
        results = await asyncio.gather(*tasks)
        results.sort(key=lambda x: x[0])

        tenant_results: list[dict] = []
        tenant_errors: list[dict] = []
        next_tenant_cursors: dict[str, dict] = {}
        next_tenant_cursors_legacy: dict[str, dict] = {}
        source = ""
        for _, item in results:
            kind = item["kind"]
            payload = item["payload"]
            if kind == "error":
                tenant_errors.append(payload)
                continue
            tenant_results.append(payload)
            if payload.get("has_more") and isinstance(payload.get("next_cursor"), dict):
                tenant_id = str(payload.get("tenant_id") or "")
                tenant_name = str(payload.get("tenant") or "")
                if tenant_id:
                    next_tenant_cursors[tenant_id] = payload["next_cursor"]
                # Compatibility map for old clients (can be lossy when names collide).
                if tenant_name:
                    next_tenant_cursors_legacy[tenant_name] = payload["next_cursor"]
            candidate_source = item.get("source")
            if not source and isinstance(candidate_source, str):
                source = candidate_source

        return self._build_list_per_tenant_response(
            source=source or "cloudvision",
            offset=offset,
            limit_per_tenant=limit_per_tenant,
            tenant_results=tenant_results,
            tenant_errors=tenant_errors,
            next_tenant_cursors=next_tenant_cursors,
            next_tenant_cursors_legacy=next_tenant_cursors_legacy,
        )

    async def _execute_device_multi_named(
        self,
        handler,
        tool_input: dict,
        usable: list[tuple[str, CvaasContext]],
    ) -> str:
        tenant_errors: list[dict] = []
        continue_codes = {
            "DEVICE_NOT_FOUND",
            "CONFIG_NOT_FOUND",
            "SERIAL_RESOLUTION_FAILED",
            "CHANGE_CONTROL_NOT_FOUND",
        }
        fail_fast_codes = {
            "INVALID_INPUT",
            "INVALID_CONFIG_URI_HOST",
            "CVAAS_BUDGET_EXCEEDED",
            "AMBIGUOUS_DEVICE",
        }

        for cred_name, ctx in usable:
            try:
                raw = await handler(self, tool_input, ctx)
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError("device tool must return an object")
            except Exception as exc:
                tenant_errors.append(
                    {
                        "tenant": cred_name,
                        "tenant_id": ctx.credential_id,
                        "error": {
                            "code": "TENANT_QUERY_FAILED",
                            "message": f"{type(exc).__name__}: {str(exc)[:120]}",
                            "retryable": True,
                        },
                    }
                )
                continue

            if "error" in data:
                err_obj = self._parse_error_object(data["error"])
                code = err_obj.get("code", "")
                if code in fail_fast_codes:
                    return raw
                if code in continue_codes or err_obj.get("retryable") is True:
                    tenant_errors.append(
                        {"tenant": cred_name, "tenant_id": ctx.credential_id, "error": err_obj}
                    )
                    continue
                tenant_errors.append(
                    {"tenant": cred_name, "tenant_id": ctx.credential_id, "error": err_obj}
                )
                continue

            data["tenant"] = cred_name
            data["tenant_id"] = ctx.credential_id
            return json.dumps(data)

        retryable_errors = [
            err
            for err in tenant_errors
            if isinstance(err, dict)
            and isinstance(err.get("error"), dict)
            and err["error"].get("code") not in continue_codes
        ]
        if retryable_errors:
            return json.dumps(
                {
                    "error": {
                        "code": "TENANT_QUERY_FAILED_ALL_TENANTS",
                        "message": (
                            "No tenant returned success for this device query "
                            "due to upstream/query failures"
                        ),
                        "retryable": any(
                            bool((err.get("error") or {}).get("retryable"))
                            for err in retryable_errors
                        ),
                    },
                    "tenant_errors": tenant_errors,
                }
            )

        return json.dumps(
            {
                "error": {
                    "code": "DEVICE_NOT_FOUND_ALL_TENANTS",
                    "message": "No tenant returned success for this device query",
                    "retryable": False,
                },
                "tenant_errors": tenant_errors,
            }
        )

    async def _resolve_named_contexts(
        self, tool_input: dict, *, need_config_read: bool = False
    ) -> tuple[list[tuple[str, CvaasContext]], str | None]:
        async with self._executor._session_factory() as db:
            await self._executor._require_permission(db, "device", "read")
            if need_config_read:
                await self._executor._require_permission(db, "config", "read")

        credentials, err = await self._executor._resolve_cvaas_credential(tool_input)
        if err:
            return [], err

        usable: list[tuple[str, CvaasContext]] = []
        for credential in credentials:
            cred_id = str(credential.id)
            ctx = self._executor._cvaas_contexts.get(cred_id)
            if ctx is None:
                try:
                    ctx = build_cvaas_context(credential)
                except ValueError as exc:
                    logger.warning(
                        "cvaas_context_build_failed",
                        credential_id=cred_id,
                        error=str(exc),
                    )
                    continue
                self._executor._cvaas_contexts[cred_id] = ctx
            usable.append((credential.name, ctx))

        if not usable:
            return (
                [],
                self._named_error(
                    "All CVaaS credentials are currently unavailable", "CREDENTIAL_UNAVAILABLE"
                ),
            )

        return usable, None

    async def _run_async_with_cvaas_budget(self, coro):
        budget_err = self._consume_cvaas_budget()
        if budget_err:
            return None, self._named_error(
                (
                    "CVaaS call limit reached "
                    f"({self._executor.MAX_CVAAS_CALLS_PER_ITERATION} calls in a single "
                    "iteration). "
                    "This is a per-iteration safety limit, not a global system limit. "
                    "Continue the remaining queries in the next iteration of the current run."
                ),
                "CVAAS_BUDGET_EXCEEDED",
            )
        try:
            return await coro, None
        except GRPCError as exc:
            if exc.status == Status.UNIMPLEMENTED:
                return None, self._named_error(
                    "CloudVision API returned UNIMPLEMENTED for this operation",
                    "UPSTREAM_UNIMPLEMENTED",
                )
            return None, self._named_error(f"CloudVision gRPC error: {exc}", "UPSTREAM_GRPC_ERROR")
        except Exception as exc:
            return None, self._named_error(f"CloudVision request failed: {exc}", "UPSTREAM_ERROR")

    @staticmethod
    def _project_inventory_row(row: inv.Device, ip_address: str = "") -> dict:
        return {
            "hostname": row.hostname or "",
            "fqdn": row.fqdn or "",
            "ip_address": ip_address,
            "system_mac_address": row.system_mac_address or "",
            "streaming_status": row.streaming_status or "",
            "model_name": row.model_name or "",
            "version": row.software_version or "",
            "serial_number": row.key.device_id or "",
        }

    async def _fetch_provisioned_ip_map_with_meta(self, channel) -> tuple[dict[str, str], dict]:
        """Fetch device_id → IP map and return caller-visible capability metadata."""
        ip_map: dict[str, str] = {}
        meta = {
            "ip_data_source": "provisioned_device_service",
            "ip_data_available": True,
        }
        try:
            stub = inv.ProvisionedDeviceServiceStub(channel)
            async for resp in stub.get_all(inv.ProvisionedDeviceStreamRequest(), timeout=30):
                device_id = resp.value.key.device_id or ""
                ip_val = ""
                try:
                    ip_val = resp.value.ip_address.value or ""
                except (AttributeError, TypeError):
                    pass
                if device_id and ip_val:
                    ip_map[device_id] = ip_val
        except GRPCError as exc:
            if exc.status not in {Status.UNIMPLEMENTED, Status.INVALID_ARGUMENT}:
                if exc.status in {Status.UNAVAILABLE, Status.DEADLINE_EXCEEDED}:
                    logger.warning(
                        "cvaas_provisioned_device_temporarily_unavailable",
                        grpc_status=str(exc.status),
                    )
                    return {}, {
                        "ip_data_source": "provisioned_device_service_temporarily_unavailable",
                        "ip_data_available": False,
                        "ip_data_warning": (
                            "CloudVision ProvisionedDeviceService is temporarily unavailable; "
                            "IP-based inventory search may be incomplete."
                        ),
                    }
                raise
            logger.info(
                "cvaas_provisioned_device_unsupported",
                grpc_status=str(exc.status),
            )
            return {}, {
                "ip_data_source": "provisioned_device_service_unavailable",
                "ip_data_available": False,
                "ip_data_warning": (
                    "CloudVision ProvisionedDeviceService is unavailable; "
                    "IP-based inventory search may be incomplete."
                ),
            }
        return ip_map, meta

    async def _fetch_provisioned_ip_map(self, channel) -> dict[str, str]:
        """Fetch device_id → IP address map from ProvisionedDeviceServiceStub.

        Returns empty dict if the service is unavailable (defensive fallback).
        Unavailability is logged server-side for SRE observability
        (same pattern as _collect_probe_count).
        """
        ip_map, _meta = await self._fetch_provisioned_ip_map_with_meta(channel)
        return ip_map

    async def _cloudvision_list_inventory_with_meta(
        self, ctx: CvaasContext, search: str = ""
    ) -> tuple[list[dict], dict]:
        async with open_cv_channel(ctx) as channel:
            ip_map, ip_meta = await self._fetch_provisioned_ip_map_with_meta(channel)
            stub = inv.DeviceServiceStub(channel)
            rows: list[dict] = []
            needle = search.strip().lower()
            async for resp in stub.get_all(inv.DeviceStreamRequest(), timeout=30):
                device_id = resp.value.key.device_id or ""
                item = self._project_inventory_row(
                    resp.value,
                    ip_address=ip_map.get(device_id, ""),
                )
                if needle:
                    hay = " ".join(
                        [
                            item["hostname"],
                            item["fqdn"],
                            item["ip_address"],
                            item["system_mac_address"],
                            item["serial_number"],
                        ]
                    ).lower()
                    if needle not in hay:
                        continue
                rows.append(item)
            rows.sort(key=lambda d: (d["hostname"], d["fqdn"], d["system_mac_address"]))
            return rows, ip_meta

    async def _cloudvision_list_inventory(self, ctx: CvaasContext, search: str = "") -> list[dict]:
        rows, _meta = await self._cloudvision_list_inventory_with_meta(ctx, search=search)
        return rows

    async def _resolve_device_ids_by_tag_element(
        self, ctx: CvaasContext, tag_query: str
    ) -> set[str]:
        async with open_cv_channel(ctx) as channel:
            stub = tagv2.ElementServiceStub(channel)
            request = tagv2.ElementStreamRequest(
                filter=tagv2.ElementFilter(
                    search=tagv2.ElementSearchFilter(
                        query_element_type=tagv2.ElementType.DEVICE,
                        query=tag_query,
                    )
                )
            )
            device_ids: set[str] = set()
            async for resp in stub.get_all(request, timeout=30):
                primary_id = resp.value.key.primary_id
                if primary_id:
                    device_ids.add(primary_id)
            return device_ids

    async def _resolve_device_ids_by_tag_assignment(
        self, ctx: CvaasContext, tag_query: str
    ) -> set[str] | None:
        query = (tag_query or "").strip()
        if (
            not query
            or "(" in query
            or ")" in query
            or re.search(r"\b(AND|OR|NOT)\b", query, re.IGNORECASE)
            or not _TAG_ASSIGNMENT_CANONICAL_RE.fullmatch(query)
        ):
            return None

        label, value = [part.strip() for part in query.split(":", 1)]
        if not label or not value or " " in label:
            return None

        async with open_cv_channel(ctx) as channel:
            stub = tagv2.TagAssignmentServiceStub(channel)
            request = tagv2.TagAssignmentStreamRequest(
                partial_eq_filter=[
                    tagv2.TagAssignment(
                        key=tagv2.TagAssignmentKey(
                            element_type=tagv2.ElementType.DEVICE,
                            label=label,
                            value=value,
                        )
                    )
                ]
            )
            device_ids: set[str] = set()
            async for resp in stub.get_all(request, timeout=30):
                device_id = resp.value.key.device_id
                if device_id:
                    device_ids.add(device_id)
            return device_ids

    def _validate_tag_query_syntax(self, tag_query: str) -> None:
        query = (tag_query or "").strip()
        if not query:
            raise ValueError("Invalid tag_query syntax: empty query")
        if query.count("(") != query.count(")"):
            raise ValueError("Invalid tag_query syntax: unbalanced parentheses")
        if query.count('"') % 2 != 0:
            raise ValueError("Invalid tag_query syntax: unbalanced double quote")
        if "::" in query:
            raise ValueError("Invalid tag_query syntax: malformed token '::'")
        if re.match(r"^(AND|OR)(\b|$)", query, re.IGNORECASE):
            raise ValueError("Invalid tag_query syntax: cannot start with boolean operator")
        if re.search(r"\b(AND|OR)$", query, re.IGNORECASE):
            raise ValueError("Invalid tag_query syntax: cannot end with boolean operator")

    async def _resolve_tag_query(
        self, ctx: CvaasContext, tag_query: str
    ) -> tuple[set[str] | None, str]:
        self._validate_tag_query_syntax(tag_query)
        try:
            device_ids = await self._resolve_device_ids_by_tag_element(ctx, tag_query)
            return device_ids, "structured"
        except GRPCError as exc:
            if exc.status == Status.INVALID_ARGUMENT:
                raise ValueError(
                    "Invalid tag_query syntax: rejected by CloudVision parser"
                ) from exc
            if exc.status != Status.UNIMPLEMENTED:
                raise
            logger.info(
                "cvaas_tag_element_service_unsupported",
                status=str(exc.status),
                tag_query=tag_query,
            )

        try:
            assignment_device_ids = await self._resolve_device_ids_by_tag_assignment(ctx, tag_query)
            if assignment_device_ids is not None:
                return assignment_device_ids, "tag_assignment_filter"
        except GRPCError as assignment_exc:
            if assignment_exc.status == Status.INVALID_ARGUMENT:
                raise ValueError(
                    "Invalid tag_query syntax: rejected by CloudVision parser"
                ) from assignment_exc
            if assignment_exc.status != Status.UNIMPLEMENTED:
                raise
            logger.info(
                "cvaas_tag_assignment_service_unsupported",
                status=str(assignment_exc.status),
                tag_query=tag_query,
            )

        return None, "search_alias"

    async def _cloudvision_find_device(
        self, ctx: CvaasContext, device_name: str = "", device_mac: str = ""
    ) -> dict | None:
        mac = device_mac.strip().lower()
        name = device_name.strip().lower()
        rows = await self._cloudvision_list_inventory(ctx)

        if mac:
            mac_matches = [row for row in rows if row["system_mac_address"].lower() == mac]
            if len(mac_matches) == 1:
                return mac_matches[0]
            if len(mac_matches) > 1:
                return {
                    "_ambiguous": True,
                    "match_type": "system_mac_address",
                    "candidates": [
                        {
                            "hostname": item["hostname"],
                            "fqdn": item["fqdn"],
                            "system_mac_address": item["system_mac_address"],
                        }
                        for item in mac_matches[:10]
                    ],
                }
            return None

        if name:
            tiered_matches: dict[str, list[dict]] = {
                "fqdn": [],
                "hostname": [],
                "short_name": [],
            }
            for row in rows:
                hostname = row["hostname"].lower()
                fqdn = row["fqdn"].lower()
                if fqdn == name:
                    tiered_matches["fqdn"].append(row)
                elif hostname == name:
                    tiered_matches["hostname"].append(row)
                elif hostname.split(".")[0] == name or fqdn.split(".")[0] == name:
                    tiered_matches["short_name"].append(row)

            for tier in ("fqdn", "hostname", "short_name"):
                matches = tiered_matches[tier]
                if len(matches) == 1:
                    return matches[0]
                if len(matches) > 1:
                    return {
                        "_ambiguous": True,
                        "match_type": tier,
                        "candidates": [
                            {
                                "hostname": item["hostname"],
                                "fqdn": item["fqdn"],
                                "system_mac_address": item["system_mac_address"],
                            }
                            for item in matches[:10]
                        ],
                    }

        return None

    async def _handle_named_get_inventory(self, tool_input: dict, ctx: CvaasContext) -> str:
        offset = int(tool_input.get("offset", 0))
        limit = int(tool_input["limit"])
        search = (tool_input.get("search") or "").strip()

        result, run_err = await self._run_async_with_cvaas_budget(
            self._cloudvision_list_inventory_with_meta(ctx, search=search)
        )
        if run_err:
            return run_err
        rows, ip_meta = result

        page = rows[offset : offset + limit]
        return json.dumps(
            {
                "source": "cloudvision.inventory.v1",
                "results": page,
                "total": len(rows),
                "returned": len(page),
                "offset": offset,
                "limit": limit,
                "has_more": offset + len(page) < len(rows),
                "next_offset": offset + len(page),
                **ip_meta,
            }
        )

    async def _handle_named_get_device_by_name(self, tool_input: dict, ctx: CvaasContext) -> str:
        device_name = (tool_input.get("device_name") or "").strip()
        if not device_name:
            return self._named_error("Missing required parameter: device_name", "INVALID_INPUT")

        row, run_err = await self._run_async_with_cvaas_budget(
            self._cloudvision_find_device(ctx, device_name=device_name)
        )
        if run_err:
            return run_err
        if row and row.get("_ambiguous"):
            return json.dumps(
                {
                    "error": {
                        "code": "AMBIGUOUS_DEVICE",
                        "message": (
                            "Multiple devices matched the provided identifier in this tenant. "
                            "Please provide a full FQDN or device MAC."
                        ),
                        "retryable": False,
                    },
                    "match_type": row.get("match_type"),
                    "candidates": row.get("candidates", []),
                }
            )
        if not row:
            return self._named_error("Device not found in this tenant", "DEVICE_NOT_FOUND")
        row = dict(row)
        row["source"] = "cloudvision.inventory.v1"
        return json.dumps(row)

    async def _handle_named_get_running_config(self, tool_input: dict, ctx: CvaasContext) -> str:
        """Fetch running configuration via the compliancecheck REST gateway.

        Backend: POST https://{host}/api/v3/services/compliancecheck.Compliance/GetConfig.
        Migrated 2026-04-23 off the cvprac legacy fallback (which was in place
        because cloudvision.configstatus.v1 returned UNIMPLEMENTED on CVaaS).
        """
        row, device_id, resolve_err = await self._resolve_device_for_config_tools(tool_input, ctx)
        if resolve_err:
            return resolve_err
        if row is None or device_id is None:
            raise RuntimeError(
                "invariant: _resolve_device_for_config_tools returned (None, None) with no error"
            )

        try:
            async with CvaasComplianceClient(
                cvaas_host=ctx.cvaas_host,
                api_token=ctx.api_token,
                verify=ctx.cert,
            ) as client:
                raw_config = await client.get_running_config(device_id)
        except httpx.TimeoutException:
            logger.error(
                "cvaas_get_running_config_timeout",
                device_id=device_id,
                cvaas_host=ctx.cvaas_host,
                exc_info=True,
            )
            return self._named_error(
                "Upstream timeout while fetching running config",
                "UPSTREAM_TIMEOUT",
                retryable=True,
            )
        except httpx.HTTPError:
            logger.error(
                "cvaas_get_running_config_http_error",
                device_id=device_id,
                cvaas_host=ctx.cvaas_host,
                exc_info=True,
            )
            return self._named_error(
                "Upstream HTTP error while fetching running config",
                "UPSTREAM_HTTP_ERROR",
                retryable=True,
            )
        except CvaasComplianceError:
            logger.error(
                "cvaas_get_running_config_failed",
                device_id=device_id,
                cvaas_host=ctx.cvaas_host,
                exc_info=True,
            )
            return self._named_error(
                "Failed to fetch running config from CVaaS compliance service",
                "CONFIG_FETCH_FAILED",
            )

        text, truncated = self._executor._truncate_output(
            raw_config, self._executor.MAX_CONFIG_CHARS
        )
        return json.dumps(
            {
                "source": "compliancecheck.Compliance.GetConfig",
                "config": text,
                "length": len(raw_config),
                "truncated": truncated,
                "device_mac": row.get("system_mac_address"),
            }
        )

    async def _handle_named_get_device_config_diff(
        self, tool_input: dict, ctx: CvaasContext
    ) -> str:
        """Fetch designed-vs-running config diff via the compliancecheck REST gateway.

        Backend: POST https://{host}/api/v3/services/compliancecheck.Compliance/GetConfigDiff.
        See docs/plans/2026-04-23-cvprac-retirement-phase1-config-via-compliancecheck.md
        for history — this handler previously routed through cloudvision.configstatus.v1
        which returns gRPC UNIMPLEMENTED(12) on current CVaaS tenants.
        """
        row, device_id, resolve_err = await self._resolve_device_for_config_tools(tool_input, ctx)
        if resolve_err:
            return resolve_err
        if row is None or device_id is None:
            raise RuntimeError(
                "invariant: _resolve_device_for_config_tools returned (None, None) with no error"
            )

        try:
            async with CvaasComplianceClient(
                cvaas_host=ctx.cvaas_host,
                api_token=ctx.api_token,
                verify=ctx.cert,
            ) as client:
                diff = await client.get_config_diff(device_id)
        except httpx.TimeoutException:
            logger.error(
                "cvaas_get_config_diff_timeout",
                device_id=device_id,
                cvaas_host=ctx.cvaas_host,
                exc_info=True,
            )
            return self._named_error(
                "Upstream timeout while fetching config diff",
                "UPSTREAM_TIMEOUT",
                retryable=True,
            )
        except httpx.HTTPError:
            logger.error(
                "cvaas_get_config_diff_http_error",
                device_id=device_id,
                cvaas_host=ctx.cvaas_host,
                exc_info=True,
            )
            return self._named_error(
                "Upstream HTTP error while fetching config diff",
                "UPSTREAM_HTTP_ERROR",
                retryable=True,
            )
        except CvaasComplianceError:
            logger.error(
                "cvaas_get_config_diff_failed",
                device_id=device_id,
                cvaas_host=ctx.cvaas_host,
                exc_info=True,
            )
            return self._named_error(
                "Failed to fetch config diff from CVaaS compliance service",
                "CONFIG_DIFF_FAILED",
            )

        entries_truncated = diff.entries[: self._executor.MAX_DIFF_ENTRIES]
        truncated = len(diff.entries) > len(entries_truncated)
        return json.dumps(
            {
                "source": "compliancecheck.Compliance.GetConfigDiff",
                "in_compliance": diff.in_compliance,
                "adds": diff.adds,
                "deletes": diff.deletes,
                "changes": diff.changes,
                "entries": [
                    {
                        "op": e.op,
                        "a_lineno": e.a_lineno,
                        "b_lineno": e.b_lineno,
                        "a_line": e.a_line,
                        "b_line": e.b_line,
                    }
                    for e in entries_truncated
                ],
                "entries_truncated": truncated,
                "total_entries": len(diff.entries),
                "device_mac": row.get("system_mac_address"),
            }
        )

    async def _handle_named_get_device_health(self, tool_input: dict, ctx: CvaasContext) -> str:
        device_name = (tool_input.get("device_name") or "").strip()
        device_mac = (tool_input.get("device_mac") or "").strip()
        if not device_name and not device_mac:
            return self._named_error(
                "Missing required parameter: device_mac or device_name",
                "INVALID_INPUT",
            )

        row, run_err = await self._run_async_with_cvaas_budget(
            self._cloudvision_find_device(ctx, device_name=device_name, device_mac=device_mac)
        )
        if run_err:
            return run_err
        if row and row.get("_ambiguous"):
            return json.dumps(
                {
                    "error": {
                        "code": "AMBIGUOUS_DEVICE",
                        "message": (
                            "Multiple devices matched the provided identifier in this tenant. "
                            "Please provide a full FQDN or device MAC."
                        ),
                        "retryable": False,
                    },
                    "match_type": row.get("match_type"),
                    "candidates": row.get("candidates", []),
                }
            )
        if not row:
            return self._named_error("Device not found in this tenant", "DEVICE_NOT_FOUND")

        probe_count = 0
        probe_err = None
        async with open_cv_channel(ctx) as channel:
            probe_stub = cm.ProbeStatsServiceStub(channel)
            probe_rows, probe_run_err = await self._run_async_with_cvaas_budget(
                self._collect_probe_count(
                    probe_stub,
                    device_id=row["serial_number"],
                )
            )
            if probe_run_err:
                probe_err = probe_run_err
            else:
                probe_count = probe_rows

        payload = {
            "source": "cloudvision.inventory.v1+connectivitymonitor.v1",
            "device": row,
            "probe_stats_count": probe_count,
        }
        if probe_err:
            payload["probe_warning"] = json.loads(probe_err).get("error", {}).get("message")
        return json.dumps(payload)

    async def _handle_named_get_inventory_by_site_or_tag(
        self, tool_input: dict, ctx: CvaasContext
    ) -> str:
        site = (tool_input.get("site") or "").strip() or None
        tag_query = (tool_input.get("tag_query") or "").strip() or None
        if not site and not tag_query:
            return self._named_error(
                "Missing required parameter: tag_query or site",
                "INVALID_INPUT",
            )

        if site and tag_query:
            normalized_query = f"(Site:{site}) AND ({tag_query})"
        elif tag_query:
            normalized_query = tag_query
        else:
            normalized_query = f"Site:{site}"

        if tag_query:
            search_alias_query = tag_query
        elif site:
            search_alias_query = site
        else:
            search_alias_query = normalized_query

        offset = int(tool_input.get("offset", 0))
        limit = int(tool_input["limit"])

        matched_ids: set[str] | None = None
        filter_mode = "search_alias"
        fallback_reason: str | None = "feature_gate_disabled"

        if self._use_tag_filter_named_tools():
            try:
                self._validate_tag_query_syntax(normalized_query)
            except ValueError as exc:
                return self._named_error(str(exc), "INVALID_INPUT")

            budget_err = self._consume_cvaas_budget()
            if budget_err:
                return budget_err

            try:
                matched_ids, filter_mode = await self._resolve_tag_query(ctx, normalized_query)
            except ValueError as exc:
                return self._named_error(str(exc), "INVALID_INPUT")
            except GRPCError as exc:
                if exc.status == Status.INVALID_ARGUMENT:
                    return self._named_error(
                        "Invalid tag_query syntax: rejected by CloudVision parser",
                        "INVALID_INPUT",
                    )
                return self._named_error(
                    f"CloudVision gRPC error: {exc}",
                    "UPSTREAM_GRPC_ERROR",
                )
            except Exception as exc:
                return self._named_error(f"CloudVision request failed: {exc}", "UPSTREAM_ERROR")

            if filter_mode == "structured":
                fallback_reason = None
            elif filter_mode == "tag_assignment_filter":
                fallback_reason = "element_service_unimplemented"
            else:
                fallback_reason = "structured_filter_unavailable"

        if matched_ids is not None:
            inv_result: tuple[list[dict[str, str]], dict[str, object]] | None
            inv_err: str | None
            inv_result, inv_err = await self._run_async_with_cvaas_budget(
                self._cloudvision_list_inventory_with_meta(ctx)
            )  # type: ignore[no-untyped-call]
            if inv_err is not None:
                return inv_err
            if inv_result is None:
                return self._named_error(
                    "CloudVision inventory call returned no data",
                    "UPSTREAM_ERROR",
                )
            rows, ip_meta = inv_result
            filtered = [row for row in rows if row.get("serial_number") in matched_ids]
            page = filtered[offset : offset + limit]
            return json.dumps(
                {
                    "source": "cloudvision.tag.v2+inventory.v1",
                    "results": page,
                    "total": len(filtered),
                    "returned": len(page),
                    "offset": offset,
                    "limit": limit,
                    "has_more": offset + len(page) < len(filtered),
                    "next_offset": offset + len(page),
                    "query": normalized_query,
                    "filter_mode": filter_mode,
                    "structured_filtering_supported": True,
                    "applied_filter": {"site": site, "tag_query": tag_query},
                    "tag_query_normalized": normalized_query,
                    "tag_resolution_source": (
                        "element_service"
                        if filter_mode == "structured"
                        else "tag_assignment_service"
                    ),
                    "fallback_reason": fallback_reason,
                    "tag_matched_device_count": len(matched_ids),
                    **ip_meta,
                }
            )

        payload = dict(tool_input)
        payload["search"] = search_alias_query
        raw = await self._handle_named_get_inventory(payload, ctx)
        data = json.loads(raw)
        if "error" in data:
            return raw

        data["query"] = search_alias_query
        data["filter_mode"] = "search_alias"
        data["structured_filtering_supported"] = False
        data["applied_filter"] = {"site": site, "tag_query": tag_query}
        data["tag_query_normalized"] = normalized_query
        data["tag_resolution_source"] = "search_alias"
        data["fallback_reason"] = fallback_reason
        data["warning"] = (
            "Structured CVaaS site/tag filtering is not available for this tenant. "
            "This response uses substring search approximation."
        )
        data["source"] = "cloudvision.inventory.v1_search"
        return json.dumps(data)

    async def _handle_named_get_change_controls(self, tool_input: dict, ctx: CvaasContext) -> str:
        mode, mode_err = self._normalize_change_controls_mode(tool_input)
        if mode_err:
            return self._named_error(mode_err, "INVALID_INPUT")
        time_semantics, semantics_err = self._normalize_change_controls_time_semantics(tool_input)
        if semantics_err:
            return self._named_error(semantics_err, "INVALID_INPUT")
        status_filter, status_err = self._normalize_change_controls_status_filter(tool_input)
        if status_err:
            return self._named_error(status_err, "INVALID_INPUT")
        include_breakdown, breakdown_err = self._normalize_include_breakdown(tool_input)
        if breakdown_err:
            return self._named_error(breakdown_err, "INVALID_INPUT")
        failure_examples_limit, failure_limit_err = self._normalize_failure_examples_limit(
            tool_input
        )
        if failure_limit_err:
            return self._named_error(failure_limit_err, "INVALID_INPUT")
        start_ts, end_ts, time_err = self._parse_change_controls_time_range(tool_input)
        if time_err:
            return self._named_error(time_err, "INVALID_INPUT")

        # Auto time-window fallback: "is anything running/scheduled/..." with
        # no explicit bounds would otherwise trigger a full-tenant scan that
        # exceeds the 30s gRPC budget on large tenants (acme-us: 7,635 CCs,
        # 50-120s scan → UNAVAILABLE). TimeBounds is the only Arista-indexed
        # filter, so we narrow the server-side scan to the last 7 days of
        # created CCs when the agent asked a status-only question. Refresh
        # (commit 50d9b26's helper) then converts stale historical-replay
        # snapshots to fresh state client-side for correct filtering.
        auto_time_window_applied: str | None = None
        if status_filter and start_ts is None and end_ts is None:
            start_ts = datetime.now(UTC) - timedelta(days=_STATUS_ONLY_AUTO_TIME_WINDOW_DAYS)
            auto_time_window_applied = _STATUS_ONLY_AUTO_TIME_WINDOW_LABEL

        extra_metadata: dict[str, object] = {
            "scope_limited": False,
            "complete_result": True,
            "scope_reason": None,
        }
        if auto_time_window_applied is not None:
            extra_metadata["auto_time_window_applied"] = auto_time_window_applied
            extra_metadata["scope_limited"] = True
            extra_metadata["complete_result"] = False
            extra_metadata["scope_reason"] = "auto_last_7d_created"
            # Natural-language companion to the machine-readable marker.
            # Anthropic's 2026 tool-response guidance
            # (anthropic.com/engineering/writing-tools-for-agents) is to
            # embed scope caveats as human-readable text in the response
            # content — Claude naturally relays such notices to the end
            # user, no system-prompt rule required.
            extra_metadata["notice"] = (
                f"Scope note: scanned change controls created in the last "
                f"{_STATUS_ONLY_AUTO_TIME_WINDOW_DAYS} days only (auto-applied "
                "to keep the query fast on large tenants). A change control "
                f"stuck in RUNNING state for more than "
                f"{_STATUS_ONLY_AUTO_TIME_WINDOW_DAYS} days would not be "
                "counted; pass an explicit time_start if you need a wider "
                "look-back."
            )

        stream_req = self._build_change_controls_batched_stream_request(
            start_ts=start_ts,
            end_ts=end_ts,
        )

        detail_level = str(tool_input.get("detail_level", "summary") or "summary").strip().lower()
        if detail_level not in {"summary", "detail"}:
            return self._named_error(
                "detail_level must be one of: summary, detail", "INVALID_INPUT"
            )

        if mode == "count":
            requires_filtered_scan = include_breakdown or (
                bool(status_filter)
                or (
                    time_semantics in {"created_in_range", "started_in_range"}
                    and (start_ts or end_ts)
                )
            )
            if requires_filtered_scan:
                count_coro = self._cloudvision_count_change_controls_filtered(
                    ctx,
                    stream_req=stream_req,
                    start_ts=start_ts,
                    end_ts=end_ts,
                    time_semantics=time_semantics,
                    status_filter=status_filter,
                    include_breakdown=include_breakdown,
                    failure_examples_limit=failure_examples_limit,
                )
            else:
                count_coro = self._cloudvision_count_change_controls(ctx, stream_req=stream_req)
            result, run_err = await self._run_async_with_cvaas_budget(count_coro)
            if run_err:
                return run_err
            if isinstance(result, dict):
                count = int(result.get("count", 0))
                return json.dumps(
                    {
                        "source": "cloudvision.changecontrol.v1",
                        "count": count,
                        "count_before_status_filter": int(
                            result.get("count_before_status_filter", count)
                        ),
                        "status_histogram_before_status_filter": result.get(
                            "status_histogram_before_status_filter", {}
                        ),
                        "execution_result_counts_before_status_filter": result.get(
                            "execution_result_counts_before_status_filter", {}
                        ),
                        "failure_reasons_before_status_filter": result.get(
                            "failure_reasons_before_status_filter", []
                        ),
                        "failed_changes_before_status_filter": result.get(
                            "failed_changes_before_status_filter", []
                        ),
                        "count_is_estimate": False,
                        **extra_metadata,
                    }
                )
            return json.dumps(
                {
                    "source": "cloudvision.changecontrol.v1",
                    "count": int(result),
                    "count_is_estimate": False,
                    **extra_metadata,
                }
            )

        cursor_key, cursor_raw, cursor_err = self._parse_change_controls_cursor(tool_input)
        if cursor_err:
            return self._named_error(cursor_err, "INVALID_INPUT")
        offset = 0 if cursor_key is not None else int(tool_input.get("offset", 0))
        limit = int(tool_input["limit"])
        result, run_err = await self._run_async_with_cvaas_budget(
            self._cloudvision_list_change_controls(
                ctx,
                offset=offset,
                limit=limit,
                stream_req=stream_req,
                detail_level=detail_level,
                time_semantics=time_semantics,
                start_ts=start_ts,
                end_ts=end_ts,
                status_filter=status_filter,
                cursor_key=cursor_key,
            )
        )
        if run_err:
            return run_err
        rows, has_more, scanned_count, next_cursor = result
        returned = len(rows)
        return json.dumps(
            {
                "source": "cloudvision.changecontrol.v1",
                "results": rows,
                "total": scanned_count,
                "total_is_estimate": False,
                "returned": returned,
                "offset": offset,
                "limit": limit,
                "has_more": has_more,
                "next_offset": offset + returned,
                "next_cursor": next_cursor,
                "cursor_applied": cursor_raw,
                "time_semantics_applied": time_semantics,
                "status_filter_applied": status_filter or [],
                "include_breakdown_applied": include_breakdown,
                **extra_metadata,
            }
        )

    async def _handle_named_get_change_control_detail(
        self, tool_input: dict, ctx: CvaasContext
    ) -> str:
        cc_id = (tool_input.get("change_control_id") or "").strip()
        if not cc_id:
            return self._named_error(
                "Missing required parameter: change_control_id",
                "INVALID_INPUT",
            )

        async with open_cv_channel(ctx) as channel:
            stub = cc.ChangeControlServiceStub(channel)
            resp, run_err = await self._run_async_with_cvaas_budget(
                stub.get_one(
                    cc.ChangeControlRequest(key=cc.ChangeControlKey(id=cc_id)),
                    timeout=30,
                )
            )
            if run_err:
                return run_err
            return json.dumps(
                {
                    "source": "cloudvision.changecontrol.v1",
                    "change_control_id": resp.value.key.id,
                    "status": str(resp.value.status),
                    "detail_available": True,
                    "device_count": len(resp.value.device_ids),
                }
            )

    async def _collect_probe_count(
        self, probe_stub: cm.ProbeStatsServiceStub, device_id: str
    ) -> int:
        seen = 0
        filtered_req = cm.ProbeStatsStreamRequest(
            partial_eq_filter=[
                cm.ProbeStats(key=cm.ProbeStatsKey(device_id=device_id)),
            ]
        )
        try:
            async for resp in probe_stub.get_all(filtered_req, timeout=20):
                if resp.value.key.device_id == device_id:
                    seen += 1
                    if seen >= 100:
                        break
            return seen
        except GRPCError as exc:
            if exc.status not in {Status.UNIMPLEMENTED, Status.INVALID_ARGUMENT}:
                raise
            logger.info(
                "cvaas_probe_stats_filter_unsupported",
                device_id=device_id,
                grpc_status=str(exc.status),
            )

        async for resp in probe_stub.get_all(cm.ProbeStatsStreamRequest(), timeout=20):
            if resp.value.key.device_id == device_id:
                seen += 1
                if seen >= 100:
                    break
        return seen

    async def _collect_change_controls(
        self,
        stub: cc.ChangeControlServiceStub,
        *,
        offset: int,
        limit: int,
        stream_req: cc.ChangeControlBatchedStreamRequest,
        detail_level: str,
        time_semantics: str,
        start_ts: datetime | None,
        end_ts: datetime | None,
        status_filter: list[str] | None,
        cursor_key: tuple[datetime, str] | None,
    ) -> tuple[list[dict], bool, int, dict | None]:
        # Phase 1: stream all time-window matches via the batched RPC
        # (Arista 2026 SOTA — survives on tenants that stream-reset under
        # plain get_all). Status filter is deferred because get_all_batched
        # with TimeBounds still returns historical-replay snapshots where
        # status is stale; we refresh in Phase 2.
        time_matched: list[cc.ChangeControl] = []
        async for batch in stub.get_all_batched(stream_req, timeout=30):
            for inner in batch.responses:
                v = inner.value
                if not self._change_control_matches_time_semantics(
                    v,
                    time_semantics=time_semantics,
                    start_ts=start_ts,
                    end_ts=end_ts,
                ):
                    continue
                time_matched.append(v)

        # Phase 2: refresh to fresh status via parallel get_one.
        fresh = await self._refresh_change_controls_with_get_one(stub, time_matched)

        # Phase 3: apply status filter + cursor + projection + heap pagination
        # on fresh values.
        stop_after = (limit + 1) if cursor_key is not None else (offset + limit + 1)
        top_rows: list[tuple[tuple[datetime, str], int, dict]] = []
        qualified_count = 0
        seq = 0
        for v in fresh:
            if not self._change_control_matches_status_filter(v, status_filter=status_filter):
                continue
            row_key = self._change_control_order_key(v)
            if cursor_key is not None and row_key >= cursor_key:
                continue
            qualified_count += 1
            row = self._project_change_control_row(v, detail_level=detail_level)
            candidate = (row_key, seq, row)
            seq += 1
            if len(top_rows) < stop_after:
                heapq.heappush(top_rows, candidate)
            elif row_key > top_rows[0][0]:
                heapq.heapreplace(top_rows, candidate)

        top_rows.sort(key=lambda pair: pair[0], reverse=True)
        rows = [row for _key, _seq, row in top_rows]
        if cursor_key is not None:
            page = rows[:limit]
            has_more = qualified_count > limit
        else:
            page = rows[offset : offset + limit]
            has_more = qualified_count > (offset + limit)
        scanned_count = qualified_count
        next_cursor = self._build_change_controls_cursor(page[-1]) if page else None
        return page, has_more, scanned_count, next_cursor

    async def _cloudvision_list_change_controls(
        self,
        ctx: CvaasContext,
        *,
        offset: int,
        limit: int,
        stream_req: cc.ChangeControlBatchedStreamRequest,
        detail_level: str,
        time_semantics: str,
        start_ts: datetime | None,
        end_ts: datetime | None,
        status_filter: list[str] | None,
        cursor_key: tuple[datetime, str] | None,
    ) -> tuple[list[dict], bool, int, dict | None]:
        async with open_cv_channel(ctx) as channel:
            stub = cc.ChangeControlServiceStub(channel)
            return await self._collect_change_controls(
                stub,
                offset=offset,
                limit=limit,
                stream_req=stream_req,
                detail_level=detail_level,
                time_semantics=time_semantics,
                start_ts=start_ts,
                end_ts=end_ts,
                status_filter=status_filter,
                cursor_key=cursor_key,
            )

    @staticmethod
    def _json_safe(value):
        if isinstance(value, dict):
            return {k: CvaasToolHandler._json_safe(v) for k, v in value.items()}
        if isinstance(value, list):
            return [CvaasToolHandler._json_safe(v) for v in value]
        if isinstance(value, datetime):
            return value.astimezone(UTC).isoformat()
        return value

    def _change_control_order_key(self, item: cc.ChangeControl) -> tuple[datetime, str]:
        created_at = self._extract_change_control_created_time(item)
        if created_at is None:
            created_at = datetime.min.replace(tzinfo=UTC)
        return created_at, str(item.key.id or "")

    @staticmethod
    def _build_change_controls_cursor(row: dict) -> dict | None:
        row_id = str(row.get("id") or "").strip()
        created_time = str(row.get("created_time") or "").strip()
        if not row_id or not created_time:
            return None
        return {"id": row_id, "created_time": created_time}

    def _project_change_control_row(self, item: cc.ChangeControl, *, detail_level: str) -> dict:
        created_at = self._extract_change_control_created_time(item)
        change_obj = getattr(item, "change", None)
        approve_obj = getattr(item, "approve", None)
        device_ids = getattr(item, "device_ids", None) or []
        name = getattr(change_obj, "name", "") if change_obj is not None else ""
        approved_by = getattr(approve_obj, "user", "") if approve_obj is not None else ""
        base = {
            "id": item.key.id,
            "name": name or "",
            "status": str(item.status),
            "error": item.error or "",
            "created_time": self._dt_to_iso(created_at),
            "created_by": self._extract_change_control_user(item),
            "approved_by": approved_by or "",
            "device_count": len(device_ids),
        }
        if detail_level != "detail":
            return base

        detail = self._json_safe(item.to_pydict())
        if isinstance(detail, dict):
            for curated_key in (
                "id",
                "name",
                "status",
                "error",
                "created_time",
                "created_by",
                "approved_by",
                "device_count",
            ):
                detail[curated_key] = base[curated_key]
            return detail
        return base

    @staticmethod
    async def _refresh_change_controls_with_get_one(
        stub: cc.ChangeControlServiceStub,
        items: list[cc.ChangeControl],
    ) -> list[cc.ChangeControl]:
        """Replace each streamed CC with a fresh `get_one` snapshot.

        CloudVision's `ChangeControlServiceStub.get_all` returns a
        stream-begin snapshot — `status`, `error`, and nested
        `stages[].status` do not reflect the current state (verified live:
        CCs that are COMPLETED via `get_one` appear as RUNNING via
        `get_all`). This helper fans out `get_one` in parallel and
        substitutes the fresh value.

        On per-id `get_one` failure we preserve the streamed payload in a
        copied proto and override the copied `status` to UNSPECIFIED so the
        existing `_classify_change_control_outcome` maps it to `unknown` —
        honest degradation without mutating the streamed input object.
        """
        if not items:
            return items

        semaphore = asyncio.Semaphore(_REFRESH_CONCURRENCY_LIMIT)

        async def _one(item: cc.ChangeControl) -> cc.ChangeControl:
            async with semaphore:
                try:
                    resp = await stub.get_one(
                        cc.ChangeControlRequest(key=cc.ChangeControlKey(id=item.key.id)),
                        timeout=30,
                    )
                    return resp.value
                except Exception as exc:
                    logger.warning(
                        "cvaas_change_control_refresh_get_one_failed",
                        cc_id=str(item.key.id or ""),
                        exc_type=type(exc).__name__,
                    )
                    degraded = copy.deepcopy(item)
                    degraded.status = cc.ChangeControlStatus.UNSPECIFIED
                    return degraded

        return list(await asyncio.gather(*(_one(it) for it in items)))

    async def _cloudvision_count_change_controls(
        self,
        ctx: CvaasContext,
        *,
        stream_req: cc.ChangeControlBatchedStreamRequest,
    ) -> int:
        # `get_meta` needs a non-batched request because cloudvision-python
        # 1.29.x does not expose get_meta_batched.
        meta_req = cc.ChangeControlStreamRequest(
            filter=stream_req.filter,
            time=stream_req.time,
        )
        async with open_cv_channel(ctx) as channel:
            stub = cc.ChangeControlServiceStub(channel)
            meta = await stub.get_meta(meta_req, timeout=20)
            return int(meta.count or 0)

    async def _cloudvision_count_change_controls_filtered(
        self,
        ctx: CvaasContext,
        *,
        stream_req: cc.ChangeControlBatchedStreamRequest,
        start_ts: datetime | None,
        end_ts: datetime | None,
        time_semantics: str,
        status_filter: list[str] | None,
        include_breakdown: bool,
        failure_examples_limit: int,
    ) -> int | dict:
        async with open_cv_channel(ctx) as channel:
            stub = cc.ChangeControlServiceStub(channel)

            # Phase 1: stream time-window matches via the batched RPC
            # (Arista 2026 SOTA — survives on tenants that stream-reset
            # under plain get_all). Status filter is deferred because
            # get_all_batched with TimeBounds still returns historical-replay
            # snapshots where status is stale; Phase 2 refresh fixes that.
            time_matched: list[cc.ChangeControl] = []
            async for batch in stub.get_all_batched(stream_req, timeout=30):
                for inner in batch.responses:
                    v = inner.value
                    if not self._change_control_matches_time_semantics(
                        v,
                        time_semantics=time_semantics,
                        start_ts=start_ts,
                        end_ts=end_ts,
                    ):
                        continue
                    time_matched.append(v)

            # Phase 2: refresh to fresh status via parallel get_one.
            fresh = await self._refresh_change_controls_with_get_one(stub, time_matched)

            # Phase 3: aggregate on fresh values.
            seen_after = 0
            seen_before = len(fresh)
            status_hist: Counter = Counter()
            outcome_hist: Counter = Counter()
            reason_hist: Counter = Counter()
            failure_examples: list[dict] = []
            for item in fresh:
                if include_breakdown:
                    status = str(item.status).upper()
                    status_hist[status] += 1
                    outcome_hist[self._classify_change_control_outcome(item)] += 1
                    err_msg = (item.error or "").strip()
                    if err_msg:
                        reason_hist[err_msg] += 1
                        if len(failure_examples) < failure_examples_limit:
                            failure_examples.append(
                                {
                                    "id": item.key.id,
                                    "status": str(item.status),
                                    "reason": err_msg,
                                    "user": self._extract_change_control_user(item),
                                    "change_time": self._dt_to_iso(
                                        self._extract_change_control_created_time(item)
                                    ),
                                    "start_time": self._dt_to_iso(
                                        self._extract_change_control_started_time(item)
                                    ),
                                }
                            )
                if self._change_control_matches_status_filter(item, status_filter=status_filter):
                    seen_after += 1

            if not include_breakdown:
                return seen_after

            return {
                "count": seen_after,
                "count_before_status_filter": seen_before,
                "status_histogram_before_status_filter": dict(status_hist),
                "execution_result_counts_before_status_filter": dict(outcome_hist),
                "failure_reasons_before_status_filter": [
                    {"reason": reason, "count": count}
                    for reason, count in reason_hist.most_common(20)
                ],
                "failed_changes_before_status_filter": failure_examples,
            }

    def _change_control_matches_time_semantics(
        self,
        item: cc.ChangeControl,
        *,
        time_semantics: str,
        start_ts: datetime | None,
        end_ts: datetime | None,
    ) -> bool:
        if time_semantics == "window_overlap":
            return True
        if start_ts is None and end_ts is None:
            return True
        if time_semantics == "created_in_range":
            event_time = self._extract_change_control_created_time(item)
        elif time_semantics == "started_in_range":
            event_time = self._extract_change_control_started_time(item)
        else:
            return True
        if event_time is None:
            return False
        if start_ts and event_time < start_ts:
            return False
        if end_ts and event_time > end_ts:
            return False
        return True

    @staticmethod
    def _change_control_matches_status_filter(
        item: cc.ChangeControl,
        *,
        status_filter: list[str] | None,
    ) -> bool:
        if not status_filter:
            return True
        return str(item.status).upper() in status_filter

    @staticmethod
    def _classify_change_control_outcome(item: cc.ChangeControl) -> str:
        err_msg = (item.error or "").strip()
        if err_msg:
            return "failed"
        status = str(item.status).upper()
        if status == "COMPLETED":
            return "success"
        if status in {"RUNNING", "SCHEDULED", "NOT_STARTED", "UNSPECIFIED"}:
            return "in_progress"
        return "unknown"

    def _extract_change_control_user(self, item: cc.ChangeControl) -> str:
        change_obj = getattr(item, "change", None)
        if change_obj is not None:
            user = getattr(change_obj, "user", None)
            if isinstance(user, str) and user.strip():
                return user.strip()
        raw = self._json_safe(item.to_pydict())
        if isinstance(raw, dict):
            change_dict = raw.get("change")
            if isinstance(change_dict, dict):
                user = change_dict.get("user")
                if isinstance(user, str) and user.strip():
                    return user.strip()
        return ""

    @staticmethod
    def _dt_to_iso(value: datetime | None) -> str | None:
        if value is None:
            return None
        return value.astimezone(UTC).isoformat()

    def _extract_change_control_created_time(self, item: cc.ChangeControl) -> datetime | None:
        change_obj = getattr(item, "change", None)
        if change_obj is None:
            return None

        parsed = self._coerce_datetime(getattr(change_obj, "time", None))
        if parsed is not None:
            return parsed

        # Fallback for SDK versions where datetime exists only in dict projection.
        raw = self._json_safe(item.to_pydict())
        if isinstance(raw, dict):
            change_dict = raw.get("change")
            if isinstance(change_dict, dict):
                return self._coerce_datetime(change_dict.get("time"))
        return None

    def _extract_change_control_started_time(self, item: cc.ChangeControl) -> datetime | None:
        start_obj = getattr(item, "start", None)
        if start_obj is not None:
            parsed = self._coerce_datetime(getattr(start_obj, "time", None))
            if parsed is not None:
                return parsed

        raw = self._json_safe(item.to_pydict())
        if isinstance(raw, dict):
            start_dict = raw.get("start")
            if isinstance(start_dict, dict):
                return self._coerce_datetime(start_dict.get("time"))
        return None

    def _coerce_datetime(self, value) -> datetime | None:
        if value is None:
            return None
        if isinstance(value, datetime):
            if value.tzinfo is None:
                return value.replace(tzinfo=UTC)
            return value.astimezone(UTC)
        if isinstance(value, str):
            parsed, err = self._parse_iso_datetime(
                value,
                field_name="change.time",
                end_of_day=False,
            )
            if err:
                return None
            return parsed
        return None

    def _cvaas_budget_error(self) -> str:
        """Return the standard CVaaS budget error JSON."""
        return self._named_error(
            (
                f"CVaaS call limit reached "
                f"({self._executor.MAX_CVAAS_CALLS_PER_ITERATION} calls in a single iteration). "
                "This is a per-iteration safety limit, not a global system limit. "
                "Continue the remaining queries in the next iteration of the current run."
            ),
            "CVAAS_BUDGET_EXCEEDED",
        )

    def _consume_cvaas_budget(self) -> str | None:
        """Reserve one actual CVaaS API request or return the standard limit error JSON."""
        if (
            self._executor._cvaas_calls_this_iteration
            >= self._executor.MAX_CVAAS_CALLS_PER_ITERATION
        ):
            return self._cvaas_budget_error()
        self._executor._cvaas_calls_this_iteration += 1
        return None

    # -----------------------------------------------------------------------
    # Helpers
    # -----------------------------------------------------------------------

    @staticmethod
    def _convert_topology_entry(entry: dict) -> dict:
        """Convert a search_topology entry from camelCase to snake_case."""
        converted = {"source": "search_topology"}
        for camel, snake in SEARCH_TOPOLOGY_FIELD_MAP.items():
            if camel in entry:
                converted[snake] = entry[camel]
        return converted

    LIST_TOOL_MAX_TENANT_CONCURRENCY = 3
