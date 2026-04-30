"""
Redis-based Agent Context Service.

Stores agent conversation context in Redis instead of process memory.
This allows Celery workers and FastAPI processes to share context,
and provides TTL-based automatic expiration.

Follows the existing pattern: settings.redis_url is already configured
for Celery broker/backend.
"""

import json
import logging
from typing import Any, Literal

from redis.asyncio import Redis

from app.services.agent_redis_keys import (
    AGENT_ACTIVE_RUN_PREFIX,
    AGENT_CANCELLED_PREFIX,
    AGENT_CONTEXT_PREFIX,
    AGENT_CONTEXT_REVISION_PREFIX,
    AGENT_CONTEXT_TTL_SECONDS,
    AGENT_RUN_PREFIX,
)

logger = logging.getLogger(__name__)

CONTEXT_ACCESS_DENIED_MESSAGE = "You do not have access to this context."


def _serialize_context(data: dict[str, Any]) -> str:
    """Serialize context for Redis, excluding the transient ``revision`` field.

    The ``revision`` counter is tracked in a separate Redis key
    (``agent:ctx_rev:<context_id>``) and set on the in-memory dict after each
    successful save.  Excluding it here prevents a stale value from being
    persisted inside the JSON payload.
    """
    return json.dumps(
        {k: v for k, v in data.items() if k != "revision"},
        ensure_ascii=False,
        default=str,
    )

_SAVE_CONTEXT_LUA = """
local current_revision = tonumber(redis.call('GET', KEYS[2]) or '0')
local next_revision = current_revision + 1
redis.call('SET', KEYS[1], ARGV[1], 'EX', ARGV[2])
redis.call('SET', KEYS[2], next_revision, 'EX', ARGV[2])
return next_revision
"""

_SAVE_CONTEXT_IF_CURRENT_LUA = """
if redis.call('GET', KEYS[2]) ~= ARGV[1] then
    return 0
end
if redis.call('EXISTS', KEYS[3]) == 1 then
    return 0
end
local current_revision = tonumber(redis.call('GET', KEYS[4]) or '0')
local next_revision = current_revision + 1
redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3])
redis.call('SET', KEYS[4], next_revision, 'EX', ARGV[3])
return next_revision
"""

# Mirror of _SAVE_CONTEXT_IF_CURRENT_LUA with the cancel-marker check INVERTED.
# Allows a cancelled run to persist its final context state (truncated messages
# + cancel marker) before the worker exits, so the user can resume the
# conversation from the last complete exchange.
_SAVE_CONTEXT_ON_CANCEL_LUA = """
if redis.call('GET', KEYS[2]) ~= ARGV[1] then
    return 0
end
if redis.call('EXISTS', KEYS[3]) == 0 then
    return 0
end
local current_revision = tonumber(redis.call('GET', KEYS[4]) or '0')
local next_revision = current_revision + 1
redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3])
redis.call('SET', KEYS[4], next_revision, 'EX', ARGV[3])
return next_revision
"""

_SAVE_CONTEXT_IF_IDLE_LUA = """
local current_revision = tonumber(redis.call('GET', KEYS[3]) or '0')
local expected_revision = tonumber(ARGV[3]) or 0
if current_revision ~= expected_revision then
    return -1
end
local active_run = redis.call('GET', KEYS[2])
if active_run then
    -- NOTE: These keys are assembled dynamically from prefixes because the
    -- currently active run_id is only known inside the script. This is safe on
    -- the project's current single-node Redis deployment, but it is not Redis
    -- Cluster-compatible because Cluster requires all accessed keys to be
    -- declared in KEYS up front.
    -- TODO: refactor for Redis Cluster compatibility (pass keys via KEYS[]).
    local result_key = ARGV[1] .. active_run
    local cancelled_key = ARGV[2] .. active_run
    if redis.call('EXISTS', result_key) == 0 and redis.call('EXISTS', cancelled_key) == 0 then
        return 0
    end
end
local next_revision = current_revision + 1
redis.call('SET', KEYS[1], ARGV[4], 'EX', ARGV[5])
redis.call('SET', KEYS[3], next_revision, 'EX', ARGV[5])
return next_revision
"""


