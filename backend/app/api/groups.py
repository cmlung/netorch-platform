"""
Device Group Management API endpoints

Provides device group CRUD operations and device membership management.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit_context import AuditContext
from app.core.database import get_db
from app.core.deps import PermissionChecker, get_audit_context
from app.models.user import User
from app.schemas.device import DeviceListResponse, DeviceResponse, PaginationInfo
from app.schemas.group import (
    AddDevicesResult,
    AddDevicesToGroupRequest,
    CreateGroupRequest,
    GroupListResponse,
    GroupResponse,
    GroupTypeCountsResponse,
    MessageResponse,
    RegionSitesResponse,
    SiteWithDeviceCount,
    UpdateGroupRequest,
)
from app.services.group_service import DeviceGroupService

router = APIRouter()


@router.get(
    "/counts",
    response_model=GroupTypeCountsResponse,
    summary="Get group type counts",
    description="Get count of groups by type (region, site, manual)",
)
async def get_group_type_counts(
    _perm: User = Depends(PermissionChecker("group", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get count of groups by type

    Returns counts for each group type (region, site, manual) and total.
    """
    group_service = DeviceGroupService(db)
    counts = await group_service.get_group_type_counts()
    return GroupTypeCountsResponse(**counts)


@router.get(
    "",
    response_model=GroupListResponse,
    summary="List device groups",
    description="List all device groups with pagination",
)
async def list_groups(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=200, description="Items per page"),
    search: str | None = Query(None, description="Search query for group name"),
    group_type: str | None = Query(None, description="Filter by group type (region, site, manual)"),
    sort_by: str = Query("name", description="Sort by field (name, created_at, updated_at)"),
    sort_order: str = Query("asc", description="Sort order (asc, desc)"),
    device_types: list[str] | None = Query(None, description="Filter device counts by types"),
    _perm: User = Depends(PermissionChecker("group", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    List all device groups with pagination

    - **page**: Page number (starts from 1)
    - **page_size**: Number of items per page (1-200)
    - **search**: Optional search query to filter by group name
    - **group_type**: Optional filter by group type (region, site, manual)

    Returns paginated list of device groups.
    """
    group_service = DeviceGroupService(db)

    # Calculate skip
    skip = (page - 1) * page_size

    # Get groups and total count from service
    groups, total, filtered_counts = await group_service.list_groups(
        skip=skip,
        limit=page_size,
        search=search,
        group_type=group_type,
        sort_by=sort_by,
        sort_order=sort_order,
        device_types=device_types,
    )

    # Calculate total pages
    total_pages = (total + page_size - 1) // page_size

    # Build response with device_count and optional filtered_device_count
    group_responses = []
    for group in groups:
        group_data = GroupResponse.model_validate(group)
        group_data.device_count = len(group.devices) if group.devices else 0
        if filtered_counts is not None:
            group_data.filtered_device_count = filtered_counts.get(group.id, 0)
        group_responses.append(group_data)

    return GroupListResponse(
        groups=group_responses,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post(
    "",
    response_model=GroupResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create device group",
    description="Create a new device group",
)
async def create_group(
    request: CreateGroupRequest,
    _perm: User = Depends(PermissionChecker("group", "create")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new device group

    - **name**: Unique group name
    - **description**: Optional group description

    Returns the created group information.
    """
    group_service = DeviceGroupService(db)

    try:
        group = await group_service.create_group(
            name=request.name,
            description=request.description,
            variables=request.variables,
            audit=audit,
        )

        return GroupResponse.model_validate(group)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get(
    "/{group_id}",
    response_model=GroupResponse,
    summary="Get device group details",
    description="Get detailed information about a specific device group",
)
async def get_group(
    group_id: UUID,
    _perm: User = Depends(PermissionChecker("group", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get device group details by ID

    - **group_id**: Group UUID

    Returns group information.
    """
    group_service = DeviceGroupService(db)

    group = await group_service.get_group(group_id)

    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Group not found: {group_id}",
        )

    return GroupResponse.model_validate(group)


@router.get(
    "/{group_id}/sites",
    response_model=RegionSitesResponse,
    summary="Get sites in region",
    description="Get all site groups under a region group with device counts",
)
async def get_region_sites(
    group_id: UUID,
    _perm: User = Depends(PermissionChecker("group", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get all site groups under a region group.

    - **group_id**: Region group UUID

    Returns list of site groups with device counts.
    Only works for region groups.
    """
    group_service = DeviceGroupService(db)

    try:
        # Get region group info
        group = await group_service.get_group(group_id)
        if not group:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Group not found: {group_id}",
            )

        region_name = (group.variables or {}).get("region", "Unknown")

        # Get sites with device counts
        sites_data = await group_service.get_region_sites(group_id)

        # Build response
        sites = [
            SiteWithDeviceCount(
                id=s["group"].id,
                name=s["group"].name,
                description=s["group"].description,
                device_count=s["device_count"],
            )
            for s in sites_data
        ]

        total_devices = sum(s["device_count"] for s in sites_data)

        return RegionSitesResponse(
            region_name=region_name,
            sites=sites,
            total_sites=len(sites),
            total_devices=total_devices,
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.put(
    "/{group_id}",
    response_model=GroupResponse,
    summary="Update device group",
    description="Update device group information",
)
async def update_group(
    group_id: UUID,
    request: UpdateGroupRequest,
    _perm: User = Depends(PermissionChecker("group", "update")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Update device group information

    - **group_id**: Group UUID
    - **name**: New group name (optional)
    - **description**: New group description (optional)
    - **variables**: New group variables (optional)

    Returns the updated group information.
    """
    group_service = DeviceGroupService(db)

    try:
        updated_group = await group_service.update_group(
            group_id=group_id,
            name=request.name,
            description=request.description,
            variables=request.variables,
            audit=audit,
        )

        if not updated_group:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Group not found: {group_id}",
            )

        return GroupResponse.model_validate(updated_group)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.delete(
    "/{group_id}",
    response_model=MessageResponse,
    summary="Delete device group",
    description="Delete a device group",
)
async def delete_group(
    group_id: UUID,
    _perm: User = Depends(PermissionChecker("group", "delete")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Delete a device group

    - **group_id**: Group UUID

    Permanently deletes the group. Devices in the group are not deleted.
    """
    group_service = DeviceGroupService(db)

    success = await group_service.delete_group(
        group_id,
        audit=audit,
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Group not found: {group_id}",
        )

    return MessageResponse(message="Group successfully deleted")


@router.get(
    "/{group_id}/devices",
    response_model=DeviceListResponse,
    summary="Get devices in group",
    description="Get all devices in a device group with pagination",
)
async def get_group_devices(
    group_id: UUID,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=200, description="Items per page"),
    is_active: bool | None = Query(None, description="Filter by active status"),
    _perm: User = Depends(PermissionChecker("group", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get all devices in a device group

    - **group_id**: Group UUID
    - **page**: Page number (starts from 1)
    - **page_size**: Number of items per page (1-200)
    - **is_active**: Filter by active status (optional)

    Returns paginated list of devices in the group.
    """
    group_service = DeviceGroupService(db)

    try:
        # Calculate skip
        skip = (page - 1) * page_size

        # Get devices in group
        devices = await group_service.get_group_devices(
            group_id=group_id,
            skip=skip,
            limit=page_size,
            is_active=is_active,
        )

        # Get total count
        total_devices = await group_service.count_devices_in_group(group_id)

        # Apply active filter to total count if specified
        if is_active is not None:
            group = await group_service.get_group(group_id)
            if group:
                total_devices = len([d for d in group.devices if d.is_active == is_active])

        # Calculate total pages
        total_pages = (total_devices + page_size - 1) // page_size

        return DeviceListResponse(
            success=True,
            data=[DeviceResponse.model_validate(device) for device in devices],
            pagination=PaginationInfo(
                page=page,
                page_size=page_size,
                total=total_devices,
                total_pages=total_pages,
            ),
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )


@router.post(
    "/{group_id}/devices",
    response_model=AddDevicesResult,
    summary="Add devices to group",
    description="Add multiple devices to a device group",
)
async def add_devices_to_group(
    group_id: UUID,
    request: AddDevicesToGroupRequest,
    _perm: User = Depends(PermissionChecker("group", "update")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Add devices to a device group

    - **group_id**: Group UUID
    - **device_ids**: List of device UUIDs to add

    Returns the number of successfully added devices and any errors.
    """
    group_service = DeviceGroupService(db)

    try:
        added_count, errors = await group_service.add_devices(
            group_id=group_id,
            device_ids=request.device_ids,
            audit=audit,
        )

        return AddDevicesResult(
            added_count=added_count,
            errors=errors,
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )


@router.delete(
    "/{group_id}/devices/{device_id}",
    response_model=MessageResponse,
    summary="Remove device from group",
    description="Remove a device from a device group",
)
async def remove_device_from_group(
    group_id: UUID,
    device_id: UUID,
    _perm: User = Depends(PermissionChecker("group", "update")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Remove a device from a device group

    - **group_id**: Group UUID
    - **device_id**: Device UUID to remove

    Removes the device from the group. The device itself is not deleted.
    """
    group_service = DeviceGroupService(db)

    try:
        success = await group_service.remove_device(
            group_id=group_id,
            device_id=device_id,
            audit=audit,
        )

        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Device or group not found, or device not in group",
            )

        return MessageResponse(message="Device successfully removed from group")

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get(
    "/{group_id}/credentials",
    summary="Get credentials in group",
    description="Get all credentials associated with a device group",
)
async def get_group_credentials(
    group_id: UUID,
    _perm: User = Depends(PermissionChecker("group", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get all credentials associated with a device group

    - **group_id**: Group UUID

    Returns list of credentials.
    """
    from app.schemas.credential import CredentialResponse

    group_service = DeviceGroupService(db)

    try:
        credentials = await group_service.get_group_credentials(group_id)
        return [CredentialResponse.model_validate(cred) for cred in credentials]

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )


@router.post(
    "/{group_id}/credentials",
    response_model=MessageResponse,
    summary="Associate credential with group",
    description="Associate a credential with a device group",
)
async def add_credential_to_group(
    group_id: UUID,
    credential_id: UUID = Query(..., description="Credential UUID to associate"),
    _perm_group: User = Depends(PermissionChecker("group", "update")),
    _perm_cred: User = Depends(PermissionChecker("credential", "read")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Associate a credential with a device group

    - **group_id**: Group UUID
    - **credential_id**: Credential UUID to associate

    Returns success message.
    """
    group_service = DeviceGroupService(db)

    try:
        added = await group_service.add_credential(
            group_id,
            credential_id,
            audit=audit,
        )

        if not added:
            return MessageResponse(message="Credential is already associated with this group")

        return MessageResponse(message="Credential successfully associated with group")

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )


@router.delete(
    "/{group_id}/credentials/{credential_id}",
    response_model=MessageResponse,
    summary="Remove credential from group",
    description="Remove a credential from a device group",
)
async def remove_credential_from_group(
    group_id: UUID,
    credential_id: UUID,
    _perm: User = Depends(PermissionChecker("group", "update")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Remove a credential from a device group

    - **group_id**: Group UUID
    - **credential_id**: Credential UUID to remove

    Removes the credential from the group. The credential itself is not deleted.
    """
    group_service = DeviceGroupService(db)

    try:
        removed = await group_service.remove_credential(
            group_id,
            credential_id,
            audit=audit,
        )

        if not removed:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Credential not associated with this group",
            )

        return MessageResponse(message="Credential successfully removed from group")

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
