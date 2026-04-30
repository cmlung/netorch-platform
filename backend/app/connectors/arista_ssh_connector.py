"""
Arista Device SSH Connector

This module provides a connector for Arista network devices using SSH
via the netmiko library. It supports Arista EOS devices.
"""

import asyncio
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


class AristaSSHConnector(DeviceConnector):
    """
    Connector for Arista devices using SSH (netmiko).

    Supports Arista EOS devices via SSH.
    Uses netmiko library for SSH connections and command execution.

    Example:
        connector = AristaSSHConnector()
        await connector.connect(device, credential)
        output = await connector.execute_command("show version")
        await connector.disconnect()
    """

    def __init__(self):
        """Initialize Arista SSH connector."""
        super().__init__()
        self.connection: ConnectHandler | None = None
        self.device_prompt: str | None = None  # Actual device prompt detected after connect

    @staticmethod
    def _normalize_prompt(prompt: str | bytes | None) -> str | None:
        if isinstance(prompt, bytes):
            prompt = prompt.decode(errors="ignore")
        if isinstance(prompt, str):
            return prompt.strip() or None
        return None

    async def connect(self, device: Any, credential: Any) -> bool:
        """
        Establish SSH connection to Arista device.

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
                "device_type": "arista_eos",
                "host": device.ip_address,
                "username": credential.username,
                "password": password,
                "port": device.device_metadata.get("ssh_port", 22)
                if device.device_metadata
                else 22,
                "timeout": 30,
                "session_timeout": 60,
                "auth_timeout": 30,
                "banner_timeout": 15,
            }

            # Add enable password (secret)
            # Priority: credential_metadata.enable_password > login password
            if credential.credential_metadata and credential.credential_metadata.get(
                "enable_password"
            ):
                connection_params["secret"] = credential.credential_metadata.get(
                    "enable_password"
                )
            else:
                # Default: use login password as enable password
                connection_params["secret"] = password

            log_connector_event(
                "arista_ssh_device_connecting",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="connect",
                ip_address=device.ip_address,
                username=credential.username,
            )

            # Run blocking netmiko connection in thread pool
            loop = asyncio.get_event_loop()
            self.connection = await loop.run_in_executor(
                None, partial(ConnectHandler, **connection_params)
            )

            self.is_connected = True

            # Detect actual device prompt and auto-enter enable mode if needed
            # Some Arista devices land in user exec mode (prompt ends with ">")
            # and require enable mode for privileged commands like "show running-config"
            try:
                detected_prompt = await loop.run_in_executor(
                    None, self.connection.find_prompt
                )
                self.device_prompt = self._normalize_prompt(detected_prompt)

                if self.device_prompt:
                    log_connector_event(
                        "arista_ssh_prompt_detected",
                        level="debug",
                        device_id=self.device_id,
                        device_name=self.device_name,
                        operation="connect",
                        detected_prompt=self.device_prompt,
                    )

                    # Auto-enter enable mode if in user exec mode (prompt ends with ">")
                    if self.device_prompt.endswith(">"):
                        log_connector_event(
                            "arista_ssh_entering_enable_mode",
                            level="debug",
                            device_id=self.device_id,
                            device_name=self.device_name,
                            operation="connect",
                        )
                        try:
                            await loop.run_in_executor(None, self.connection.enable)
                            # Re-detect prompt after enable
                            new_prompt = await loop.run_in_executor(
                                None, self.connection.find_prompt
                            )
                            self.device_prompt = self._normalize_prompt(new_prompt)
                            log_connector_event(
                                "arista_ssh_enable_mode_entered",
                                device_id=self.device_id,
                                device_name=self.device_name,
                                operation="connect",
                                new_prompt=self.device_prompt,
                            )
                        except Exception as enable_err:
                            log_connector_event(
                                "arista_ssh_enable_mode_failed",
                                level="warning",
                                device_id=self.device_id,
                                device_name=self.device_name,
                                operation="connect",
                                error_message=str(enable_err),
                            )
                            # Continue anyway - some commands may still work

            except Exception as prompt_err:
                # Non-fatal: fall back to default prompt detection
                log_connector_event(
                    "arista_ssh_prompt_detection_failed",
                    level="warning",
                    device_id=self.device_id,
                    device_name=self.device_name,
                    operation="connect",
                    error_message=str(prompt_err),
                )
                self.device_prompt = None

            log_connector_event(
                "arista_ssh_device_connected",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="connect",
            )
            return True

        except NetmikoAuthenticationException as e:
            log_connector_event(
                "arista_ssh_authentication_failed",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="connect",
            )
            raise ConnectorConnectionError(f"Authentication failed: {e}")

        except NetmikoTimeoutException as e:
            log_connector_event(
                "arista_ssh_connection_timeout",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="connect",
            )
            raise ConnectorConnectionError(f"Connection timeout: {e}")

        except SSHException as e:
            log_connector_event(
                "arista_ssh_error",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="connect",
            )
            raise ConnectorConnectionError(f"SSH error: {e}")

        except Exception as e:
            log_connector_event(
                "arista_ssh_connection_error",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="connect",
            )
            raise ConnectorConnectionError(f"Connection failed: {e}")

    async def disconnect(self) -> None:
        """
        Close SSH connection to device.

        Gracefully closes the SSH connection and cleans up resources.
        """
        if self.connection:
            try:
                log_connector_event(
                    "arista_ssh_device_disconnecting",
                    level="debug",
                    device_id=self.device_id,
                    device_name=self.device_name,
                    operation="disconnect",
                )
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, self.connection.disconnect)
                self.is_connected = False
                self.connection = None
                log_connector_event(
                    "arista_ssh_device_disconnected",
                    device_id=self.device_id,
                    device_name=self.device_name,
                    operation="disconnect",
                )
            except Exception as e:
                log_connector_event(
                    "arista_ssh_disconnect_error",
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
            str: Command output

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If command execution fails
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to device")

        try:
            log_connector_event(
                "arista_ssh_command_executing",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_command",
                command=command,
            )

            # Run blocking command execution in thread pool
            loop = asyncio.get_event_loop()
            output = await loop.run_in_executor(
                None, partial(self.connection.send_command, command, read_timeout=60)
            )

            log_connector_event(
                "arista_ssh_command_executed",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_command",
                output_length=len(output),
            )
            return output

        except Exception as e:
            log_connector_event(
                "arista_ssh_command_execution_failed",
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
                "arista_ssh_connection_test_failed",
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
        version, serial number, and system MAC.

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
                "arista_ssh_device_info_retrieving",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_device_info",
            )

            # Execute show version command
            version_output = await self.execute_command("show version")

            # Parse basic information
            device_info = {
                "device_type": "arista_eos",
            }

            # Parse Arista-specific fields
            lines = version_output.split("\n")
            for line in lines:
                line = line.strip()

                # Extract hostname
                if line.startswith("Hostname:"):
                    device_info["hostname"] = line.split(":", 1)[1].strip()

                # Extract model
                elif line.startswith("Hardware version:") or "Model:" in line:
                    device_info["model"] = line.split(":", 1)[1].strip() if ":" in line else line

                # Extract software version
                elif line.startswith("Software image version:"):
                    device_info["version"] = line.split(":", 1)[1].strip()

                # Extract serial number
                elif line.startswith("Serial number:"):
                    device_info["serial_number"] = line.split(":", 1)[1].strip()

                # Extract system MAC
                elif line.startswith("System MAC address:"):
                    device_info["system_mac"] = line.split(":", 1)[1].strip()

                # Extract uptime
                elif "uptime is" in line.lower():
                    parts = line.split("uptime is")
                    if len(parts) >= 2:
                        device_info["uptime"] = parts[1].strip()

            log_connector_event(
                "arista_ssh_device_info_retrieved",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_device_info",
            )
            return device_info

        except Exception as e:
            log_connector_event(
                "arista_ssh_device_info_failed",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_device_info",
            )
            raise CommandExecutionError(f"Failed to retrieve device information: {e}")

    async def get_config(self) -> str:
        """
        Get device configuration.

        Retrieves the running configuration from the device.

        Returns:
            str: Configuration content

        Raises:
            ConnectorConnectionError: If not connected to device
            CommandExecutionError: If command execution fails
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to device")

        try:
            log_connector_event(
                "arista_ssh_config_retrieving",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_config",
            )

            # Execute show running-config command
            config = await self.execute_command("show running-config")

            log_connector_event(
                "arista_ssh_config_retrieved",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_config",
                config_size=len(config),
            )
            return config

        except Exception as e:
            log_connector_event(
                "arista_ssh_config_retrieval_failed",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_config",
            )
            raise CommandExecutionError(f"Failed to retrieve configuration: {e}")

    async def execute_config_commands(self, commands: list[str]) -> str:
        """
        Execute configuration commands on the device.

        Args:
            commands: List of configuration commands to execute

        Returns:
            str: Command output

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If command execution fails
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to device")

        try:
            log_connector_event(
                "arista_ssh_config_commands_executing",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_config_commands",
                command_count=len(commands),
            )

            # Run blocking config commands in thread pool
            loop = asyncio.get_event_loop()
            output = await loop.run_in_executor(
                None, partial(self.connection.send_config_set, commands)
            )

            log_connector_event(
                "arista_ssh_config_commands_executed",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_config_commands",
            )
            return output

        except Exception as e:
            log_connector_event(
                "arista_ssh_config_commands_failed",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_config_commands",
            )
            raise CommandExecutionError(f"Failed to execute configuration commands: {e}")

    async def save_config(self) -> str:
        """
        Save running configuration to startup configuration.

        Returns:
            str: Command output

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If save fails
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to device")

        try:
            log_connector_event(
                "arista_ssh_config_saving",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="save_config",
            )

            # Run blocking save command in thread pool
            loop = asyncio.get_event_loop()
            output = await loop.run_in_executor(None, self.connection.save_config)

            log_connector_event(
                "arista_ssh_config_saved",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="save_config",
            )
            return output

        except Exception as e:
            log_connector_event(
                "arista_ssh_config_save_failed",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="save_config",
            )
            raise CommandExecutionError(f"Failed to save configuration: {e}")
