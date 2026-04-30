"""
Audit Log API endpoints

Provides audit log querying and export functionality.
Requires admin permissions for all operations.
"""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import PermissionChecker
from app.models.user import User
from app.schemas.audit_log import (
    AuditLogListResponse,
    AuditLogResponse,
)
from app.services.audit_service import AuditService

router = APIRouter()


@router.get(
    "",
    response_model=AuditLogListResponse,
    summary="List audit logs",
    description="List audit logs with pagination and filtering (admin only)",
)
async def list_audit_logs(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=200, description="Items per page"),
    user_id: UUID | None = Query(None, description="Filter by user ID"),
    action: str | None = Query(None, description="Filter by action"),
    resource: str | None = Query(None, description="Filter by resource type"),
    resource_id: UUID | None = Query(None, description="Filter by resource ID"),
    start_date: datetime | None = Query(None, description="Filter by start date (ISO 8601)"),
    end_date: datetime | None = Query(None, description="Filter by end date (ISO 8601)"),
    search: str | None = Query(None, description="Search term"),
    _perm: User = Depends(PermissionChecker("audit_log", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    List audit logs with pagination and filtering

    - **page**: Page number (starts from 1)
    - **page_size**: Number of items per page (1-200)
    - **user_id**: Filter by user ID (optional)
    - **action**: Filter by action (e.g., "login", "create", "update", "delete") (optional)
    - **resource**: Filter by resource type (e.g., "device", "task", "user") (optional)
    - **resource_id**: Filter by resource ID (optional)
    - **start_date**: Filter by start date (inclusive, ISO 8601 format) (optional)
    - **end_date**: Filter by end date (inclusive, ISO 8601 format) (optional)
    - **search**: Search term (optional)

    Requires admin/superuser permissions.
    Returns paginated list of audit logs ordered by timestamp (newest first).
    """
    audit_service = AuditService(db)

    # Calculate skip
    skip = (page - 1) * page_size

    # Get audit logs
    logs = await audit_service.query_logs(
        user_id=user_id,
        action=action,
        resource=resource,
        resource_id=resource_id,
        start_date=start_date,
        end_date=end_date,
        search=search,
        skip=skip,
        limit=page_size,
    )

    # Get total count
    total = await audit_service.count_logs(
        user_id=user_id,
        action=action,
        resource=resource,
        resource_id=resource_id,
        start_date=start_date,
        end_date=end_date,
        search=search,
    )

    # Calculate total pages
    total_pages = (total + page_size - 1) // page_size

    # Convert to response models
    log_responses = []
    for log in logs:
        log_dict = {
            "id": log.id,
            "user_id": log.user_id,
            "username": log.user.username if log.user else None,
            "action": log.action,
            "resource": log.resource,
            "resource_id": log.resource_id,
            "details": log.details,
            "ip_address": log.ip_address,
            "user_agent": log.user_agent,
            "timestamp": log.timestamp,
        }
        log_responses.append(AuditLogResponse(**log_dict))

    return AuditLogListResponse(
        logs=log_responses,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/{log_id}",
    response_model=AuditLogResponse,
    summary="Get audit log details",
    description="Get detailed information about a specific audit log (admin only)",
)
async def get_audit_log(
    log_id: UUID,
    _perm: User = Depends(PermissionChecker("audit_log", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get audit log details by ID

    - **log_id**: Audit log UUID

    Requires admin/superuser permissions.
    Returns detailed audit log information.
    """
    audit_service = AuditService(db)

    log = await audit_service.get_log(log_id)

    if not log:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Audit log not found: {log_id}",
        )

    # Convert to response model
    log_dict = {
        "id": log.id,
        "user_id": log.user_id,
        "username": log.user.username if log.user else None,
        "action": log.action,
        "resource": log.resource,
        "resource_id": log.resource_id,
        "details": log.details,
        "ip_address": log.ip_address,
        "user_agent": log.user_agent,
        "timestamp": log.timestamp,
    }

    return AuditLogResponse(**log_dict)


@router.get(
    "/export",
    summary="Export audit logs",
    description="Export audit logs to CSV or JSON format (admin only)",
)
async def export_audit_logs(
    format: str = Query("csv", pattern="^(csv|json)$", description="Export format (csv or json)"),
    user_id: UUID | None = Query(None, description="Filter by user ID"),
    action: str | None = Query(None, description="Filter by action"),
    resource: str | None = Query(None, description="Filter by resource type"),
    resource_id: UUID | None = Query(None, description="Filter by resource ID"),
    start_date: datetime | None = Query(None, description="Filter by start date (ISO 8601)"),
    end_date: datetime | None = Query(None, description="Filter by end date (ISO 8601)"),
    limit: int = Query(10000, ge=1, le=50000, description="Maximum number of records to export"),
    _perm: User = Depends(PermissionChecker("audit_log", "export")),
    db: AsyncSession = Depends(get_db),
):
    """
    Export audit logs to CSV or JSON format

    - **format**: Export format ("csv" or "json")
    - **user_id**: Filter by user ID (optional)
    - **action**: Filter by action (optional)
    - **resource**: Filter by resource type (optional)
    - **resource_id**: Filter by resource ID (optional)
    - **start_date**: Filter by start date (inclusive, ISO 8601 format) (optional)
    - **end_date**: Filter by end date (inclusive, ISO 8601 format) (optional)
    - **limit**: Maximum number of records to export (1-50000, default: 10000)

    Requires admin/superuser permissions.
    Returns audit logs in the specified format as a downloadable file.
    """
    audit_service = AuditService(db)

    if format == "csv":
        # Export as CSV
        csv_data = await audit_service.export_logs_csv(
            user_id=user_id,
            action=action,
            resource=resource,
            resource_id=resource_id,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
        )

        # Return CSV response
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"audit_logs_{timestamp}.csv"
        return Response(
            content=csv_data,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )

    else:  # format == "json"
        # Export as JSON
        json_data = await audit_service.export_logs_json(
            user_id=user_id,
            action=action,
            resource=resource,
            resource_id=resource_id,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
        )

        # Return JSON response
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"audit_logs_{timestamp}.json"
        return Response(
            content=json_data,
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
