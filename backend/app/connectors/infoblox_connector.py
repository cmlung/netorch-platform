"""
Infoblox Device Connector

This module provides a connector for Infoblox IPAM/DNS/DHCP appliances
using the WAPI (Web API) via the infoblox-client library.
"""

import asyncio
from typing import Any

from infoblox_client import connector

from app.connectors.base import (
    CommandExecutionError,
    ConnectionTestResult,
    DeviceConnector,
)
from app.connectors.base import (
    ConnectionError as ConnectorConnectionError,
)
from app.core.logging_helpers import log_connector_event
from app.services.encryption_service import encryption_service


class InfobloxConnector(DeviceConnector):
    """
    Connector for Infoblox appliances using WAPI.

    Supports Infoblox NIOS devices for IPAM, DNS, and DHCP management.
    Uses infoblox-client library for WAPI connections.

    Example:
        connector = InfobloxConnector()
        await connector.connect(device, credential)
        info = await connector.get_device_info()
        await connector.disconnect()
    """

    def __init__(self):
        """Initialize Infoblox connector."""
        super().__init__()
        self.connection: connector.Connector | None = None
        self.wapi_version: str = "2.11"  # Default WAPI version

    async def connect(self, device: Any, credential: Any) -> bool:
        """
        Establish connection to Infoblox WAPI.

        Args:
            device: Device model instance with hostname, ip_address, metadata
            credential: Credential model instance with username and password

        Returns:
            bool: True if connection successful

        Raises:
            ConnectorConnectionError: If connection fails
        """
        try:
            # Get connection parameters from device metadata
            metadata = device.device_metadata or {}
            self.wapi_version = metadata.get("wapi_version", "2.11")
            use_https = metadata.get("use_https", True)
            verify_ssl = metadata.get("verify_ssl", False)
            metadata.get("port", 443 if use_https else 80)

            log_connector_event(
                "infoblox_connecting",
                hostname=device.hostname,
                ip_address=device.ip_address,
                wapi_version=self.wapi_version,
            )

            # Decrypt password from encrypted_password field
            password = None
            if credential.encrypted_password:
                try:
                    password = encryption_service.decrypt(credential.encrypted_password)
                except Exception as e:
                    log_connector_event("password_decryption_failed", level="error", error=e)
                    raise ConnectorConnectionError(f"Failed to decrypt credential password: {e}")

            # Create connector options
            opts = {
                "host": device.ip_address,
                "username": credential.username,
                "password": password,
                "wapi_version": self.wapi_version,
                "max_retries": 3,
                "http_request_timeout": 30,
                "max_results": None,
                "ssl_verify": verify_ssl,
                "log_api_calls_as_info": False,
                "paging": True,
            }

            # Create connection in thread pool
            loop = asyncio.get_event_loop()

            def _create_connection():
                conn = connector.Connector(opts)
                # Test connection by getting grid info
                conn.get_object("grid")
                return conn

            self.connection = await loop.run_in_executor(None, _create_connection)

            self.is_connected = True
            log_connector_event("infoblox_connected", hostname=device.hostname)
            return True

        except Exception as e:
            log_connector_event(
                "infoblox_connection_failed", level="error", error=e, hostname=device.hostname
            )
            raise ConnectorConnectionError(f"Connection failed: {e}")

    async def disconnect(self) -> None:
        """
        Close connection to Infoblox WAPI.

        WAPI is stateless HTTP(S), so this mainly cleans up resources.
        """
        if self.connection:
            try:
                log_connector_event("Disconnecting from Infoblox device", level="debug")
                self.connection = None
                self.is_connected = False
                log_connector_event("Successfully disconnected from Infoblox device")
            except Exception as e:
                log_connector_event("infoblox_disconnect_error", level="error", error=e)
                self.is_connected = False
                self.connection = None

    async def execute_command(self, command: str) -> str:
        """
        Execute a command on Infoblox device.

        Note: Infoblox uses WAPI, not CLI commands.
        This method provides limited command mapping for compatibility.

        Args:
            command: Command string (limited support)

        Returns:
            str: Command result

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If command not supported
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to Infoblox device")

        command_lower = command.lower().strip()

        try:
            if command_lower in ["show version", "get version", "show info"]:
                info = await self.get_device_info()
                return str(info)

            else:
                raise CommandExecutionError(
                    f"Command '{command}' not supported. "
                    "Infoblox uses WAPI, not CLI commands. Use specific API methods."
                )

        except Exception as e:
            log_connector_event("infoblox_command_execution_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to execute command '{command}': {e}")

    async def test_connection(self, device: Any, credential: Any) -> ConnectionTestResult:
        """
        Test if connection to Infoblox is possible.

        Args:
            device: Device model instance
            credential: Credential model instance

        Returns:
            ConnectionTestResult: Detailed result of the connection test
        """
        import time

        start_time = time.time()
        try:
            await self.connect(device, credential)

            # Get device info while connected
            device_info = await self.get_device_info()

            await self.disconnect()

            end_time = time.time()
            latency_ms = (end_time - start_time) * 1000

            return ConnectionTestResult(
                success=True, latency_ms=latency_ms, device_info=device_info, warnings=[]
            )
        except Exception as e:
            log_connector_event(
                "infoblox_connection_test_failed",
                level="warning",
                hostname=device.hostname,
                error_type=type(e).__name__,
                error_message=str(e),
            )
            return ConnectionTestResult(success=False, error_message=str(e), warnings=[])

    async def get_device_info(self) -> dict[str, Any]:
        """
        Get device information from Infoblox.

        Retrieves grid and member information.

        Returns:
            dict: Device information

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve device info
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to Infoblox device")

        try:
            log_connector_event("Retrieving Infoblox device information", level="debug")

            loop = asyncio.get_event_loop()

            # Get grid information
            def _get_grid():
                grid = self.connection.get_object("grid")
                return grid[0] if grid else {}

            grid_info = await loop.run_in_executor(None, _get_grid)

            # Get member information
            def _get_members():
                members = self.connection.get_object("member")
                return members

            members_info = await loop.run_in_executor(None, _get_members)

            device_info = {
                "grid": grid_info,
                "members": members_info,
                "wapi_version": self.wapi_version,
                "member_count": len(members_info) if members_info else 0,
            }

            log_connector_event("Successfully retrieved Infoblox device information")
            return device_info

        except Exception as e:
            log_connector_event("infoblox_device_info_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve device information: {e}")

    async def get_config(self) -> str:
        """
        Get Infoblox configuration.

        Returns:
            str: Configuration as JSON string

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve config
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to Infoblox device")

        try:
            log_connector_event("Retrieving Infoblox configuration", level="debug")
            device_info = await self.get_device_info()
            import json

            return json.dumps(device_info, indent=2)
        except Exception as e:
            log_connector_event("infoblox_config_retrieval_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve configuration: {e}")

    async def get_networks(self) -> list[dict[str, Any]]:
        """
        Get all networks from Infoblox.

        Returns:
            list: List of network objects

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve networks
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to Infoblox device")

        try:
            log_connector_event("Retrieving networks from Infoblox", level="debug")

            loop = asyncio.get_event_loop()

            def _get_networks():
                return self.connection.get_object("network")

            networks = await loop.run_in_executor(None, _get_networks)

            log_connector_event(
                "infoblox_networks_retrieved", network_count=len(networks) if networks else 0
            )
            return networks or []

        except Exception as e:
            log_connector_event("infoblox_networks_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve networks: {e}")

    async def get_dns_zones(self) -> list[dict[str, Any]]:
        """
        Get all DNS zones from Infoblox.

        Returns:
            list: List of DNS zone objects

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve zones
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to Infoblox device")

        try:
            log_connector_event("Retrieving DNS zones from Infoblox", level="debug")

            loop = asyncio.get_event_loop()

            def _get_zones():
                return self.connection.get_object("zone_auth")

            zones = await loop.run_in_executor(None, _get_zones)

            log_connector_event("infoblox_zones_retrieved", zone_count=len(zones) if zones else 0)
            return zones or []

        except Exception as e:
            log_connector_event("infoblox_zones_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve DNS zones: {e}")
