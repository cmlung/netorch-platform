"""
Device management schemas for request and response validation

Defines Pydantic models for device management API endpoints.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.models.credential import CredentialSource


# Request Schemas
class CreateDeviceRequest(BaseModel):
    """Create device request"""

    hostname: str = Field(..., min_length=1, max_length=255, description="Device hostname")
    ip_address: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Device IP address (IPv4/IPv6) or hostname (FQDN)",
    )
    device_type: str = Field(
        ..., min_length=1, max_length=50, description="Device type (cisco, arista, meraki, etc.)"
    )
    vendor: str = Field(..., min_length=1, max_length=100, description="Device vendor name")
    location: str | None = Field(None, max_length=255, description="Physical location of device")
    tags: dict | None = Field(None, description="Dictionary of tags for device categorization")
    metadata: dict | None = Field(None, description="Additional device information")
    is_active: bool = Field(default=True, description="Whether the device is active")


class UpdateDeviceRequest(BaseModel):
    """Update device request"""

    hostname: str | None = Field(None, min_length=1, max_length=255, description="New hostname")
    ip_address: str | None = Field(
        None,
        min_length=1,
        max_length=255,
        description="New IP address (IPv4/IPv6) or hostname (FQDN)",
    )
    device_type: str | None = Field(
        None, min_length=1, max_length=50, description="New device type"
    )
    vendor: str | None = Field(None, min_length=1, max_length=100, description="New vendor name")
    location: str | None = Field(None, max_length=255, description="New location")
    tags: dict | None = Field(None, description="New tags")
    metadata: dict | None = Field(None, description="New metadata")
    is_active: bool | None = Field(None, description="New active status")


class BatchCreateDevicesRequest(BaseModel):
    """Batch create devices request"""

    devices: list[CreateDeviceRequest] = Field(
        ..., min_length=1, description="List of devices to create"
    )


class BatchDeleteDevicesRequest(BaseModel):
    """Batch delete devices request"""

    device_ids: list[UUID] = Field(..., min_length=1, description="List of device UUIDs to delete")


class ImportDevicesRequest(BaseModel):
    """Import devices request"""

    content: str = Field(..., description="CSV or JSON content")
    format: str = Field(..., description="Import format: 'csv' or 'json'")

    @field_validator("format")
    @classmethod
    def validate_format(cls, v: str) -> str:
        """Validate import format"""
        if v.lower() not in ("csv", "json"):
            raise ValueError("Format must be 'csv' or 'json'")
        return v.lower()


class AddCredentialRequest(BaseModel):
    """Add credential to device request"""

    credential_id: UUID = Field(..., description="Credential UUID to associate")


class OverrideCredentialRequest(BaseModel):
    """Override an inherited credential with a direct one"""

    override_credential_id: UUID = Field(..., description="Replacement credential UUID")
    reason: str | None = Field(None, max_length=500, description="Reason for override")


class ExcludeCredentialRequest(BaseModel):
    """Exclude an inherited credential from this device"""

    reason: str | None = Field(None, max_length=500, description="Reason for exclusion")


# Response Schemas
class CredentialWithSource(BaseModel):
    """Credential with source information"""

    credential: "CredentialResponse" = Field(..., description="Credential information")
    source: CredentialSource = Field(
        ...,
        description="Source: 'direct', 'inherited', or 'excluded'",
    )
    source_group_id: UUID | None = Field(None, description="Group ID if inherited from group")
    source_group_name: str | None = Field(None, description="Group name if inherited from group")
    override_reason: str | None = Field(None, description="Reason for override/exclude")


class DeviceResponse(BaseModel):
    """Device information response"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="Device UUID")
    hostname: str = Field(..., description="Device hostname")
    ip_address: str = Field(..., description="Device IP address or hostname (FQDN)")
    device_type: str = Field(..., description="Device type")
    vendor: str = Field(..., description="Device vendor")
    location: str | None = Field(None, description="Device location")
    tags: dict | None = Field(None, description="Device tags")
    metadata: dict | None = Field(None, description="Device metadata", alias="device_metadata")
    site_id: str | None = Field(None, description="Site ID for grouping")
    region: str | None = Field(None, description="Region from SolarWinds custom property")
    solarwinds_node_id: int | None = Field(None, description="SolarWinds Node ID")
    solarwinds_source_id: str | None = Field(None, description="SolarWinds Source ID")
    is_active: bool = Field(..., description="Whether device is active")
    credentials: list["CredentialResponse"] = Field(
        default_factory=list, description="Associated credentials (legacy)"
    )
    credentials_with_source: list[CredentialWithSource] | None = Field(
        None, description="Credentials with source information"
    )
    groups: list["DeviceGroupResponse"] = Field(
        default_factory=list, description="Associated groups"
    )
    created_at: datetime = Field(..., description="Device creation timestamp")
    updated_at: datetime = Field(..., description="Device last update timestamp")

    @field_validator("tags", mode="before")
    @classmethod
    def validate_tags(cls, v):
        """Handle legacy list tags by converting to dict"""
        if isinstance(v, list):
            return {tag: "true" for tag in v if isinstance(tag, str)}
        return v


class PaginationInfo(BaseModel):
    """Pagination information"""

    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Number of items per page")
    total: int = Field(..., description="Total number of items")
    total_pages: int = Field(..., description="Total number of pages")


class DeviceListResponse(BaseModel):
    """Device list response with pagination"""

    success: bool = Field(default=True, description="Request success status")
    data: list[DeviceResponse] = Field(..., description="List of devices")
    pagination: PaginationInfo = Field(..., description="Pagination information")


class BatchCreateResult(BaseModel):
    """Batch create devices result"""

    created: list[DeviceResponse] = Field(..., description="Successfully created devices")
    errors: list[dict] = Field(..., description="Errors for failed devices")
    total_created: int = Field(..., description="Total number of devices created")
    total_errors: int = Field(..., description="Total number of errors")


class ImportResult(BaseModel):
    """Import devices result"""

    created: list[DeviceResponse] = Field(..., description="Successfully imported devices")
    errors: list[dict] = Field(..., description="Errors for failed imports")
    total_created: int = Field(..., description="Total number of devices imported")
    total_errors: int = Field(..., description="Total number of errors")


class BatchDeleteResult(BaseModel):
    """Batch delete devices result"""

    deleted_count: int = Field(..., description="Number of devices deleted")
    errors: list[dict] = Field(..., description="Errors for failed deletions")


class ConnectionTestResult(BaseModel):
    """Device connection test result"""

    success: bool = Field(..., description="Whether connection test succeeded")
    message: str = Field(..., description="Test result message")
    latency_ms: float | None = Field(None, description="Connection latency in milliseconds")
    device_info: dict | None = Field(None, description="Device information retrieved during test")
    warnings: list[str] | None = Field(None, description="Warnings encountered during test")
    details: dict | None = Field(None, description="Additional test details")


class MessageResponse(BaseModel):
    """Generic message response"""

    message: str = Field(..., description="Response message")


# Import these after DeviceResponse is defined to avoid circular import
from app.schemas.credential import CredentialResponse
from app.schemas.group import DeviceGroupResponse

# Rebuild DeviceResponse model to resolve forward references
DeviceResponse.model_rebuild()
