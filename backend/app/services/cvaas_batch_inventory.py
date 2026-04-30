"""Batch-scoped CVaaS inventory snapshot.

Pre-fetches each CVaaS tenant's device inventory once per batch into a
Redis hash keyed by lowercase hostname. Lets `AristaCvaasBackup.connect`
resolve hostname → (tenant, serial, mac) in O(1) instead of streaming
the whole cloudvision inventory per device per tenant.

Works alongside (does not replace) the live `resolve_cvaas_device_by_hostname`
in `cvaas_client.py`. On snapshot miss, callers fall back to the live path —
so Redis failure degrades latency but never correctness.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterable

from cloudvision.api.arista.inventory import v1 as inv
from grpclib import GRPCError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.logging import logger
from app.services.cvaas_client import (
    CvaasContext,
    CvaasDeviceEntry,
    open_cv_channel,
)

CVAAS_BATCH_INVENTORY_PREFIX = "netorch:batch:cvaas_inv:"
CVAAS_BATCH_INVENTORY_TTL_SECONDS = 600  # 10 min, covers worst-case batch runtime


def _key(batch_id: str, credential_id: str) -> str:
    """Redis hash key for one tenant's inventory snapshot within one batch."""
    return f"{CVAAS_BATCH_INVENTORY_PREFIX}{batch_id}:{credential_id}"


async def snapshot_inventory(
    redis: Redis,
    batch_id: str,
    contexts: Iterable[CvaasContext],
) -> dict[str, int]:
    """Stream each context's inventory once and write it to a Redis hash.

    Returns a dict `{credential_id: device_count}` for observability.
    Per-tenant stream errors are caught + logged; other tenants still proceed.
    Redis write errors are caught + logged; the affected tenant's snapshot
    is considered unavailable and lookups will fall through to the live path.

    Tenants are snapshotted in parallel via asyncio.gather — the sequential
    loop (C3) turned worst-case latency into N × stream_timeout, which pinned
    the `/backup-all` HTTP handler. Per-tenant isolation is preserved because
    `_snapshot_one_tenant` never re-raises (all errors end as `return 0`).
    """
    contexts_list = list(contexts)
    if not contexts_list:
        return {}
    results = await asyncio.gather(
        *(_snapshot_one_tenant(redis, batch_id, ctx) for ctx in contexts_list),
    )
    return {ctx.credential_id: count for ctx, count in zip(contexts_list, results)}


async def _snapshot_one_tenant(
    redis: Redis,
    batch_id: str,
    ctx: CvaasContext,
) -> int:
    """Stream one tenant's devices into Redis. Returns number of entries stored.

    Ambiguous hostnames (same lowercase key appearing ≥2 times in the stream)
    are dropped so that snapshot semantics match the live-path matcher
    `find_device_in_inventory`, which returns None for ambiguous matches.
    Writing either candidate would silently let the backup connector fetch
    config from the wrong device.
    """
    key = _key(batch_id, ctx.credential_id)
    count = 0
    unambiguous: dict[str, str] = {}
    ambiguous: set[str] = set()
    try:
        async with open_cv_channel(ctx) as channel:
            stub = inv.DeviceServiceStub(channel)
            # X10: only snapshot actively-streaming devices — they are the
            # only candidates for backup anyway.
            request = inv.DeviceStreamRequest(
                partial_eq_filter=[inv.Device(streaming_status=inv.StreamingStatus.ACTIVE)]
            )
            async for resp in stub.get_all(request, timeout=30):
                value = resp.value
                hostname = (value.hostname or "").strip().lower()
                if not hostname:
                    continue
                if hostname in ambiguous:
                    continue
                if hostname in unambiguous:
                    # Second sighting — demote to ambiguous and discard both.
                    ambiguous.add(hostname)
                    del unambiguous[hostname]
                    continue
                unambiguous[hostname] = json.dumps(
                    {
                        "fqdn": value.fqdn or "",
                        "system_mac_address": value.system_mac_address or "",
                        "serial_number": value.key.device_id or "",
                    }
                )
    except (GRPCError, OSError) as exc:
        logger.warning(
            "cvaas_inventory_snapshot_stream_failed",
            batch_id=batch_id,
            credential_id=ctx.credential_id,
            error_type=type(exc).__name__,
            error_message=str(exc),
        )
        return count

    if ambiguous:
        logger.info(
            "cvaas_inventory_snapshot_ambiguous_dropped",
            batch_id=batch_id,
            credential_id=ctx.credential_id,
            ambiguous_count=len(ambiguous),
        )

    if not unambiguous:
        logger.info(
            "cvaas_inventory_snapshot_built",
            batch_id=batch_id,
            credential_id=ctx.credential_id,
            device_count=0,
        )
        return 0

    # Single-trip hset(mapping=...) + expire via pipeline.
    # - Collapses N+1 RTTs into 1 (C5).
    # - expire is queued in the same pipeline so a mid-way failure can't leave
    #   a data-bearing key without TTL (C4).
    try:
        async with redis.pipeline(transaction=False) as pipe:
            pipe.hset(key, mapping=unambiguous)
            pipe.expire(key, CVAAS_BATCH_INVENTORY_TTL_SECONDS)
            await pipe.execute()
        count = len(unambiguous)
    except RedisError as redis_err:
        logger.warning(
            "cvaas_inventory_snapshot_redis_write_failed",
            batch_id=batch_id,
            credential_id=ctx.credential_id,
            error=str(redis_err),
        )
        return 0

    logger.info(
        "cvaas_inventory_snapshot_built",
        batch_id=batch_id,
        credential_id=ctx.credential_id,
        device_count=count,
    )
    return count


async def lookup_in_snapshot(
    redis: Redis,
    batch_id: str,
    credential_id: str,
    hostname: str,
) -> CvaasDeviceEntry | None:
    """O(1) Redis hash lookup. Returns None on any miss (absent / corrupt / Redis error)."""
    if not hostname or not hostname.strip():
        return None
    field = hostname.strip().lower()
    try:
        raw = await redis.hget(_key(batch_id, credential_id), field)
    except RedisError as redis_err:
        logger.warning(
            "cvaas_inventory_snapshot_lookup_failed",
            batch_id=batch_id,
            credential_id=credential_id,
            hostname=hostname,
            error=str(redis_err),
        )
        return None

    if not raw:
        return None

    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        logger.warning(
            "cvaas_inventory_snapshot_corrupt_payload",
            batch_id=batch_id,
            credential_id=credential_id,
            hostname=hostname,
        )
        return None

    return CvaasDeviceEntry(
        hostname=field,
        fqdn=data.get("fqdn", "") or "",
        # Snapshots carry only gRPC-backed fields; the Device proto has no
        # ip_address, so there is nothing to store. See cvaas_client.py
        # `resolve_cvaas_device_by_hostname` for the same constraint.
        ip_address="",
        system_mac_address=data.get("system_mac_address", "") or "",
        serial_number=data.get("serial_number", "") or "",
    )
