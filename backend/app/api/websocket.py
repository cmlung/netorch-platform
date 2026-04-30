"""
WebSocket API

Real-time updates for executions and notifications.
"""

import asyncio
import json
import uuid
from collections.abc import Callable
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status
from fastapi.exceptions import WebSocketException
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user_ws
from app.core.logging_helpers import log_error_with_context
from app.core.rbac import check_permission
from app.models.user import User
from app.services.agent_redis_keys import AGENT_OWNER_PREFIX
from app.services.authz_signal_service import (
    get_auth_session_channel,
    get_auth_user_channel,
)
from app.services.websocket_service import (
    ConnectionManager,
    execution_manager,
    execution_run_manager,
    notification_manager,
    task_manager,
)

router = APIRouter()

# Agent manager for agent WebSocket connections
agent_manager = ConnectionManager()


# Redis client for pub/sub
async def get_redis_pubsub() -> Redis:
    """Get a dedicated Redis client for pub/sub.

    Pub/sub holds a connection for the lifetime of the WebSocket session, so it
    should not consume slots from the shared request/worker pool.
    """
    return Redis.from_url(settings.redis_url, decode_responses=True)

logger = structlog.get_logger(__name__)


def _require_ws_permission(user: User, resource: str, action: str) -> None:
    """Raise WebSocketException(1008) if user lacks the given permission.

    Uses :func:`check_permission` from ``app.core.rbac`` which grants
    superusers unconditional access.
    """
    if not check_permission(user, resource, action):
        raise WebSocketException(
            code=status.WS_1008_POLICY_VIOLATION,
            reason=f"Permission denied: {resource}:{action}",
        )


def _ws_permission_authorizer(
    *required: tuple[str, str],
) -> Callable:
    """Factory that returns an async authorizer callback for WebSocketSession.

    The returned callback checks ``settings.rbac_enforcement_enabled`` first.
    If disabled, it skips permission checks entirely (feature flag off).
    Otherwise, it calls :func:`_require_ws_permission` for each
    ``(resource, action)`` pair.

    Args:
        *required: One or more ``(resource, action)`` tuples to check.

    Returns:
        Async callback ``(user, resource_id, db) -> None`` that raises
        :class:`WebSocketException` if the user lacks any required permission.
    """

    async def _authorizer(
        user: User,
        resource_id: str,
        db: AsyncSession | None,
    ) -> None:
        if not settings.rbac_enforcement_enabled:
            return
        for resource, action in required:
            _require_ws_permission(user, resource, action)

    return _authorizer


