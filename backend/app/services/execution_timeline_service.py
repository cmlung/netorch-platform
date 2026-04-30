"""
Execution timeline logging service.

Provides a single, consistent entry point for timeline events so execution
troubleshooting can rely on application_logs only.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.core.execution_timeline import sanitize_timeline_extra
from app.services.log_service import LogService


class ExecutionTimelineService:
    """Service for writing sequenced execution timeline logs."""

    def __init__(
        self,
        log_service: LogService,
        execution_id: str,
        task_id: str,
        correlation_id: str | None = None,
        user_id: str | None = None,
        device_id: str | None = None,
        attempt: int = 1,
        worker_hostname: str | None = None,
    ):
        self.log_service = log_service
        self.execution_id = execution_id
        self.task_id = task_id
        self.correlation_id = correlation_id
        self.user_id = user_id
        self.device_id = device_id
        self.attempt = attempt
        self.worker_hostname = worker_hostname
        self.sequence = 0

    async def log_info(
        self,
        event: str,
        phase: str,
        extra: dict[str, Any] | None = None,
        message: str | None = None,
    ) -> None:
        await self._log(level="INFO", event=event, phase=phase, extra=extra, message=message)

    async def log_warning(
        self,
        event: str,
        phase: str,
        extra: dict[str, Any] | None = None,
        message: str | None = None,
    ) -> None:
        await self._log(level="WARN", event=event, phase=phase, extra=extra, message=message)

    async def log_error(
        self,
        event: str,
        phase: str,
        extra: dict[str, Any] | None = None,
        message: str | None = None,
        error_type: str | None = None,
        error_message: str | None = None,
    ) -> None:
        await self._log(
            level="ERROR",
            event=event,
            phase=phase,
            extra=extra,
            message=message,
            error_type=error_type,
            error_message=error_message,
        )

    async def _log(
        self,
        *,
        level: str,
        event: str,
        phase: str,
        extra: dict[str, Any] | None,
        message: str | None,
        error_type: str | None = None,
        error_message: str | None = None,
    ) -> None:
        self.sequence += 1
        safe_extra = sanitize_timeline_extra(extra or {})
        safe_extra.update(
            {
                "phase": phase,
                "sequence": self.sequence,
                "attempt": self.attempt,
                "worker_hostname": self.worker_hostname,
                "event_timestamp": datetime.now(UTC).isoformat(),
            }
        )

        payload = {
            "level": level,
            "event": event,
            "message": message,
            "task_id": self.task_id,
            "execution_id": self.execution_id,
            "correlation_id": self.correlation_id,
            "user_id": self.user_id,
            "device_id": self.device_id,
            "error_type": error_type,
            "error_message": error_message,
            "extra": safe_extra,
        }

        await self.log_service.create_logs_batch([payload])
