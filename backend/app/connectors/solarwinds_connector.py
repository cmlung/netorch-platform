"""
SolarWinds Device Connector

This module provides a connector for SolarWinds Orion platform
using the SWIS (SolarWinds Information Service) REST/JSON API.
"""

from typing import Any

import httpx

from app.connectors.base import (
    CommandExecutionError,
    DeviceConnector,
)
from app.connectors.base import (
    ConnectionError as ConnectorConnectionError,
)
from app.core.logging_helpers import log_connector_event
from app.services.encryption_service import encryption_service


class SolarWindsConnector(DeviceConnector):
    """
    Connector for SolarWinds Orion platform using SWIS REST/JSON API.

    Supports SolarWinds NPM, NCM, and other Orion modules.
    Uses SWIS REST/JSON API connections via httpx.

    Example:
        connector = SolarWindsConnector()
        await connector.connect(device, credential)
        info = await connector.get_device_info()
        await connector.disconnect()
    """

    def __init__(self):
        """Initialize SolarWinds connector."""
        super().__init__()
        self.connection: httpx.AsyncClient | None = None
        self.server_hostname: str | None = None
        self.base_url: str | None = None
        self.auth: tuple[str, str | None] | None = None

    async def connect(self, device: Any, credential: Any) -> bool:
        """
        Establish connection to SolarWinds Orion SWIS REST/JSON API.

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
            verify_ssl = metadata.get("verify_ssl", True)
            port = metadata.get("port", 17774)  # Default SWIS port (HTTPS)
            swis_path = metadata.get("swis_path", "/SolarWinds/InformationService/v3/Json")

            # Use hostname or IP address
            self.server_hostname = device.hostname or device.ip_address

            log_connector_event(
                "solarwinds_connecting",
                server_hostname=self.server_hostname,
                username=credential.username,
            )

            # Decrypt password from encrypted_password field
            password = None
            if credential.encrypted_password:
                try:
                    password = encryption_service.decrypt(credential.encrypted_password)
                except Exception as e:
                    log_connector_event("password_decryption_failed", level="error", error=e)
                    raise ConnectorConnectionError(f"Failed to decrypt credential password: {e}")

            self.base_url = f"https://{self.server_hostname}:{port}{swis_path}".rstrip("/")
            self.connection = httpx.AsyncClient(verify=verify_ssl, timeout=30.0)
            self.auth = (credential.username, password)

            # Test connection by querying server info
            await self._query("SELECT ServerName, Version FROM Orion.Websites")

            self.is_connected = True
            log_connector_event("solarwinds_connected", server_hostname=self.server_hostname)
            return True

        except Exception as e:
            log_connector_event(
                "solarwinds_connection_failed",
                level="error",
                error=e,
                server_hostname=self.server_hostname,
            )
            raise ConnectorConnectionError(f"Connection failed: {e}")

    async def disconnect(self) -> None:
        """
        Close connection to SolarWinds SWIS REST/JSON API.

        SWIS is stateless HTTP(S), so this mainly cleans up resources.
        """
        if self.connection:
            try:
                log_connector_event("Disconnecting from SolarWinds Orion", level="debug")
                await self.connection.aclose()
                self.connection = None
                self.is_connected = False
                log_connector_event("Successfully disconnected from SolarWinds Orion")
            except Exception as e:
                log_connector_event("solarwinds_disconnect_error", level="error", error=e)
                self.is_connected = False
                self.connection = None

    async def execute_command(self, command: str) -> str:
        """
        Execute a command on SolarWinds.

        Note: SolarWinds uses SWQL queries, not CLI commands.
        This method provides limited command mapping for compatibility.

        Args:
            command: Command string (SWQL query or mapped command)

        Returns:
            str: Command result

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If command execution fails
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to SolarWinds Orion")

        try:
            command_lower = command.lower().strip()

            # Map common commands to SWQL queries
            if command_lower in ["show version", "get version"]:
                info = await self.get_device_info()
                return str(info)

            elif command_lower.startswith("select "):
                # Execute SWQL query
                result = await self.query(command)
                return str(result)

            else:
                raise CommandExecutionError(
                    f"Command '{command}' not supported. "
                    "Use SWQL queries (SELECT ...) or specific API methods."
                )

        except Exception as e:
            log_connector_event("solarwinds_command_execution_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to execute command '{command}': {e}")

    async def test_connection(self, device: Any, credential: Any) -> bool:
        """
        Test if connection to SolarWinds is possible.

        Args:
            device: Device model instance
            credential: Credential model instance

        Returns:
            bool: True if connection test successful, False otherwise
        """
        try:
            await self.connect(device, credential)
            await self.disconnect()
            return True
        except Exception as e:
            log_connector_event(
                "solarwinds_connection_test_failed",
                level="warning",
                hostname=device.hostname,
                error_type=type(e).__name__,
                error_message=str(e),
            )
            return False

    async def get_device_info(self) -> dict[str, Any]:
        """
        Get SolarWinds Orion server information.

        Retrieves server version, modules, and configuration.

        Returns:
            dict: Server information

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve info
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to SolarWinds Orion")

        try:
            log_connector_event("Retrieving SolarWinds Orion information", level="debug")

            server_info = await self._query("SELECT ServerName, Version, IP FROM Orion.Websites")
            modules_info = await self._query("SELECT ModuleName, ModuleVersion FROM Orion.Modules")

            device_info = {
                "server": server_info.get("results", []) if server_info else [],
                "modules": modules_info.get("results", []) if modules_info else [],
                "hostname": self.server_hostname,
            }

            log_connector_event("Successfully retrieved SolarWinds Orion information")
            return device_info

        except Exception as e:
            log_connector_event("solarwinds_server_info_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve server information: {e}")

    async def get_config(self) -> str:
        """
        Get SolarWinds configuration.

        Returns:
            str: Configuration as JSON string

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve config
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to SolarWinds Orion")

        try:
            log_connector_event("Retrieving SolarWinds configuration", level="debug")
            device_info = await self.get_device_info()
            import json

            return json.dumps(device_info, indent=2)
        except Exception as e:
            log_connector_event("solarwinds_config_retrieval_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve configuration: {e}")

    async def _query(self, swql_query: str, parameters: dict | None = None) -> dict[str, Any]:
        if not self.connection or not self.auth or not self.base_url:
            raise ConnectorConnectionError("Not connected to SolarWinds Orion")

        payload = {"query": swql_query, "parameters": parameters or {}}
        response = await self.connection.post(
            f"{self.base_url}/Query",
            json=payload,
            auth=self.auth,
        )
        response.raise_for_status()
        return response.json()

    async def query(self, swql_query: str, parameters: dict | None = None) -> dict[str, Any]:
        """
        Execute a SWQL query.

        Args:
            swql_query: SWQL query string

        Returns:
            dict: Query results

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If query fails
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to SolarWinds Orion")

        try:
            log_connector_event("solarwinds_swql_query_executing", level="debug", query=swql_query)

            result = await self._query(swql_query, parameters=parameters)

            log_connector_event("SWQL query executed successfully")
            return result

        except Exception as e:
            log_connector_event("solarwinds_swql_query_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to execute query: {e}")

    async def get_nodes(self, limit: int = 100) -> list[dict[str, Any]]:
        """
        Get monitored nodes from SolarWinds.

        Args:
            limit: Maximum number of nodes to retrieve

        Returns:
            list: List of node objects

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If unable to retrieve nodes
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to SolarWinds Orion")

        try:
            log_connector_event("solarwinds_nodes_retrieving", level="debug", limit=limit)

            query = f"""
                SELECT TOP {int(limit)}
                    NodeID, Caption, IPAddress, Status, StatusDescription,
                    MachineType, Vendor, Location
                FROM Orion.Nodes
                ORDER BY NodeID
            """

            result = await self.query(query)
            nodes = result.get("results", []) if result else []

            log_connector_event("solarwinds_nodes_retrieved", node_count=len(nodes))
            return nodes

        except Exception as e:
            log_connector_event("solarwinds_nodes_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve nodes: {e}")

    async def get_node_by_ip(self, ip_address: str) -> dict[str, Any] | None:
        """
        Get a specific node by IP address.

        Args:
            ip_address: IP address of the node

        Returns:
            dict or None: Node information if found

        Raises:
            ConnectorConnectionError: If not connected
            CommandExecutionError: If query fails
        """
        if not self.is_connected or not self.connection:
            raise ConnectorConnectionError("Not connected to SolarWinds Orion")

        try:
            log_connector_event(
                "solarwinds_node_by_ip_retrieving", level="debug", ip_address=ip_address
            )

            query = """
                SELECT NodeID, Caption, IPAddress, Status, StatusDescription,
                       MachineType, Vendor, Location
                FROM Orion.Nodes
                WHERE IPAddress = @ip_address
            """

            result = await self.query(query, parameters={"ip_address": ip_address})
            nodes = result.get("results", []) if result else []

            if nodes:
                log_connector_event("solarwinds_node_found", ip_address=ip_address)
                return nodes[0]
            else:
                log_connector_event("solarwinds_node_not_found", ip_address=ip_address)
                return None

        except Exception as e:
            log_connector_event("solarwinds_node_by_ip_failed", level="error", error=e)
            raise CommandExecutionError(f"Failed to retrieve node: {e}")