class WebSocketSession:
    """
    Manages a single WebSocket session lifecycle.
    Handles connection, authentication, Redis subscription, and message routing.
    """

    def __init__(
        self,
        websocket: WebSocket,
        manager: ConnectionManager,
        resource_id: str,
        redis_channel: str,
        connection_type: str = "generic",
        db: AsyncSession | None = None,
        authorizer: Callable | None = None,
        auth_revalidate_interval_seconds: int = 30,
    ):
        self.websocket = websocket
        self.manager = manager
        self.resource_id = resource_id
        self.redis_channel = redis_channel
        self.connection_type = connection_type
        self.user: User | None = None
        self.db = db
        self.authorizer = authorizer
        self.auth_revalidate_interval_seconds = auth_revalidate_interval_seconds
        # Auth state -- populated by _bind_authenticated_state
        self.auth_token: str | None = None
        self.auth_user_channel: str | None = None
        self.auth_session_channel: str | None = None
        # Generate unique request ID for tracking
        self.request_id = str(uuid.uuid4())

    def _bind_authenticated_state(self, user: User, token: str) -> None:
        """Bind auth-related state after successful authentication.

        Sets ``self.user``, ``self.auth_token``, and computes the auth
        revoke channels so the session can subscribe to them.
        """
        self.user = user
        self.auth_token = token
        self.auth_user_channel = get_auth_user_channel(str(user.id))
        self.auth_session_channel = get_auth_session_channel(token)

    async def _authenticate(self) -> User:
        """
        Authenticate the user from JWT token in query parameters.

        Raises:
            WebSocketException: If authentication fails
        """
        # Prefer server-trusted session cookie, keep query token fallback for compatibility
        token = self.websocket.cookies.get(settings.session_cookie_name)
        if not token:
            token = self.websocket.query_params.get("token")

        if not token:
            raise WebSocketException(
                code=status.WS_1008_POLICY_VIOLATION, reason="Missing authentication token"
            )

        if not self.db:
            raise WebSocketException(
                code=status.WS_1011_INTERNAL_ERROR, reason="Database session not available"
            )

        try:
            # Use existing JWT validation function
            user = await get_current_user_ws(token, self.db)
            self._bind_authenticated_state(user, token)
            return user
        except Exception as e:
            raise WebSocketException(
                code=status.WS_1008_POLICY_VIOLATION, reason=f"Authentication failed: {str(e)}"
            )

    async def _reauthorize_current_session(self) -> None:
        """Perform a fresh DB permission recheck for the current session.

        Fetches a fresh User from the database using the stored token,
        then runs the authorizer callback. Updates ``self.user`` on success.

        Raises:
            Exception: If authentication or authorization fails.
        """
        if not self.auth_token or not self.db:
            return
        fresh_user = await get_current_user_ws(self.auth_token, self.db)
        if self.authorizer:
            await self.authorizer(fresh_user, self.resource_id, self.db)
        self.user = fresh_user

    async def _periodic_auth_revalidate(self) -> None:
        """Periodically revalidate session auth as a correctness backstop.

        Sleeps for ``auth_revalidate_interval_seconds`` then performs a
        fresh DB recheck. Closes the WebSocket on any failure.
        """
        try:
            await asyncio.sleep(self.auth_revalidate_interval_seconds)
            await self._reauthorize_current_session()
        except Exception:
            logger.info(
                "periodic_auth_revalidate_failed",
                connection_type=self.connection_type,
                resource_id=self.resource_id,
                user=self.user.username if self.user else None,
            )
            try:
                await self.websocket.close(
                    code=status.WS_1008_POLICY_VIOLATION,
                    reason="Authorization revoked",
                )
            except Exception:
                pass

    async def _handle_auth_signal(self, payload: dict) -> None:
        """Handle an auth revoke signal received on an auth channel.

        - ``session_revoked``: Close immediately with 1008.
        - ``authz_revoked`` with ``force_reauth``: Try a fresh DB recheck;
          close if it fails, stay connected if it passes.
        """
        signal_type = payload.get("type")

        if signal_type == "session_revoked":
            logger.info(
                "ws_session_revoked",
                reason=payload.get("reason"),
                connection_type=self.connection_type,
                resource_id=self.resource_id,
            )
            try:
                await self.websocket.close(
                    code=status.WS_1008_POLICY_VIOLATION,
                    reason="Session revoked",
                )
            except Exception:
                pass
            return

        if signal_type == "authz_revoked" and payload.get("force_reauth"):
            try:
                await self._reauthorize_current_session()
                logger.info(
                    "ws_authz_recheck_passed",
                    connection_type=self.connection_type,
                    resource_id=self.resource_id,
                )
            except Exception:
                logger.info(
                    "ws_authz_recheck_failed",
                    connection_type=self.connection_type,
                    resource_id=self.resource_id,
                )
                try:
                    await self.websocket.close(
                        code=status.WS_1008_POLICY_VIOLATION,
                        reason="Authorization revoked",
                    )
                except Exception:
                    pass

    async def run(self):
        """Main session loop."""
        # Bind request_id to structlog context for all logs in this session
        structlog.contextvars.bind_contextvars(
            request_id=self.request_id,
            connection_type=self.connection_type,
            resource_id=self.resource_id,
        )

        try:
            # Authenticate if not already done
            if not self.user:
                self.user = await self._authenticate()

            # Add user to context after authentication
            structlog.contextvars.bind_contextvars(user=self.user.username)

            # Run authorizer BEFORE connecting -- denied user never appears as connected
            if self.authorizer:
                await self.authorizer(self.user, self.resource_id, self.db)

            # Connect to manager
            await self.manager.connect(self.websocket, self.resource_id, self.user)

            # Send initial confirmation
            await self.manager.send_personal_message(
                {
                    "type": "connected",
                    "resource_id": self.resource_id,
                    "connection_type": self.connection_type,
                    "message": f"Connected to {self.connection_type} updates",
                },
                self.websocket,
            )

            # Setup Redis Pub/Sub -- subscribe to resource channel + auth channels
            redis_client = await get_redis_pubsub()
            pubsub = redis_client.pubsub()
            channels_to_subscribe = [self.redis_channel]
            if self.auth_user_channel:
                channels_to_subscribe.append(self.auth_user_channel)
            if self.auth_session_channel:
                channels_to_subscribe.append(self.auth_session_channel)
            await pubsub.subscribe(*channels_to_subscribe)

            # Create tasks for concurrent execution
            websocket_task = asyncio.create_task(self._handle_websocket_messages())
            redis_task = asyncio.create_task(self._handle_redis_messages(pubsub))
            tasks = {websocket_task, redis_task}

            # Add periodic revalidation task if authorizer is set
            if self.authorizer and self.auth_token:
                revalidate_task = asyncio.create_task(self._periodic_auth_revalidate())
                tasks.add(revalidate_task)

            try:
                # Wait for either task to complete
                done, pending = await asyncio.wait(
                    tasks, return_when=asyncio.FIRST_COMPLETED
                )

                # Cancel remaining tasks gracefully
                for task in pending:
                    task.cancel()
                    try:
                        await task
                    except asyncio.CancelledError:
                        pass

                # Check if any task raised an exception
                for task in done:
                    if task.exception():
                        raise task.exception()

            finally:
                # Cleanup Redis -- unsubscribe all channels
                for ch in channels_to_subscribe:
                    await pubsub.unsubscribe(ch)
                await pubsub.close()
                await redis_client.aclose()

        except WebSocketDisconnect:
            # Normal disconnect
            pass
        except WebSocketException as ws_exc:
            # Auth/authz denial -- close gracefully if possible
            try:
                await self.websocket.close(code=ws_exc.code, reason=ws_exc.reason)
            except Exception:
                pass
        except Exception as e:
            log_error_with_context(
                "websocket_session_error",
                e,
                connection_type=self.connection_type,
                resource_id=self.resource_id,
                user=self.user.username if self.user else None,
            )
            # Only try to close if not already closed
            try:
                await self.websocket.close(code=status.WS_1011_INTERNAL_ERROR)
            except Exception:
                pass
        finally:
            # Cleanup manager connection
            self.manager.disconnect(self.websocket, self.resource_id)

    async def _handle_websocket_messages(self):
        """Handle incoming messages from the WebSocket client."""
        try:
            while True:
                data = await self.websocket.receive_text()
                try:
                    message = json.loads(data)
                    # Handle ping/pong
                    if message.get("type") == "ping":
                        await self.manager.send_personal_message(
                            {"type": "pong", "timestamp": message.get("timestamp")},
                            self.websocket,
                        )
                except json.JSONDecodeError:
                    pass
        except WebSocketDisconnect:
            raise

    async def _handle_redis_messages(self, pubsub):
        """Handle incoming messages from Redis Pub/Sub.

        Distinguishes auth signals (on auth_user_channel / auth_session_channel)
        from resource data messages. Auth signals are routed to
        :meth:`_handle_auth_signal`; resource data is forwarded to the client.
        """
        auth_channels = {self.auth_user_channel, self.auth_session_channel} - {None}

        async for message in pubsub.listen():
            if message["type"] == "message":
                try:
                    data = json.loads(message["data"])
                    channel = message.get("channel", "")

                    if channel in auth_channels:
                        await self._handle_auth_signal(data)
                    else:
                        await self.manager.send_personal_message(data, self.websocket)
                except json.JSONDecodeError:
                    pass


