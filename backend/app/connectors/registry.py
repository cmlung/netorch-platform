"""
Device Connector Registry

This module provides a registry for managing device connectors.
It allows registration of new connector types and retrieval of
appropriate connectors based on device type.
"""

from app.connectors.base import DeviceConnector, DeviceNotSupportedError
from app.core.logging_helpers import log_connector_event


class ConnectorRegistry:
    """
    Registry for device connectors.

    This class maintains a mapping of device types to their corresponding
    connector classes. It provides methods to register new connectors and
    retrieve connectors for specific device types.

    Example:
        # Register a new connector
        ConnectorRegistry.register("cisco", CiscoConnector)

        # Get a connector instance
        connector = ConnectorRegistry.get_connector("cisco")
    """

    # Class-level dictionary to store connector mappings
    _connectors: dict[str, type[DeviceConnector]] = {}
    _default_registration_enabled = True

    @classmethod
    def _default_connector_registrations(cls) -> dict[str, type[DeviceConnector]]:
        from app.connectors.arista_connector import AristaConnector
        from app.connectors.arista_ssh_connector import AristaSSHConnector
        from app.connectors.bind_connector import BINDConnector
        from app.connectors.cisco_connector import CiscoConnector
        from app.connectors.infoblox_connector import InfobloxConnector
        from app.connectors.meraki_connector import MerakiConnector
        from app.connectors.solarwinds_connector import SolarWindsConnector

        return {
            "cisco": CiscoConnector,
            "arista": AristaSSHConnector,
            "arista_eapi": AristaConnector,
            "meraki": MerakiConnector,
            "infoblox": InfobloxConnector,
            "solarwinds": SolarWindsConnector,
            "bind": BINDConnector,
        }

    @classmethod
    def _ensure_registered(cls) -> None:
        """Lazy-load connector registrations to avoid import-order coupling."""
        if not cls._default_registration_enabled:
            return

        for device_type, connector_class in cls._default_connector_registrations().items():
            if device_type not in cls._connectors:
                cls.register(device_type, connector_class)

    @classmethod
    def register(cls, device_type: str, connector_class: type[DeviceConnector]) -> None:
        """
        Register a new device connector.

        Args:
            device_type: Device type identifier (e.g., "cisco", "arista", "meraki")
            connector_class: Connector class that implements DeviceConnector interface

        Raises:
            TypeError: If connector_class doesn't inherit from DeviceConnector
            ValueError: If device_type is empty or None

        Example:
            ConnectorRegistry.register("cisco", CiscoConnector)
        """
        if not device_type:
            raise ValueError("Device type cannot be empty or None")

        if not issubclass(connector_class, DeviceConnector):
            raise TypeError(
                f"Connector class must inherit from DeviceConnector, got {connector_class.__name__}"
            )

        # Check if already registered
        if device_type in cls._connectors:
            log_connector_event(
                "connector_overwriting",
                level="warning",
                device_type=device_type,
                old_connector=cls._connectors[device_type].__name__,
                new_connector=connector_class.__name__,
            )

        cls._connectors[device_type] = connector_class
        log_connector_event(
            "connector_registered", connector_name=connector_class.__name__, device_type=device_type
        )

    @classmethod
    def get_connector(cls, device_type: str) -> DeviceConnector:
        """
        Get a connector instance for the specified device type.

        Args:
            device_type: Device type identifier

        Returns:
            DeviceConnector: New instance of the appropriate connector

        Raises:
            DeviceNotSupportedError: If no connector found for device type
            ValueError: If device_type is empty or None

        Example:
            connector = ConnectorRegistry.get_connector("cisco")
            await connector.connect(device, credential)
        """
        if not device_type:
            raise ValueError("Device type cannot be empty or None")

        cls._ensure_registered()
        connector_class = cls._connectors.get(device_type)

        if not connector_class:
            available_types = ", ".join(cls._connectors.keys()) if cls._connectors else "none"
            raise DeviceNotSupportedError(
                f"No connector found for device type: '{device_type}'. "
                f"Available types: {available_types}"
            )

        log_connector_event("connector_instance_creating", level="debug", device_type=device_type)
        return connector_class()

    @classmethod
    def unregister(cls, device_type: str) -> bool:
        """
        Unregister a device connector.

        Args:
            device_type: Device type identifier to unregister

        Returns:
            bool: True if connector was unregistered, False if not found

        Example:
            ConnectorRegistry.unregister("cisco")
        """
        if device_type in cls._connectors:
            connector_class = cls._connectors.pop(device_type)
            log_connector_event(
                "connector_unregistered",
                connector_name=connector_class.__name__,
                device_type=device_type,
            )
            return True
        return False

    @classmethod
    def list_supported_types(cls) -> list[str]:
        """
        Get list of all supported device types.

        Returns:
            list: List of registered device type identifiers

        Example:
            types = ConnectorRegistry.list_supported_types()
            print(f"Supported devices: {', '.join(types)}")
        """
        cls._ensure_registered()
        return list(cls._connectors.keys())

    @classmethod
    def is_supported(cls, device_type: str) -> bool:
        """
        Check if a device type is supported.

        Args:
            device_type: Device type identifier to check

        Returns:
            bool: True if device type is supported, False otherwise

        Example:
            if ConnectorRegistry.is_supported("cisco"):
                connector = ConnectorRegistry.get_connector("cisco")
        """
        cls._ensure_registered()
        return device_type in cls._connectors

    @classmethod
    def clear(cls, *, disable_default_registration: bool = True) -> None:
        """
        Clear all registered connectors.

        This is primarily useful for testing purposes.

        Args:
            disable_default_registration: When True, also disable lazy
                auto-registration of default connectors after clearing.

        Warning:
            This will remove all registered connectors. Use with caution.
        """
        cls._connectors.clear()
        cls._default_registration_enabled = not disable_default_registration
        log_connector_event("connectors_cleared", level="warning")

    @classmethod
    def get_connector_class(cls, device_type: str) -> type[DeviceConnector] | None:
        """
        Get the connector class (not instance) for a device type.

        Args:
            device_type: Device type identifier

        Returns:
            Type[DeviceConnector] or None: Connector class if found, None otherwise

        Example:
            connector_class = ConnectorRegistry.get_connector_class("cisco")
            if connector_class:
                print(f"Connector class: {connector_class.__name__}")
        """
        cls._ensure_registered()
        return cls._connectors.get(device_type)
