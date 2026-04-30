# Device Connectors

This module provides the device-connector infrastructure for the
NetOrch Platform. It defines a uniform interface for connecting to and
managing a variety of network devices.

## Architecture Overview

### `DeviceConnector` (abstract base class)

`DeviceConnector` is the abstract base class for every device
connector. It defines the following core methods:

- `connect(device, credential)` — open a connection to the device
- `disconnect()` — close the connection
- `execute_command(command)` — run a command on the device
- `test_connection(device, credential)` — test whether a connection is
  possible
- `get_device_info()` — fetch device metadata

### `ConnectorRegistry`

`ConnectorRegistry` is a registry-pattern implementation that manages
the set of supported device-connector types.

It provides:

- Registering a new connector type
- Retrieving the connector for a given device type
- Listing all supported device types
- Checking whether a given device type is supported

## Usage

### 1. Writing a Custom Connector

```python
from app.connectors.base import DeviceConnector

class MyDeviceConnector(DeviceConnector):
    """Custom device connector."""

    async def connect(self, device, credential) -> bool:
        # Connection logic
        self.connection = create_connection(device, credential)
        self.is_connected = True
        return True

    async def disconnect(self) -> None:
        # Disconnection logic
        if self.connection:
            self.connection.close()
        self.is_connected = False

    async def execute_command(self, command: str) -> str:
        # Command execution logic
        if not self.is_connected:
            raise ConnectionError("Not connected to device")
        return self.connection.send_command(command)

    async def test_connection(self, device, credential) -> bool:
        # Connection test logic
        try:
            await self.connect(device, credential)
            await self.disconnect()
            return True
        except Exception:
            return False

    async def get_device_info(self) -> dict:
        # Retrieve device metadata
        if not self.is_connected:
            raise ConnectionError("Not connected to device")
        return {
            "hostname": self.connection.hostname,
            "model": self.connection.model,
            "version": self.connection.version,
        }
```

### 2. Registering a Connector

```python
from app.connectors.registry import ConnectorRegistry

ConnectorRegistry.register("my_device", MyDeviceConnector)
```

### 3. Using a Connector

```python
# Get an instance
connector = ConnectorRegistry.get_connector("my_device")

# Connect
await connector.connect(device, credential)

# Execute a command
result = await connector.execute_command("show version")

# Fetch device info
info = await connector.get_device_info()

# Disconnect
await connector.disconnect()
```

### 4. Using as an Async Context Manager

```python
# The connection is closed automatically when leaving the block.
async with ConnectorRegistry.get_connector("my_device") as connector:
    await connector.connect(device, credential)
    result = await connector.execute_command("show version")
```

## Supported Device Types

The following types are planned or implemented:

- **Cisco** — Cisco switches and routers (SSH via Netmiko)
- **Arista** — Arista switches (eAPI)
- **Meraki** — Cisco Meraki devices (Dashboard API)
- **Infoblox** — Infoblox DNS/DHCP/IPAM (REST API)
- **Mist** — Juniper Mist access points (REST API)
- **SolarWinds** — SolarWinds monitoring platform (REST API)
- **BIND** — Linux BIND DNS server (SSH)

## Error Handling

The connector module defines the following exceptions:

- `ConnectionError` — raised when a connection fails
- `CommandExecutionError` — raised when command execution fails
- `DeviceNotSupportedError` — raised for an unsupported device type

Example:

```python
from app.connectors.base import DeviceNotSupportedError

try:
    connector = ConnectorRegistry.get_connector("unsupported_device")
except DeviceNotSupportedError as e:
    print(f"Device type not supported: {e}")
```

## Registry API

### Register a connector

```python
ConnectorRegistry.register(device_type: str, connector_class: Type[DeviceConnector])
```

### Get a connector instance

```python
connector = ConnectorRegistry.get_connector(device_type: str) -> DeviceConnector
```

### Check support

```python
is_supported = ConnectorRegistry.is_supported(device_type: str) -> bool
```

### List all supported types

```python
types = ConnectorRegistry.list_supported_types() -> list[str]
```

### Unregister

```python
success = ConnectorRegistry.unregister(device_type: str) -> bool
```

### Get the connector class (not an instance)

```python
connector_class = ConnectorRegistry.get_connector_class(device_type: str) -> Type[DeviceConnector]
```

### Clear the registry

```python
ConnectorRegistry.clear()  # primarily for tests
```

## Tests

Run the connector tests:

```bash
uv run pytest tests/test_connector_registry.py -v
```

## Examples

See `backend/examples/connector_example.py` for a full worked example.

Run it:

```bash
uv run python examples/connector_example.py
```

## Extensibility

The architecture is designed to be extensible:

1. **New device types** — implement `DeviceConnector` and call
   `register()`.
2. **Dynamic loading** — connectors can be registered at runtime.
3. **Plugins** — external connector plugins can be added in the future.

## Best Practices

1. **Use async context managers** whenever possible to ensure
   connections close cleanly.
2. **Handle errors** — always handle `ConnectionError` and
   `DeviceNotSupportedError`.
3. **Test before running** — use `test_connection()` to validate
   connectivity before dispatching work.
4. **Clean up** — make sure `disconnect()` releases every resource.
5. **Log** — add sensible logging inside connectors to aid debugging.

## Roadmap

- Implement concrete connectors (Cisco, Arista, Meraki, etc.)
- Integrate with the Task Execution Engine
- Add connection pooling
- Add retry logic
- Add performance monitoring
