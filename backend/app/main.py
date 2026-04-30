"""
NetOrch Backend - FastAPI Application
"""

import os
import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.core.config import settings
from app.core.logging import log_exception
from app.core.middleware import RequestIDMiddleware, limiter

_startup_logger = structlog.get_logger("netorch.startup")

# Known-bad default secrets that must be changed before production
_DEFAULT_SECRETS = frozenset({"your-secret-key-change-this-in-production"})


def _validate_startup_config() -> None:
    """Validate critical security configuration at startup.

    - Rejects known-bad default secrets in production mode.
    - Logs RBAC enforcement status for operational visibility.
    """
    environment = os.environ.get("ENVIRONMENT", "").lower()

    # Block startup if default secret key is used in production
    if settings.secret_key in _DEFAULT_SECRETS and environment == "production":
        _startup_logger.critical(
            "default_secret_key_detected",
            message=(
                "Application refuses to start: default SECRET_KEY detected in production. "
                "Set a secure SECRET_KEY environment variable."
            ),
        )
        sys.exit(1)

    # Warn in non-production environments
    if settings.secret_key in _DEFAULT_SECRETS:
        _startup_logger.warning(
            "default_secret_key_detected",
            message="Using default SECRET_KEY — change this before deploying to production.",
        )

    # Log RBAC enforcement status
    _startup_logger.info(
        "rbac_status",
        enforcement_enabled=settings.rbac_enforcement_enabled,
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Application lifespan: startup validation with no custom shutdown cleanup."""
    _validate_startup_config()
    yield


app = FastAPI(
    title="NetOrch API",
    description="Network Orchestration Platform API",
    version="0.1.0",
    lifespan=lifespan,
)

# Add rate limiter to app state
app.state.limiter = limiter

# Add rate limit exceeded handler
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Add Request ID Middleware (FIRST - before CORS)
app.add_middleware(RequestIDMiddleware)

# CORS 設定
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],  # Expose Request ID header
)


# Security Headers Middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Add security headers to all responses"""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

    # CSP: Allow Swagger UI resources from CDN
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "img-src 'self' data: https://fastapi.tiangolo.com; "
        "font-src 'self' https://cdn.jsdelivr.net"
    )
    return response


from starlette.exceptions import HTTPException as StarletteHTTPException

_SAFE_HTTP_ERROR_TEXT_KEYS = ("summary", "field", "type")
_SAFE_HTTP_ERROR_VIOLATION_TEXT_KEYS = (
    "type",
    "name",
    "reason",
    "suggestion",
)
_SAFE_HTTP_ERROR_VIOLATION_NUMBER_KEYS = ("line", "column")


def _sanitize_structured_http_detail(detail: dict[str, Any]) -> dict[str, Any] | None:
    """Allow only the structured error fields we explicitly expose to clients."""
    message = detail.get("message")
    if not isinstance(message, str):
        return None

    sanitized: dict[str, Any] = {"message": message}

    for key in _SAFE_HTTP_ERROR_TEXT_KEYS:
        value = detail.get(key)
        if isinstance(value, str):
            sanitized[key] = value

    violations = detail.get("violations")
    if isinstance(violations, list):
        sanitized_violations = []
        for violation in violations:
            if not isinstance(violation, dict):
                continue

            sanitized_violation: dict[str, Any] = {}
            for key in _SAFE_HTTP_ERROR_VIOLATION_TEXT_KEYS:
                value = violation.get(key)
                if isinstance(value, str):
                    sanitized_violation[key] = value

            for key in _SAFE_HTTP_ERROR_VIOLATION_NUMBER_KEYS:
                if key in violation:
                    value = violation.get(key)
                    if value is None or isinstance(value, int):
                        sanitized_violation[key] = value

            if sanitized_violation:
                sanitized_violations.append(sanitized_violation)

        sanitized["violations"] = sanitized_violations

    return sanitized


# Exception Handlers
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Handle validation errors"""
    errors = []
    for error in exc.errors():
        error_dict = dict(error)
        # Convert bytes to string for JSON serialization
        if isinstance(error_dict.get("input"), bytes):
            error_dict["input"] = error_dict["input"].decode("utf-8", errors="replace")
        errors.append(error_dict)

    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Invalid input data",
                "details": errors,
                "request_id": getattr(request.state, "request_id", None),
            },
        },
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    """Handle HTTP exceptions"""
    detail = exc.detail
    if isinstance(detail, dict):
        # Only preserve structured fields that are explicitly part of our
        # public error contract. Unknown keys are dropped rather than leaked.
        error_detail = _sanitize_structured_http_detail(detail) or {
            "message": "HTTP error",
        }
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "error": {
                    **error_detail,
                    "code": "HTTP_ERROR",
                    "request_id": getattr(request.state, "request_id", None),
                },
            },
        )
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error": {
                "code": "HTTP_ERROR",
                "message": str(detail),
                "request_id": getattr(request.state, "request_id", None),
            },
        },
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle general exceptions"""
    # Log the exception with structured logging
    log_exception(
        exc,
        request_id=getattr(request.state, "request_id", None),
        path=request.url.path,
        method=request.method,
        user_id=getattr(getattr(request.state, "user", None), "id", None),
    )

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "success": False,
            "error": {
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected error occurred",
                "details": str(exc) if settings.debug else None,
                "request_id": getattr(request.state, "request_id", None),
            },
        },
    )


# Health check endpoints
@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "success": True,
        "data": {
            "status": "ok",
            "message": "NetOrch API is running",
            "version": "0.1.0",
        },
    }


@app.get("/health")
async def health():
    """Health check endpoint"""
    return {
        "success": True,
        "data": {"status": "healthy"},
    }


# Register API routers
from app.api import (
    ai,
    audit_logs,
    auth,
    configs,
    credentials,
    devices,
    execution_runs,
    executions,
    groups,
    logs,
    permissions,
    roles,
    schedules,
    scripts,
    solarwinds,
    tasks,
    users,
    websocket,
)

app.include_router(auth.router, prefix="/auth", tags=["Authentication"])
app.include_router(users.router, prefix="/users", tags=["Users"])
app.include_router(roles.router, prefix="/roles", tags=["Roles"])
app.include_router(permissions.router, prefix="/permissions", tags=["Permissions"])
app.include_router(devices.router, prefix="/devices", tags=["Devices"])
app.include_router(groups.router, prefix="/groups", tags=["Device Groups"])
app.include_router(credentials.router, prefix="/credentials", tags=["Credentials"])

app.include_router(tasks.router, prefix="/tasks", tags=["Tasks"])
app.include_router(executions.router, prefix="/executions", tags=["Executions"])
app.include_router(execution_runs.router, prefix="/execution-runs", tags=["Execution Runs"])
app.include_router(audit_logs.router, prefix="/audit-logs", tags=["Audit Logs"])
app.include_router(scripts.router, prefix="/scripts", tags=["Scripts"])
app.include_router(configs.router, tags=["Configs"])
app.include_router(schedules.router, prefix="/schedules", tags=["Schedules"])
app.include_router(logs.router, prefix="/api", tags=["Logs"])
app.include_router(websocket.router, tags=["WebSocket"])
app.include_router(solarwinds.router, prefix="/integrations/solarwinds", tags=["SolarWinds"])
app.include_router(ai.router, prefix="/ai", tags=["AI Assistant"])
