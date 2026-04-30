"""
Redis client factories.

FastAPI request paths can safely share an async connection pool per process.
Celery tasks cannot: each task runs on a fresh event loop via run_async(),
so reusing an async Redis connection created on an older loop can trigger
"attached to a different loop" failures.
"""

from redis.asyncio import ConnectionPool, Redis

from app.core.config import settings

# Lazy-initialized shared pool (created on first use)
_pool: ConnectionPool | None = None


def _get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool.from_url(
            settings.redis_url,
            max_connections=50,
            decode_responses=True,
            socket_keepalive=True,
            socket_connect_timeout=30,
            socket_timeout=120,
            retry_on_timeout=True,
            health_check_interval=30,  # 每 30 秒 PING 檢查連線存活
        )
    return _pool


def get_redis() -> Redis:
    """Get a Redis client backed by the shared connection pool.

    Connections are acquired/released automatically per-operation.
    Calling ``aclose()`` on the returned client is safe — it releases
    the held connection back to the pool without closing the pool.
    """
    return Redis(connection_pool=_get_pool())


def get_task_redis() -> Redis:
    """Get a dedicated async Redis client for Celery task event loops.

    This bypasses the shared pool so each task gets fresh connections bound
    to its current event loop. Callers should close the client with
    ``await client.aclose()`` when done.
    """
    return Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_keepalive=True,
        socket_connect_timeout=30,
        socket_timeout=120,
        retry_on_timeout=True,
        health_check_interval=30,
    )
