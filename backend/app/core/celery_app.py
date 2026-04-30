"""
Celery Application Configuration

Configures Celery for asynchronous task execution with Redis as broker and backend.
"""

import os

# ========================================================
# 企業隱私保護：強制 Hugging Face Hub 完全離線模式
# 必須在任何 HuggingFace/Transformers import 之前設置
# 這阻止所有 HF API 請求（包括 metadata、版本檢查等）
# ========================================================
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import socket
import sys

from celery import Celery
from celery.schedules import crontab

from app.core.logging import logger

from .config import settings

# TCP keepalive socket 常數（macOS 和 Linux 使用不同值）
_keepalive_options: dict[int, int] = {}
if sys.platform == "linux":
    _keepalive_options = {
        socket.TCP_KEEPIDLE: 60,   # 閒置 60 秒後開始探測
        socket.TCP_KEEPINTVL: 10,  # 每 10 秒探測一次
        socket.TCP_KEEPCNT: 3,     # 連續 3 次失敗視為斷線
    }
elif sys.platform == "darwin":
    _keepalive_options = {
        socket.TCP_KEEPALIVE: 60,  # macOS: 閒置 60 秒後開始探測
        socket.TCP_KEEPINTVL: 10,
        socket.TCP_KEEPCNT: 3,
    }

# Create Celery application instance
celery_app = Celery(
    "netorch",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=[
        "app.tasks.execution_tasks",
        "app.tasks.config_tasks",
        "app.tasks.embedding_tasks",
        "app.tasks.scheduler_tasks",
        "app.tasks.solarwinds_tasks",
        "app.tasks.agent_tasks",
    ],  # Auto-discover tasks
)

# Configure Celery
celery_app.conf.update(
    # Task serialization
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    # Result backend settings
    result_expires=3600 * 24,  # Results expire after 24 hours
    # Task execution settings
    task_track_started=True,  # Track when tasks start
    task_time_limit=3600 * 2,  # Hard time limit: 2 hours
    task_soft_time_limit=3600,  # Soft time limit: 1 hour
    task_acks_late=True,  # Acknowledge tasks after completion
    worker_cancel_long_running_tasks_on_connection_loss=True,  # Cancel tasks on connection loss
    worker_prefetch_multiplier=1,  # Fetch one task at a time
    # Retry settings
    task_default_retry_delay=60,  # Retry after 60 seconds
    task_max_retries=0,  # Default: no retry unless explicitly set in task
    # Worker settings
    worker_max_tasks_per_child=1000,  # Restart worker after 1000 tasks
    worker_disable_rate_limits=False,
    # Timezone
    timezone="UTC",
    enable_utc=True,
    # Beat schedule (for scheduled tasks)
    beat_schedule={
        # Check for due schedules every minute
        "check-due-schedules": {
            "task": "app.tasks.scheduler_tasks.check_due_schedules",
            "schedule": crontab(minute="*"),  # Run every minute
        },
        # Example: Clean up old executions every day at midnight
        "cleanup-old-executions": {
            "task": "app.tasks.execution_tasks.cleanup_old_executions",
            "schedule": crontab(hour=0, minute=0),
        },
    },
    # Broker settings
    broker_connection_retry_on_startup=True,
    broker_connection_retry=True,
    broker_connection_max_retries=10,
    broker_heartbeat=60,  # 每 60 秒偵測 broker 連線是否存活
    broker_transport_options={
        "visibility_timeout": 3600,
        # Kombu 重連 backoff 參數
        "interval_start": 0.1,
        "interval_step": 0.2,
        "interval_max": 3.0,
        # TCP keepalive — 讓 OS 主動偵測死掉的 TCP 連線
        "socket_keepalive": True,
        "socket_keepalive_options": _keepalive_options or {},
        # 閒置連線每 30 秒 PING 探活（Kombu Redis Transport 原生支援）
        "health_check_interval": 30,
        "retry_on_timeout": True,
    },
    # Redis socket 設定 — 適用於 broker 和 result backend
    redis_socket_timeout=120.0,
    redis_socket_connect_timeout=30.0,
    redis_socket_keepalive=True,
    redis_retry_on_timeout=True,
    # Result backend settings
    result_backend_max_retries=10,
    result_backend_retry_on_timeout=True,
    result_backend_transport_options={
        "socket_keepalive": True,
    },
)


# Task routes
# - config backup → dedicated queue for higher concurrency (prefork, many SSH workers)
# - embedding → dedicated solo-pool queue; MPS/Metal is fork-unsafe, so it must NOT run
#   on a prefork worker (forked children SIGABRT on MPS init, bug found 2026-04-28)
celery_app.conf.task_routes = {
    "app.tasks.config_tasks.backup_device_config": {"queue": "config_backup"},
    "app.tasks.embedding_tasks.index_device_config": {"queue": "embedding"},
}


# Optional: Configure Celery to use custom task base class
# This can be used to add common functionality to all tasks
class BaseTask(celery_app.Task):
    """Base task class with common functionality"""

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """Called when task fails"""
        # Log failure
        logger.error(
            "celery_task_failed",
            task_id=task_id,
            error_type=type(exc).__name__,
            error_message=str(exc),
            exc_info=True,
        )
        super().on_failure(exc, task_id, args, kwargs, einfo)

    def on_retry(self, exc, task_id, args, kwargs, einfo):
        """Called when task is retried"""
        # Log retry
        logger.warning(
            "celery_task_retrying",
            task_id=task_id,
            error_type=type(exc).__name__,
            error_message=str(exc),
        )
        super().on_retry(exc, task_id, args, kwargs, einfo)

    def on_success(self, retval, task_id, args, kwargs):
        """Called when task succeeds"""
        # Log success
        logger.info("celery_task_succeeded", task_id=task_id)
        super().on_success(retval, task_id, args, kwargs)


# Set the base task class
celery_app.Task = BaseTask


# Export celery_app for use in other modules
__all__ = ["celery_app"]