@router.websocket("/ws/executions/{execution_id}")
async def websocket_execution_updates(
    websocket: WebSocket,
    execution_id: str,
    db: AsyncSession = Depends(get_db),
):
    """WebSocket endpoint for real-time execution status updates."""
    try:
        UUID(execution_id)
    except ValueError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    session = WebSocketSession(
        websocket=websocket,
        manager=execution_manager,
        resource_id=execution_id,
        redis_channel=f"execution:{execution_id}",
        connection_type="execution",
        db=db,
        authorizer=_ws_permission_authorizer(("execution", "read")),
    )
    await session.run()


@router.websocket("/ws/execution-runs/{run_id}")
async def websocket_execution_run_updates(
    websocket: WebSocket,
    run_id: str,
    db: AsyncSession = Depends(get_db),
):
    """WebSocket endpoint for real-time execution run updates."""
    try:
        UUID(run_id)
    except ValueError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    session = WebSocketSession(
        websocket=websocket,
        manager=execution_run_manager,
        resource_id=run_id,
        redis_channel=f"execution_run:{run_id}",
        connection_type="execution_run",
        db=db,
        authorizer=_ws_permission_authorizer(("execution_run", "read")),
    )
    await session.run()


@router.websocket("/ws/tasks/{task_id}/executions")
async def websocket_task_executions(
    websocket: WebSocket,
    task_id: str,
    db: AsyncSession = Depends(get_db),
):
    """WebSocket endpoint for real-time updates of ALL executions for a specific task."""
    try:
        UUID(task_id)
    except ValueError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    session = WebSocketSession(
        websocket=websocket,
        manager=task_manager,
        resource_id=task_id,
        redis_channel=f"task:{task_id}",
        connection_type="task_executions",
        db=db,
        authorizer=_ws_permission_authorizer(("task", "read")),
    )
    await session.run()


