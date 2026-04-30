"""Backfill missing embeddings for device configs.

Finds DeviceConfig rows (status='success', content not null) that have no
matching rows in config_chunks, and enqueues index_device_config tasks to
the 'embedding' queue. Newest configs are processed first.

Usage:
    # Dry-run: just count
    .venv/bin/python scripts/backfill_missing_embeddings.py

    # Enqueue first 10 (sanity check)
    .venv/bin/python scripts/backfill_missing_embeddings.py --execute --limit 10

    # Enqueue all missing, then watch until queue drains
    .venv/bin/python scripts/backfill_missing_embeddings.py --execute --wait
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.redis import get_redis
from app.models.config_chunk import ConfigChunk
from app.models.device import DeviceConfig

EMBEDDING_QUEUE = "embedding"
DEFAULT_CHUNK_SIZE = 50  # Enqueue N tasks between progress prints
WATCH_INTERVAL_S = 10    # Poll every N seconds in --wait mode


def _log(msg: str) -> None:
    ts = time.strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


# --- query helpers ---


async def find_missing_config_ids(
    session: AsyncSession, limit: int | None
) -> list[str]:
    """Return DeviceConfig ids that have no chunks yet (newest first)."""
    indexed_subq = select(ConfigChunk.device_config_id).distinct()
    stmt = (
        select(DeviceConfig.id)
        .where(DeviceConfig.status == "success")
        .where(DeviceConfig.content.isnot(None))
        .where(~DeviceConfig.id.in_(indexed_subq))
        .order_by(DeviceConfig.created_at.desc())
    )
    if limit:
        stmt = stmt.limit(limit)
    res = await session.execute(stmt)
    return [str(r[0]) for r in res.fetchall()]


async def count_status(session: AsyncSession) -> tuple[int, int]:
    """Return (indexed_configs, total_eligible_configs)."""
    indexed = await session.execute(
        select(func.count(func.distinct(ConfigChunk.device_config_id)))
    )
    total = await session.execute(
        select(func.count(DeviceConfig.id))
        .where(DeviceConfig.status == "success")
        .where(DeviceConfig.content.isnot(None))
    )
    return int(indexed.scalar() or 0), int(total.scalar() or 0)


async def embedding_queue_depth() -> int:
    """Redis list length for the 'embedding' Celery queue (-1 on failure)."""
    try:
        redis = get_redis()
        try:
            return int(await redis.llen(EMBEDDING_QUEUE))
        finally:
            await redis.aclose()
    except Exception as e:  # noqa: BLE001
        _log(f"(queue depth unavailable: {e})")
        return -1


# --- enqueue + watch ---


def enqueue_in_chunks(ids: list[str], chunk_size: int) -> None:
    """Enqueue ids one-by-one; print progress every `chunk_size` enqueues."""
    from app.tasks.embedding_tasks import index_device_config

    total = len(ids)
    t0 = time.perf_counter()
    for i, cid in enumerate(ids, start=1):
        index_device_config.delay(cid)
        if i % chunk_size == 0 or i == total:
            elapsed = time.perf_counter() - t0
            rate = i / elapsed if elapsed > 0 else 0
            _log(f"enqueued {i}/{total}  ({rate:.0f} task/s)")


async def watch_until_drain(initial_total: int, start_indexed: int) -> None:
    """Poll DB + queue every WATCH_INTERVAL_S, print progress until drained."""
    _log("watching progress... (Ctrl+C to stop; enqueued tasks keep running)")
    last_indexed = start_indexed
    last_time = time.time()

    while True:
        async with AsyncSessionLocal() as s:
            indexed, total_eligible = await count_status(s)
        queue = await embedding_queue_depth()

        delta = indexed - last_indexed
        now = time.time()
        span = now - last_time
        rate_per_min = (delta / span * 60) if span > 0 else 0.0

        done_this_run = indexed - start_indexed
        remaining = max(0, initial_total - done_this_run)
        eta = "-"
        if rate_per_min > 0 and remaining > 0:
            eta_min = remaining / rate_per_min
            eta = str(timedelta(minutes=round(eta_min)))

        _log(
            f"indexed={indexed}/{total_eligible}  "
            f"+{delta} in last {span:.0f}s ({rate_per_min:.1f}/min)  "
            f"queue_depth={queue}  remaining~{remaining}  eta={eta}"
        )

        if queue == 0 and remaining == 0:
            _log("drained; exiting watch")
            return

        last_indexed = indexed
        last_time = now
        await asyncio.sleep(WATCH_INTERVAL_S)


# --- main ---


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--execute", action="store_true",
        help="Actually enqueue tasks (default is dry-run)",
    )
    ap.add_argument(
        "--limit", type=int, default=None,
        help="Cap to N configs (newest first)",
    )
    ap.add_argument(
        "--wait", action="store_true",
        help="After enqueue, watch progress until queue drains",
    )
    ap.add_argument(
        "--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE,
        help=f"Print progress every N enqueues (default: {DEFAULT_CHUNK_SIZE})",
    )
    return ap.parse_args()


async def amain(args: argparse.Namespace) -> int:
    async with AsyncSessionLocal() as s:
        indexed_before, total_eligible = await count_status(s)
        ids = await find_missing_config_ids(s, args.limit)

    _log(f"eligible success-configs:   {total_eligible}")
    _log(f"already indexed:            {indexed_before}")
    _log(f"missing (this run):         {len(ids)}")
    if args.limit:
        _log(f"(capped by --limit={args.limit})")

    if not args.execute:
        _log("dry-run — re-run with --execute to enqueue")
        return 0

    if not ids:
        _log("nothing to do")
        return 0

    pre_depth = await embedding_queue_depth()
    _log(f"embedding queue depth before: {pre_depth}")

    enqueue_in_chunks(ids, chunk_size=args.chunk_size)

    post_depth = await embedding_queue_depth()
    _log(f"embedding queue depth after:  {post_depth}")

    if args.wait:
        await watch_until_drain(initial_total=len(ids), start_indexed=indexed_before)

    return 0


def main() -> int:
    args = parse_args()
    try:
        return asyncio.run(amain(args))
    except KeyboardInterrupt:
        _log("interrupted")
        return 130


if __name__ == "__main__":
    sys.exit(main())