class AgentContextService:
    """Manages agent conversation context in Redis."""

    def __init__(self, redis: Redis):
        self.redis = redis

    def _key(self, context_id: str) -> str:
        return f"{AGENT_CONTEXT_PREFIX}{context_id}"

    def _active_run_key(self, context_id: str) -> str:
        return f"{AGENT_ACTIVE_RUN_PREFIX}{context_id}"

    def _revision_key(self, context_id: str) -> str:
        return f"{AGENT_CONTEXT_REVISION_PREFIX}{context_id}"

    async def save_context(
        self,
        context_id: str,
        data: dict[str, Any],
        *,
        run_id: str | None = None,
    ) -> bool:
        """Save context to Redis with TTL.

        When ``run_id`` is provided, only the active, non-cancelled run for the
        context is allowed to write. This prevents stale cancelled runs from
        overwriting a newer conversation continuation.
        """
        payload = _serialize_context(data)
        if run_id is None:
            next_revision = await self.redis.eval(
                _SAVE_CONTEXT_LUA,
                2,
                self._key(context_id),
                self._revision_key(context_id),
                payload,
                AGENT_CONTEXT_TTL_SECONDS,
            )
            data["revision"] = int(next_revision)
            return True

        stored = await self.redis.eval(
            _SAVE_CONTEXT_IF_CURRENT_LUA,
            4,
            self._key(context_id),
            self._active_run_key(context_id),
            f"{AGENT_CANCELLED_PREFIX}{run_id}",
            self._revision_key(context_id),
            run_id,
            payload,
            AGENT_CONTEXT_TTL_SECONDS,
        )
        if not stored:
            logger.info(
                "Skipped stale context save: context_id=%s run_id=%s",
                context_id,
                run_id,
            )
            return False
        data["revision"] = int(stored)
        return True

    async def save_context_on_cancel(
        self,
        context_id: str,
        data: dict[str, Any],
        *,
        run_id: str,
    ) -> bool:
        """Save context for a cancelled run.

        Only succeeds when *both* conditions hold:
        1. ``run_id`` is the current active run for the context.
        2. The cancel marker ``agent:cancelled:<run_id>`` exists.

        This is the mirror of the normal ``save_context(run_id=...)`` path,
        which requires the cancel marker to be **absent**.  Together, the two
        paths cover the full lifecycle: normal saves while running, and one
        final save after cancellation.
        """
        payload = _serialize_context(data)
        stored = await self.redis.eval(
            _SAVE_CONTEXT_ON_CANCEL_LUA,
            4,
            self._key(context_id),
            self._active_run_key(context_id),
            f"{AGENT_CANCELLED_PREFIX}{run_id}",
            self._revision_key(context_id),
            run_id,
            payload,
            AGENT_CONTEXT_TTL_SECONDS,
        )
        if not stored:
            logger.info(
                "Skipped cancel context save: context_id=%s run_id=%s "
                "(not active or not cancelled)",
                context_id,
                run_id,
            )
            return False
        data["revision"] = int(stored)
        return True

    async def save_context_if_idle(
        self,
        context_id: str,
        data: dict[str, Any],
        *,
        expected_revision: int = 0,
    ) -> Literal["stale", "busy", "stored"]:
        """Save context only when there is no actively running writer.

        A stale ``agent:active_run`` marker from a completed/cancelled run does
        not block the write; only a run without a terminal result still counts
        as active.
        """
        payload = _serialize_context(data)
        stored = await self.redis.eval(
            _SAVE_CONTEXT_IF_IDLE_LUA,
            3,
            self._key(context_id),
            self._active_run_key(context_id),
            self._revision_key(context_id),
            AGENT_RUN_PREFIX,
            AGENT_CANCELLED_PREFIX,
            expected_revision,
            payload,
            AGENT_CONTEXT_TTL_SECONDS,
        )
        if stored == -1:
            logger.info(
                "Skipped stale context save: context_id=%s expected_revision=%s",
                context_id,
                expected_revision,
            )
            return "stale"
        if not stored:
            logger.info("Skipped context save while active run is still writing: %s", context_id)
            return "busy"
        data["revision"] = int(stored)
        return "stored"

    async def get_initializing_run_id(self, context_id: str) -> str | None:
        """Return the active run_id only when the context is still initializing.

        Mirrors the stale-marker semantics used by ``save_context_if_idle``:
        a stored terminal result or a cancel marker means the ``active_run``
        key is stale and must be ignored.
        """
        active_run_id = await self.redis.get(self._active_run_key(context_id))
        if not active_run_id:
            return None

        result_payload, cancel_marker = await self.redis.mget(
            f"{AGENT_RUN_PREFIX}{active_run_id}",
            f"{AGENT_CANCELLED_PREFIX}{active_run_id}",
        )
        if result_payload is not None or cancel_marker is not None:
            return None
        return active_run_id

    async def load_context(self, context_id: str) -> dict[str, Any] | None:
        """Load context from Redis. Returns None if not found or expired.

        Uses a single ``MGET`` so the context payload and its revision are read
        from the same Redis command, avoiding an unnecessary split-brain window
        between two separate ``GET`` calls.
        """
        raw, raw_revision = await self.redis.mget(
            self._key(context_id),
            self._revision_key(context_id),
        )
        if raw is None:
            return None
        context = json.loads(raw)
        context["revision"] = int(raw_revision) if raw_revision is not None else 0
        return context

    async def load_context_for_user(
        self, context_id: str, user_id: str
    ) -> dict[str, Any] | None:
        """Load context and verify ownership. Raises ValueError if not owner."""
        context = await self.load_context(context_id)
        if context is None:
            return None
        if context.get("user_id") != user_id:
            raise ValueError(CONTEXT_ACCESS_DENIED_MESSAGE)
        return context

    async def delete_context(self, context_id: str) -> bool:
        """Delete context data and its active-run marker from Redis."""
        result = await self.redis.delete(
            self._key(context_id),
            self._revision_key(context_id),
            self._active_run_key(context_id),
        )
        return result > 0
