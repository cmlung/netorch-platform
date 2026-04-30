"""
IOS Command Executor

Executes IOS command scripts on network devices through Netmiko.
"""

import asyncio
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from netmiko.exceptions import (
    NetmikoAuthenticationException,
    NetmikoTimeoutException,
    SSHException,
)

from .base import ExecutionResult, TaskExecutor


class IOSCommandExecutor(TaskExecutor):
    """Executor for plain IOS command scripts."""

    def __init__(self):
        self.running_executions: dict[UUID, bool] = {}

    async def execute(
        self,
        task: Any,
        device: Any | None = None,
        credential: Any | None = None,
        execution_id: UUID | None = None,
        **kwargs,
    ) -> ExecutionResult:
        import logging

        logger = logging.getLogger(__name__)
        # Version marker to verify Celery worker is using latest code
        logger.info(
            "IOSCommandExecutor.execute v2.1 - CiscoConnector-aligned device_type"
        )

        started_at = datetime.now(UTC)

        if not device:
            return ExecutionResult(
                status="failed",
                error="ios_command execution requires a target device",
                return_code=1,
                started_at=started_at,
                ended_at=datetime.now(UTC),
            )

        commands = self._parse_commands(task.script_content)
        if not commands:
            return ExecutionResult(
                status="failed",
                error="No IOS commands found in script content",
                return_code=1,
                started_at=started_at,
                ended_at=datetime.now(UTC),
            )

        try:
            base_params, connection_attempts = self._build_connection_params(device, credential)
        except ValueError as error:
            return ExecutionResult(
                status="failed",
                error=str(error),
                return_code=1,
                started_at=started_at,
                ended_at=datetime.now(UTC),
            )

        timeout = getattr(task, "timeout", 3600)

        try:
            if execution_id:
                self.running_executions[execution_id] = True

            # Try each connection attempt with fallback (consistent with CiscoConnector)
            last_error = None
            for attempt_type, host in connection_attempts:
                connection_params = {**base_params, "host": str(host)}
                try:
                    output = await asyncio.wait_for(
                        asyncio.to_thread(self._run_commands, connection_params, commands),
                        timeout=timeout,
                    )

                    ended_at = datetime.now(UTC)
                    duration = (ended_at - started_at).total_seconds()
                    return ExecutionResult(
                        status="completed",
                        output=output,
                        return_code=0,
                        duration=duration,
                        started_at=started_at,
                        ended_at=ended_at,
                        metadata={
                            "device": getattr(device, "hostname", None),
                            "command_count": len(commands),
                            "connection_type": attempt_type,
                        },
                    )
                except TimeoutError:
                    raise  # Don't fallback on timeout - it's a task-level issue
                except NetmikoAuthenticationException:
                    # Authentication errors should NOT trigger fallback
                    # (wrong credentials won't work on IP either)
                    raise
                except (NetmikoTimeoutException, SSHException, OSError) as e:
                    # Network/connectivity errors - try fallback if available
                    last_error = e
                    if attempt_type == "hostname" and len(connection_attempts) > 1:
                        continue  # Try fallback to IP
                    raise
                except Exception:
                    # Other errors (e.g., command execution errors) - no fallback
                    raise

            # Should not reach here, but handle edge case
            raise last_error or Exception("All connection attempts failed")

        except TimeoutError:
            ended_at = datetime.now(UTC)
            duration = (ended_at - started_at).total_seconds()
            return ExecutionResult(
                status="timeout",
                error=f"Execution exceeded timeout of {timeout} seconds",
                return_code=124,
                duration=duration,
                started_at=started_at,
                ended_at=ended_at,
            )
        except Exception as error:
            ended_at = datetime.now(UTC)
            duration = (ended_at - started_at).total_seconds()
            return ExecutionResult(
                status="failed",
                error=str(error),
                return_code=1,
                duration=duration,
                started_at=started_at,
                ended_at=ended_at,
            )
        finally:
            if execution_id and execution_id in self.running_executions:
                del self.running_executions[execution_id]

    async def validate(self, task: Any) -> bool:
        return len(self._parse_commands(task.script_content)) > 0

    async def cancel(self, execution_id: UUID) -> bool:
        return False

    def _parse_commands(self, content: str) -> list[str]:
        """Parse script content into a list of commands.

        Filters out:
        - Empty lines
        - Comment lines starting with # or !
        - Mode switching commands (conf t, configure terminal, end)
          since send_config_set handles these automatically
        """
        # Commands that should be filtered out (handled by Netmiko automatically)
        skip_commands = {
            "conf t",
            "configure terminal",
            "configure t",
            "config t",
            "end",
        }

        commands: list[str] = []
        for line in content.splitlines():
            # Strip whitespace and remove carriage returns (Windows line endings)
            command = line.strip().replace("\r", "")
            # Also remove any non-printable characters
            command = "".join(char for char in command if char.isprintable() or char == " ")

            # Skip empty lines
            if not command:
                continue

            # Skip comments (# or !)
            if command.startswith("#") or command == "!":
                continue

            # Skip mode switching commands (handled by send_config_set)
            if command.lower() in skip_commands:
                continue

            commands.append(command)
        return commands

    def _build_connection_params(
        self, device: Any, credential: Any | None
    ) -> tuple[dict[str, Any], list[tuple[str, str]]]:
        """Build connection parameters and connection attempts list.

        Returns:
            Tuple of (base_params without host, connection_attempts list)
            connection_attempts is a list of (attempt_type, host) tuples
            to try in order (hostname first, then ip_address as fallback)
        """
        if not credential:
            raise ValueError("ios_command execution requires a credential")

        username = getattr(credential, "username", None)
        encrypted_password = getattr(credential, "encrypted_password", None)
        if not username or not encrypted_password:
            raise ValueError("Credential must include username and password for ios_command")

        from app.services.encryption_service import encryption_service

        password = encryption_service.decrypt(encrypted_password)
        if not password:
            raise ValueError("Failed to decrypt credential password for ios_command")

        # Build connection attempts list (hostname first, IP fallback)
        # This is consistent with CiscoConnector behavior
        hostname = getattr(device, "hostname", None)
        ip_address = getattr(device, "ip_address", None)

        connection_attempts: list[tuple[str, str]] = []
        if hostname:
            connection_attempts.append(("hostname", hostname))
        if ip_address and ip_address != hostname:
            connection_attempts.append(("ip_address", ip_address))

        if not connection_attempts:
            raise ValueError("Target device missing ip_address/hostname")

        # Get SSH port from device metadata (consistent with CiscoConnector)
        device_metadata = getattr(device, "device_metadata", None) or {}
        ssh_port = device_metadata.get("ssh_port", 22) if device_metadata else 22

        base_params = {
            "device_type": self._resolve_device_type(device),
            "port": ssh_port,
            "username": str(username),
            "password": password,
            # Connection timeouts - increased to handle slow devices
            "timeout": 30,
            "conn_timeout": 20,  # Paramiko connection timeout
            "session_timeout": 120,  # Overall session timeout
            "auth_timeout": 30,  # Authentication timeout
            "banner_timeout": 30,  # Banner read timeout
            # Disable fast_cli for devices with non-standard prompts (e.g., FQDN hostnames)
            # This forces Netmiko to use timing-based methods instead of prompt detection
            "fast_cli": False,
            "global_delay_factor": 2,  # Increase delay between commands for reliability
        }

        return base_params, connection_attempts

    def _resolve_device_type(self, device: Any) -> str:
        """Resolve Netmiko device_type from device metadata.

        Uses the SAME logic as CiscoConnector for consistency:
        - Reads from device.device_metadata.subtype (not device.device_type)
        - Falls back to "cisco_ios" if not specified
        """
        # Mapping from device subtype to Netmiko device type
        # Same as CiscoConnector.DEVICE_TYPE_MAP
        device_type_map = {
            "ios": "cisco_ios",
            "ios-xe": "cisco_xe",
            "ios-xr": "cisco_xr",
            "nxos": "cisco_nxos",
            "asa": "cisco_asa",
        }

        device_metadata = getattr(device, "device_metadata", None) or {}
        device_subtype = device_metadata.get("subtype", "ios") if device_metadata else "ios"
        return device_type_map.get(device_subtype, "cisco_ios")

    def _is_exec_command(self, command: str) -> bool:
        """Check if a command should be executed in privileged exec mode.

        These commands run outside of config mode and should use send_command
        or send_command_timing.
        """
        normalized = command.lower().strip()

        # Commands that run in privileged exec mode
        exec_prefixes = (
            "show ",
            "ping ",
            "traceroute ",
            "dir ",
            "more ",
            "copy ",
            "delete ",
            "verify ",
            "debug ",
            "undebug ",
            "terminal ",
            "clear ",
        )

        # Special exec commands (exact match or prefix)
        exec_commands = {
            "wr",
            "wr mem",
            "write",
            "write mem",
            "write memory",
            "reload",
            "enable",
            "disable",
        }

        if normalized.startswith(exec_prefixes):
            return True

        # Check for exact match or prefix match for exec commands
        for exec_cmd in exec_commands:
            if normalized == exec_cmd or normalized.startswith(exec_cmd + " "):
                return True

        return False

    def _run_commands(self, connection_params: dict[str, Any], commands: list[str]) -> str:
        """Execute commands on the device.

        Uses send_command_timing for ALL commands to avoid Netmiko's prompt
        detection issues with devices that have non-standard prompts (FQDN, etc.).
        This is more robust than send_config_set which has internal prompt detection
        that can fail with certain device configurations.
        """
        import logging

        from netmiko import ConnectHandler

        logger = logging.getLogger(__name__)
        output_chunks: list[str] = []
        connection = None
        in_config_mode = False

        try:
            # Connect to device
            logger.info(f"IOSCommandExecutor: Connecting to {connection_params.get('host')}")
            connection = ConnectHandler(**connection_params)

            # Log detected prompt for debugging
            try:
                device_prompt = connection.find_prompt()
                logger.info(f"IOSCommandExecutor: Detected prompt: {device_prompt}")
            except Exception as prompt_err:
                logger.warning(f"IOSCommandExecutor: Prompt detection failed: {prompt_err}")

            for command in commands:
                if self._is_exec_command(command):
                    # If we're in config mode, exit first
                    if in_config_mode:
                        logger.info("IOSCommandExecutor: Exiting config mode for exec command")
                        end_result = connection.send_command_timing("end", read_timeout=10)
                        output_chunks.append(end_result.strip())
                        in_config_mode = False

                    # Execute in privileged exec mode using timing-based method
                    logger.info(f"IOSCommandExecutor: Executing exec command: {command}")
                    result = connection.send_command_timing(command, read_timeout=60)
                    output_chunks.append(f"$ {command}\n{result}")
                else:
                    # Config command - enter config mode if not already
                    if not in_config_mode:
                        logger.info("IOSCommandExecutor: Entering config mode")
                        config_result = connection.send_command_timing(
                            "configure terminal", read_timeout=10
                        )
                        output_chunks.append(config_result.strip())
                        in_config_mode = True

                    # Send config command using timing-based method
                    logger.info(f"IOSCommandExecutor: Executing config command: {command}")
                    result = connection.send_command_timing(command, read_timeout=30)
                    output_chunks.append(f"{command}\n{result}".strip())

            # Exit config mode if still in it
            if in_config_mode:
                logger.info("IOSCommandExecutor: Exiting config mode")
                end_result = connection.send_command_timing("end", read_timeout=10)
                output_chunks.append(end_result.strip())

            return "\n\n".join(output_chunks)

        finally:
            if connection:
                try:
                    connection.disconnect()
                except Exception:
                    pass
