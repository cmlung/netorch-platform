"""
Device Management API endpoints

Provides device CRUD operations, batch operations, import/export,
credential management, and connection testing.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit_context import AuditContext
from app.core.database import get_db
from app.core.deps import PermissionChecker, get_audit_context
from app.models.credential import CredentialSource
from app.models.user import User
from app.schemas.device import (
    AddCredentialRequest,
    BatchCreateDevicesRequest,
    BatchCreateResult,
    BatchDeleteDevicesRequest,
    BatchDeleteResult,
    ConnectionTestResult,
    CreateDeviceRequest,
    CredentialWithSource,
    DeviceListResponse,
    DeviceResponse,
    ExcludeCredentialRequest,
    ImportDevicesRequest,
    ImportResult,
    MessageResponse,
    OverrideCredentialRequest,
    UpdateDeviceRequest,
)
from app.services.device_service import DeviceService
from app.services.import_service import ImportService

router = APIRouter()


@router.get(
    "/vendors",
    response_model=list[str],
    summary="Get distinct vendors",
    description="Get all distinct vendor values from devices",
)
async def get_vendors(
    _perm: User = Depends(PermissionChecker("device", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get all distinct vendor values.

    Returns list of unique vendor strings.
    """
    device_service = DeviceService(db)
    return await device_service.get_distinct_vendors()


