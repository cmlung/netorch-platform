"""Redis-based batch backup state tracking.

Uses Redis hash with HINCRBY for lock-free counter updates
from parallel Celery workers. Keys auto-expire via TTL.
"""

from collections.abc import Awaitable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, cast

from redis.asyncio import Redis

from app.core.config import settings
from app.core.logging import logger

BATCH_BACKUP_PREFIX = "netorch:batch:backup:"

BatchStatus = Literal["running", "completed"]
BatchCounterField = Literal["success", "failed"]


@dataclass(frozen=True)
class BatchBackupStatus:
    """Immutable snapshot of a batch backup run."""

    batch_id: str
    total: int
    success: int
    failed: int
    pending: int
    status: BatchStatus
    ready: bool
    started_at: str
    timeout_seconds: int


def _key(batch_id: str) -> str:
    return f"{BATCH_BACKUP_PREFIX}{batch_id}"


def _get_batch_timeout_seconds() -> int:
    return settings.batch_timeout_seconds


def _get_batch_ttl_seconds() -> int:
    return _get_batch_timeout_seconds() + 900


async def create_batch(redis: Redis, batch_id: str, total: int) -> None:
    """Initialize a new batch. HSETNX for counters prevents race with fast workers."""
    key = _key(batch_id)
    started_at = datetime.now(UTC).isoformat()
    async with redis.pipeline(transaction=False) as pipe:
        pipe.hset(
            key,
            mapping={
                "total": str(total),
                "started_at": started_at,
                "last_updated": started_at,
            },
        )
        pipe.hsetnx(key, "success", "0")
        pipe.hsetnx(key, "failed", "0")
        pipe.expire(key, _get_batch_ttl_seconds())
        await pipe.execute()


async def increment_batch_counter(redis: Redis, batch_id: str, field: BatchCounterField) -> None:
    """Atomically increment a batch counter. Refreshes TTL and last_updated."""
    key = _key(batch_id)
    async with redis.pipeline(transaction=False) as pipe:
        pipe.hincrby(key, field, 1)
        pipe.hset(key, "last_updated", datetime.now(UTC).isoformat())
        pipe.expire(key, _get_batch_ttl_seconds())
        await pipe.execute()


async def delete_batch(redis: Redis, batch_id: str) -> None:
    """Delete a batch key (e.g., ghost batch when zero tasks dispatched)."""
    await redis.delete(_key(batch_id))


async def adjust_batch_total(redis: Redis, batch_id: str, new_total: int) -> None:
    """Adjust total after partial dispatch failure."""
    await cast(Awaitable[int], redis.hset(_key(batch_id), "total", str(new_total)))


async def get_batch_status(redis: Redis, batch_id: str) -> BatchBackupStatus | None:
    """Read current batch status. Returns None if not found or corrupted."""
    data = await cast(Awaitable[dict[str, str]], redis.hgetall(_key(batch_id)))

    if not data:
        return None

    if "total" not in data or "started_at" not in data:
        logger.warning("batch_status_missing_metadata", batch_id=batch_id, keys=list(data.keys()))
        return None

    try:
        total = int(data["total"])
        success = int(data.get("success", "0"))
        failed = int(data.get("failed", "0"))
        started_at = data["started_at"]
        parsed_start = datetime.fromisoformat(started_at)
        if parsed_start.tzinfo is None:
            raise ValueError("naive datetime — missing timezone info")
    except (ValueError, TypeError) as parse_err:
        logger.warning("batch_status_parse_error", batch_id=batch_id, error=str(parse_err))
        return None

    pending = max(0, total - success - failed)

    # Status is purely a function of pending count. Wall-clock judgment was
    # removed — Celery tasks have their own task_time_limit (7200s) and the
    # Redis TTL (sliding, ~45 min) handles dead-batch cleanup via the FE's
    # existing 404 / "tracking lost" path. The server never terminates a
    # batch on elapsed time alone.
    if pending <= 0:
        status: BatchStatus = "completed"
        ready = True
    else:
        status = "running"
        ready = False

    return BatchBackupStatus(
        batch_id=batch_id,
        total=total,
        success=success,
        failed=failed,
        pending=pending,
        status=status,
        ready=ready,
        started_at=started_at,
        timeout_seconds=_get_batch_timeout_seconds(),
    )