@router.websocket("/ws/notifications")
async def websocket_notifications(
    websocket: WebSocket,
    db: AsyncSession = Depends(get_db),
):
    """WebSocket endpoint for real-time notifications."""
    # We need to authenticate first to get the real user ID
    # Create a temporary session just for authentication
    temp_session = WebSocketSession(
        websocket=websocket,
        manager=notification_manager,
        resource_id="temp",  # Temporary, will be replaced
        redis_channel="temp",
        connection_type="notifications",
        db=db,
    )

    try:
        # Authenticate to get real user
        user = await temp_session._authenticate()
        user_id = str(user.id)

        # Now create the real session with the authenticated user's ID
        session = WebSocketSession(
            websocket=websocket,
            manager=notification_manager,
            resource_id=user_id,
            redis_channel=f"notifications:{user_id}",
            connection_type="notifications",
            db=db,
        )
        # Set the user directly since we already authenticated
        session.user = user

        # Run the session (skip authentication since we already did it)
        await session.run()

    except WebSocketException:
        # Authentication failed, close connection
        try:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        except Exception:
            pass


@router.websocket("/ws/agent/{run_id}")
async def agent_websocket(
    websocket: WebSocket,
    run_id: str,
    db: AsyncSession = Depends(get_db),
):
    """
    WebSocket endpoint for agent run real-time progress.

    Verifies that the authenticated user owns this run_id before
    subscribing to Redis channel `agent:{run_id}`.

    Message types:
    - thinking: Agent is starting a new LLM iteration
    - text_delta: LLM text token (streamed in real-time)
    - tool_start: Agent is executing a tool
    - tool_complete: Tool execution finished
    - complete: Agent finished (success/failure/context_overflow)
    """
    # Validate run_id format (consistent with other WS endpoints)
    try:
        UUID(run_id)
    except ValueError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Pre-auth: verify run ownership before full session lifecycle
    token = websocket.cookies.get(settings.session_cookie_name)
    if not token:
        token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    try:
        user = await get_current_user_ws(token, db)
    except Exception:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Check run ownership
    redis_client = await get_redis_pubsub()
    try:
        owner = await redis_client.get(f"{AGENT_OWNER_PREFIX}{run_id}")
        if owner != str(user.id):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
    finally:
        await redis_client.aclose()

    # Ownership verified — proceed with normal WebSocket session
    session = WebSocketSession(
        websocket=websocket,
        manager=agent_manager,
        resource_id=run_id,
        redis_channel=f"agent:{run_id}",
        connection_type="agent",
        db=db,
    )
    session.user = user  # Skip re-auth (same pattern as notifications endpoint)
    await session.run()


