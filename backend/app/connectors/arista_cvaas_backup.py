"""Arista CVaaS Backup Connector — REST-based config retrieval."""

from __future__ import annotations

import time
from typing import Any

import httpx
from grpclib import GRPCError
from redis.exceptions import RedisError

from app.connectors.base import (
    ConnectionError as ConnectorConnectionError,
)
from app.connectors.base import (
    ConnectionTestResult,
)
from app.core.logging import logger
from app.core.logging_helpers import log_connector_event
from app.core.redis import get_task_redis
from app.services.cvaas_batch_inventory import lookup_in_snapshot
from app.services.cvaas_client import (
    CvaasContext,
    build_cvaas_context,
    resolve_cvaas_device_by_hostname,
)
from app.services.cvaas_compliance_client import (
    CvaasComplianceClient,
    CvaasComplianceError,
)


class AristaCvaasBackup:
    """Config-backup-only connector for Arista CVaaS.

    Uses cloudvision gRPC inventory v1 to resolve hostname → serial number,
    then compliancecheck REST (`GetConfig`) to fetch the running config.
    Retired the cvprac `get_device_configuration(mac)` path on 2026-04-24.
    """

    def __init__(self) -> None:
        self.is_connected = False
        self.device_id: str | None = None
        self.device_name: str | None = None
        self._ctx: CvaasContext | None = None
        self._system_mac: str | None = None
        self._serial_number: str | None = None

    async def connect(
        self,
        device: Any,
        credential: Any,
        *,
        batch_id: str | None = None,
    ) -> bool:
        self.device_id = str(device.id)
        self.device_name = device.hostname

        if not self.device_name or not str(self.device_name).strip():
            raise ConnectorConnectionError(
                f"Device '{self.device_id}' has empty hostname; cannot resolve CVaaS identity"
            )

        ctx = build_cvaas_context(credential)
        self._ctx = ctx

        match = None
        if batch_id:
            redis = get_task_redis()
            try:
                match = await lookup_in_snapshot(
                    redis, batch_id, ctx.credential_id, device.hostname
                )
                if match is not None:
                    logger.info(
                        "cvaas_inventory_snapshot_hit",
                        batch_id=batch_id,
                        credential_id=ctx.credential_id,
                        hostname=device.hostname,
                    )
                else:
                    logger.info(
                        "cvaas_inventory_snapshot_miss",
                        batch_id=batch_id,
                        credential_id=ctx.credential_id,
                        hostname=device.hostname,
                    )
            except (RedisError, OSError) as redis_err:
                # Transport-level failure against Redis → fall back to live
                # resolver. Anything wider (AttributeError, TypeError…) is a
                # real bug and should surface rather than silently degrade.
                logger.warning(
                    "cvaas_inventory_snapshot_lookup_error",
                    batch_id=batch_id,
                    credential_id=ctx.credential_id,
                    error_type=type(redis_err).__name__,
                    error_message=str(redis_err),
                )
                match = None
            finally:
                # get_task_redis() 建立獨立連線；docstring 要求由呼叫端 aclose。
                # 這是關鍵的 resource-leak 防線：每個 backup task 可能跑 N 台
                # 裝置，少 close 一次就累積一條連線。
                await redis.aclose()

        if match is None:
            try:
                match = await resolve_cvaas_device_by_hostname(ctx, device.hostname)
            except (GRPCError, OSError) as exc:
                raise ConnectorConnectionError(
                    "CVaaS inventory resolve failed for "
                    f"'{device.hostname}' ({type(exc).__name__}: {exc})"
                ) from exc
        if not match:
            raise ConnectorConnectionError(
                f"Device '{device.hostname}' not found or ambiguous in CVaaS inventory"
            )
        if not match.serial_number or not match.system_mac_address:
            raise ConnectorConnectionError(
                "CVaaS inventory returned incomplete entry for "
                f"'{device.hostname}' "
                f"(serial_number={match.serial_number!r}, "
                f"system_mac_address={match.system_mac_address!r})"
            )
        self._system_mac = match.system_mac_address
        self._serial_number = match.serial_number
        self.is_connected = True
        log_connector_event(
            "cvaas_connected",
            device_id=self.device_id,
            hostname=self.device_name,
            system_mac=self._system_mac,
            serial_number=self._serial_number,
        )
        return True

    async def disconnect(self) -> None:
        self.is_connected = False
        self._system_mac = None
        self._serial_number = None
        self._ctx = None

    async def get_config(self) -> str:
        if not self.is_connected or not self._serial_number or not self._ctx:
            raise ConnectorConnectionError("Not connected — call connect() first")
        ctx = self._ctx
        serial = self._serial_number

        try:
            async with CvaasComplianceClient(
                cvaas_host=ctx.cvaas_host,
                api_token=ctx.api_token,
                verify=ctx.cert,
            ) as client:
                return await client.get_running_config(serial)
        except (CvaasComplianceError, httpx.HTTPError, OSError) as exc:
            raise ConnectorConnectionError(
                "Failed to fetch running config for "
                f"'{self.device_name}' ({type(exc).__name__}: {exc})"
            ) from exc

    async def test_connection(self, device: Any, credential: Any) -> ConnectionTestResult:
        start = time.time()
        try:
            await self.connect(device, credential)
            latency = (time.time() - start) * 1000
            return ConnectionTestResult(
                success=True,
                latency_ms=round(latency, 1),
                device_info={
                    "system_mac": self._system_mac,
                    "serial_number": self._serial_number,
                },
            )
        except Exception as e:
            latency = (time.time() - start) * 1000
            return ConnectionTestResult(
                success=False,
                latency_ms=round(latency, 1),
                error_message=str(e),
            )
        finally:
            await self.disconnect()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.is_connected:
            await self.disconnect()
