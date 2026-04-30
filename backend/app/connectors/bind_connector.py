"""
BIND DNS Connector

This module provides a connector for BIND DNS servers.
Since BIND doesn't have a native API, this connector uses SSH
to execute commands and manage zone files.
"""

import asyncio
import re
from functools import partial
from typing import Any

from netmiko import ConnectHandler
from netmiko.exceptions import (
    NetmikoAuthenticationException,
    NetmikoTimeoutException,
    SSHException,
)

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


class BINDConnector(DeviceConnector):
    """
    Connector for BIND DNS servers using SSH.

    Since BIND doesn't have a native API, this connector uses SSH
    to execute rndc commands and manage zone files.

    Example:
        connector = BINDConnector()
        await connector.connect(device, credential)
        status = await connector.execute_command("rndc status")
        await connector.disconnect()
    """

    def __init__(self):
        """Initialize BIND connector."""
        super().__init__()
        self.connection: ConnectHandler | None = None
        self.rndc_path: str = "/usr/sbin/rndc"
        self.named_checkconf_path: str = "/usr/sbin/named-checkconf"

    async def connect(self, device: Any, credential: Any) -> bool:
        """
        Establish SSH connection to BIND DNS server.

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
            ssh_port = metadata.get("ssh_port", 22)
            device_type = metadata.get("device_type", "linux")  # linux or unix

            # Get custom paths if specified
            self.rndc_path = metadata.get("rndc_path", "/usr/sbin/rndc")
            self.named_checkconf_path = metadata.get(
                "named_checkconf_path", "/usr/sbin/named-checkconf"
            )

            # Decrypt password from encrypted_password field
            password = None
            if credential.encrypted_password:
                try:
                    password = encryption_service.decrypt(credential.encrypted_password)
                except Exception as e:
                    log_connector_event("password_decryption_failed", level="error", error=e)
                    raise ConnectorConnectionError(f"Failed to decrypt credential password: {e}")

            # Prepare connection parameters
            connection_params = {
                "device_type": device_type,
                "host": device.ip_address,
                "username": credential.username,
                "password": password,
                "port": ssh_port,
                "timeout": 30,
                "session_timeout": 60,
                "auth_timeout": 30,
            }

            # Add SSH key if available (decrypt if needed)
            if credential.encrypted_ssh_key:
                try:
                    ssh_key = encryption_service.decrypt(credential.encrypted_ssh_key)
                    # Write to temporary file for netmiko
                    import tempfile

                    with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".pem") as f:
                        f.write(ssh_key)
                        connection_params["use_keys"] = True
                        connection_params["key_file"] = f.name
                except Exception as e:
                    log_connector_event(
                        "ssh_key_processing_failed",
                        level="warning",
                        error_type=type(e).__name__,
                        error_message=str(e),
                    )

            log_connector_event(
                "bind_server_connecting",
                hostname=device.hostname,
                ip_address=device.ip_address,
                username=credential.username,
            )

            # Run blocking netmiko connection in thread pool
            loop = asyncio.get_event_loop()
            self.connection = await loop.run_in_executor(
                None, partial(ConnectHandler, **connection_params)
            )

            self.is_connected = True
            log_connector_event("bind_server_connected", hostname=device.hostname)
            return True

        except NetmikoAuthenticationException as e:
            log_connector_event(
                "bind_authentication_failed", level="error", error=e, hostname=device.hostname
            )
            raise ConnectorConnectionError(f"Authentication failed: {e}")

        except NetmikoTimeoutException as e:
            log_connector_event(
                "bind_connection_timeout", level="error", error=e, hostname=device.hostname
            )
            raise ConnectorConnectionError(f"Connection timeout: {e}")

        except SSHException as e:
            log_connector_event("bind_ssh_error", level="error", error=e, hostname=device.hostname)
            raise ConnectorConnectionError(f"SSH error: {e}")

        except Exception as e:
            log_connector_event(
                "bind_connection_error", level="error", error=e, hostname=device.hostname
            )
            raise ConnectorConnectionError(f"Connection failed: {e}")

    async def disconnect(self) -> None:
        """
        Close SSH connection to BIND server.

        Gracefully closes the SSH connection and cleans up resources.
        """
        if self.connection:
            try:
                log_connector_event("Disconnecting from BIND server", level="debug")
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, self.connection.disconnect)
                self.is_connected = False
                self.connection = None
                log_connector_event("Successfully disconnected from BIND server")
            except Exception as e:
                log_connector_event("bind_disconnect_error", level="error", error=e)
                self.is_connected = False
                self.connection = None

    async def execute_command(self, command: str) -> str:
        """
        Execute a command on the BIND server.

        Args:
            command: Shell command to execute (typically rndc commands)

        Returns:
            str: Command output

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If command execution fails
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to BIND server")

        try:
            log_connector_event("bind_command_executing", level="debug", command=command)

            # Run blocking command execution in thread pool
            loop = asyncio.get_event_loop()
            output = await loop.run_in_executor(
                None, partial(self.connection.send_command, command, read_timeout=60)
            )

            log_connector_event("bind_command_executed", level="debug", output_length=len(output))
            return output

        except Exception as e:
            log_connector_event("bind_command_execution_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to execute command '{command}': {e}")

    async def test_connection(self, device: Any, credential: Any) -> ConnectionTestResult:
        """
        Test if connection to BIND server is possible.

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
                "bind_connection_test_failed",
                level="warning",
                hostname=device.hostname,
                error_type=type(e).__name__,
                error_message=str(e),
            )
            return ConnectionTestResult(success=False, error_message=str(e), warnings=[])

    async def get_device_info(self) -> dict[str, Any]:
        """
        Get BIND server information.

        Retrieves BIND version, status, and configuration info.

        Returns:
            dict: Server information

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve info
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to BIND server")

        try:
            log_connector_event("Retrieving BIND server information", level="debug")

            # Get BIND version
            version_output = await self.execute_command(f"{self.rndc_path} status")

            # Get named configuration check
            config_check = await self.execute_command(self.named_checkconf_path)

            # Parse version from status output
            version_match = re.search(r"version:\s+(.+)", version_output)
            version = version_match.group(1) if version_match else "unknown"

            device_info = {
                "version": version,
                "status_output": version_output,
                "config_check": config_check,
                "rndc_path": self.rndc_path,
            }

            log_connector_event("Successfully retrieved BIND server information")
            return device_info

        except Exception as e:
            log_connector_event("bind_server_info_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve server information: {e}")

    async def get_config(self) -> str:
        """
        Get BIND configuration.

        Returns:
            str: Configuration content

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve config
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to BIND server")

        try:
            log_connector_event(
                "bind_config_retrieving", level="debug", config_path=self.named_conf_path
            )
            config = await self.execute_command(f"cat {self.named_conf_path}")
            return config
        except Exception as e:
            log_connector_event("bind_config_retrieval_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve configuration: {e}")

    async def rndc_status(self) -> str:
        """
        Get BIND server status using rndc.

        Returns:
            str: Status output

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If command fails
        """
        return await self.execute_command(f"{self.rndc_path} status")

    async def rndc_reload(self, zone: str | None = None) -> str:
        """
        Reload BIND configuration or specific zone.

        Args:
            zone: Optional zone name to reload. If None, reloads all zones.

        Returns:
            str: Reload output

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If reload fails
        """
        if zone:
            command = f"{self.rndc_path} reload {zone}"
        else:
            command = f"{self.rndc_path} reload"

        return await self.execute_command(command)

    async def rndc_reconfig(self) -> str:
        """
        Reload BIND configuration file.

        Returns:
            str: Reconfig output

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If reconfig fails
        """
        return await self.execute_command(f"{self.rndc_path} reconfig")

    async def get_zone_list(self) -> list[str]:
        """
        Get list of zones from BIND server.

        Returns:
            list: List of zone names

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve zones
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to BIND server")

        try:
            log_connector_event("Retrieving zone list", level="debug")

            # Get zone status
            output = await self.execute_command(f"{self.rndc_path} zonestatus")

            # Parse zone names from output
            zones = []
            for line in output.split("\n"):
                # Look for zone names in the output
                zone_match = re.search(r"name:\s+(.+)", line)
                if zone_match:
                    zones.append(zone_match.group(1).strip())

            log_connector_event("bind_zones_retrieved", zone_count=len(zones))
            return zones

        except Exception as e:
            log_connector_event("bind_zone_list_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve zone list: {e}")

    async def check_zone(self, zone: str, zone_file: str) -> str:
        """
        Check zone file syntax.

        Args:
            zone: Zone name
            zone_file: Path to zone file

        Returns:
            str: Check output

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If check fails
        """
        command = f"named-checkzone {zone} {zone_file}"
        return await self.execute_command(command)

    async def flush_cache(self) -> str:
        """
        Flush DNS cache.

        Returns:
            str: Flush output

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If flush fails
        """
        return await self.execute_command(f"{self.rndc_path} flush")

    async def get_statistics(self) -> str:
        """
        Get BIND statistics.

        Returns:
            str: Statistics output

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve statistics
        """
        return await self.execute_command(f"{self.rndc_path} stats")
