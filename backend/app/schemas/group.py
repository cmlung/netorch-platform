"""
Device group management schemas for request and response validation

Defines Pydantic models for device group management API endpoints.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


# Request Schemas
class CreateGroupRequest(BaseModel):
    """Create device group request"""

    name: str = Field(..., min_length=1, max_length=255, description="Unique group name")
    description: str | None = Field(None, max_length=1000, description="Group description")
    variables: dict | None = Field(default_factory=dict, description="Group variables (JSON)")


class UpdateGroupRequest(BaseModel):
    """Update device group request"""

    name: str | None = Field(None, min_length=1, max_length=255, description="New group name")
    description: str | None = Field(None, max_length=1000, description="New group description")
    variables: dict | None = Field(None, description="New group variables (JSON)")


class AddDevicesToGroupRequest(BaseModel):
    """Add devices to group request"""

    device_ids: list[UUID] = Field(..., min_length=1, description="List of device UUIDs to add")


class RemoveDevicesFromGroupRequest(BaseModel):
    """Remove devices from group request"""

    device_ids: list[UUID] = Field(..., min_length=1, description="List of device UUIDs to remove")


# Response Schemas
class GroupResponse(BaseModel):
    """Device group information response"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="Group UUID")
    name: str = Field(..., description="Group name")
    description: str | None = Field(None, description="Group description")
    variables: dict | None = Field(default_factory=dict, description="Group variables")
    device_count: int = Field(default=0, description="Number of devices in this group")
    filtered_device_count: int | None = Field(
        None, description="Number of devices matching device_types filter"
    )
    created_at: datetime = Field(..., description="Group creation timestamp")
    updated_at: datetime = Field(..., description="Group last update timestamp")


class GroupListResponse(BaseModel):
    """Device group list response with pagination"""

    groups: list[GroupResponse] = Field(..., description="List of device groups")
    total: int = Field(..., description="Total number of groups")
    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Number of items per page")
    total_pages: int = Field(..., description="Total number of pages")


class AddDevicesResult(BaseModel):
    """Add devices to group result"""

    added_count: int = Field(..., description="Number of devices successfully added")
    errors: list[dict] = Field(..., description="Errors for failed additions")


class RemoveDevicesResult(BaseModel):
    """Remove devices from group result"""

    removed_count: int = Field(..., description="Number of devices successfully removed")
    errors: list[dict] = Field(..., description="Errors for failed removals")


class MessageResponse(BaseModel):
    """Generic message response"""

    message: str = Field(..., description="Response message")


class GroupTypeCountsResponse(BaseModel):
    """Group type counts response"""

    region: int = Field(..., description="Number of region groups")
    site: int = Field(..., description="Number of site groups")
    manual: int = Field(..., description="Number of manual groups")
    total: int = Field(..., description="Total number of groups")


class SiteWithDeviceCount(BaseModel):
    """Site group with device count"""

    model_config = {"from_attributes": True}

    id: UUID = Field(..., description="Site group UUID")
    name: str = Field(..., description="Site group name")
    description: str | None = Field(None, description="Site group description")
    device_count: int = Field(..., description="Number of devices in this site")


class RegionSitesResponse(BaseModel):
    """Region sites response"""

    region_name: str = Field(..., description="Region name")
    sites: list[SiteWithDeviceCount] = Field(..., description="Sites in this region")
    total_sites: int = Field(..., description="Total number of sites")
    total_devices: int = Field(..., description="Total devices across all sites")


# Alias for use in device schema
DeviceGroupResponse = GroupResponse
