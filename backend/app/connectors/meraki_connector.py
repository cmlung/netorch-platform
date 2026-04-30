"""
Meraki Device Connector

This module provides a connector for Cisco Meraki cloud-managed devices
using the Meraki Dashboard API via the meraki SDK.
"""

import asyncio
from functools import partial
from typing import Any

import meraki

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


class MerakiConnector(DeviceConnector):
    """
    Connector for Cisco Meraki devices using Dashboard API.

    Supports Meraki cloud-managed devices including MX, MS, MR, and MV.
    Uses meraki SDK for API connections and device management.

    Note: Meraki uses a cloud-based API, so the 'device' represents
    an organization/network context rather than direct device access.

    Example:
        connector = MerakiConnector()
        await connector.connect(device, credential)
        info = await connector.get_device_info()
        await connector.disconnect()
    """

    def __init__(self):
        """Initialize Meraki connector."""
        super().__init__()
        self.dashboard: meraki.DashboardAPI | None = None
        self.organization_id: str | None = None
        self.network_id: str | None = None
        self.device_serial: str | None = None

    async def connect(self, device: Any, credential: Any) -> bool:
        """
        Establish connection to Meraki Dashboard API.

        Args:
            device: Device model instance with metadata containing:
                    - organization_id: Meraki organization ID
                    - network_id: (optional) Meraki network ID
                    - serial: (optional) Device serial number
            credential: Credential model instance with API key

        Returns:
            bool: True if connection successful

        Raises:
            ConnectorConnectionError: If connection fails
        """
        try:
            # Extract Meraki-specific parameters from device metadata
            metadata = device.device_metadata or {}
            self.organization_id = metadata.get("organization_id")
            self.network_id = metadata.get("network_id")
            self.device_serial = metadata.get("serial")

            if not self.organization_id:
                raise ConnectorConnectionError(
                    "organization_id is required in device metadata for Meraki devices"
                )

            # Get API key from credential
            # Meraki uses API key instead of username/password
            api_key = None

            # Try encrypted_api_token first
            if credential.encrypted_api_token:
                try:
                    api_key = encryption_service.decrypt(credential.encrypted_api_token)
                except Exception as e:
                    log_connector_event("api_token_decryption_failed", level="error", error=e)
                    raise ConnectorConnectionError(f"Failed to decrypt API token: {e}")
            # Fallback to encrypted_password
            elif credential.encrypted_password:
                try:
                    api_key = encryption_service.decrypt(credential.encrypted_password)
                except Exception as e:
                    log_connector_event("password_decryption_failed", level="error", error=e)
                    raise ConnectorConnectionError(f"Failed to decrypt credential: {e}")
            else:
                raise ConnectorConnectionError("API key is required for Meraki connection")

            log_connector_event("meraki_connecting", organization_id=self.organization_id)

            # Create Dashboard API client in thread pool
            loop = asyncio.get_event_loop()

            def _create_dashboard():
                dashboard = meraki.DashboardAPI(
                    api_key=api_key,
                    suppress_logging=True,
                    maximum_retries=3,
                    wait_on_rate_limit=True,
                )
                # Test connection by getting organization info
                dashboard.organizations.getOrganization(self.organization_id)
                return dashboard

            self.dashboard = await loop.run_in_executor(None, _create_dashboard)

            self.is_connected = True
            log_connector_event("meraki_connected")
            return True

        except meraki.exceptions.APIError as e:
            log_connector_event("meraki_api_error", level="error", error=e)
            raise ConnectorConnectionError(f"Meraki API error: {e}")

        except Exception as e:
            log_connector_event("meraki_connection_error", level="error", error=e)
            raise ConnectorConnectionError(f"Connection failed: {e}")

    async def disconnect(self) -> None:
        """
        Close connection to Meraki Dashboard API.

        Meraki API is stateless HTTP, so this mainly cleans up resources.
        """
        if self.dashboard:
            try:
                log_connector_event("Disconnecting from Meraki Dashboard API", level="debug")
                # Meraki SDK doesn't have explicit disconnect
                self.dashboard = None
                self.is_connected = False
                log_connector_event("Successfully disconnected from Meraki Dashboard API")
            except Exception as e:
                log_connector_event("meraki_disconnect_error", level="error", error=e)
                self.is_connected = False
                self.dashboard = None

    async def execute_command(self, command: str) -> str:
        """
        Execute a command on Meraki device.

        Note: Meraki doesn't support traditional CLI commands.
        This method is provided for interface compatibility but
        has limited functionality. Use specific API methods instead.

        Args:
            command: Command string (limited support)

        Returns:
            str: Command result

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If command not supported
        """
        if not self.is_connected or not self.dashboard:
            raise ConnectorConnectionError("Not connected to Meraki Dashboard API")

        # Meraki doesn't support traditional CLI commands
        # Map some common commands to API calls
        command_lower = command.lower().strip()

        try:
            if command_lower in ["show version", "get version"]:
                info = await self.get_device_info()
                return str(info)

            elif command_lower in ["show status", "get status"]:
                if self.device_serial:
                    loop = asyncio.get_event_loop()
                    status = await loop.run_in_executor(
                        None, partial(self.dashboard.devices.getDeviceStatus, self.device_serial)
                    )
                    return str(status)
                else:
                    raise CommandExecutionError("Device serial required for status command")

            else:
                raise CommandExecutionError(
                    f"Command '{command}' not supported. "
                    "Meraki uses Dashboard API, not CLI commands."
                )

        except Exception as e:
            log_connector_event("meraki_command_execution_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to execute command '{command}': {e}")

    async def test_connection(self, device: Any, credential: Any) -> ConnectionTestResult:
        """
        Test if connection to Meraki Dashboard API is possible.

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

            # Try to get device info if serial is available
            device_info = None
            if self.device_serial:
                try:
                    device_info = await self.get_device_info()
                except Exception as e:
                    log_connector_event(
                        "meraki_test_device_info_failed",
                        level="warning",
                        error_type=type(e).__name__,
                        error_message=str(e),
                    )

            await self.disconnect()

            end_time = time.time()
            latency_ms = (end_time - start_time) * 1000

            return ConnectionTestResult(
                success=True, latency_ms=latency_ms, device_info=device_info, warnings=[]
            )
        except Exception as e:
            log_connector_event(
                "meraki_connection_test_failed",
                level="warning",
                error_type=type(e).__name__,
                error_message=str(e),
            )
            return ConnectionTestResult(success=False, error_message=str(e), warnings=[])

    async def get_device_info(self) -> dict[str, Any]:
        """
        Get device information from Meraki Dashboard.

        Returns organization, network, and device information.

        Returns:
            dict: Device information

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve device info
        """
        if not self.is_connected or not self.dashboard:
            raise ConnectorConnectionError("Not connected to Meraki Dashboard API")

        try:
            log_connector_event("Retrieving Meraki device information", level="debug")

            loop = asyncio.get_event_loop()
            device_info = {}

            # Get organization info
            org_info = await loop.run_in_executor(
                None, partial(self.dashboard.organizations.getOrganization, self.organization_id)
            )
            device_info["organization"] = org_info

            # Get network info if network_id is available
            if self.network_id:
                network_info = await loop.run_in_executor(
                    None, partial(self.dashboard.networks.getNetwork, self.network_id)
                )
                device_info["network"] = network_info

            # Get device info if serial is available
            if self.device_serial:
                device_details = await loop.run_in_executor(
                    None, partial(self.dashboard.devices.getDevice, self.device_serial)
                )
                device_info["device"] = device_details

                # Get device status
                device_status = await loop.run_in_executor(
                    None, partial(self.dashboard.devices.getDeviceStatus, self.device_serial)
                )
                device_info["status"] = device_status

            log_connector_event("Successfully retrieved Meraki device information")
            return device_info

        except meraki.exceptions.APIError as e:
            log_connector_event("meraki_device_info_api_error", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve device information: {e}")

        except Exception as e:
            log_connector_event("meraki_device_info_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve device information: {e}")

    async def get_config(self) -> str:
        """
        Get Meraki device configuration.

        Returns:
            str: Configuration as JSON string

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve config
        """
        if not self.is_connected or not self.dashboard:
            raise ConnectorConnectionError("Not connected to Meraki Dashboard API")

        try:
            log_connector_event("Retrieving Meraki configuration", level="debug")
            device_info = await self.get_device_info()
            import json

            return json.dumps(device_info, indent=2)
        except Exception as e:
            log_connector_event("meraki_config_retrieval_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve configuration: {e}")

    async def get_organization_devices(self) -> list[dict[str, Any]]:
        """
        Get all devices in the organization.

        Returns:
            list: List of device information dictionaries

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve devices
        """
        if not self.is_connected or not self.dashboard:
            raise ConnectorConnectionError("Not connected to Meraki Dashboard API")

        try:
            log_connector_event(
                "meraki_org_devices_retrieving", level="debug", organization_id=self.organization_id
            )

            loop = asyncio.get_event_loop()
            devices = await loop.run_in_executor(
                None,
                partial(self.dashboard.organizations.getOrganizationDevices, self.organization_id),
            )

            log_connector_event("meraki_org_devices_retrieved", device_count=len(devices))
            return devices

        except meraki.exceptions.APIError as e:
            log_connector_event("meraki_org_devices_api_error", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve devices: {e}")

        except Exception as e:
            log_connector_event("meraki_org_devices_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve devices: {e}")

    async def get_network_devices(self) -> list[dict[str, Any]]:
        """
        Get all devices in the network.

        Returns:
            list: List of device information dictionaries

        Raises:
            ConnectorConnectionError: If not connected or network_id not set
            CommandExecutionError: If unable to retrieve devices
        """
        if not self.is_connected or not self.dashboard:
            raise ConnectorConnectionError("Not connected to Meraki Dashboard API")

        if not self.network_id:
            raise CommandExecutionError("network_id is required to get network devices")

        try:
            log_connector_event(
                "meraki_network_devices_retrieving", level="debug", network_id=self.network_id
            )

            loop = asyncio.get_event_loop()
            devices = await loop.run_in_executor(
                None, partial(self.dashboard.networks.getNetworkDevices, self.network_id)
            )

            log_connector_event("meraki_network_devices_retrieved", device_count=len(devices))
            return devices

        except meraki.exceptions.APIError as e:
            log_connector_event("meraki_network_devices_api_error", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve network devices: {e}")

        except Exception as e:
            log_connector_event("meraki_network_devices_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve network devices: {e}")

    async def update_device(self, updates: dict[str, Any]) -> dict[str, Any]:
        """
        Update device configuration.

        Args:
            updates: Dictionary of device attributes to update

        Returns:
            dict: Updated device information

        Raises:
            ConnectorConnectionError: If not connected or device_serial not set
            CommandExecutionError: If update fails
        """
        if not self.is_connected or not self.dashboard:
            raise ConnectorConnectionError("Not connected to Meraki Dashboard API")

        if not self.device_serial:
            raise CommandExecutionError("device_serial is required to update device")

        try:
            log_connector_event(
                "meraki_device_updating", level="debug", device_serial=self.device_serial
            )

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None, partial(self.dashboard.devices.updateDevice, self.device_serial, **updates)
            )

            log_connector_event("meraki_device_updated", device_serial=self.device_serial)
            return result

        except meraki.exceptions.APIError as e:
            log_connector_event("meraki_device_update_api_error", level="error", error=e)
            raise CommandExecutionError(f"Failed to update device: {e}")

        except Exception as e:
            log_connector_event("meraki_device_update_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to update device: {e}")
