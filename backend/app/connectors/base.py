"""
Device Connector Base Classes

This module defines the abstract base class for all device connectors.
Device connectors provide a unified interface for connecting to and
interacting with various network devices.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass
class ConnectionTestResult:
    """Result of a connection test."""

    success: bool
    latency_ms: float | None = None
    device_info: dict[str, Any] | None = None
    error_message: str | None = None
    warnings: list[str] = field(default_factory=list)


class DeviceConnector(ABC):
    """
    Abstract base class for device-specific connectors.

    All device connectors must implement this interface to provide
    consistent connection and command execution capabilities across
    different device types and vendors.
    """

    def __init__(self):
        """Initialize the connector."""
        self.connection = None
        self.is_connected = False
        # Device context for logging
        self.device_id: str | None = None
        self.device_name: str | None = None

    @abstractmethod
    async def connect(self, device: Any, credential: Any) -> bool:
        """
        Establish connection to the device.

        Args:
            device: Device model instance containing connection details
            credential: Credential model instance with authentication info

        Returns:
            bool: True if connection successful, False otherwise

        Raises:
            ConnectionError: If connection fails
        """
        pass

    @abstractmethod
    async def disconnect(self) -> None:
        """
        Close connection to the device.

        Should gracefully close any open connections and clean up resources.
        """
        pass

    @abstractmethod
    async def execute_command(self, command: str) -> str:
        """
        Execute a command on the device.

        Args:
            command: Command string to execute

        Returns:
            str: Command output

        Raises:
            ConnectionError: If not connected to device
            CommandExecutionError: If command execution fails
        """
        pass

    @abstractmethod
    async def test_connection(self, device: Any, credential: Any) -> ConnectionTestResult:
        """
        Test if connection to device is possible.

        This method should attempt to connect and immediately disconnect
        to verify that the device is reachable and credentials are valid.

        Args:
            device: Device model instance
            credential: Credential model instance

        Returns:
            ConnectionTestResult: Detailed result of the connection test
        """
        pass

    @abstractmethod
    async def get_device_info(self) -> dict[str, Any]:
        """
        Get device information.

        Retrieves basic device information such as hostname, model,
        version, serial number, etc.

        Returns:
            dict: Device information

        Raises:
            ConnectionError: If not connected to device
        """
        pass

    @abstractmethod
    async def get_config(self) -> str:
        """
        Get device configuration.

        Retrieves the running configuration from the device.

        Returns:
            str: Configuration content

        Raises:
            ConnectionError: If not connected to device
            CommandExecutionError: If command execution fails
        """
        pass

    async def __aenter__(self):
        """Context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - ensure connection is closed."""
        if self.is_connected:
            await self.disconnect()


class ConnectionError(Exception):
    """Raised when device connection fails."""

    pass


class CommandExecutionError(Exception):
    """Raised when command execution fails."""

    pass


class DeviceNotSupportedError(Exception):
    """Raised when device type is not supported."""

    pass


@runtime_checkable
class ConfigBackupProtocol(Protocol):
    """Protocol for config-backup-only connectors (e.g., CVaaS)."""

    async def connect(self, device: Any, credential: Any) -> bool: ...

    async def disconnect(self) -> None: ...

    async def get_config(self) -> str: ...

    async def test_connection(self, device: Any, credential: Any) -> ConnectionTestResult: ...

    async def __aenter__(self): ...

    async def __aexit__(self, exc_type, exc_val, exc_tb): ...
