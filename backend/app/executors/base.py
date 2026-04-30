"""
Base classes for task executors
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass
class ExecutionResult:
    """Result of a task execution"""

    status: str  # "completed", "failed", "timeout"
    output: str | None = None
    error: str | None = None
    duration: float | None = None  # seconds
    return_code: int | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    metadata: dict[str, Any] | None = None
    warnings: list[str] | None = None

    def is_success(self) -> bool:
        """Check if execution was successful"""
        return self.status == "completed" and self.return_code == 0


class TaskExecutor(ABC):
    """
    Abstract base class for all task executors.

    Each executor is responsible for executing a specific type of task
    (Ansible playbook, Python script, or IOS command script).
    """

    @abstractmethod
    async def execute(
        self,
        task: Any,  # Task model
        device: Any | None = None,  # Device model
        **kwargs,
    ) -> ExecutionResult:
        """
        Execute the task on the specified device.

        Args:
            task: The task to execute
            device: Optional device to execute on
            **kwargs: Additional execution parameters

        Returns:
            ExecutionResult with status, output, and error information

        Raises:
            ExecutionError: If execution fails
            TimeoutError: If execution exceeds timeout
        """
        pass

    @abstractmethod
    async def validate(self, task: Any) -> bool:
        """
        Validate task before execution.

        Args:
            task: The task to validate

        Returns:
            True if task is valid, False otherwise

        Raises:
            ValidationError: If task validation fails
        """
        pass

    @abstractmethod
    async def cancel(self, execution_id: UUID) -> bool:
        """
        Cancel a running execution.

        Args:
            execution_id: ID of the execution to cancel

        Returns:
            True if cancellation was successful, False otherwise
        """
        pass

    def get_executor_type(self) -> str:
        """Get the type of this executor"""
        return self.__class__.__name__
