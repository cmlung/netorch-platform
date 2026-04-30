"""
Custom middleware for FastAPI application

Provides rate limiting, request ID tracking, and other middleware functionality.
"""

import time
import uuid
from collections.abc import Callable

import structlog
from fastapi import Request, Response
from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.middleware.base import BaseHTTPMiddleware

# Get logger
logger = structlog.get_logger()

# Initialize rate limiter
# Uses client IP address as the key for rate limiting
limiter = Limiter(key_func=get_remote_address)


def get_limiter() -> Limiter:
    """
    Get the rate limiter instance

    Returns:
        Limiter instance configured for the application
    """
    return limiter


class RequestIDMiddleware(BaseHTTPMiddleware):
    """
    Middleware to generate and track request IDs

    Generates a unique request ID for each request and adds it to:
    - Request state (accessible in route handlers)
    - Response headers (X-Request-ID)
    - Structlog context (automatically included in all logs)
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Generate or use existing request ID
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))

        # Generate or use existing correlation ID (for distributed tracing)
        correlation_id = request.headers.get("X-Correlation-ID", str(uuid.uuid4()))

        # Store in request state
        request.state.request_id = request_id
        request.state.correlation_id = correlation_id

        # Bind to structlog context (will be included in all logs)
        structlog.contextvars.bind_contextvars(request_id=request_id, correlation_id=correlation_id)

        # Try to extract user_id from JWT token if present
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            try:
                from app.services.auth_service import AuthService

                token = auth_header.split(" ")[1]
                payload = AuthService.decode_access_token(token)
                if payload and "sub" in payload:
                    structlog.contextvars.bind_contextvars(user_id=payload["sub"])
            except Exception:
                # If token decode fails, just skip user_id binding
                pass

        # Record start time
        start_time = time.time()

        # Process request
        response = await call_next(request)

        # Calculate duration
        duration_ms = int((time.time() - start_time) * 1000)

        # Log request completion
        # Good taste logging strategy for NetOrch:
        # - All errors (4xx, 5xx)
        # - Slow requests (>500ms)
        # - Critical operations (tasks, executions)
        # - Skip health checks and logs API

        should_log = False

        # Skip noise
        if request.url.path == "/health" and response.status_code == 200:
            should_log = False
        elif request.url.path == "/api/logs":
            should_log = False
        # Log important events
        elif response.status_code >= 400:
            should_log = True
        elif duration_ms > 500:
            should_log = True
        elif request.url.path.startswith("/api/tasks"):
            should_log = True
        elif request.url.path.startswith("/api/executions"):
            should_log = True

        if should_log:
            log_level = (
                "error"
                if response.status_code >= 500
                else "warning"
                if response.status_code >= 400
                else "info"
            )
            log_func = getattr(logger, log_level)
            log_func(
                "request_completed",
                path=request.url.path,
                method=request.method,
                status_code=response.status_code,
                duration_ms=duration_ms,
            )

        # Add request ID and correlation ID to response headers
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Correlation-ID"] = correlation_id

        # Clear structlog context
        structlog.contextvars.clear_contextvars()

        return response
