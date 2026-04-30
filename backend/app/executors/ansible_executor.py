"""
Ansible Playbook Executor

Executes Ansible playbooks on target devices using ansible-runner.
"""

import asyncio
import json
import os
import re
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import yaml

from .base import ExecutionResult, TaskExecutor
from .validators import ValidatorRegistry


class AnsibleExecutor(TaskExecutor):
    """
    Executor for Ansible playbooks.

    Uses ansible-runner to execute playbooks with proper inventory
    and credential management.
    """

    def __init__(self):
        self.running_executions: dict[UUID, Any] = {}

    async def execute(
        self,
        task: Any,
        device: Any | None = None,
        credential: Any | None = None,
        **kwargs,
    ) -> ExecutionResult:
        """
        Execute an Ansible playbook on the target device.

        Args:
            task: Task object containing playbook content
            device: Target device object
            credential: Credential object for authentication
            **kwargs: Additional parameters

        Returns:
            ExecutionResult with execution status and output
        """
        started_at = datetime.now(UTC)

        # Check if ansible-runner is available (Unix/Linux/WSL/Docker)
        import importlib.util

        if importlib.util.find_spec("ansible_runner") is None:
            # ansible-runner not available
            import platform

            system = platform.system()

            ended_at = datetime.now(UTC)
            error_msg = (
                f"ansible-runner not available on {system}. "
                "Ansible tasks require a Unix/Linux environment. "
            )

            if system == "Windows":
                error_msg += (
                    "Please run Celery worker in Docker or WSL:\n"
                    "  - Docker: docker-compose up celery-worker\n"
                    "  - WSL: Use start_celery_wsl.bat"
                )
            else:
                error_msg += "Please install: pip install ansible-runner"

            return ExecutionResult(
                status="failed",
                error=error_msg,
                started_at=started_at,
                ended_at=ended_at,
            )

        # Create temporary directory for playbook and artifacts
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = Path(tmpdir)

            # Write playbook to temporary file
            playbook_path = tmpdir_path / "playbook.yml"
            playbook_path.write_text(task.script_content)

            # Prepare inventory
            inventory = self._prepare_inventory(device, credential)

            # Write inventory as JSON to avoid PyYAML type coercion issues.
            # PyYAML silently converts strings like "yes"/"no"/"true" to booleans
            # and may corrupt passwords containing special YAML characters (#, :, {}).
            # JSON has no such ambiguity and is natively supported by Ansible.
            inventory_path = tmpdir_path / "inventory.json"
            inventory_path.write_text(json.dumps(inventory, indent=2))

            # Create ansible.cfg for SSH compatibility with network devices
            # ssh_type = auto: prefers libssh (ansible-pylibssh) when available,
            # falls back to paramiko for legacy devices with weak KEX algorithms.
            # Per-host ssh_type is set in inventory based on device metadata.
            ansible_cfg_path = tmpdir_path / "ansible.cfg"
            ansible_cfg_content = """[defaults]
host_key_checking = False
timeout = 30
nocolor = True
deprecation_warnings = False
system_warnings = False
command_warnings = False

[persistent_connection]
ssh_type = auto
connect_timeout = 30
command_timeout = 30
buffer_read_timeout = 0.1

[paramiko_connection]
host_key_checking = False
host_key_auto_add = True
look_for_keys = False
"""
            ansible_cfg_path.write_text(ansible_cfg_content)

            # Prepare environment variables
            env_vars = os.environ.copy()

            # Ensure the venv's bin directory is in PATH so that
            # ansible-runner can find ansible-playbook when spawning
            # subprocesses (supervisord does not activate the venv,
            # so PATH may not include .venv/bin/).
            venv_bin = str(Path(sys.executable).parent)
            current_path = env_vars.get("PATH", "")
            if venv_bin not in current_path.split(os.pathsep):
                env_vars["PATH"] = venv_bin + os.pathsep + current_path

            # Point to our custom ansible.cfg
            env_vars["ANSIBLE_CONFIG"] = str(ansible_cfg_path)

            # Get timeout from task or use default
            timeout = getattr(task, "timeout", 3600)

            try:
                # Run playbook asynchronously
                runner = await asyncio.wait_for(
                    self._run_playbook(
                        tmpdir,
                        str(playbook_path),
                        str(inventory_path),
                        env_vars,
                    ),
                    timeout=timeout,
                )

                ended_at = datetime.now(UTC)
                duration = (ended_at - started_at).total_seconds()

                # Collect output
                stdout = self._collect_stdout(runner)
                stderr = self._collect_stderr(runner)

                # Determine status using validator
                device_type = device.device_type if device else "default"
                validator = ValidatorRegistry.get_validator(device_type)
                validation_result = validator.validate(stdout, stderr, runner.rc)

                status = "completed" if validation_result.is_valid else "failed"
                error_msg = stderr if runner.rc != 0 else None

                # Extract Ansible task error messages from stdout.
                # Ansible reports task failures (including auth errors) in
                # stdout as 'fatal: ... "msg": "..."'. We must surface these
                # in result.error so that the multi-credential retry loop
                # in execution_tasks.py can detect auth errors via
                # is_auth_error() and try the next credential.
                if runner.rc != 0 and stdout:
                    ansible_error = self._extract_ansible_error(stdout)
                    if ansible_error:
                        error_msg = f"{ansible_error}\n{error_msg}" if error_msg else ansible_error

                if not validation_result.is_valid and validation_result.reason:
                    if error_msg:
                        error_msg += f"\nValidation Error: {validation_result.reason}"
                    else:
                        error_msg = f"Validation Error: {validation_result.reason}"

                return ExecutionResult(
                    status=status,
                    output=stdout,
                    error=error_msg,
                    duration=duration,
                    return_code=runner.rc,
                    started_at=started_at,
                    ended_at=ended_at,
                    warnings=validation_result.warnings,
                    metadata={
                        "playbook": task.script_content[:200],  # First 200 chars
                        "device": device.hostname if device else None,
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

    async def _run_playbook(
        self,
        private_data_dir: str,
        playbook_path: str,
        inventory_path: str,
        env_vars: dict,
    ) -> Any:
        """
        Run ansible playbook in a separate thread to avoid blocking.
        """
        import ansible_runner

        # Run in executor to avoid blocking event loop
        loop = asyncio.get_event_loop()
        runner = await loop.run_in_executor(
            None,
            lambda: ansible_runner.run(
                private_data_dir=private_data_dir,
                playbook=playbook_path,
                inventory=inventory_path,
                envvars=env_vars,
                quiet=False,
                suppress_env_files=True,
            ),
        )

        return runner

    def _prepare_inventory(
        self,
        device: Any | None,
        credential: Any | None,
    ) -> dict:
        """
        Prepare Ansible inventory from device and credential.

        Args:
            device: Device object
            credential: Credential object

        Returns:
            Inventory dictionary
        """
        if not device:
            # No device specified, return empty inventory
            return {"all": {"hosts": {}}}

        # Ensure we have a valid IP address
        if not device.ip_address:
            raise ValueError(f"Device {device.hostname} has no IP address configured")

        host_vars = {
            "ansible_host": device.ip_address,
        }

        # Set SSH port from device metadata (match CiscoConnector behavior)
        ssh_port = 22
        if hasattr(device, "device_metadata") and device.device_metadata:
            ssh_port = device.device_metadata.get("ssh_port", 22)
        if ssh_port != 22:
            host_vars["ansible_port"] = ssh_port

        # Map device_type to ansible_network_os
        network_os_map = {
            "cisco": "ios",
            "cisco_ios": "ios",
            "arista": "eos",
            "arista_eos": "eos",
            "juniper": "junos",
            "juniper_junos": "junos",
        }

        # Set ansible_network_os based on device type
        if device.device_type:
            device_type_lower = device.device_type.lower()
            network_os = network_os_map.get(device_type_lower, device_type_lower)
            host_vars["ansible_network_os"] = network_os

            # Set connection type for network devices
            host_vars["ansible_connection"] = "ansible.netcommon.network_cli"

            # Determine SSH type: libssh (modern) vs paramiko (legacy device compat)
            # Legacy devices often only support SHA-1 KEX algorithms which libssh rejects.
            # Default to paramiko for broad compatibility; opt-in to libssh via
            # device metadata: {"ssh_type": "libssh"}
            ssh_type = "paramiko"
            if hasattr(device, "device_metadata") and device.device_metadata:
                ssh_type = device.device_metadata.get("ssh_type", "paramiko")
            host_vars["ansible_network_cli_ssh_type"] = ssh_type

            # Paramiko settings (moved from ansible.cfg [paramiko_connection]
            # to inventory host_vars to avoid deprecation warnings)
            if ssh_type == "paramiko":
                host_vars["ansible_paramiko_host_key_auto_add"] = True
                host_vars["ansible_paramiko_look_for_keys"] = False

        # Add credential information if available
        if credential:
            if credential.username:
                host_vars["ansible_user"] = credential.username

            # Try to get password (support both encrypted and decrypted for testing)
            password = None
            if hasattr(credential, "encrypted_password") and credential.encrypted_password:
                try:
                    from app.services.encryption_service import encryption_service

                    password = encryption_service.decrypt(credential.encrypted_password)
                except Exception as e:
                    from app.core.logging_helpers import log_error_with_context

                    log_error_with_context("credential_password_decryption_failed", e)
                    # Fallback to decrypted_password if available (for testing)
                    if hasattr(credential, "decrypted_password"):
                        password = credential.decrypted_password
                    else:
                        raise ValueError(f"Failed to decrypt credential password: {e}")
            elif hasattr(credential, "decrypted_password") and credential.decrypted_password:
                password = credential.decrypted_password

            if password:
                host_vars["ansible_password"] = password

            # Enable mode (become) for Cisco devices — mirrors CiscoConnector behavior
            # Priority: credential_metadata.enable_password > login password
            enable_password = password  # Default: use login password
            if (
                hasattr(credential, "credential_metadata")
                and credential.credential_metadata
                and credential.credential_metadata.get("enable_password")
            ):
                enable_password = credential.credential_metadata["enable_password"]

            if enable_password:
                host_vars["ansible_become"] = True
                host_vars["ansible_become_method"] = "enable"
                host_vars["ansible_become_password"] = enable_password

            # Handle SSH key if provided
            if hasattr(credential, "encrypted_ssh_key") and credential.encrypted_ssh_key:
                try:
                    from app.services.encryption_service import encryption_service

                    ssh_key = encryption_service.decrypt(credential.encrypted_ssh_key)
                    # Write SSH key to temporary file
                    # Note: This is handled in the temporary directory context
                    host_vars["ansible_ssh_private_key_content"] = ssh_key
                except Exception as e:
                    from app.core.logging_helpers import log_error_with_context

                    log_error_with_context("credential_ssh_key_decryption_failed", e)

        # Add group variables if available
        if device and hasattr(device, "groups") and device.groups:
            # Iterate through groups and merge variables
            # Note: Later groups override earlier ones if keys conflict
            for group in device.groups:
                if hasattr(group, "variables") and group.variables:
                    for key, value in group.variables.items():
                        # Inject as is (e.g., MIST_ORG_ID)
                        # Ensure key is string
                        host_vars[str(key)] = str(value)

        # Build inventory structure
        # Use a simple identifier as the host key, not the hostname
        # This prevents Ansible from trying to resolve the hostname
        host_key = device.hostname if device.hostname else "target_device"

        inventory = {"all": {"hosts": {host_key: host_vars}}}

        return inventory

    @staticmethod
    def _extract_ansible_error(stdout: str) -> str | None:
        """Extract task error messages from Ansible stdout.

        Ansible reports task failures as JSON in stdout, e.g.:
            fatal: [host]: FAILED! => {"msg": "Failed to authenticate: ..."}

        We extract the "msg" value so that callers (like the multi-credential
        retry loop) can inspect the *actual* error reason.
        """
        # Try JSON extraction: handle escaped quotes in msg value
        msg_match = re.search(r'"msg"\s*:\s*"((?:[^"\\]|\\.)+)"', stdout)
        if msg_match:
            return msg_match.group(1).replace('\\"', '"')

        # Fallback: look for [ERROR] lines from Ansible
        error_match = re.search(r"\[ERROR\][:\s]*(.+)", stdout)
        if error_match:
            return error_match.group(1).strip()

        return None

    _ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
    _BLANK_LINES_RE = re.compile(r"\n{3,}")

    @classmethod
    def _clean_output(cls, text: str) -> str:
        """Strip ANSI escape codes and Ansible warning/deprecation noise from output."""
        text = cls._ANSI_RE.sub("", text)
        lines = text.splitlines(keepends=True)
        cleaned: list[str] = []
        skip_until_blank = False
        for line in lines:
            stripped = line.strip()
            if "[WARNING]" in stripped or "[DEPRECATION WARNING]" in stripped:
                skip_until_blank = True
                continue
            if skip_until_blank:
                if stripped == "" or stripped.startswith(
                    ("PLAY ", "TASK ", "ok:", "changed:", "fatal:", "skipping:")
                ):
                    skip_until_blank = False
                else:
                    continue
            cleaned.append(line)
        return cls._BLANK_LINES_RE.sub("\n\n", "".join(cleaned)).strip()

    def _collect_runner_output(self, runner: Any, attr: str) -> str:
        """Collect and clean stdout or stderr from ansible-runner."""
        try:
            source = getattr(runner, attr, None)
            if not source:
                return ""
            raw = source.read() if hasattr(source, "read") else str(source)
            return self._clean_output(raw)
        except Exception:
            return ""

    def _collect_stdout(self, runner: Any) -> str:
        return self._collect_runner_output(runner, "stdout")

    def _collect_stderr(self, runner: Any) -> str:
        return self._collect_runner_output(runner, "stderr")

    async def validate(self, task: Any) -> bool:
        """
        Validate Ansible playbook syntax.

        Args:
            task: Task object containing playbook

        Returns:
            True if playbook is valid YAML
        """
        try:
            playbook = yaml.safe_load(task.script_content)
            return isinstance(playbook, list | dict)
        except yaml.YAMLError:
            return False
        except Exception:
            return False

    async def cancel(self, execution_id: UUID) -> bool:
        """
        Cancel a running Ansible execution.

        Args:
            execution_id: ID of execution to cancel

        Returns:
            True if cancelled successfully
        """
        # Note: ansible-runner doesn't provide easy cancellation
        # This would require process management
        # For now, return False indicating cancellation not supported
        return False
