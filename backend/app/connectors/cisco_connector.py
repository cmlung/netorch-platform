"""
Cisco Device Connector

This module provides a connector for Cisco network devices using SSH
via the netmiko library. It supports various Cisco device types including
routers, switches, and other IOS/IOS-XE/NX-OS devices.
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


class CiscoConnector(DeviceConnector):
    """
    Connector for Cisco devices using SSH (netmiko).

    Supports Cisco IOS, IOS-XE, IOS-XR, and NX-OS devices.
    Uses netmiko library for SSH connections and command execution.

    Example:
        connector = CiscoConnector()
        await connector.connect(device, credential)
        output = await connector.execute_command("show version")
        await connector.disconnect()
    """

    # Mapping of device subtypes to netmiko device types
    DEVICE_TYPE_MAP = {
        "ios": "cisco_ios",
        "ios-xe": "cisco_xe",
        "ios-xr": "cisco_xr",
        "nxos": "cisco_nxos",
        "asa": "cisco_asa",
    }

    def __init__(self):
        """Initialize Cisco connector."""
        super().__init__()
        self.connection: ConnectHandler | None = None
        self.device_type: str = "cisco_ios"  # Default
        self.device_prompt: str | None = None  # Actual device prompt detected after connect

    async def connect(self, device: Any, credential: Any) -> bool:
        """
        Establish SSH connection to Cisco device.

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

            # Determine device type from metadata
            device_subtype = (
                device.device_metadata.get("subtype", "ios") if device.device_metadata else "ios"
            )

            # Auto-detect NX-OS from machine_type if subtype not explicitly set
            # NX-OS requires different handling (ANSI codes, prompt detection)
            if device_subtype == "ios" and device.device_metadata:
                machine_type = device.device_metadata.get("machine_type", "")
                if "Nexus" in machine_type or "NX-OS" in machine_type:
                    device_subtype = "nxos"
                    log_connector_event(
                        "cisco_nxos_auto_detected",
                        level="debug",
                        device_id=self.device_id,
                        device_name=self.device_name,
                        operation="connect",
                        machine_type=machine_type,
                    )

            self.device_type = self.DEVICE_TYPE_MAP.get(device_subtype, "cisco_ios")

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

            # Prepare base connection parameters
            ssh_port = (
                device.device_metadata.get("ssh_port", 22)
                if device.device_metadata
                else 22
            )
            base_params = {
                "device_type": self.device_type,
                "username": credential.username,
                "password": password,
                "port": ssh_port,
                "timeout": 30,
                "conn_timeout": 20,  # Paramiko connection timeout (increased for slow devices)
                "session_timeout": 120,  # Overall session timeout
                "auth_timeout": 30,
                "banner_timeout": 30,  # Increased for slow devices
            }

            # Add enable password (secret)
            # Priority: credential_metadata.enable_password > login password
            if credential.credential_metadata and credential.credential_metadata.get(
                "enable_password"
            ):
                try:
                    enable_pwd = credential.credential_metadata.get("enable_password")
                    base_params["secret"] = enable_pwd
                except Exception as e:
                    log_connector_event(
                        "enable_password_processing_failed",
                        level="warning",
                        error_type=type(e).__name__,
                        error_message=str(e),
                        device_id=self.device_id,
                        device_name=self.device_name,
                        operation="connect",
                    )
            else:
                # Default: use login password as enable password
                base_params["secret"] = password

            loop = asyncio.get_event_loop()

            # Strategy: Try hostname first, fallback to IP address if hostname fails.
            # Authentication errors should NOT trigger fallback
            # (wrong credentials won't work on IP either).
            connection_attempts = []
            if device.hostname:
                connection_attempts.append(("hostname", device.hostname))
            if device.ip_address and device.ip_address != device.hostname:
                connection_attempts.append(("ip_address", device.ip_address))

            if not connection_attempts:
                raise ConnectorConnectionError(
                    f"Device {self.device_name} has no hostname or IP address configured"
                )

            last_error = None
            for attempt_type, host in connection_attempts:
                connection_params = {**base_params, "host": host}

                log_connector_event(
                    "cisco_device_connecting",
                    device_id=self.device_id,
                    device_name=self.device_name,
                    operation="connect",
                    connection_type=attempt_type,
                    connection_host=host,
                    ip_address=device.ip_address,
                    username=credential.username,
                )

                try:
                    self.connection = await loop.run_in_executor(
                        None, partial(ConnectHandler, **connection_params)
                    )
                    self.is_connected = True

                    # Detect actual device prompt for reliable command execution
                    # This handles cases where device prompt differs from expected
                    # (e.g., FQDN hostnames, custom prompts, older IOS versions)
                    try:
                        detected_prompt = await loop.run_in_executor(
                            None, self.connection.find_prompt
                        )
                        if isinstance(detected_prompt, bytes):
                            detected_prompt = detected_prompt.decode(errors="ignore")

                        if isinstance(detected_prompt, str):
                            normalized_prompt = detected_prompt.strip()
                            self.device_prompt = normalized_prompt or None
                        else:
                            self.device_prompt = None
                            log_connector_event(
                                "cisco_prompt_ignored",
                                level="warning",
                                device_id=self.device_id,
                                device_name=self.device_name,
                                operation="connect",
                                prompt_type=type(detected_prompt).__name__,
                            )

                        if self.device_prompt:
                            log_connector_event(
                                "cisco_prompt_detected",
                                level="debug",
                                device_id=self.device_id,
                                device_name=self.device_name,
                                operation="connect",
                                detected_prompt=self.device_prompt,
                            )

                            # Auto-enter enable mode if in user exec mode (prompt ends with ">")
                            if self.device_prompt.endswith(">"):
                                log_connector_event(
                                    "cisco_entering_enable_mode",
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
                                    if isinstance(new_prompt, str):
                                        self.device_prompt = new_prompt.strip()
                                    log_connector_event(
                                        "cisco_enable_mode_entered",
                                        device_id=self.device_id,
                                        device_name=self.device_name,
                                        operation="connect",
                                        new_prompt=self.device_prompt,
                                    )
                                except Exception as enable_err:
                                    log_connector_event(
                                        "cisco_enable_mode_failed",
                                        level="warning",
                                        device_id=self.device_id,
                                        device_name=self.device_name,
                                        operation="connect",
                                        error_message=str(enable_err),
                                    )
                                    # Continue anyway - some commands may still work

                        # Disable paging to prevent command output from pausing
                        # This MUST be done after entering enable mode
                        try:
                            await loop.run_in_executor(
                                None,
                                partial(
                                    self.connection.send_command,
                                    "terminal length 0",
                                    read_timeout=10,
                                ),
                            )
                            log_connector_event(
                                "cisco_paging_disabled",
                                level="debug",
                                device_id=self.device_id,
                                device_name=self.device_name,
                                operation="connect",
                            )
                        except Exception as term_err:
                            log_connector_event(
                                "cisco_paging_disable_failed",
                                level="warning",
                                device_id=self.device_id,
                                device_name=self.device_name,
                                operation="connect",
                                error_message=str(term_err),
                            )
                            # Non-fatal: continue anyway

                    except Exception as prompt_err:
                        # Non-fatal: fall back to default prompt detection
                        log_connector_event(
                            "cisco_prompt_detection_failed",
                            level="warning",
                            device_id=self.device_id,
                            device_name=self.device_name,
                            operation="connect",
                            error_message=str(prompt_err),
                        )
                        self.device_prompt = None

                    # Log if we used fallback
                    if attempt_type == "ip_address" and last_error is not None:
                        log_connector_event(
                            "cisco_connection_fallback_success",
                            level="warning",
                            device_id=self.device_id,
                            device_name=self.device_name,
                            operation="connect",
                            fallback_reason=str(last_error),
                            original_host=device.hostname,
                            fallback_host=device.ip_address,
                        )

                    log_connector_event(
                        "cisco_device_connected",
                        device_id=self.device_id,
                        device_name=self.device_name,
                        operation="connect",
                        connection_type=attempt_type,
                        connection_host=host,
                    )
                    return True

                except NetmikoAuthenticationException as e:
                    # Authentication errors should NOT trigger fallback
                    log_connector_event(
                        "cisco_authentication_failed",
                        level="error",
                        error=e,
                        device_id=self.device_id,
                        device_name=self.device_name,
                        operation="connect",
                    )
                    raise ConnectorConnectionError(f"Authentication failed: {e}")

                except (NetmikoTimeoutException, SSHException, OSError) as e:
                    # Network/connectivity errors - try fallback if available
                    last_error = e
                    error_type = type(e).__name__

                    if attempt_type == "hostname" and len(connection_attempts) > 1:
                        # Log and try fallback to IP
                        log_connector_event(
                            "cisco_connection_fallback_triggered",
                            level="warning",
                            device_id=self.device_id,
                            device_name=self.device_name,
                            operation="connect",
                            error_type=error_type,
                            error_message=str(e),
                            failed_host=host,
                            fallback_host=device.ip_address,
                        )
                        continue
                    else:
                        # No more fallback options
                        event_name = (
                            "cisco_connection_timeout"
                            if isinstance(e, NetmikoTimeoutException)
                            else "cisco_ssh_error"
                        )
                        log_connector_event(
                            event_name,
                            level="error",
                            error=e,
                            device_id=self.device_id,
                            device_name=self.device_name,
                            operation="connect",
                        )
                        if isinstance(e, NetmikoTimeoutException):
                            raise ConnectorConnectionError(f"Connection timeout: {e}")
                        elif isinstance(e, SSHException):
                            raise ConnectorConnectionError(f"SSH error: {e}")
                        else:
                            raise ConnectorConnectionError(f"Connection failed: {e}")

                except Exception as e:
                    log_connector_event(
                        "cisco_connection_failed",
                        level="error",
                        error=e,
                        device_id=self.device_id,
                        device_name=self.device_name,
                        operation="connect",
                    )
                    raise ConnectorConnectionError(f"Connection failed: {e}")

            # Should not reach here, but just in case
            raise ConnectorConnectionError(
                f"All connection attempts failed for {self.device_name}: {last_error}"
            )

        except ConnectorConnectionError:
            # Re-raise connector errors as-is
            raise

        except Exception as e:
            # Catch any unexpected errors
            log_connector_event(
                "cisco_connection_failed",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="connect",
            )
            raise ConnectorConnectionError(f"Unexpected connection error: {e}")

    async def disconnect(self) -> None:
        """
        Close SSH connection to device.

        Gracefully closes the SSH connection and cleans up resources.
        """
        if self.connection:
            try:
                log_connector_event(
                    "cisco_device_disconnecting",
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
                    "cisco_device_disconnected",
                    device_id=self.device_id,
                    device_name=self.device_name,
                    operation="disconnect",
                )
            except Exception as e:
                log_connector_event(
                    "cisco_disconnect_error",
                    level="error",
                    error=e,
                    device_id=self.device_id,
                    device_name=self.device_name,
                    operation="disconnect",
                )
                # Still mark as disconnected even if error occurs
                self.is_connected = False
                self.connection = None

    async def execute_command(self, command: str, read_timeout: int = 60) -> str:
        """
        Execute a command on the Cisco device.

        Args:
            command: CLI command to execute
            read_timeout: Timeout in seconds for reading command output (default: 60)

        Returns:
            str: Command output

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If command execution fails
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to device")

        import re

        try:
            log_connector_event(
                "cisco_command_executing",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_command",
                command=command,
            )

            # Build send_command kwargs
            send_kwargs = {
                "command_string": command,
                "read_timeout": read_timeout,
            }

            # Use detected prompt for more reliable command execution
            # This handles devices where hostname doesn't match expected pattern
            # (e.g., FQDN hostnames like SPLDS06-Auto.example.com)
            # NOTE: Skip for NX-OS - it has ANSI codes and different echo behavior
            # that Netmiko's native detection handles better
            if self.device_type != "cisco_nxos":
                if isinstance(self.device_prompt, str) and self.device_prompt.strip():
                    # Escape special regex characters in the prompt and create pattern
                    escaped_prompt = re.escape(self.device_prompt)
                    send_kwargs["expect_string"] = escaped_prompt

            # Run blocking command execution in thread pool
            loop = asyncio.get_event_loop()

            # Use send_command_timing for NX-OS to avoid prompt detection issues
            # NX-OS has ANSI codes and echo behavior that confuse send_command's
            # pattern matching, but send_command_timing works reliably
            if self.device_type == "cisco_nxos":
                output = await loop.run_in_executor(
                    None,
                    partial(
                        self.connection.send_command_timing,
                        send_kwargs["command_string"],
                        delay_factor=2,
                        max_loops=500,
                    ),
                )
            else:
                output = await loop.run_in_executor(
                    None, partial(self.connection.send_command, **send_kwargs)
                )

            log_connector_event(
                "cisco_command_executed",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_command",
                output_length=len(output),
            )
            return output

        except Exception as e:
            log_connector_event(
                "cisco_command_execution_failed",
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
                "cisco_connection_test_failed",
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
        Get device information from Cisco device.

        Retrieves basic device information including hostname, model,
        version, serial number, and uptime.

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
                "cisco_device_info_retrieving",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_device_info",
            )

            # Execute show version command
            version_output = await self.execute_command("show version")

            # Parse basic information (simplified parsing)
            device_info = {
                "raw_output": version_output,
                "device_type": self.device_type,
            }

            # Try to extract common fields
            lines = version_output.split("\n")
            for line in lines:
                line = line.strip()

                # Extract hostname
                if "hostname" in line.lower():
                    parts = line.split()
                    if len(parts) >= 2:
                        device_info["hostname"] = parts[-1]

                # Extract version
                if "version" in line.lower() and "software" in line.lower():
                    device_info["version"] = line

                # Extract serial number
                if "serial" in line.lower() and "number" in line.lower():
                    parts = line.split(":")
                    if len(parts) >= 2:
                        device_info["serial_number"] = parts[-1].strip()

                # Extract model
                if "model" in line.lower() or "cisco" in line.lower():
                    if "bytes" not in line.lower():  # Avoid memory lines
                        device_info["model"] = line

                # Extract uptime
                if "uptime is" in line.lower():
                    parts = line.split("uptime is")
                    if len(parts) >= 2:
                        device_info["uptime"] = parts[1].strip()

            log_connector_event(
                "cisco_device_info_retrieved",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_device_info",
            )
            return device_info

        except Exception as e:
            log_connector_event(
                "cisco_device_info_failed",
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
                "cisco_config_retrieving",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_config",
            )

            # Execute show running-config command
            config = await self.execute_command("show running-config")

            log_connector_event(
                "cisco_config_retrieved",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="get_config",
                config_size=len(config),
            )
            return config

        except Exception as e:
            log_connector_event(
                "cisco_config_retrieval_failed",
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
                "cisco_config_commands_executing",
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
                "cisco_config_commands_executed",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="execute_config_commands",
            )
            return output

        except Exception as e:
            log_connector_event(
                "cisco_config_commands_failed",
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
                "cisco_config_saving",
                level="debug",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="save_config",
            )

            # Run blocking save command in thread pool
            loop = asyncio.get_event_loop()
            output = await loop.run_in_executor(None, self.connection.save_config)

            log_connector_event(
                "cisco_config_saved",
                device_id=self.device_id,
                device_name=self.device_name,
                operation="save_config",
            )
            return output

        except Exception as e:
            log_connector_event(
                "cisco_config_save_failed",
                level="error",
                error=e,
                device_id=self.device_id,
                device_name=self.device_name,
                operation="save_config",
            )
            raise CommandExecutionError(f"Failed to save configuration: {e}")
