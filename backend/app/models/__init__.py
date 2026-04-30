"""
Database models

Import all models here to ensure they are registered with Base.metadata
for Alembic autogenerate to work properly.
"""

# Import all models
from app.models.ai_review import AIReview
from app.models.application_log import ApplicationLog
from app.models.audit_log import AuditLog
from app.models.config_chunk import ConfigChunk
from app.models.credential import Credential, device_credentials, device_excluded_credentials
from app.models.device import Device
from app.models.execution import Execution
from app.models.execution_run import ExecutionRun
from app.models.group import DeviceGroup, device_group_members
from app.models.permission import Permission
from app.models.role import Role, role_permissions, user_roles
from app.models.script import Script
from app.models.session import UserSession
from app.models.site import Site
from app.models.solarwinds_sync_run import SolarWindsSyncRun
from app.models.task import Task, task_dependencies, task_devices, task_groups
from app.models.user import User

__all__ = [
    "AIReview",
    "User",
    "Role",
    "Permission",
    "UserSession",
    "AuditLog",
    "Device",
    "DeviceGroup",
    "Credential",
    "Task",
    "Execution",
    "ExecutionRun",
    "user_roles",
    "role_permissions",
    "device_group_members",
    "device_credentials",
    "device_excluded_credentials",
    "task_devices",
    "task_groups",
    "task_dependencies",
    "Script",
    "ApplicationLog",
    "SolarWindsSyncRun",
    "ConfigChunk",
    "Site",
]