# Helper functions for sending updates


async def send_execution_status_update(
    execution_id: str,
    status: str,
    task_id: str = None,
    device_id: str = None,
    device_hostname: str = None,
):
    """
    Send execution status update to all connected clients.
    """
    from datetime import UTC, datetime

    message = {
        "type": "status",
        "execution_id": execution_id,
        "task_id": task_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "data": {
            "status": status,
            "device_id": device_id,
            "device_hostname": device_hostname,
        },
    }

    await execution_manager.broadcast_to_resource(message, execution_id)
    if task_id:
        await task_manager.broadcast_to_resource(message, task_id)


async def send_execution_log_update(
    execution_id: str,
    log_message: str,
    task_id: str = None,
    level: str = "info",
):
    """
    Send execution log update to all connected clients.
    """
    from datetime import UTC, datetime

    message = {
        "type": "log",
        "execution_id": execution_id,
        "task_id": task_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "data": {
            "message": log_message,
            "level": level,
        },
    }

    await execution_manager.broadcast_to_resource(message, execution_id)
    if task_id:
        await task_manager.broadcast_to_resource(message, task_id)


async def send_execution_progress_update(
    execution_id: str,
    completed: int,
    total: int,
    task_id: str = None,
):
    """
    Send execution progress update to all connected clients.
    """
    from datetime import UTC, datetime

    percentage = int((completed / total) * 100) if total > 0 else 0

    message = {
        "type": "progress",
        "execution_id": execution_id,
        "task_id": task_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "data": {
            "completed": completed,
            "total": total,
            "percentage": percentage,
        },
    }

    await execution_manager.broadcast_to_resource(message, execution_id)
    if task_id:
        await task_manager.broadcast_to_resource(message, task_id)


async def send_execution_complete_update(
    execution_id: str,
    status: str,
    duration: float,
    task_id: str = None,
    output: str = None,
    error: str = None,
):
    """
    Send execution completion update to all connected clients.
    """
    from datetime import UTC, datetime

    message = {
        "type": "complete",
        "execution_id": execution_id,
        "task_id": task_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "data": {
            "status": status,
            "duration": duration,
            "output": output,
            "error": error,
        },
    }

    await execution_manager.broadcast_to_resource(message, execution_id)
    if task_id:
        await task_manager.broadcast_to_resource(message, task_id)


async def send_notification(
    user_id: str,
    severity: str,
    title: str,
    message: str,
    data: dict = None,
):
    """
    Send notification to a specific user.
    """
    from datetime import UTC, datetime
    from uuid import uuid4

    notification = {
        "type": "notification",
        "id": str(uuid4()),
        "timestamp": datetime.now(UTC).isoformat(),
        "severity": severity,
        "title": title,
        "message": message,
        "data": data or {},
    }

    await notification_manager.broadcast_to_resource(notification, user_id)


# Export connection managers for use in other modules
__all__ = [
    "router",
    "agent_manager",
    "execution_manager",
    "notification_manager",
    "task_manager",
    "send_execution_status_update",
    "send_execution_log_update",
    "send_execution_progress_update",
    "send_execution_complete_update",
    "send_notification",
]
