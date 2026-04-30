"""
CVaaS Client Module — shared by the backup connector and the agent tool handler.

Provides context construction, hostname resolution, inventory projection, and
cloudvision gRPC channel management for Arista CloudVision as-a-Service
(CVaaS) API access.

See docs/plans/2026-03-20-cvaas-design-notes.md for historical design notes.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import NamedTuple
from urllib.parse import urlparse

from cloudvision.api.arista.inventory import v1 as inv
from cloudvision.api.client import AsyncCVClient

from app.core.logging import logger

# --- Constants ---

CVAAS_SERVICE_NAME = "cvaas"
CVAAS_VENDOR = "Arista Networks"  # Device.vendor value for CVaaS routing
# Cap the SDK bootstrap (which does a synchronous ssl.get_server_certificate
# handshake under the hood — see cloudvision.api.client). Legit handshakes
# complete in <1s; 5s leaves headroom while preventing an unreachable endpoint
# from pinning the event loop. Match the value the retired cvprac path used.
CVAAS_CONNECT_TIMEOUT = 5.0

# Explicit camelCase → snake_case mapping for search_topology() response.
# Do NOT use regex — search_topology() mutates response dict, and regex
# handles acronyms like isMLAGEnabled incorrectly. Only listed fields are
# extracted; unlisted fields are discarded.
SEARCH_TOPOLOGY_FIELD_MAP = {
    "hostname": "hostname",
    "fqdn": "fqdn",
    "ipAddress": "ip_address",
    "systemMacAddress": "system_mac_address",
    "serialNumber": "serial_number",
    "modelName": "model_name",
    "version": "version",
    "containerName": "container_name",
    "status": "status",
}


# --- Types ---


class CvaasDeviceEntry(NamedTuple):
    """Lightweight inventory entry — snake_case projection of CVaaS API response."""

    hostname: str
    fqdn: str
    ip_address: str
    system_mac_address: str
    streaming_status: str = ""
    model_name: str = ""
    version: str = ""
    serial_number: str = ""


# --- Helpers ---


def parse_cvaas_host(url: str | None) -> str:
    """Extract hostname from a CVaaS URL."""
    if not url or not url.strip():
        raise ValueError("cvaas_url is required but was empty or None")
    url = url.strip()
    if "://" in url:
        parsed = urlparse(url)
        host = parsed.hostname
        if not host:
            raise ValueError(f"Could not parse hostname from cvaas_url: {url!r}")
    else:
        host = url.split("/")[0].split(":")[0].lower()

    if host.endswith(".arista.io") and not host.startswith("www."):
        logger.warning(
            "cvaas_host_missing_www_prefix",
            host=host,
            hint="CVaaS regional endpoints use 'www.' prefix (see docstring). "
            "If connection fails, try: www." + host,
        )

    return host


def find_device_in_inventory(
    entries: list[CvaasDeviceEntry],
    device_name: str,
) -> CvaasDeviceEntry | None:
    """Find a device in inventory using three-step name matching.

    Order: (1) hostname exact → (2) fqdn exact → (3) short-name fallback.
    Returns None if not found or ambiguous (multiple hostname matches).
    All comparisons are case-insensitive.

    A fourth IP-match step was removed 2026-04-28 (see X4 in
    .context/peer-review-report-0427_2355.md). The CloudVision gRPC `Device`
    proto has no `ip_address` field, so the backup path cannot populate one
    and this step was unreachable dead code. DB audit confirmed zero devices
    use an IPv4 literal as hostname. If that invariant ever breaks, reinstate
    IP matching at the caller that actually knows how to get an IP (e.g.
    cvaas_tool_handler's ip_map projection).
    """
    if not entries or not device_name:
        return None

    name_lower = device_name.strip().lower()
    if not name_lower:
        return None

    # Step 1: hostname exact match
    hostname_matches = [e for e in entries if e.hostname.lower() == name_lower]
    if len(hostname_matches) == 1:
        return hostname_matches[0]
    if len(hostname_matches) > 1:
        return None  # ambiguous

    # Step 2: fqdn exact match
    for e in entries:
        if e.fqdn.lower() == name_lower:
            return e

    # Step 3: short-name fallback (no dot in input → match fqdn prefix)
    if "." not in name_lower:
        prefix_matches = [e for e in entries if e.fqdn.lower().split(".")[0] == name_lower]
        if len(prefix_matches) == 1:
            return prefix_matches[0]

    return None


@dataclass(frozen=True)
class CvaasContext:
    """Immutable CVaaS connection parameters."""

    credential_id: str
    cvaas_host: str
    api_token: str
    cert: str | bool = True

    def __repr__(self) -> str:
        return (
            f"CvaasContext(credential_id={self.credential_id!r}, "
            f"cvaas_host={self.cvaas_host!r}, "
            f"api_token='***', "
            f"cert={self.cert!r})"
        )


def build_cvaas_context(credential) -> CvaasContext:  # type: ignore[no-untyped-def]
    """Extract CVaaS connection parameters from a Credential ORM object."""
    from app.services.encryption_service import encryption_service

    metadata = credential.credential_metadata or {}
    cvaas_url = metadata.get("cvaas_url")
    if not cvaas_url:
        raise ValueError(
            f"Credential '{credential.name}' missing required CVaaS configuration (cvaas_url)"
        )

    cert: str | bool = True
    cert_path = metadata.get("cvaas_cert_path")
    if cert_path:
        if not os.path.isfile(cert_path):
            raise ValueError(f"cvaas_cert_path does not exist: {cert_path}")
        cert = cert_path

    if not credential.encrypted_api_token:
        raise ValueError(f"Credential '{credential.name}' has no API token configured")

    return CvaasContext(
        credential_id=str(credential.id),
        cvaas_host=parse_cvaas_host(cvaas_url),
        api_token=encryption_service.decrypt(credential.encrypted_api_token),
        cert=cert,
    )


async def resolve_cvaas_device_by_hostname(
    ctx: CvaasContext, hostname: str
) -> CvaasDeviceEntry | None:
    """Resolve a hostname or FQDN to a `CvaasDeviceEntry` via cloudvision gRPC.

    Minimal helper used by `AristaCvaasBackup.connect`. Streams the full
    device list once per call, then delegates matching to
    `find_device_in_inventory` (hostname exact → fqdn exact → short-name
    prefix). IP matching is not supported — CloudVision gRPC Device proto
    does not expose an `ip_address` field.

    Returns None if no match or ambiguous (multiple hostname matches).

    Raises:
        ValueError: if hostname is empty.
        GRPCError / OSError: propagated from the stream; caller handles.
    """
    if not hostname or not hostname.strip():
        raise ValueError("hostname is required")

    entries = []
    async with open_cv_channel(ctx) as channel:
        stub = inv.DeviceServiceStub(channel)
        # X10: filter server-side to devices actively streaming — the retired
        # REST path used `?provisioned=true`; the gRPC equivalent is
        # streaming_status == ACTIVE. Pulling INACTIVE/UNSPECIFIED would only
        # surface decommissioned devices we'd discard client-side anyway.
        request = inv.DeviceStreamRequest(
            partial_eq_filter=[inv.Device(streaming_status=inv.StreamingStatus.ACTIVE)]
        )
        async for resp in stub.get_all(request, timeout=30):
            value = resp.value
            entries.append(
                CvaasDeviceEntry(
                    hostname=value.hostname or "",
                    fqdn=value.fqdn or "",
                    # CloudVision gRPC Device proto has no ip_address field
                    # (introspection 2026-04-28). The agent-tool path fills
                    # this via a separate provisioned-IP map; the backup path
                    # resolves by hostname only, so leaving it empty is the
                    # source of truth.
                    ip_address="",
                    system_mac_address=value.system_mac_address or "",
                    serial_number=value.key.device_id or "",
                )
            )

    return find_device_in_inventory(entries, hostname)


@asynccontextmanager
async def open_cv_channel(
    ctx: CvaasContext,
    *,
    connect_timeout: float = CVAAS_CONNECT_TIMEOUT,
):
    """Open a CloudVision gRPC channel for one operation.

    `AsyncCVClient.from_token` internally calls `ssl.get_server_certificate`
    when no private CA is provided. That helper is synchronous and ignores
    its timeout parameter — so running it on the event loop blocks every
    concurrent coroutine until the TCP+TLS handshake returns (or wedges).
    We therefore push ONLY `from_token` to `asyncio.to_thread` and bound it
    with `asyncio.wait_for` so a hung endpoint cannot pin the caller.

    `client.__enter__` (gRPC channel creation) stays on the event loop on
    purpose: grpclib binds to the running loop inside `grpclib.Channel`
    via `asyncio.get_event_loop()`, and a worker thread has none.

    `ctx.cert` (private-CA trust anchor path) is forwarded to the SDK as
    `cacert=`. A missing private-CA path silently degrades TLS verification,
    which is exactly the X5 regression this wrapper guards against.
    """
    kwargs: dict = {}
    if isinstance(ctx.cert, str):
        kwargs["cacert"] = ctx.cert

    def _bootstrap():
        return AsyncCVClient.from_token(ctx.api_token, ctx.cvaas_host, **kwargs)

    client = await asyncio.wait_for(
        asyncio.to_thread(_bootstrap),
        timeout=connect_timeout,
    )
    channel = client.__enter__()
    try:
        yield channel
    finally:
        client.__exit__(None, None, None)
