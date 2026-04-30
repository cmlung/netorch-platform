"""HTTP client for the CVaaS compliancecheck.Compliance REST gateway.

Target endpoint:
    POST https://{cvaas_host}/api/v3/services/compliancecheck.Compliance/GetConfigDiff

Verified on 2026-04-23 against acme-us / acme-lab / acme-jpn tenants
via backend/scripts/diagnostics/verify_compliancecheck_api.py.
"""

from __future__ import annotations

from typing import Literal

import httpx
from pydantic import BaseModel, Field

GET_CONFIG_DIFF_PATH = "/api/v3/services/compliancecheck.Compliance/GetConfigDiff"
GET_CONFIG_PATH = "/api/v3/services/compliancecheck.Compliance/GetConfig"


class CvaasComplianceError(Exception):
    """Raised when the compliancecheck endpoint returns a non-2xx or no usable diff.

    ``status_code`` carries the HTTP status when the error originated from a
    response (None for parse/shape failures). Callers such as
    ``app.tasks.config_tasks._is_cvaas_transient_error`` use it to decide
    whether the failure is retry-worthy (5xx, 429) or definitive (4xx, schema
    errors).
    """

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


DiffOp = Literal["ADD", "DELETE", "CHANGE"]


class DiffEntry(BaseModel):
    op: DiffOp
    a_lineno: int = 0
    b_lineno: int = 0
    a_line: str = ""
    b_line: str = ""


class ConfigDiff(BaseModel):
    in_compliance: bool
    adds: int = Field(ge=0)
    deletes: int = Field(ge=0)
    changes: int = Field(ge=0)
    entries: list[DiffEntry]


class CvaasComplianceClient:
    """Async context-managed client. One instance per request is fine — no caching."""

    def __init__(
        self,
        *,
        cvaas_host: str,
        api_token: str,
        transport: httpx.AsyncBaseTransport | None = None,
        verify: bool | str = True,
        timeout: float = 30.0,
    ) -> None:
        self._base_url = f"https://{cvaas_host}"
        self._headers = {"Authorization": f"Bearer {api_token}"}
        self._transport = transport
        self._verify = verify
        self._timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> CvaasComplianceClient:
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            headers=self._headers,
            transport=self._transport,
            verify=self._verify,
            timeout=self._timeout,
        )
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: object,
    ) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def get_config_diff(self, device_id: str) -> ConfigDiff:
        """Fetch structured designed-vs-running diff for a device.

        Raises:
            CvaasComplianceError: non-2xx response or no diff entries parseable.
            RuntimeError: client not entered via `async with`.
        """
        if self._client is None:
            raise RuntimeError("CvaasComplianceClient not entered — use `async with`")

        payload = {
            "lhs": {"device_id": device_id, "type": "DESIGNED_CONFIG"},
            "rhs": {"device_id": device_id, "type": "RUNNING_CONFIG"},
        }
        resp = await self._client.post(GET_CONFIG_DIFF_PATH, json=payload)
        if resp.status_code != 200:
            # Response body may contain internal infra details / auth echoes; do not
            # surface it in the exception (callers log with exc_info for operators).
            raise CvaasComplianceError(
                f"GetConfigDiff returned HTTP {resp.status_code}",
                status_code=resp.status_code,
            )

        try:
            body = resp.json()
        except ValueError as exc:
            raise CvaasComplianceError(f"Non-JSON response: {exc}") from exc

        return _parse_diff_entries(body)

    async def get_running_config(self, device_id: str) -> str:
        """Fetch the running configuration text for a device.

        The REST gateway streams the response as an array. Each element is a
        oneof — `config` (text chunk), `error`, `configFilterCodes` (per-line
        managed/unmanaged annotations, observed on some tenants like
        acme-jpn), or `sources`. We concatenate all `config` chunks, raise
        on streamed `error`, and ignore only metadata (`configFilterCodes`,
        `sources`) because the agent does not use per-line annotations.

        Raises:
            CvaasComplianceError: non-2xx response or no config text parseable.
            RuntimeError: client not entered via `async with`.
        """
        if self._client is None:
            raise RuntimeError("CvaasComplianceClient not entered — use `async with`")

        payload = {"request": {"device_id": device_id, "type": "RUNNING_CONFIG"}}
        resp = await self._client.post(GET_CONFIG_PATH, json=payload)
        if resp.status_code != 200:
            # Response body may contain internal infra details / auth echoes; do not
            # surface it in the exception (callers log with exc_info for operators).
            raise CvaasComplianceError(
                f"GetConfig returned HTTP {resp.status_code}",
                status_code=resp.status_code,
            )

        try:
            body = resp.json()
        except ValueError as exc:
            raise CvaasComplianceError(f"Non-JSON response: {exc}") from exc

        return _parse_config_text(body)


