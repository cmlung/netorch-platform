"""
Execution timeline event definitions and sanitization helpers.

This module defines the canonical event names for execution observability and
shared helpers for consistent/safe logging payloads.
"""

from __future__ import annotations

from typing import Any

TIMELINE_EVENTS = [
    "task_execution_started",
    "execution_context_loaded",
    "execution_auth_profile_selected",
    "execution_device_login_started",
    "execution_device_login_succeeded",
    "execution_device_login_failed",
    "execution_device_login_unreachable",
    "pre_config_capture_started",
    "pre_config_capture_completed",
    "pre_config_capture_failed",
    "script_execution_started",
    "script_execution_completed",
    "script_execution_failed",
    "script_output_chunk",
    "post_config_capture_started",
    "post_config_capture_completed",
    "post_config_capture_failed",
    "config_diff_started",
    "config_diff_completed",
    "config_diff_failed",
    "execution_status_persist_started",
    "execution_status_persist_completed",
    "execution_status_persist_failed",
    "celery_task_dispatched",
    "celery_task_started",
    "celery_task_retry_scheduled",
    "celery_task_revoked",
    "celery_task_finished",
    "task_execution_completed",
    "task_execution_failed",
]

TIMELINE_REQUIRED_CONTEXT = {
    "execution_id",
    "task_id",
    "correlation_id",
    "phase",
    "sequence",
    "attempt",
}

SENSITIVE_KEYS = {
    "password",
    "token",
    "secret",
    "api_key",
    "ssh_key",
    "credential_password",
    "encrypted_password",
    "encrypted_api_token",
    "encrypted_ssh_key",
}


def sanitize_timeline_extra(extra: dict[str, Any]) -> dict[str, Any]:
    """Remove sensitive fields from timeline extra payload."""
    sanitized: dict[str, Any] = {}
    for key, value in extra.items():
        lowered = key.lower()
        if lowered in SENSITIVE_KEYS or any(part in lowered for part in SENSITIVE_KEYS):
            continue
        sanitized[key] = value
    return sanitized
