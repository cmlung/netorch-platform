"""
Audit log service

Provides audit log operations including logging actions, querying logs,
and exporting logs to CSV/JSON formats.
"""

import csv
import json
from datetime import UTC, datetime, timedelta
from io import StringIO
from typing import Any
from uuid import UUID

from sqlalchemy import String, delete, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.audit_context import AuditContext
from app.models.audit_log import AuditLog
from app.models.user import User


class AuditService:
    """Service for audit log operations"""

    def __init__(self, db: AsyncSession):
        """
        Initialize audit service

        Args:
            db: Database session
        """
        self.db = db

    async def log_action(
        self,
        action: str,
        resource: str,
        resource_id: UUID | None = None,
        details: dict[str, Any] | None = None,
        *,
        audit: AuditContext | None = None,
    ) -> AuditLog:
        """
        Log an action to the audit log

        Args:
            action: Action performed (e.g., "login", "create", "update", "delete")
            resource: Resource type affected (e.g., "device", "task", "user")
            resource_id: ID of the affected resource (optional)
            details: Additional details about the operation (optional)
            audit: AuditContext providing user_id/ip_address/user_agent

        Returns:
            Created AuditLog object
        """
        _audit = audit or AuditContext()
        audit_log = AuditLog(
            user_id=_audit.user_id,
            action=action,
            resource=resource,
            resource_id=resource_id,
            details=details,
            ip_address=_audit.ip_address,
            user_agent=_audit.user_agent,
        )

        self.db.add(audit_log)
        await self.db.flush()

        return audit_log

    async def query_logs(
        self,
        user_id: UUID | None = None,
        action: str | None = None,
        resource: str | None = None,
        resource_id: UUID | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[AuditLog]:
        """
        Query audit logs with optional filtering

        Args:
            user_id: Filter by user ID (optional)
            action: Filter by action (optional)
            resource: Filter by resource type (optional)
            resource_id: Filter by resource ID (optional)
            start_date: Filter by start date (inclusive, optional)
            end_date: Filter by end date (inclusive, optional)
            skip: Number of records to skip (for pagination)
            limit: Maximum number of records to return

        Returns:
            List of AuditLog objects matching the filters

        Example:
            # Get all device creation logs in the last 7 days
            logs = await audit_service.query_logs(
                action="create",
                resource="device",
                start_date=datetime.now() - timedelta(days=7)
            )
        """
        query = select(AuditLog).options(joinedload(AuditLog.user))

        # Apply filters
        if user_id:
            query = query.where(AuditLog.user_id == user_id)

        if action:
            query = query.where(AuditLog.action == action)

        if resource:
            query = query.where(AuditLog.resource == resource)

        if resource_id:
            query = query.where(AuditLog.resource_id == resource_id)

        if start_date:
            query = query.where(AuditLog.timestamp >= start_date)

        if end_date:
            query = query.where(AuditLog.timestamp <= end_date)

        if search:
            # Search in action, resource, details (cast to text), and username
            search_term = f"%{search}%"
            query = query.join(User, isouter=True).where(
                or_(
                    AuditLog.action.ilike(search_term),
                    AuditLog.resource.ilike(search_term),
                    func.cast(AuditLog.resource_id, String).ilike(search_term),
                    func.cast(AuditLog.details, String).ilike(search_term),
                    User.username.ilike(search_term),
                )
            )

        # Order by timestamp descending (newest first) and apply pagination
        query = query.order_by(desc(AuditLog.timestamp)).offset(skip).limit(limit)

        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def get_log(self, log_id: UUID) -> AuditLog | None:
        """
        Get a specific audit log by ID

        Args:
            log_id: Audit log UUID

        Returns:
            AuditLog object if found, None otherwise
        """
        result = await self.db.execute(
            select(AuditLog)
            .where(AuditLog.id == log_id)
            .options(joinedload(AuditLog.user))
        )
        return result.scalar_one_or_none()

    async def count_logs(
        self,
        user_id: UUID | None = None,
        action: str | None = None,
        resource: str | None = None,
        resource_id: UUID | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        search: str | None = None,
    ) -> int:
        """
        Count audit logs matching the filters

        Args:
            user_id: Filter by user ID (optional)
            action: Filter by action (optional)
            resource: Filter by resource type (optional)
            resource_id: Filter by resource ID (optional)
            start_date: Filter by start date (inclusive, optional)
            end_date: Filter by end date (inclusive, optional)

        Returns:
            Number of audit logs matching the filters
        """
        query = select(func.count(AuditLog.id))

        # Apply filters
        if user_id is not None:
            query = query.where(AuditLog.user_id == user_id)

        if action is not None:
            query = query.where(AuditLog.action == action)

        if resource is not None:
            query = query.where(AuditLog.resource == resource)

        if resource_id is not None:
            query = query.where(AuditLog.resource_id == resource_id)

        if start_date is not None:
            query = query.where(AuditLog.timestamp >= start_date)

        if end_date is not None:
            query = query.where(AuditLog.timestamp <= end_date)

        result = await self.db.execute(query)
        return result.scalar_one()

    async def export_logs_csv(
        self,
        user_id: UUID | None = None,
        action: str | None = None,
        resource: str | None = None,
        resource_id: UUID | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 10000,
    ) -> str:
        """
        Export audit logs to CSV format

        Args:
            user_id: Filter by user ID (optional)
            action: Filter by action (optional)
            resource: Filter by resource type (optional)
            resource_id: Filter by resource ID (optional)
            start_date: Filter by start date (inclusive, optional)
            end_date: Filter by end date (inclusive, optional)
            limit: Maximum number of records to export (default: 10000)

        Returns:
            CSV string containing the audit logs

        Example:
            csv_data = await audit_service.export_logs_csv(
                resource="device",
                start_date=datetime.now() - timedelta(days=30)
            )
            # Save to file or return as HTTP response
        """
        # Query logs with filters
        logs = await self.query_logs(
            user_id=user_id,
            action=action,
            resource=resource,
            resource_id=resource_id,
            start_date=start_date,
            end_date=end_date,
            skip=0,
            limit=limit,
        )

        # Create CSV in memory
        output = StringIO()
        writer = csv.writer(output)

        # Write header
        writer.writerow(
            [
                "ID",
                "User ID",
                "Username",
                "Action",
                "Resource",
                "Resource ID",
                "Details",
                "IP Address",
                "User Agent",
                "Timestamp",
            ]
        )

        # Write data rows
        for log in logs:
            writer.writerow(
                [
                    str(log.id),
                    str(log.user_id) if log.user_id else "",
                    log.user.username if log.user else "",
                    log.action,
                    log.resource,
                    str(log.resource_id) if log.resource_id else "",
                    json.dumps(log.details) if log.details else "",
                    log.ip_address or "",
                    log.user_agent or "",
                    log.timestamp.isoformat(),
                ]
            )

        return output.getvalue()

    async def export_logs_json(
        self,
        user_id: UUID | None = None,
        action: str | None = None,
        resource: str | None = None,
        resource_id: UUID | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 10000,
    ) -> str:
        """
        Export audit logs to JSON format

        Args:
            user_id: Filter by user ID (optional)
            action: Filter by action (optional)
            resource: Filter by resource type (optional)
            resource_id: Filter by resource ID (optional)
            start_date: Filter by start date (inclusive, optional)
            end_date: Filter by end date (inclusive, optional)
            limit: Maximum number of records to export (default: 10000)

        Returns:
            JSON string containing the audit logs

        Example:
            json_data = await audit_service.export_logs_json(
                action="delete",
                start_date=datetime.now() - timedelta(days=7)
            )
            # Save to file or return as HTTP response
        """
        # Query logs with filters
        logs = await self.query_logs(
            user_id=user_id,
            action=action,
            resource=resource,
            resource_id=resource_id,
            start_date=start_date,
            end_date=end_date,
            skip=0,
            limit=limit,
        )

        # Convert to list of dictionaries
        logs_data = []
        for log in logs:
            log_dict = {
                "id": str(log.id),
                "user_id": str(log.user_id) if log.user_id else None,
                "username": log.user.username if log.user else None,
                "action": log.action,
                "resource": log.resource,
                "resource_id": str(log.resource_id) if log.resource_id else None,
                "details": log.details,
                "ip_address": log.ip_address,
                "user_agent": log.user_agent,
                "timestamp": log.timestamp.isoformat(),
            }
            logs_data.append(log_dict)

        # Convert to JSON
        return json.dumps(logs_data, indent=2, ensure_ascii=False)

    async def delete_old_logs(self, days: int = 90) -> int:
        """
        Delete audit logs older than specified number of days

        Args:
            days: Number of days to retain logs (default: 90)

        Returns:
            Number of logs deleted

        Note:
            This method should be called periodically (e.g., via scheduled task)
            to maintain database size and comply with data retention policies.

        Example:
            # Delete logs older than 90 days
            deleted_count = await audit_service.delete_old_logs(days=90)
        """
        cutoff_date = datetime.now(UTC) - timedelta(days=days)

        result = await self.db.execute(
            delete(AuditLog).where(AuditLog.timestamp < cutoff_date)
        )
        count = result.rowcount
        await self.db.commit()

        return count
