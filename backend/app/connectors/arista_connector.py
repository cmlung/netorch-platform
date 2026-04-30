"""
Arista Device Connector

This module provides a connector for Arista network devices using eAPI
via the pyeapi library. It supports Arista EOS devices with eAPI enabled.
"""

import asyncio
from typing import Any

import pyeapi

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


class AristaConnector(DeviceConnector):
    """
    Connector for Arista devices using eAPI (pyeapi).

    Supports Arista EOS devices with eAPI enabled over HTTP/HTTPS.
    Uses pyeapi library for API connections and command execution.

    Example:
        connector = AristaConnector()
        await connector.connect(device, credential)
        output = await connector.execute_command("show version")
        await connector.disconnect()
    """

    def __init__(self):
        """Initialize Arista connector."""
        super().__init__()
        self.connection: pyeapi.client.Node | None = None
        self.use_https: bool = True

    async def connect(self, device: Any, credential: Any) -> bool:
        """
        Establish eAPI connection to Arista device.

        Args:
            device: Device model instance with hostname, ip_address, metadata
            credential: Credential model instance with username and password

        Returns:
            bool: True if connection successful

        Raises:
            ConnectorConnectionError: If connection fails
        """
        try:
            # Store device context for logging
            self.device_id = str(device.id) if hasattr(device, "id") else None
            self.device_name = device.hostname

            # Get connection parameters from device metadata
            metadata = device.device_metadata or {}
            self.use_https = metadata.get("use_https", True)
            port = metadata.get("eapi_port")

            # Default ports based on protocol
            if port is None:
                port = 443 if self.use_https else 80

            # Decrypt password from encrypted_password field
            password = None
            if credential.encrypted_password:
                try:
                    password = encryption_service.decrypt(credential.encrypted_password)
                except Exception as e:
                    log_connector_event(
                        "password_decryption_failed",
                        level="error",
                        error=e,
                        device_id=self.device_id,
                        device_name=self.device_name,
                        operation="connect",
                    )
                    raise ConnectorConnectionError(f"Failed to decrypt credential password: {e}")

            # Prepare connection parameters
            connection_params = {
                "host": device.ip_address,
                "username": credential.username,
                "password": password,
                "transport": "https" if self.use_https else "http",
                "port": port,
                "timeout": 30,
            }

            log_connector_event(
                "arista_device_connecting",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="connect",
                ip_address=device.ip_address,
                transport=connection_params["transport"],
                port=port,
            )

            # Create connection in thread pool (pyeapi is synchronous)
            loop = asyncio.get_event_loop()

            def _create_connection():
                # Create connection using pyeapi
                conn = pyeapi.connect(
                    transport=connection_params["transport"],
                    host=connection_params["host"],
                    username=connection_params["username"],
                    password=connection_params["password"],
                    port=connection_params["port"],
                    timeout=connection_params["timeout"],
                )
                # Test connection by running a simple command
                conn.execute(["show version"])
                return conn

            self.connection = await loop.run_in_executor(None, _create_connection)

            self.is_connected = True
            log_connector_event(
                "arista_device_connected",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="connect",
            )
            return True

        except pyeapi.eapilib.ConnectionError as e:
            error_msg = str(e)
            if "timed out" in error_msg.lower() or "timeout" in error_msg.lower():
                detailed_msg = (
                    f"Connection timeout: Unable to reach device {device.ip_address}.\n\n"
                    "Common causes:\n"
                    "1. Incorrect hostname or IP address\n"
                    "2. Device is offline or not reachable\n"
                    "3. Firewall blocking HTTPS (port {port})\n"
                    "4. eAPI is not enabled on the device (management api http-commands)"
                )
                log_connector_event(
                    "arista_connection_timeout",
                    level="error",
                    error=e,
                    device_id=self.device_id,
                    device_name=self.device_name,
                    operation="connect",
                )
                raise ConnectorConnectionError(detailed_msg)

            log_connector_event(
                "arista_connection_failed",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="connect",
            )
            raise ConnectorConnectionError(f"Connection failed: {e}")

        except pyeapi.eapilib.CommandError as e:
            log_connector_event(
                "arista_authentication_failed",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="connect",
            )
            raise ConnectorConnectionError(f"Authentication failed: {e}")

        except Exception as e:
            log_connector_event(
                "arista_connection_error",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="connect",
            )
            raise ConnectorConnectionError(f"Connection failed: {e}")

    async def disconnect(self) -> None:
        """
        Close eAPI connection to device.

        pyeapi connections are stateless HTTP(S) requests,
        so this mainly cleans up the connection object.
        """
        if self.connection:
            try:
                log_connector_event(
                    "arista_device_disconnecting",
                    level="debug",
                    device_id=self.device_id,
                    device_name=self.device_name,
                    operation="disconnect",
                )
                # pyeapi doesn't have explicit disconnect, just clear reference
                self.connection = None
                self.is_connected = False
                log_connector_event(
                    "arista_device_disconnected",
                    device_id=self.device_id,
                    device_name=self.device_name,
                    operation="disconnect",
                )
            except Exception as e:
                log_connector_event(
                    "arista_disconnect_error",
                    level="error",
                    error=e,
                    device_id=self.device_id,
                    device_name=self.device_name,
                    operation="disconnect",
                )
                self.is_connected = False
                self.connection = None

    async def execute_command(self, command: str) -> str:
        """
        Execute a command on the Arista device.

        Args:
            command: CLI command to execute

        Returns:
            str: Command output (JSON formatted)

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If command execution fails
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to device")

        try:
            log_connector_event(
                "arista_command_executing",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_command",
                command=command,
            )

            # Run command in thread pool
            loop = asyncio.get_event_loop()

            def _execute():
                result = self.connection.execute([command])
                # Extract result - pyeapi returns dict with 'result' key
                if result and "result" in result:
                    return str(result["result"][0]) if result["result"] else ""
                return str(result)

            output = await loop.run_in_executor(None, _execute)

            log_connector_event(
                "arista_command_executed",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_command",
                output_length=len(output),
            )
            return output

        except pyeapi.eapilib.CommandError as e:
            log_connector_event(
                "arista_command_execution_failed",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_command",
                command=command,
            )
            raise CommandExecutionError(f"Failed to execute command '{command}': {e}")

        except Exception as e:
            log_connector_event(
                "arista_command_error",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_command",
                command=command,
            )
            raise CommandExecutionError(f"Failed to execute command '{command}': {e}")

    async def test_connection(self, device: Any, credential: Any) -> ConnectionTestResult:
        """
        Test if connection to device is possible.

        Attempts to connect and immediately disconnect to verify
        connectivity and credentials.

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
                "arista_connection_test_failed",
                level="warning",
                device_id=self.device_id,
                device_name=device.hostname,
                operation="test_connection",
                error_type=type(e).__name__,
                error_message=str(e),
            )
            return ConnectionTestResult(success=False, error_message=str(e), warnings=[])

    async def get_device_info(self) -> dict[str, Any]:
        """
        Get device information from Arista device.

        Retrieves basic device information including hostname, model,
        version, serial number, and MAC address.

        Returns:
            dict: Device information

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve device info
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to device")

        try:
            log_connector_event(
                "arista_device_info_retrieving",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_device_info",
            )

            # Run show version in thread pool
            loop = asyncio.get_event_loop()

            def _get_version():
                result = self.connection.execute(["show version"])
                return result["result"][0] if result and "result" in result else {}

            version_data = await loop.run_in_executor(None, _get_version)

            # Extract device information from version output
            device_info = {
                "hostname": version_data.get("hostname", ""),
                "model": version_data.get("modelName", ""),
                "version": version_data.get("version", ""),
                "serial_number": version_data.get("serialNumber", ""),
                "system_mac": version_data.get("systemMacAddress", ""),
                "hardware_revision": version_data.get("hardwareRevision", ""),
                "uptime": version_data.get("uptime", 0),
                "architecture": version_data.get("architecture", ""),
                "internal_version": version_data.get("internalVersion", ""),
                "raw_data": version_data,
            }

            log_connector_event(
                "arista_device_info_retrieved",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_device_info",
            )
            return device_info

        except Exception as e:
            log_connector_event(
                "arista_device_info_failed",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_device_info",
            )
            raise CommandExecutionError(f"Failed to retrieve device information: {e}")

    async def execute_config_commands(self, commands: list[str]) -> dict[str, Any]:
        """
        Execute configuration commands on the device.

        Args:
            commands: List of configuration commands to execute

        Returns:
            dict: Command execution results

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If command execution fails
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to device")

        try:
            log_connector_event(
                "arista_config_commands_executing",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_config_commands",
                command_count=len(commands),
            )

            # Prepare config commands with configure mode
            config_commands = ["configure"] + commands + ["end"]

            # Run commands in thread pool
            loop = asyncio.get_event_loop()

            def _execute_config():
                result = self.connection.execute(config_commands)
                return result

            result = await loop.run_in_executor(None, _execute_config)

            log_connector_event(
                "arista_config_commands_executed",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_config_commands",
            )
            return result

        except pyeapi.eapilib.CommandError as e:
            log_connector_event(
                "arista_config_commands_failed",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_config_commands",
            )
            raise CommandExecutionError(f"Failed to execute configuration commands: {e}")

        except Exception as e:
            log_connector_event(
                "arista_config_error",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_config_commands",
            )
            raise CommandExecutionError(f"Failed to execute configuration commands: {e}")

    async def get_config(self) -> str:
        """
        Get running configuration from device.

        Returns:
            str: Running configuration

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve config
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to device")

        try:
            log_connector_event(
                "arista_config_retrieving",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_config",
            )

            loop = asyncio.get_event_loop()

            def _get_config():
                result = self.connection.execute(["show running-config"])
                if result and "result" in result and result["result"]:
                    # Extract config text from result
                    config_data = result["result"][0]
                    if isinstance(config_data, dict) and "output" in config_data:
                        return config_data["output"]
                    return str(config_data)
                return ""

            config = await loop.run_in_executor(None, _get_config)

            log_connector_event(
                "arista_config_retrieved",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_config",
            )
            return config

        except Exception as e:
            log_connector_event(
                "arista_config_retrieval_failed",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_config",
            )
            raise CommandExecutionError(f"Failed to retrieve running configuration: {e}")
