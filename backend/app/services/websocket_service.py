import json

from fastapi import WebSocket

from app.core.logging_helpers import log_error_with_context, log_websocket_event
from app.core.redis import get_redis
from app.models.user import User


class ConnectionManager:
    """Manages WebSocket connections for real-time updates"""

    def __init__(self):
        # Store active connections: {resource_id: {websocket1, websocket2, ...}}
        self.active_connections: dict[str, set[WebSocket]] = {}
        # Store user info for each connection: {websocket: user}
        self.connection_users: dict[WebSocket, User] = {}

    async def connect(self, websocket: WebSocket, resource_id: str, user: User):
        """
        Accept a new WebSocket connection.

        Args:
            websocket: WebSocket connection
            resource_id: ID of the resource to subscribe to (e.g., execution_id)
            user: Authenticated user
        """
        await websocket.accept()

        # Add to active connections
        if resource_id not in self.active_connections:
            self.active_connections[resource_id] = set()
        self.active_connections[resource_id].add(websocket)

        # Store user info
        self.connection_users[websocket] = user

        log_websocket_event(
            "websocket_connected",
            user=user.username,
            resource_id=resource_id,
            resource_type="unknown",  # Will be determined by the specific manager
        )

    def disconnect(self, websocket: WebSocket, resource_id: str):
        """
        Remove a WebSocket connection.

        Args:
            websocket: WebSocket connection
            resource_id: ID of the resource
        """
        # Remove from active connections
        if resource_id in self.active_connections:
            self.active_connections[resource_id].discard(websocket)
            if not self.active_connections[resource_id]:
                del self.active_connections[resource_id]

        # Remove user info
        if websocket in self.connection_users:
            user = self.connection_users[websocket]
            log_websocket_event(
                "websocket_disconnected",
                user=user.username,
                resource_id=resource_id,
                resource_type="unknown",
            )
            del self.connection_users[websocket]

    async def send_personal_message(self, message: dict, websocket: WebSocket):
        """
        Send a message to a specific WebSocket connection.

        Args:
            message: Message dictionary to send
            websocket: Target WebSocket connection
        """
        try:
            await websocket.send_json(message)
        except Exception as e:
            log_error_with_context("websocket_send_failed", e)

    async def broadcast_to_resource(self, message: dict, resource_id: str):
        """
        Broadcast a message to all connections subscribed to a resource.

        Args:
            message: Message dictionary to send
            resource_id: ID of the resource
        """
        if resource_id not in self.active_connections:
            return

        # Get all connections for this resource
        connections = list(self.active_connections[resource_id])

        # Send to all connections
        for connection in connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                log_error_with_context("websocket_broadcast_failed", e, resource_id=resource_id)
                # Remove failed connection
                self.disconnect(connection, resource_id)

    async def broadcast_to_all(self, message: dict):
        """
        Broadcast a message to all active connections.

        Args:
            message: Message dictionary to send
        """
        for resource_id in list(self.active_connections.keys()):
            await self.broadcast_to_resource(message, resource_id)


# Create connection managers
execution_manager = ConnectionManager()
execution_run_manager = ConnectionManager()
notification_manager = ConnectionManager()
task_manager = ConnectionManager()


class WebSocketService:
    """Service for publishing WebSocket events via Redis."""

    async def broadcast(self, channel: str, message: dict):
        """
        Publish message to Redis channel.

        Args:
            channel: Redis channel name (e.g., "execution:{id}", "task:{id}")
            message: Dictionary message to publish
        """
        try:
            client = get_redis()
            await client.publish(channel, json.dumps(message))
            await client.aclose()
        except Exception as e:
            log_error_with_context("redis_publish_failed", e, channel=channel)
