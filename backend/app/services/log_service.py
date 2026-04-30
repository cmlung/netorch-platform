"""
Log Service

Handles application log storage and retrieval from database.
"""

from datetime import UTC, datetime
from inspect import isawaitable
from uuid import UUID

from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.application_log import ApplicationLog
from app.models.device import Device
from app.models.task import Task
from app.models.user import User


class LogService:
    """Service for managing application logs"""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_log(
        self,
        level: str,
        event: str,
        message: str | None = None,
        request_id: str | None = None,
        correlation_id: str | None = None,
        user_id: str | None = None,
        task_id: str | None = None,
        execution_id: str | None = None,
        device_id: str | None = None,
        path: str | None = None,
        method: str | None = None,
        status_code: int | None = None,
        duration_ms: int | None = None,
        error_type: str | None = None,
        error_message: str | None = None,
        stack_trace: str | None = None,
        logger_name: str | None = None,
        extra: dict | None = None,
    ) -> ApplicationLog:
        """Create a new log entry"""
        log = ApplicationLog(
            level=level.upper(),
            event=event,
            message=message,
            request_id=request_id,
            correlation_id=correlation_id,
            user_id=user_id,
            task_id=task_id,
            execution_id=execution_id,
            device_id=device_id,
            path=path,
            method=method,
            status_code=status_code,
            duration_ms=duration_ms,
            error_type=error_type,
            error_message=error_message,
            stack_trace=stack_trace,
            logger_name=logger_name,
            extra=extra,
            timestamp=datetime.now(UTC),
        )
        add_result = self.db.add(log)
        if isawaitable(add_result):
            await add_result
        await self.db.commit()
        await self.db.refresh(log)
        return log

    async def create_logs_batch(self, logs: list[dict]) -> list[ApplicationLog]:
        """Create multiple log entries in one transaction."""
        if not logs:
            return []

        records = []
        for payload in logs:
            record = ApplicationLog(
                level=str(payload.get("level", "INFO")).upper(),
                event=payload["event"],
                message=payload.get("message"),
                request_id=payload.get("request_id"),
                correlation_id=payload.get("correlation_id"),
                user_id=payload.get("user_id"),
                task_id=payload.get("task_id"),
                execution_id=payload.get("execution_id"),
                device_id=payload.get("device_id"),
                path=payload.get("path"),
                method=payload.get("method"),
                status_code=payload.get("status_code"),
                duration_ms=payload.get("duration_ms"),
                error_type=payload.get("error_type"),
                error_message=payload.get("error_message"),
                stack_trace=payload.get("stack_trace"),
                logger_name=payload.get("logger_name"),
                extra=payload.get("extra"),
                timestamp=payload.get("timestamp", datetime.now(UTC)),
            )
            records.append(record)

        add_all_result = self.db.add_all(records)
        if isawaitable(add_all_result):
            await add_all_result
        await self.db.commit()
        for record in records:
            await self.db.refresh(record)
        return records

    async def list_logs(
        self,
        level: str | None = None,
        request_id: str | None = None,
        correlation_id: str | None = None,
        task_id: str | None = None,
        execution_id: str | None = None,
        user_id: str | None = None,
        device_id: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[list[ApplicationLog], int]:
        """List logs with filtering"""
        query = select(ApplicationLog)
        count_query = select(func.count(ApplicationLog.id))

        # Apply filters
        if level:
            query = query.where(ApplicationLog.level == level.upper())
            count_query = count_query.where(ApplicationLog.level == level.upper())
        if request_id:
            query = query.where(ApplicationLog.request_id == request_id)
            count_query = count_query.where(ApplicationLog.request_id == request_id)
        if correlation_id:
            query = query.where(ApplicationLog.correlation_id == correlation_id)
            count_query = count_query.where(ApplicationLog.correlation_id == correlation_id)
        if task_id:
            query = query.where(ApplicationLog.task_id == task_id)
            count_query = count_query.where(ApplicationLog.task_id == task_id)
        if execution_id:
            query = query.where(ApplicationLog.execution_id == execution_id)
            count_query = count_query.where(ApplicationLog.execution_id == execution_id)
        if user_id:
            query = query.where(ApplicationLog.user_id == user_id)
            count_query = count_query.where(ApplicationLog.user_id == user_id)
        if device_id:
            query = query.where(ApplicationLog.device_id == device_id)
            count_query = count_query.where(ApplicationLog.device_id == device_id)

        if search:
            search_filter = or_(
                ApplicationLog.message.ilike(f"%{search}%"),
                ApplicationLog.request_id == search,
                ApplicationLog.correlation_id == search,
                ApplicationLog.task_id == search,
                ApplicationLog.execution_id == search,
                ApplicationLog.user_id == search,
                ApplicationLog.device_id == search,
            )
            query = query.where(search_filter)
            count_query = count_query.where(search_filter)

        # Order by timestamp descending (newest first)
        query = query.order_by(desc(ApplicationLog.timestamp))

        # Pagination
        query = query.offset(skip).limit(limit)

        # Execute queries
        result = await self.db.execute(query)
        logs = list(result.scalars().all())

        count_result = await self.db.execute(count_query)
        total = count_result.scalar() or 0

        return logs, total

    async def get_log(self, log_id: UUID) -> ApplicationLog | None:
        """Get a single log by ID"""
        query = select(ApplicationLog).where(ApplicationLog.id == log_id)
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def enrich_logs(self, logs: list[ApplicationLog]) -> list[dict]:
        """Enrich logs with names for user, task, and device"""
        if not logs:
            return []

        # Collect IDs
        user_ids = {UUID(log.user_id) for log in logs if log.user_id}
        task_ids = {UUID(log.task_id) for log in logs if log.task_id}
        device_ids = {UUID(log.device_id) for log in logs if log.device_id}

        # Fetch names
        users = {}
        if user_ids:
            result = await self.db.execute(
                select(User.id, User.username).where(User.id.in_(user_ids))
            )
            users = {str(uid): name for uid, name in result.all()}

        tasks = {}
        if task_ids:
            result = await self.db.execute(select(Task.id, Task.name).where(Task.id.in_(task_ids)))
            tasks = {str(tid): name for tid, name in result.all()}

        devices = {}
        if device_ids:
            result = await self.db.execute(
                select(Device.id, Device.hostname).where(Device.id.in_(device_ids))
            )
            devices = {str(did): name for did, name in result.all()}

        # Enrich logs
        enriched_logs = []
        for log in logs:
            # Convert SQLAlchemy model to dict
            log_dict = {c.name: getattr(log, c.name) for c in log.__table__.columns}

            # Add names
            log_dict["user_name"] = users.get(log.user_id)
            log_dict["task_name"] = tasks.get(log.task_id)
            log_dict["device_name"] = devices.get(log.device_id)

            enriched_logs.append(log_dict)

        return enriched_logs
