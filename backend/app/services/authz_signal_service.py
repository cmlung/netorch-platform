"""
Authorization signal service -- Redis pub/sub revoke primitives.

Publishes permission/session revocation events to Redis channels
so that active WebSocket sessions (Phase 2) and future SSE streams
(Phase 7) can react in near-real-time.

Channel naming:
  - auth:user:{user_id}     -- permission/role changes for a specific user
  - auth:session:{sha256}   -- session invalidation for a specific token

Consumers subscribe to these channels and either:
  1. Close immediately (session_revoked)
  2. Perform a fresh DB permission recheck (authz_revoked with force_reauth)
"""

import hashlib
import json
from collections.abc import Iterable

import structlog

from app.core.redis import get_redis

logger = structlog.get_logger(__name__)

# Channel prefixes -- used by both publishers and subscribers
AUTH_USER_CHANNEL_PREFIX = "auth:user:"
AUTH_SESSION_CHANNEL_PREFIX = "auth:session:"


def get_auth_user_channel(user_id: str) -> str:
    """Return the Redis pub/sub channel for a user's auth revocation events.

    Args:
        user_id: The user ID (UUID string).

    Returns:
        Channel name in the form ``auth:user:{user_id}``.
    """
    return f"{AUTH_USER_CHANNEL_PREFIX}{user_id}"


def get_auth_session_channel(token: str) -> str:
    """Return the Redis pub/sub channel for a session's revocation events.

    The token is hashed with SHA-256 so that the raw JWT never appears
    as a Redis key/channel name.

    Args:
        token: The raw JWT token string.

    Returns:
        Channel name in the form ``auth:session:{sha256_hex}``.
    """
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    return f"{AUTH_SESSION_CHANNEL_PREFIX}{token_hash}"


async def publish_users_authz_revoke(
    user_ids: Iterable[str],
    *,
    reason: str,
    force_reauth: bool = True,
) -> None:
    """Publish an authorization revoked signal to multiple users' channels.

    User IDs are deduplicated and sorted for deterministic ordering.
    Uses :func:`get_redis` (shared pool, fire-and-forget).

    Args:
        user_ids: Iterable of user ID strings.
        reason: Human-readable reason for the revocation.
        force_reauth: If True, consumers should perform a fresh DB recheck.
    """
    unique_ids = sorted(set(user_ids))
    if not unique_ids:
        return

    payload = json.dumps({
        "type": "authz_revoked",
        "reason": reason,
        "force_reauth": force_reauth,
    })

    redis = get_redis()
    try:
        for uid in unique_ids:
            channel = get_auth_user_channel(uid)
            await redis.publish(channel, payload)
            logger.info(
                "authz_revoke_published",
                channel=channel,
                reason=reason,
                force_reauth=force_reauth,
            )
    finally:
        await redis.aclose()


async def publish_user_authz_revoke(
    user_id: str,
    *,
    reason: str,
    force_reauth: bool = True,
) -> None:
    """Publish an authorization revoked signal for a single user.

    Convenience wrapper around :func:`publish_users_authz_revoke`.

    Args:
        user_id: The user ID string.
        reason: Human-readable reason for the revocation.
        force_reauth: If True, consumers should perform a fresh DB recheck.
    """
    await publish_users_authz_revoke(
        [user_id], reason=reason, force_reauth=force_reauth
    )


async def publish_session_revoke(token: str, *, reason: str) -> None:
    """Publish a session revoked signal to the session's channel.

    The consumer should close the connection immediately -- there is no
    ``force_reauth`` field because the session itself is invalid.

    Args:
        token: The raw JWT token string (will be SHA-256 hashed for channel name).
        reason: Human-readable reason for the revocation.
    """
    channel = get_auth_session_channel(token)
    payload = json.dumps({
        "type": "session_revoked",
        "reason": reason,
    })

    redis = get_redis()
    try:
        await redis.publish(channel, payload)
        logger.info(
            "session_revoke_published",
            channel=channel,
            reason=reason,
        )
    finally:
        await redis.aclose()
