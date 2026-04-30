"""
SolarWinds SWIS REST/JSON service
"""

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import logger
from app.models.credential import Credential
from app.services.encryption_service import encryption_service


class SolarWindsService:
    """Service for SolarWinds SWIS REST/JSON queries"""

    DEFAULT_SWIS_PORT = 17774
    DEFAULT_SWIS_PATH = "/SolarWinds/InformationService/v3/Json"
    DEFAULT_VERIFY_SSL = True
    DEFAULT_STATUS_UP = 1
    DEFAULT_OBJECT_SUBTYPES = ["Router", "Switch"]
    DEFAULT_EXCLUDE_DESCRIPTIONS: list[str] = []  # e.g., ["NX-OS", "Nexus"]
    DEFAULT_VENDOR_FILTERS: list[str] = ["Cisco", "Arista Networks"]

    # Custom property fields to check for site ID (in priority order)
    SITE_ID_FIELDS = ["SiteIDNew", "SiteID"]

    # Custom property fields to check for device category
    CATEGORY_FIELDS = ["Catagory"]

    # Custom property fields to check for region
    REGION_FIELDS = ["Region"]

    def __init__(self, source: dict):
        if not source.get("source_id"):
            raise ValueError("source_id is required")
        if not source.get("host"):
            raise ValueError("host is required")
        if not source.get("username"):
            raise ValueError("username is required")
        if source.get("password") is None:
            raise ValueError("password is required")

        base_url = (
            f"https://{source['host']}:{source.get('port', 17774)}"
            f"{source.get('swis_path', '/SolarWinds/InformationService/v3/Json')}"
        )
        self.base_url = base_url.rstrip("/")
        self.source = source
        self.auth = (source["username"], source["password"])
        self.client = httpx.Client(
            verify=source.get("verify_ssl", True),
            timeout=30.0,
        )
        # Cache for custom property fields (lazy loaded)
        self._custom_property_fields: set[str] | None = None

    def close(self) -> None:
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    @staticmethod
    def _coerce_bool(value: object, default: bool) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"true", "1", "yes", "on"}:
                return True
            if lowered in {"false", "0", "no", "off"}:
                return False
        return default

    @staticmethod
    def _coerce_int(value: object, default: int) -> int:
        if value is None:
            return default
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return default
        return parsed if parsed > 0 else default

    @staticmethod
    def _coerce_optional_int(value: object) -> int | None:
        if value is None:
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _coerce_string(value: object, default: str) -> str:
        if isinstance(value, str) and value.strip():
            return value.strip()
        return default

    @staticmethod
    def _coerce_string_list(value: object, default: list[str]) -> list[str]:
        if isinstance(value, list):
            items = [item.strip() for item in value if isinstance(item, str) and item.strip()]
            if items:
                return items
        return default

    @staticmethod
    def _resolve_vendor_filters(metadata: dict) -> list[str]:
        """Resolve vendor_filters from credential metadata."""
        if vendor_filters := metadata.get("vendor_filters"):
            coerced = SolarWindsService._coerce_string_list(vendor_filters, [])
            if coerced:
                return coerced
        return list(SolarWindsService.DEFAULT_VENDOR_FILTERS)

    @staticmethod
    def _build_source_from_credential(credential: Credential) -> dict | None:
        metadata = credential.credential_metadata or {}
        if metadata.get("service_name") != "solarwinds":
            return None

        if metadata.get("active") is not None and not SolarWindsService._coerce_bool(
            metadata.get("active"), True
        ):
            return None

        source_id_raw = metadata.get("source_id") or credential.name
        source_id = (
            source_id_raw.strip()
            if isinstance(source_id_raw, str) and source_id_raw.strip()
            else None
        )
        host = metadata.get("host")
        host_value = host.strip() if isinstance(host, str) and host.strip() else None

        if source_id is None or host_value is None or not credential.username:
            logger.warning(
                "solarwinds_source_credential_incomplete",
                credential_id=str(credential.id),
                source_id=source_id,
                has_host=host_value is not None,
                has_username=bool(credential.username),
            )
            return None

        if not credential.encrypted_password:
            logger.warning(
                "solarwinds_source_credential_missing_password",
                credential_id=str(credential.id),
                source_id=source_id,
            )
            return None

        try:
            password = encryption_service.decrypt(credential.encrypted_password)
        except Exception as exc:
            logger.warning(
                "solarwinds_source_credential_decrypt_failed",
                credential_id=str(credential.id),
                source_id=source_id,
                error=str(exc),
            )
            return None

        swis_path = SolarWindsService._coerce_string(
            metadata.get("swis_path"), SolarWindsService.DEFAULT_SWIS_PATH
        )
        if not swis_path.startswith("/"):
            swis_path = f"/{swis_path}"

        return {
            "source_id": source_id,
            "host": host_value,
            "username": credential.username,
            "password": password,
            "port": SolarWindsService._coerce_int(
                metadata.get("port"), SolarWindsService.DEFAULT_SWIS_PORT
            ),
            "swis_path": swis_path,
            "verify_ssl": SolarWindsService._coerce_bool(
                metadata.get("verify_ssl"), SolarWindsService.DEFAULT_VERIFY_SSL
            ),
            "status_up": (
                SolarWindsService._coerce_optional_int(metadata.get("status_up"))
                if metadata.get("status_up") is not None
                else SolarWindsService.DEFAULT_STATUS_UP
            ),
            "vendor_filters": SolarWindsService._resolve_vendor_filters(metadata),
            "object_subtypes": SolarWindsService._coerce_string_list(
                metadata.get("object_subtypes"), SolarWindsService.DEFAULT_OBJECT_SUBTYPES
            ),
            "exclude_descriptions": SolarWindsService._coerce_string_list(
                metadata.get("exclude_descriptions"),
                SolarWindsService.DEFAULT_EXCLUDE_DESCRIPTIONS,
            ),
        }

    @staticmethod
    async def build_sources(db: AsyncSession) -> list[dict]:
        result = await db.execute(
            select(Credential).where(
                Credential.credential_metadata["service_name"].as_string() == "solarwinds"
            )
        )
        credentials = list(result.scalars().all())
        sources: list[dict] = []
        seen_ids: set[str] = set()

        for credential in credentials:
            source = SolarWindsService._build_source_from_credential(credential)
            if source is None:
                continue
            source_id = source["source_id"]
            if source_id in seen_ids:
                logger.warning(
                    "solarwinds_source_duplicate_source_id",
                    source_id=source_id,
                    credential_id=str(credential.id),
                )
                continue
            seen_ids.add(source_id)
            sources.append(source)

        sources.sort(key=lambda item: item["source_id"])
        return sources

    def resolve_site_id(self, props: dict) -> str | None:
        """Resolve site ID from node properties, checking multiple possible fields."""
        site_id_new = props.get("SiteIDNew")
        site_id = props.get("SiteID")
        if site_id_new and site_id:
            logger.warning(
                "solarwinds_site_id_conflict",
                source_id=self.source.get("source_id"),
                site_id_new=site_id_new,
                site_id=site_id,
            )
        return site_id_new or site_id

    def discover_description_field(self, hostname: str = "example-switch-01") -> dict:
        """Discover the correct field name for SNMP sysDescr in Orion.Nodes.

        This is a diagnostic method to help identify the correct SWQL field name
        for the Description field, which varies between SolarWinds versions.
        """
        result = {"fields": [], "device_values": {}}

        try:
            # Query for fields containing "Desc" or "Sys" in Orion.Nodes
            swql = """
            SELECT Name FROM Metadata.Property
            WHERE EntityName = @entity
              AND (Name LIKE '%Desc%' OR Name LIKE '%Sys%')
            ORDER BY Name
            """
            fields_result = self.query(swql, {"entity": "Orion.Nodes"})
            result["fields"] = [r.get("Name") for r in fields_result if r.get("Name")]

            # Use print for immediate output
            print("=== DESCRIPTION FIELDS DISCOVERY ===")
            print(f"Source: {self.source.get('source_id')}")
            print(f"Fields found: {result['fields']}")

            logger.info(
                "solarwinds_description_fields_discovered",
                source_id=self.source.get("source_id"),
                fields=result["fields"],
            )

            # Query the specific device to see actual values - test one field at a time
            test_fields = ["Description", "NodeDescription"]
            for field in test_fields:
                if field in result["fields"]:
                    try:
                        swql2 = (
                            f"SELECT n.Caption, n.{field} FROM Orion.Nodes n "
                            f"WHERE n.Caption = @hostname"
                        )
                        device_result = self.query(swql2, {"hostname": hostname})
                        if device_result:
                            print(f"\n=== {hostname} - {field} ===")
                            for k, v in device_result[0].items():
                                if v:
                                    v_str = str(v)
                                    if len(v_str) > 100:
                                        print(f"  {k}: {v_str[:100]}...")
                                    else:
                                        print(f"  {k}: {v_str}")
                    except Exception as e:
                        print(f"  {field}: QUERY FAILED - {e}")
        except Exception as e:
            print(f"=== DISCOVERY ERROR: {e} ===")
            logger.warning(
                "solarwinds_description_discovery_failed",
                source_id=self.source.get("source_id"),
                error=str(e),
            )

        return result

    def get_custom_property_fields(self) -> set[str]:
        """Get available custom property fields from SolarWinds metadata.

        This queries the SolarWinds metadata to discover which custom property
        fields are available on this server, allowing dynamic adaptation to
        different server configurations.
        """
        if self._custom_property_fields is not None:
            return self._custom_property_fields

        try:
            swql = "SELECT Name FROM Metadata.Property WHERE EntityName = @entity"
            results = self.query(swql, {"entity": "Orion.NodesCustomProperties"})
            self._custom_property_fields = {r.get("Name") for r in results if r.get("Name")}
            logger.info(
                "solarwinds_custom_properties_discovered",
                source_id=self.source.get("source_id"),
                field_count=len(self._custom_property_fields),
            )
        except Exception as e:
            logger.warning(
                "solarwinds_custom_properties_discovery_failed",
                source_id=self.source.get("source_id"),
                error=str(e),
            )
            self._custom_property_fields = set()

        return self._custom_property_fields

    def _build_custom_property_select(self) -> str:
        """Build SELECT clause for custom property fields based on available fields.

        Dynamically checks which fields exist on this SolarWinds server and
        only includes those in the query to avoid errors.
        """
        available_fields = self.get_custom_property_fields()
        cp_fields = []

        # Check site ID fields
        for field in self.SITE_ID_FIELDS:
            if field in available_fields:
                cp_fields.append(f"cp.{field}")

        # Check category fields
        for field in self.CATEGORY_FIELDS:
            if field in available_fields:
                cp_fields.append(f"cp.{field}")

        # Check region fields
        for field in self.REGION_FIELDS:
            if field in available_fields:
                cp_fields.append(f"cp.{field}")

        if cp_fields:
            return ", " + ", ".join(cp_fields)
        return ""

    def query(self, swql: str, parameters: dict | None = None) -> list[dict]:
        payload = {"query": swql, "parameters": parameters or {}}
        resp = self.client.post(
            f"{self.base_url}/Query",
            json=payload,
            auth=self.auth,
        )
        resp.raise_for_status()
        return resp.json().get("results", [])

    def _build_exclusion_clauses(self) -> str:
        """Build WHERE clause to exclude devices by NodeDescription patterns.

        Returns SWQL fragment like:
          AND n.NodeDescription NOT LIKE '%NX-OS%'
          AND n.NodeDescription NOT LIKE '%Nexus%'

        This allows excluding NX-OS switches and ACI controllers from sync
        when only IOS devices are needed for config backup.

        Note: NodeDescription contains the SNMP sysDescr value and is more
        reliable than the Description field which only contains "Cisco".
        """
        exclude_descriptions = self.source.get(
            "exclude_descriptions", self.DEFAULT_EXCLUDE_DESCRIPTIONS
        )
        if not exclude_descriptions:
            return ""

        clauses = []
        for pattern in exclude_descriptions:
            # Escape single quotes for SWQL string literals
            safe_pattern = pattern.replace("'", "''")
            clauses.append(f"n.NodeDescription NOT LIKE '%{safe_pattern}%'")

        return " AND " + " AND ".join(clauses)

    def _build_vendor_clause(self) -> tuple[str, dict]:
        """Build WHERE clause and parameters for vendor filtering.

        Supports single or multiple vendors via OR conditions.
        Uses parameterized queries to prevent SWQL injection.
        """
        vendor_filters = self.source.get("vendor_filters") or list(self.DEFAULT_VENDOR_FILTERS)

        if len(vendor_filters) == 1:
            return "n.Vendor = @vendor_0", {"vendor_0": vendor_filters[0]}

        clauses = []
        params = {}
        for i, vendor in enumerate(vendor_filters):
            param_name = f"vendor_{i}"
            clauses.append(f"n.Vendor = @{param_name}")
            params[param_name] = vendor
        return f"({' OR '.join(clauses)})", params

    def fetch_nodes(self) -> list[dict]:
        """Fetch network devices from SolarWinds for configured vendors.

        Supports multi-vendor querying (e.g., Cisco + Arista Networks)
        via vendor_filters configuration.

        Returns node data including:
        - NodeID, Caption, IPAddress, Vendor, ObjectSubType, Status
        - MachineType, NodeDescription
        - Custom properties: Catagory, SiteIDNew/SiteID, Region (if available)
        """
        cp_select = self._build_custom_property_select()
        exclusion_clauses = self._build_exclusion_clauses()
        vendor_clause, vendor_params = self._build_vendor_clause()

        swql = f"""
        SELECT n.NodeID, n.Caption, n.IPAddress, n.Vendor, n.ObjectSubType, n.Status,
               n.MachineType, n.NodeDescription{cp_select}
        FROM Orion.Nodes n
        LEFT JOIN Orion.NodesCustomProperties cp ON cp.NodeID = n.NodeID
        WHERE {vendor_clause}
          AND (@status_up IS NULL OR n.Status = @status_up){exclusion_clauses}
        """

        logger.debug(
            "solarwinds_fetch_nodes_query",
            source_id=self.source.get("source_id"),
            cp_select=cp_select,
            vendor_filters=self.source.get("vendor_filters"),
        )

        return self.query(
            swql,
            {
                **vendor_params,
                "status_up": self.source.get("status_up"),
            },
        )

    # Backward compatibility alias
    fetch_cisco_up_nodes = fetch_nodes