def _parse_config_text(body: object) -> str:
    """Concatenate all `config` fields across the streamed response array."""
    if not isinstance(body, list):
        raise CvaasComplianceError(f"Expected JSON array, got {type(body).__name__}")

    chunks: list[str] = []
    for element in body:
        if not isinstance(element, dict):
            continue
        if in_band_error := _extract_in_band_error(element):
            raise CvaasComplianceError(f"GetConfig in-band error: {in_band_error}")
        chunk = element.get("config")
        if isinstance(chunk, str):
            chunks.append(chunk)

    if not chunks:
        raise CvaasComplianceError("empty config — no `config` element in response")
    return "".join(chunks)


def _parse_diff_entries(body: object) -> ConfigDiff:
    """Walk the streamed REST array and extract ADD/DELETE/CHANGE entries.

    The REST gateway arrays every streamed gRPC response into a list, where each
    element is a oneof — `diff`, `summary`, `lhs`/`rhs` error, or `sources`.
    We only consume `diff.entries`; everything else is observability we don't need.

    Fail-closed guards (do not conflate "unknown state" with "compliant"):
    - Empty array → raise (gateway/proxy anomaly; real responses always carry
      summary/sources/diff even for compliant devices).
    - No `diff.entries` AND summary reports non-zero add/delete/change → raise
      (summary contradicts entries — treat as upstream inconsistency, not
      silent compliance).
    """
    if not isinstance(body, list):
        raise CvaasComplianceError(f"Expected JSON array, got {type(body).__name__}")

    if not body:
        raise CvaasComplianceError("GetConfigDiff returned empty response")

    entries: list[DiffEntry] = []
    summary_block: dict | None = None
    for element in body:
        if not isinstance(element, dict):
            continue
        if in_band_error := _extract_in_band_error(element):
            raise CvaasComplianceError(f"GetConfigDiff in-band error: {in_band_error}")
        if summary_block is None and isinstance(element.get("summary"), dict):
            summary_block = element["summary"]
        diff_block = element.get("diff")
        if not isinstance(diff_block, dict):
            continue
        for raw in diff_block.get("entries", []):
            if not isinstance(raw, dict):
                continue
            op = raw.get("op")
            if op not in ("ADD", "DELETE", "CHANGE"):
                continue
            entries.append(
                DiffEntry(
                    op=op,
                    a_lineno=int(raw.get("a_lineno") or 0),
                    b_lineno=int(raw.get("b_lineno") or 0),
                    a_line=raw.get("a_line") or "",
                    b_line=raw.get("b_line") or "",
                )
            )

    if not entries and summary_block is not None:
        s_add = int(summary_block.get("add") or 0)
        s_del = int(summary_block.get("delete") or 0)
        s_chg = int(summary_block.get("change") or 0)
        if s_add or s_del or s_chg:
            raise CvaasComplianceError(
                f"summary reports {s_add}/{s_del}/{s_chg} non-zero diffs but entries are empty"
            )

    adds = sum(1 for e in entries if e.op == "ADD")
    deletes = sum(1 for e in entries if e.op == "DELETE")
    changes = sum(1 for e in entries if e.op == "CHANGE")
    return ConfigDiff(
        in_compliance=(adds == 0 and deletes == 0 and changes == 0),
        adds=adds,
        deletes=deletes,
        changes=changes,
        entries=entries,
    )


def _extract_in_band_error(element: dict) -> str | None:
    direct_error = element.get("error")
    if direct_error is not None:
        return _format_stream_error(direct_error)

    for side in ("lhs", "rhs"):
        side_obj = element.get(side)
        if not isinstance(side_obj, dict):
            continue
        side_error = side_obj.get("error")
        if side_error is not None:
            return f"{side}: {_format_stream_error(side_error)}"

    return None


def _format_stream_error(raw_error: object) -> str:
    if isinstance(raw_error, dict):
        code = str(raw_error.get("code") or "").strip()
        message = str(raw_error.get("message") or "").strip()
        if code and message:
            return f"{code} - {message}"
        if code:
            return code
        if message:
            return message
        return str(raw_error)
    return str(raw_error)
