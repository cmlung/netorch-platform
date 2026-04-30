"""
Correlation ID tracking for distributed request tracing

Enables tracking requests across HTTP → WebSocket → Celery → SSH
"""

import uuid

import structlog


def generate_correlation_id() -> str:
    """Generate a new correlation ID"""
    return str(uuid.uuid4())


def bind_correlation_id(correlation_id: str | None = None) -> str:
    """Bind correlation ID to logging context

    Args:
        correlation_id: Existing correlation ID, or None to generate new one

    Returns:
        The correlation ID that was bound
    """
    if not correlation_id:
        correlation_id = generate_correlation_id()

    structlog.contextvars.bind_contextvars(correlation_id=correlation_id)
    return correlation_id


def get_correlation_id() -> str | None:
    """Get current correlation ID from context

    Returns:
        Current correlation ID or None
    """
    # Try to get from structlog context
    try:
        import structlog

        context = structlog.contextvars.get_contextvars()
        return context.get("correlation_id")
    except Exception:
        return None


def clear_correlation_id() -> None:
    """Clear correlation ID from context"""
    try:
        structlog.contextvars.clear_contextvars()
    except Exception:
        pass
