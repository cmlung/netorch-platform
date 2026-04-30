"""
Structured logging configuration using structlog
"""

import logging
import logging.handlers
import sys
import traceback
from pathlib import Path
from typing import Any

import structlog
from structlog.types import EventDict, WrappedLogger

from app.core.config import settings


def add_app_context(logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
    """Add application context to log entries"""
    event_dict["app"] = "netorch"
    return event_dict


# Configure structlog
structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        add_app_context,
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

# Setup log file
log_dir = Path("/var/log/netorch")
if not log_dir.exists():
    log_dir = Path("logs")
log_dir.mkdir(exist_ok=True, parents=True)
log_file = log_dir / "app.log"

# Configure standard library logging with both file and console handlers
root_logger = logging.getLogger()
root_logger.setLevel(logging.DEBUG if settings.debug else logging.INFO)

# Remove existing handlers
root_logger.handlers.clear()

# Console handler (stdout)
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setFormatter(logging.Formatter("%(message)s"))
root_logger.addHandler(console_handler)

# File handler with rotation
file_handler = logging.handlers.RotatingFileHandler(
    log_file,
    maxBytes=10 * 1024 * 1024,  # 10MB
    backupCount=5,
)
file_handler.setFormatter(logging.Formatter("%(message)s"))
root_logger.addHandler(file_handler)

# Get structured logger
logger = structlog.get_logger()


def log_exception(exc: Exception, **context: Any) -> None:
    """
    Log exception with full context

    Args:
        exc: Exception to log
        **context: Additional context to include in log
    """
    logger.error(
        "exception",
        exception_type=type(exc).__name__,
        exception_message=str(exc),
        stack_trace=traceback.format_exc(),
        **context,
    )
