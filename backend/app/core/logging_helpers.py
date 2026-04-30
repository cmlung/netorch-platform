"""
Logging helpers for structured logging

Provides reusable functions for common logging patterns with consistent context.
"""

import traceback
from typing import Any

from app.core.logging import logger


def log_task_execution(
    event: str,
    task_id: str,
    task_name: str,
    execution_id: str | None = None,
    user_id: str | None = None,
    level: str = "info",
    **extra: Any,
) -> None:
    """記錄任務執行事件

    Args:
        event: Event name (e.g., "task_execution_started")
        task_id: Task UUID
        task_name: Task name
        execution_id: Execution UUID (optional)
        user_id: User UUID (optional)
        level: Log level (info, warning, error)
        **extra: Additional context
    """
    log_func = getattr(logger, level)
    log_func(
        event,
        task_id=task_id,
        task_name=task_name,
        execution_id=execution_id,
        user_id=user_id,
        **extra,
    )


def log_websocket_event(
    event: str, user: str, resource_id: str, resource_type: str, **extra: Any
) -> None:
    """記錄 WebSocket 事件

    Args:
        event: Event name (e.g., "websocket_connected")
        user: Username
        resource_id: Resource UUID
        resource_type: Resource type (task, execution, etc.)
        **extra: Additional context
    """
    logger.info(event, user=user, resource_id=resource_id, resource_type=resource_type, **extra)


def log_device_operation(
    event: str,
    device_id: str,
    device_name: str,
    operation: str,
    user_id: str | None = None,
    level: str = "info",
    **extra: Any,
) -> None:
    """記錄設備操作

    Args:
        event: Event name (e.g., "device_connection_started")
        device_id: Device UUID
        device_name: Device hostname
        operation: Operation type (connect, execute, backup, etc.)
        user_id: User UUID (optional)
        level: Log level
        **extra: Additional context
    """
    log_func = getattr(logger, level)
    log_func(
        event,
        device_id=device_id,
        device_name=device_name,
        operation=operation,
        user_id=user_id,
        **extra,
    )


def log_error_with_context(event: str, error: Exception, **context: Any) -> None:
    """記錄錯誤並包含完整 context

    Args:
        event: Event name (e.g., "task_execution_failed")
        error: Exception object
        **context: Additional context (task_id, user_id, etc.)
    """
    logger.error(
        event,
        error_type=type(error).__name__,
        error_message=str(error),
        stack_trace=traceback.format_exc(),
        **context,
    )


def log_connector_event(
    event: str, level: str = "info", error: Exception | None = None, **context: Any
) -> None:
    """記錄 connector 事件

    Args:
        event: Event name (e.g., "cisco_device_connected")
        level: Log level (debug, info, warning, error)
        error: Exception object (optional, for error level)
        **context: Additional context (hostname, command, etc.)
    """
    log_func = getattr(logger, level)
    if error and level == "error":
        log_func(
            event,
            error_type=type(error).__name__,
            error_message=str(error),
            stack_trace=traceback.format_exc(),
            **context,
        )
    else:
        log_func(event, **context)
