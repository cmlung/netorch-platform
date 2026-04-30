"""
Task model for automation task management
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.credential import Credential
    from app.models.device import Device
    from app.models.execution import Execution
    from app.models.group import DeviceGroup
    from app.models.script import Script, ScriptVersion
    from app.models.user import User


# Association table for Task-Device many-to-many relationship
task_devices = Table(
    "task_devices",
    Base.metadata,
    Column("task_id", ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("device_id", ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True),
)


# Association table for Task-DeviceGroup many-to-many relationship
task_groups = Table(
    "task_groups",
    Base.metadata,
    Column("task_id", ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("group_id", ForeignKey("device_groups.id", ondelete="CASCADE"), primary_key=True),
)


# Association table for Task dependencies (self-referential many-to-many)
task_dependencies = Table(
    "task_dependencies",
    Base.metadata,
    Column("task_id", ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("prerequisite_id", ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
)


class Task(Base):
    """
    Task model for managing automation tasks.

    Attributes:
        id: Unique identifier (UUID)
        name: Task name
        task_type: Type of task (ansible, python, ios_command)
        script_content: The script or playbook content
        parameters: JSON field for task parameters
        timeout: Execution timeout in seconds
        retry_policy: JSON field for retry configuration
        rollback_script: Optional rollback script content
        created_by: User ID who created the task
        created_at: Timestamp when task was created
        updated_at: Timestamp when task was last updated

    Relationships:
        devices: Many-to-many relationship with Device
        groups: Many-to-many relationship with DeviceGroup
        executions: One-to-many relationship with Execution
        dependencies: Many-to-many self-referential relationship for task dependencies
        creator: Many-to-one relationship with User (created_by)

    Note: template and schedule relationships will be added in Stage 5
    """

    __tablename__ = "tasks"

    # Primary key
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    # Task identification
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    task_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True, comment="Task type: ansible, python, ios_command"
    )

    # Task content
    script_content: Mapped[str] = mapped_column(
        Text, nullable=False, comment="The script or playbook content"
    )

    # Task configuration
    parameters: Mapped[dict | None] = mapped_column(
        JSON, nullable=True, comment="Task parameters as key-value pairs"
    )

    timeout: Mapped[int] = mapped_column(
        Integer, default=3600, nullable=False, comment="Execution timeout in seconds"
    )

    retry_policy: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
        comment=(
            "Retry configuration: "
            "max_retries, interval, backoff_factor, max_interval, retry_on"
        ),
    )

    rollback_script: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="Optional rollback script content"
    )

    # Script Library reference
    script_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("scripts.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Reference to a script in the library",
    )

    # Task ownership
    created_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Default Credential (Optional)
    credential_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("credentials.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Default credential for this task (e.g., for service tasks)",
    )

    # Target device type filter
    target_device_types: Mapped[list[str] | None] = mapped_column(
        JSON,
        nullable=True,
        default=None,
        comment="Device type filter for execution targets; NULL = no filter",
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    devices: Mapped[list[Device]] = relationship(
        "Device",
        secondary=task_devices,
        back_populates="tasks",
        lazy="raise_on_sql",
    )

    groups: Mapped[list[DeviceGroup]] = relationship(
        "DeviceGroup",
        secondary=task_groups,
        back_populates="tasks",
        lazy="raise_on_sql",
    )

    executions: Mapped[list[Execution]] = relationship(
        "Execution", back_populates="task", cascade="all, delete-orphan", lazy="raise_on_sql"
    )

    # Self-referential many-to-many for task dependencies
    dependencies: Mapped[list[Task]] = relationship(
        "Task",
        secondary=task_dependencies,
        primaryjoin=id == task_dependencies.c.task_id,
        secondaryjoin=id == task_dependencies.c.prerequisite_id,
        backref="dependent_tasks",
        lazy="raise_on_sql",
    )

    creator: Mapped[User] = relationship("User", foreign_keys=[created_by], lazy="raise_on_sql")

    script: Mapped[Script | None] = relationship(
        "Script", foreign_keys=[script_id], back_populates="tasks", lazy="raise_on_sql"
    )

    versions: Mapped[list[TaskVersion]] = relationship(
        "TaskVersion", back_populates="task", cascade="all, delete-orphan", lazy="raise_on_sql"
    )

    credential: Mapped[Credential | None] = relationship(
        "Credential", foreign_keys=[credential_id], lazy="raise_on_sql"
    )

    schedules: Mapped[list[Schedule]] = relationship(
        "Schedule", back_populates="task", cascade="all, delete-orphan", lazy="raise_on_sql"
    )

    def __repr__(self) -> str:
        return f"<Task(id={self.id}, name={self.name}, type={self.task_type})>"


class TaskVersion(Base):
    """
    TaskVersion model for tracking task configuration history.

    Attributes:
        id: Unique identifier (UUID)
        task_id: Foreign key to Task
        version_number: Version number (incrementing)
        configuration: Snapshot of task configuration
        script_version_id: Optional link to specific script version
        created_by: User ID who created this version
        created_at: Timestamp when version was created
    """

    __tablename__ = "task_versions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    task_id: Mapped[UUID] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )

    version_number: Mapped[int] = mapped_column(Integer, nullable=False)

    configuration: Mapped[dict] = mapped_column(
        JSON, nullable=False, comment="Snapshot of task configuration"
    )

    script_version_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("script_versions.id", ondelete="SET NULL"), nullable=True, index=True
    )

    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    task: Mapped[Task] = relationship("Task", back_populates="versions", lazy="raise_on_sql")

    script_version: Mapped[ScriptVersion | None] = relationship(
        "ScriptVersion", lazy="raise_on_sql"
    )

    creator: Mapped[User] = relationship("User", foreign_keys=[created_by], lazy="raise_on_sql")

    def __repr__(self) -> str:
        return f"<TaskVersion(task_id={self.task_id}, version={self.version_number})>"


class Schedule(Base):
    """
    Schedule model for automated task execution.

    Attributes:
        id: Unique identifier
        task_id: Foreign key to Task
        name: Schedule name
        cron_expression: Cron expression for scheduling
        is_active: Whether schedule is active
        last_run_at: Timestamp of last execution
        next_run_at: Timestamp of next scheduled execution
        created_by: User ID who created the schedule
    """

    __tablename__ = "schedules"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4, index=True)

    task_id: Mapped[UUID] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False)

    cron_expression: Mapped[str] = mapped_column(
        String(100), nullable=False, comment="Cron expression (e.g., '0 0 * * *')"
    )

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    task: Mapped[Task] = relationship("Task", back_populates="schedules", lazy="raise_on_sql")

    creator: Mapped[User] = relationship("User", foreign_keys=[created_by], lazy="raise_on_sql")

    def __repr__(self) -> str:
        return f"<Schedule(id={self.id}, name={self.name}, cron={self.cron_expression})>"
