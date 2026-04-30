"""
WebSocket Utilities

Helper functions for sending WebSocket updates from Celery tasks.

Since Celery tasks run in separate worker processes, they cannot directly
access the WebSocket connection managers. Instead, we use Redis pub/sub
to send messages from workers to the main application, which then broadcasts
them to connected WebSocket clients.
"""

import json

from redis import Redis

from app.core.config import settings


def get_redis_client() -> Redis:
    """Get Redis client for pub/sub"""
    return Redis.from_url(settings.redis_url, decode_responses=True)


def publish_execution_status_update(
    execution_id: str,
    status: str,
    device_id: str | None = None,
    device_hostname: str | None = None,
):
    """
    Publish execution status update to Redis pub/sub.

    This will be picked up by the WebSocket server and broadcast to clients.

    Args:
        execution_id: Execution UUID
        status: New status (pending, running, completed, failed, etc.)
        device_id: Device UUID (optional)
        device_hostname: Device hostname (optional)
    """
    from datetime import UTC, datetime

    redis_client = get_redis_client()

    message = {
        "type": "status",
        "execution_id": execution_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "data": {
            "status": status,
            "device_id": device_id,
            "device_hostname": device_hostname,
        },
    }

    # Publish to Redis channel
    channel = f"execution:{execution_id}"
    redis_client.publish(channel, json.dumps(message))


def publish_execution_log_update(
    execution_id: str,
    log_message: str,
    level: str = "info",
):
    """
    Publish execution log update to Redis pub/sub.

    Args:
        execution_id: Execution UUID
        log_message: Log message
        level: Log level (info, warning, error)
    """
    from datetime import UTC, datetime

    redis_client = get_redis_client()

    message = {
        "type": "log",
        "execution_id": execution_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "data": {
            "message": log_message,
            "level": level,
        },
    }

    # Publish to Redis channel
    channel = f"execution:{execution_id}"
    redis_client.publish(channel, json.dumps(message))


def publish_execution_progress_update(
    execution_id: str,
    completed: int,
    total: int,
):
    """
    Publish execution progress update to Redis pub/sub.

    Args:
        execution_id: Execution UUID
        completed: Number of completed devices
        total: Total number of devices
    """
    from datetime import UTC, datetime

    redis_client = get_redis_client()

    percentage = int((completed / total) * 100) if total > 0 else 0

    message = {
        "type": "progress",
        "execution_id": execution_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "data": {
            "completed": completed,
            "total": total,
            "percentage": percentage,
        },
    }

    # Publish to Redis channel
    channel = f"execution:{execution_id}"
    redis_client.publish(channel, json.dumps(message))


def publish_execution_complete_update(
    execution_id: str,
    status: str,
    duration: float,
    output: str | None = None,
    error: str | None = None,
):
    """
    Publish execution completion update to Redis pub/sub.

    Args:
        execution_id: Execution UUID
        status: Final status (completed, failed)
        duration: Execution duration in seconds
        output: Execution output (optional)
        error: Error message (optional)
    """
    from datetime import UTC, datetime

    redis_client = get_redis_client()

    message = {
        "type": "complete",
        "execution_id": execution_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "data": {
            "status": status,
            "duration": duration,
            "output": output,
            "error": error,
        },
    }

    # Publish to Redis channel
    channel = f"execution:{execution_id}"
    redis_client.publish(channel, json.dumps(message))


def publish_notification(
    user_id: str,
    severity: str,
    title: str,
    message: str,
    data: dict | None = None,
):
    """
    Publish notification to Redis pub/sub.

    Args:
        user_id: User UUID
        severity: Notification severity (info, warning, error, success)
        title: Notification title
        message: Notification message
        data: Additional notification data (optional)
    """
    from datetime import UTC, datetime
    from uuid import uuid4

    redis_client = get_redis_client()

    notification = {
        "type": "notification",
        "id": str(uuid4()),
        "timestamp": datetime.now(UTC).isoformat(),
        "severity": severity,
        "title": title,
        "message": message,
        "data": data or {},
    }

    # Publish to Redis channel
    channel = f"notifications:{user_id}"
    redis_client.publish(channel, json.dumps(notification))


__all__ = [
    "publish_execution_status_update",
    "publish_execution_log_update",
    "publish_execution_progress_update",
    "publish_execution_complete_update",
    "publish_notification",
]