@router.get(
    "/regions",
    response_model=list[str],
    summary="Get distinct regions",
    description="Get all distinct region values from devices",
)
async def get_regions(
    _perm: User = Depends(PermissionChecker("device", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get all distinct region values

    Returns list of unique region strings.
    """
    device_service = DeviceService(db)
    return await device_service.get_distinct_regions()


@router.get(
    "/device-types",
    response_model=list[str],
    summary="Get distinct device types",
    description="Get all distinct device_type values from devices",
)
async def get_device_types(
    _perm: User = Depends(PermissionChecker("device", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get all distinct device type values.

    Returns list of unique device_type strings.
    """
    device_service = DeviceService(db)
    return await device_service.get_distinct_device_types()


@router.get(
    "",
    response_model=DeviceListResponse,
    summary="List devices",
    description="List all devices with pagination and filtering",
)
async def list_devices(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=200, description="Items per page"),
    query: str | None = Query(None, description="Search text for hostname or IP"),
    device_type: str | None = Query(None, description="Filter by device type"),
    device_types: list[str] | None = Query(None, description="Filter by device types (multiple)"),
    vendor: str | None = Query(None, description="Filter by vendor"),
    location: str | None = Query(None, description="Filter by location"),
    regions: list[str] | None = Query(None, description="Filter by regions (multiple)"),
    is_active: bool | None = Query(None, description="Filter by active status"),
    sort_by: str = Query(
        "hostname",
        description="Sort by field (hostname, ip_address, vendor, site_id, region, updated_at)",
    ),
    sort_order: str = Query("asc", description="Sort order (asc, desc)"),
    _perm: User = Depends(PermissionChecker("device", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    List all devices with pagination and filtering

    - **page**: Page number (starts from 1)
    - **page_size**: Number of items per page (1-200)
    - **query**: Search text for hostname or IP address (optional)
    - **device_type**: Filter by device type (optional)
    - **vendor**: Filter by vendor (optional)
    - **location**: Filter by location (optional)
    - **regions**: Filter by regions (multiple values, optional)
    - **is_active**: Filter by active status (optional)

    Returns paginated list of devices.
    """
    device_service = DeviceService(db)

    # Calculate skip
    skip = (page - 1) * page_size

    # Get devices and total count
    # Always use search_devices as it now handles both filtering and counting efficiently
    devices, total = await device_service.search_devices(
        query_text=query,
        device_type=device_type,
        device_types=device_types,
        vendor=vendor,
        location=location,
        regions=regions,
        is_active=is_active,
        skip=skip,
        limit=page_size,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    # Calculate total pages
    total_pages = (total + page_size - 1) // page_size

    return DeviceListResponse(
        success=True,
        data=[DeviceResponse.model_validate(device) for device in devices],
        pagination={
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
        },
    )


@router.post(
    "",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create device",
    description="Create a new device",
)
async def create_device(
    request: CreateDeviceRequest,
    _perm: User = Depends(PermissionChecker("device", "create")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new device

    - **hostname**: Device hostname (unique)
    - **ip_address**: Device IP address (unique)
    - **device_type**: Type of device (cisco, arista, meraki, etc.)
    - **vendor**: Device vendor name
    - **location**: Physical location (optional)
    - **tags**: Flexible tagging (optional)
    - **metadata**: Additional device information (optional)
    - **is_active**: Whether device is active (default: True)

    Returns the created device information.
    """
    device_service = DeviceService(db)

    try:
        device = await device_service.create_device(
            hostname=request.hostname,
            ip_address=request.ip_address,
            device_type=request.device_type,
            vendor=request.vendor,
            location=request.location,
            tags=request.tags,
            metadata=request.metadata,
            is_active=request.is_active,
            audit=audit,
        )

        # Re-fetch with relationships loaded for serialization
        device = await device_service.get_device(device.id) or device
        return DeviceResponse.model_validate(device)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get(
    "/{device_id}",
    response_model=DeviceResponse,
    summary="Get device details",
    description="Get detailed information about a specific device",
)
async def get_device(
    device_id: UUID,
    _perm: User = Depends(PermissionChecker("device", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get device details by ID

    - **device_id**: Device UUID

    Returns device information including credentials and groups.
    """
    device_service = DeviceService(db)

    device = await device_service.get_device(device_id)

    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device not found: {device_id}",
        )

    # Get available credentials with source info (single traversal)
    available_credentials = await device_service.get_available_credentials(device)

    # Build both formats from the same data — no duplicate traversal
    credentials_with_source = [
        CredentialWithSource(
            credential=ci["credential"],
            source=ci["source"],
            source_group_id=ci["source_group_id"],
            source_group_name=ci["source_group_name"],
            override_reason=ci.get("override_reason"),
        )
        for ci in available_credentials
    ]
    # Legacy: non-excluded credentials for backward compatibility
    legacy_credentials = [
        ci["credential"]
        for ci in available_credentials
        if ci["source"] != CredentialSource.EXCLUDED
    ]

    device_dict = {
        "id": device.id,
        "hostname": device.hostname,
        "ip_address": device.ip_address,
        "device_type": device.device_type,
        "vendor": device.vendor,
        "location": device.location,
        "tags": device.tags,
        "device_metadata": device.device_metadata,
        "is_active": device.is_active,
        "credentials": legacy_credentials,
        "credentials_with_source": credentials_with_source,
        "groups": device.groups,
        "created_at": device.created_at,
        "updated_at": device.updated_at,
    }

    return DeviceResponse.model_validate(device_dict)


@router.put(
    "/{device_id}",
    response_model=DeviceResponse,
    summary="Update device",
    description="Update device information",
)
async def update_device(
    device_id: UUID,
    request: UpdateDeviceRequest,
    _perm: User = Depends(PermissionChecker("device", "update")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Update device information

    - **device_id**: Device UUID
    - **hostname**: New hostname (optional)
    - **ip_address**: New IP address (optional)
    - **device_type**: New device type (optional)
    - **vendor**: New vendor (optional)
    - **location**: New location (optional)
    - **tags**: New tags (optional)
    - **metadata**: New metadata (optional)
    - **is_active**: New active status (optional)

    Returns the updated device information.
    """
    device_service = DeviceService(db)

    try:
        updated_device = await device_service.update_device(
            device_id=device_id,
            hostname=request.hostname,
            ip_address=request.ip_address,
            device_type=request.device_type,
            vendor=request.vendor,
            location=request.location,
            tags=request.tags,
            metadata=request.metadata,
            is_active=request.is_active,
            audit=audit,
        )

        if not updated_device:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Device not found: {device_id}",
            )

        return DeviceResponse.model_validate(updated_device)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.delete(
    "/{device_id}",
    response_model=MessageResponse,
    summary="Delete device",
    description="Delete a device",
)
async def delete_device(
    device_id: UUID,
    _perm: User = Depends(PermissionChecker("device", "delete")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Delete a device

    - **device_id**: Device UUID

    Permanently deletes the device and all associated data.
    """
    device_service = DeviceService(db)

    success = await device_service.delete_device(
        device_id,
        audit=audit,
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device not found: {device_id}",
        )

    return MessageResponse(message="Device successfully deleted")


@router.post(
    "/batch",
    response_model=BatchCreateResult,
    status_code=status.HTTP_201_CREATED,
    summary="Batch create devices",
    description="Create multiple devices in a single request",
)
async def batch_create_devices(
    request: BatchCreateDevicesRequest,
    _perm: User = Depends(PermissionChecker("device", "create")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Batch create devices

    - **devices**: List of device data to create

    Creates multiple devices in a single request.
    Returns list of created devices and any errors.
    """
    device_service = DeviceService(db)

    # Convert request models to dicts
    devices_data = [device.model_dump() for device in request.devices]

    # Batch create
    created_devices, errors = await device_service.batch_create(
        devices_data,
        audit=audit,
    )

    return BatchCreateResult(
        created=[DeviceResponse.model_validate(device) for device in created_devices],
        errors=errors,
        total_created=len(created_devices),
        total_errors=len(errors),
    )


@router.post(
    "/import",
    response_model=ImportResult,
    status_code=status.HTTP_201_CREATED,
    summary="Import devices",
    description="Import devices from CSV or JSON",
)
async def import_devices(
    request: ImportDevicesRequest,
    _perm: User = Depends(PermissionChecker("device", "create")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Import devices from CSV or JSON

    - **content**: CSV or JSON content as string
    - **format**: Import format ('csv' or 'json')

    CSV Format:
        hostname,ip_address,device_type,vendor,location,tags,metadata,is_active

    JSON Format:
        [{"hostname": "...", "ip_address": "...", ...}, ...]

    Returns list of imported devices and any errors.
    """
    device_service = DeviceService(db)

    if request.format == "csv":
        data, parse_errors = ImportService.parse_csv_content(request.content)
    elif request.format == "json":
        data, parse_errors = ImportService.parse_json_content(request.content)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported format: {request.format}",
        )

    created_devices = []
    create_errors = []

    if data:
        created_devices, create_errors = await device_service.batch_create(
            data,
            audit=audit,
        )

    # Combine errors
    errors = parse_errors + create_errors

    return ImportResult(
        created=[DeviceResponse.model_validate(device) for device in created_devices],
        errors=errors,
        total_created=len(created_devices),
        total_errors=len(errors),
    )


@router.delete(
    "/batch",
    response_model=BatchDeleteResult,
    summary="Batch delete devices",
    description="Delete multiple devices in a single request",
)
async def batch_delete_devices(
    request: BatchDeleteDevicesRequest,
    _perm: User = Depends(PermissionChecker("device", "delete")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Batch delete devices

    - **device_ids**: List of device UUIDs to delete

    Deletes multiple devices in a single request.
    Returns count of deleted devices and any errors.
    """
    device_service = DeviceService(db)

    deleted_count, errors = await device_service.batch_delete(
        request.device_ids,
        audit=audit,
    )

    return BatchDeleteResult(
        deleted_count=deleted_count,
        errors=errors,
    )


@router.post(
    "/{device_id}/credentials",
    response_model=MessageResponse,
    summary="Add credential to device",
    description="Associate a credential with a device",
)
async def add_credential_to_device(
    device_id: UUID,
    request: AddCredentialRequest,
    _perm_device: User = Depends(PermissionChecker("device", "update")),
    _perm_cred: User = Depends(PermissionChecker("credential", "read")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Associate a credential with a device

    - **device_id**: Device UUID
    - **credential_id**: Credential UUID to associate

    Associates the specified credential with the device.
    """
    device_service = DeviceService(db)

    try:
        success = await device_service.add_credential(
            device_id=device_id,
            credential_id=request.credential_id,
            audit=audit,
        )

        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Device or credential not found",
            )

        return MessageResponse(message="Credential successfully added to device")

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.delete(
    "/{device_id}/credentials/{credential_id}",
    response_model=MessageResponse,
    summary="Remove credential from device",
    description="Remove credential association from a device",
)
async def remove_credential_from_device(
    device_id: UUID,
    credential_id: UUID,
    _perm: User = Depends(PermissionChecker("device", "update")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Remove credential association from a device

    - **device_id**: Device UUID
    - **credential_id**: Credential UUID to remove

    Removes the credential association from the device.
    """
    device_service = DeviceService(db)

    try:
        success = await device_service.remove_credential(
            device_id=device_id,
            credential_id=credential_id,
            audit=audit,
        )

        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Device or credential not found",
            )

        return MessageResponse(message="Credential successfully removed from device")

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.post(
    "/{device_id}/credentials/{credential_id}/override",
    response_model=MessageResponse,
    summary="Override inherited credential",
    description="Override an inherited credential with a direct one for this device",
)
async def override_credential(
    device_id: UUID,
    credential_id: UUID,
    request: OverrideCredentialRequest,
    _perm_device: User = Depends(PermissionChecker("device", "update")),
    _perm_cred: User = Depends(PermissionChecker("credential", "read")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Override an inherited credential with a direct one

    - **device_id**: Device UUID
    - **credential_id**: Inherited credential UUID to override
    - **override_credential_id**: Replacement credential UUID
    - **reason**: Optional reason for override
    """
    device_service = DeviceService(db)

    try:
        await device_service.override_inherited_credential(
            device_id=device_id,
            credential_id=credential_id,
            override_credential_id=request.override_credential_id,
            reason=request.reason,
            audit=audit,
        )

        return MessageResponse(message="Credential override applied successfully")

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.post(
    "/{device_id}/credentials/{credential_id}/exclude",
    response_model=MessageResponse,
    summary="Exclude inherited credential",
    description="Exclude an inherited credential from being used on this device",
)
async def exclude_credential(
    device_id: UUID,
    credential_id: UUID,
    request: ExcludeCredentialRequest,
    _perm: User = Depends(PermissionChecker("device", "update")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Exclude an inherited credential from this device

    - **device_id**: Device UUID
    - **credential_id**: Inherited credential UUID to exclude
    - **reason**: Optional reason for exclusion
    """
    device_service = DeviceService(db)

    try:
        await device_service.exclude_inherited_credential(
            device_id=device_id,
            credential_id=credential_id,
            reason=request.reason,
            audit=audit,
        )

        return MessageResponse(message="Credential excluded successfully")

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.delete(
    "/{device_id}/credentials/{credential_id}/exclude",
    response_model=MessageResponse,
    summary="Remove credential exclusion",
    description="Remove an exclusion, restoring inherited credential behavior",
)
async def remove_exclusion(
    device_id: UUID,
    credential_id: UUID,
    _perm: User = Depends(PermissionChecker("device", "update")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Remove credential exclusion (restore inherited behavior)

    Only removes the exclusion record — does not affect direct credentials.

    - **device_id**: Device UUID
    - **credential_id**: Credential UUID to unexclude
    """
    device_service = DeviceService(db)

    try:
        success = await device_service.remove_credential_exclusion(
            device_id=device_id,
            credential_id=credential_id,
            audit=audit,
        )

        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No exclusion found for this credential",
            )

        return MessageResponse(message="Exclusion removed, inherited credential restored")

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.post(
    "/{device_id}/test-connection",
    response_model=ConnectionTestResult,
    summary="Test device connection",
    description="Test connection to a device using associated credentials",
)
async def test_device_connection(
    device_id: UUID,
    credential_id: UUID | None = Query(
        None,
        description=(
            "Optional credential ID to use for testing. "
            "If not provided, uses the first available credential "
            "(prioritizing direct credentials)."
        ),
    ),
    _perm: User = Depends(PermissionChecker("device", "read")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Test connection to a device

    - **device_id**: Device UUID
    - **credential_id**: Optional credential UUID to use for testing.
      If not provided, uses the first available credential
      (prioritizing direct credentials).

    Tests connection to the device using the specified or first associated credential.
    Returns connection test result with success status and details.
    """
    device_service = DeviceService(db)

    result = await device_service.test_connection(device_id, credential_id)

    return ConnectionTestResult(
        success=result["success"],
        message=result["message"],
        latency_ms=result.get("latency_ms"),
        device_info=result.get("device_info"),
        warnings=result.get("warnings"),
        details=result.get("details"),
    )
