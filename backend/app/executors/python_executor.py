"""
Python Script Executor

Executes Python scripts with device information and credentials injected
as environment variables.
"""

import asyncio
import os
import sys
import tempfile
from datetime import UTC, datetime
from inspect import isawaitable
from typing import Any
from uuid import UUID

from .base import ExecutionResult, TaskExecutor
from .security import SecurityValidator
from .validators import ValidatorRegistry


class PythonScriptExecutor(TaskExecutor):
    """
    Executor for Python scripts.

    Executes Python scripts in isolated processes with device information
    and credentials provided through environment variables.
    """

    def __init__(self):
        self.running_executions: dict[UUID, asyncio.subprocess.Process] = {}

    async def execute(
        self,
        task: Any,
        device: Any | None = None,
        credential: Any | None = None,
        execution_id: UUID | None = None,
        **kwargs,
    ) -> ExecutionResult:
        """
        Execute a Python script with device context.

        Args:
            task: Task object containing script content
            device: Target device object (optional)
            credential: Credential object for authentication (optional)
            **kwargs: Additional parameters

        Returns:
            ExecutionResult with execution status and output
        """
        started_at = datetime.now(UTC)
        progress_callback = kwargs.pop("progress_callback", None)

        # Security Validation
        is_safe, validation_detail = SecurityValidator.validate(task.script_content)
        if not is_safe:
            error_message = (
                validation_detail["message"]
                if isinstance(validation_detail, dict)
                else str(validation_detail)
            )
            return ExecutionResult(
                status="failed",
                output="",
                error=error_message,
                duration=0.0,
                started_at=started_at,
                ended_at=started_at,
                metadata={
                    "script": task.script_content[:200],
                    "validation_detail": validation_detail,
                },
            )

        # Create temporary script file
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False, encoding="utf-8"
        ) as script_file:
            script_file.write(task.script_content)
            script_path = script_file.name

        try:
            # Prepare environment variables
            env_vars = self._prepare_environment(device, credential, task, kwargs)

            # Get timeout from task or use default
            timeout = getattr(task, "timeout", 3600)

            try:
                # Execute script asynchronously
                result = await asyncio.wait_for(
                    self._run_script(script_path, env_vars, execution_id, progress_callback),
                    timeout=timeout,
                )

                ended_at = datetime.now(UTC)
                duration = (ended_at - started_at).total_seconds()

                # Determine status using validator
                device_type = device.device_type if device else "default"
                validator = ValidatorRegistry.get_validator(device_type)
                validation_result = validator.validate(
                    result["stdout"], result["stderr"], result["returncode"]
                )

                status = "completed" if validation_result.is_valid else "failed"
                error_msg = result["stderr"] if result["returncode"] != 0 else None
                if not validation_result.is_valid and validation_result.reason:
                    if error_msg:
                        error_msg += f"\nValidation Error: {validation_result.reason}"
                    else:
                        error_msg = f"Validation Error: {validation_result.reason}"

                # Combine stdout and stderr for full logs
                full_output = result["stdout"]
                if result["stderr"]:
                    if full_output:
                        full_output += "\n--- STDERR ---\n"
                    full_output += result["stderr"]

                if not full_output:
                    full_output = "No output captured."

                return ExecutionResult(
                    status=status,
                    output=full_output,
                    error=error_msg,
                    duration=duration,
                    return_code=result["returncode"],
                    started_at=started_at,
                    ended_at=ended_at,
                    warnings=validation_result.warnings,
                    metadata={
                        "script": task.script_content[:200],  # First 200 chars
                        "device": device.hostname if device else None,
                        "script_path": script_path,
                    },
                )

            except TimeoutError:
                ended_at = datetime.now(UTC)
                duration = (ended_at - started_at).total_seconds()

                return ExecutionResult(
                    status="timeout",
                    error=f"Execution exceeded timeout of {timeout} seconds",
                    duration=duration,
                    started_at=started_at,
                    ended_at=ended_at,
                )

        finally:
            # Clean up temporary script file
            try:
                os.unlink(script_path)
            except Exception:
                pass  # Ignore cleanup errors

    async def _run_script(
        self,
        script_path: str,
        env_vars: dict,
        execution_id: UUID | None = None,
        progress_callback: Any | None = None,
    ) -> dict:
        """
        Run Python script in a subprocess.

        Args:
            script_path: Path to the script file
            env_vars: Environment variables
            execution_id: Execution ID for process tracking

        Returns:
            Dictionary with returncode, stdout, and stderr
        """
        def supports_streaming(stream: Any) -> bool:
            if stream is None:
                return False
            if "unittest.mock" in type(stream).__module__:
                return False
            return callable(getattr(stream, "readline", None))

        # Use asyncio subprocess
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-u",
            script_path,
            env=env_vars,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        # Register process if execution_id provided
        if execution_id:
            self.running_executions[execution_id] = process

        try:
            if (
                not progress_callback
                or not supports_streaming(process.stdout)
                or not supports_streaming(process.stderr)
            ):
                stdout_raw, stderr_raw = await process.communicate()
                return {
                    "returncode": process.returncode,
                    "stdout": stdout_raw.decode(errors="replace") if stdout_raw else "",
                    "stderr": stderr_raw.decode(errors="replace") if stderr_raw else "",
                }

            async def emit_chunk(payload: dict[str, Any]) -> None:
                if not progress_callback:
                    return
                result = progress_callback(payload)
                if isawaitable(result):
                    await result

            async def read_stream(
                stream: asyncio.StreamReader | None,
                stream_name: str,
            ) -> str:
                if stream is None:
                    return ""
                chunks: list[str] = []
                while True:
                    line = await stream.readline()
                    if not line:
                        break
                    if isinstance(line, bytes | bytearray):
                        text = bytes(line).decode(errors="replace")
                    elif isinstance(line, str):
                        text = line
                    else:
                        text = str(line)
                    chunks.append(text)
                    await emit_chunk(
                        {
                            "event": "script_output_chunk",
                            "stream": stream_name,
                            "message": text.rstrip("\n"),
                        }
                    )
                return "".join(chunks)

            stdout, stderr = await asyncio.gather(
                read_stream(process.stdout, "stdout"),
                read_stream(process.stderr, "stderr"),
            )
            await process.wait()

            return {
                "returncode": process.returncode,
                "stdout": stdout,
                "stderr": stderr,
            }
        finally:
            # Cleanup registration
            if execution_id and execution_id in self.running_executions:
                del self.running_executions[execution_id]

    def _prepare_environment(
        self,
        device: Any | None,
        credential: Any | None,
        task: Any,
        kwargs: dict,
    ) -> dict:
        """
        Prepare environment variables for script execution.

        Args:
            device: Device object
            credential: Credential object
            task: Task object
            kwargs: Additional parameters

        Returns:
            Dictionary of environment variables
        """
        # Start with current environment
        env_vars = os.environ.copy()
        env_vars["PYTHONUNBUFFERED"] = "1"

        # Add device information if available
        if device:
            env_vars["DEVICE_HOSTNAME"] = str(device.hostname)
            env_vars["DEVICE_IP"] = str(device.ip_address)

            # Map device_type to Netmiko-compatible device_type
            # This allows Python scripts to use DEVICE_TYPE directly with Netmiko
            netmiko_device_type_map = {
                "arista": "arista_eos",
                "cisco": "cisco_ios",
                "juniper": "juniper_junos",
                "hp": "hp_procurve",
                "dell": "dell_os10",
            }
            # Use mapped value if available, otherwise use original
            device_type_value = netmiko_device_type_map.get(
                device.device_type.lower(), device.device_type
            )
            env_vars["DEVICE_TYPE"] = str(device_type_value)

            if hasattr(device, "vendor") and device.vendor:
                env_vars["DEVICE_VENDOR"] = str(device.vendor)

            if hasattr(device, "location") and device.location:
                env_vars["DEVICE_LOCATION"] = str(device.location)

        # Add credential information if available
        if credential:
            if hasattr(credential, "username") and credential.username:
                env_vars["CREDENTIAL_USERNAME"] = str(credential.username)

            # Decrypt password from encrypted_password field
            if hasattr(credential, "encrypted_password") and credential.encrypted_password:
                try:
                    from app.services.encryption_service import encryption_service

                    password = encryption_service.decrypt(credential.encrypted_password)
                    env_vars["CREDENTIAL_PASSWORD"] = password
                except Exception as e:
                    from app.core.logging_helpers import log_error_with_context

                    log_error_with_context(
                        "password_decryption_failed",
                        e,
                        credential_id=str(credential.id) if hasattr(credential, "id") else None,
                    )

            # Decrypt API token if available
            if hasattr(credential, "encrypted_api_token") and credential.encrypted_api_token:
                try:
                    from app.services.encryption_service import encryption_service

                    api_token = encryption_service.decrypt(credential.encrypted_api_token)
                    env_vars["CREDENTIAL_API_TOKEN"] = api_token
                except Exception as e:
                    from app.core.logging_helpers import log_error_with_context

                    log_error_with_context(
                        "api_token_decryption_failed",
                        e,
                        credential_id=str(credential.id) if hasattr(credential, "id") else None,
                    )

        # Add group variables if available
        if device and hasattr(device, "groups") and device.groups:
            # Iterate through groups and merge variables
            # Note: Later groups override earlier ones if keys conflict
            for group in device.groups:
                if hasattr(group, "variables") and group.variables:
                    for key, value in group.variables.items():
                        # Inject as is (e.g., MIST_ORG_ID)
                        # Ensure key is string and valid env var name
                        env_key = str(key)
                        env_vars[env_key] = str(value)

        # Add task parameters if available
        if hasattr(task, "parameters") and task.parameters:
            # Convert task parameters to environment variables
            # Prefix with TASK_PARAM_ to avoid conflicts
            for key, value in task.parameters.items():
                env_key = f"TASK_PARAM_{key.upper()}"
                env_vars[env_key] = str(value)

        # Add any additional kwargs as environment variables
        for key, value in kwargs.items():
            if isinstance(value, str | int | float | bool):
                env_key = f"EXEC_{key.upper()}"
                env_vars[env_key] = str(value)

        return env_vars

    async def validate(self, task: Any) -> bool:
        """
        Validate Python script syntax.

        Args:
            task: Task object containing script

        Returns:
            True if script has valid Python syntax
        """
        try:
            # Try to compile the script
            compile(task.script_content, "<string>", "exec")
            return True
        except SyntaxError:
            return False
        except Exception:
            return False

    async def cancel(self, execution_id: UUID) -> bool:
        """
        Cancel a running Python script execution.

        Args:
            execution_id: ID of execution to cancel

        Returns:
            True if cancelled successfully
        """
        if execution_id in self.running_executions:
            process = self.running_executions[execution_id]
            try:
                process.terminate()
                # We don't need to wait here, communicate() in _run_script will return
                return True
            except Exception:
                return False

        return False
