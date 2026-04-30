"""
Scheduler service

Provides operations for managing task schedules and checking for due tasks.
"""

from datetime import UTC, datetime
from uuid import UUID

from croniter import croniter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit_context import AuditContext
from app.models.task import Schedule
from app.services.audit_service import AuditService


class SchedulerService:
    """Service for task scheduling management"""

    def __init__(self, db: AsyncSession):
        """
        Initialize scheduler service

        Args:
            db: Database session
        """
        self.db = db
        self.audit_service = AuditService(db)

    async def create_schedule(
        self,
        task_id: UUID,
        name: str,
        cron_expression: str,
        user_id: UUID,
        is_active: bool = True,
    ) -> Schedule:
        """
        Create a new schedule
        """
        # Validate cron expression
        if not croniter.is_valid(cron_expression):
            raise ValueError(f"Invalid cron expression: {cron_expression}")

        # Calculate next run time
        now = datetime.now(UTC)
        iter = croniter(cron_expression, now)
        next_run_at = iter.get_next(datetime)

        schedule = Schedule(
            task_id=task_id,
            name=name,
            cron_expression=cron_expression,
            is_active=is_active,
            created_by=user_id,
            next_run_at=next_run_at if is_active else None,
        )

        self.db.add(schedule)
        await self.audit_service.log_action(
            action="create_schedule",
            resource="schedule",
            resource_id=schedule.id,
            details={"task_id": str(task_id), "cron": cron_expression},
            audit=AuditContext(user_id=user_id),
        )
        await self.db.commit()
        await self.db.refresh(schedule)

        return schedule

    async def list_schedules(self, task_id: UUID | None = None, limit: int = 100) -> list[Schedule]:
        """
        List schedules, optionally filtered by task
        """
        query = select(Schedule).order_by(Schedule.created_at.desc()).limit(limit)

        if task_id:
            query = query.where(Schedule.task_id == task_id)

        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def get_schedule(self, schedule_id: UUID) -> Schedule | None:
        """
        Get a specific schedule
        """
        result = await self.db.execute(select(Schedule).where(Schedule.id == schedule_id))
        return result.scalar_one_or_none()

    async def update_schedule(
        self,
        schedule_id: UUID,
        user_id: UUID,
        name: str | None = None,
        cron_expression: str | None = None,
        is_active: bool | None = None,
    ) -> Schedule | None:
        """
        Update a schedule
        """
        schedule = await self.get_schedule(schedule_id)
        if not schedule:
            return None

        updates = {}
        if name is not None:
            schedule.name = name
            updates["name"] = name

        if cron_expression is not None:
            if not croniter.is_valid(cron_expression):
                raise ValueError(f"Invalid cron expression: {cron_expression}")
            schedule.cron_expression = cron_expression
            updates["cron_expression"] = cron_expression

            # Recalculate next run if active
            if schedule.is_active:
                now = datetime.now(UTC)
                iter = croniter(cron_expression, now)
                schedule.next_run_at = iter.get_next(datetime)

        if is_active is not None:
            schedule.is_active = is_active
            updates["is_active"] = is_active

            if is_active:
                # Calculate next run from NOW
                now = datetime.now(UTC)
                iter = croniter(schedule.cron_expression, now)
                schedule.next_run_at = iter.get_next(datetime)
            else:
                schedule.next_run_at = None

        await self.audit_service.log_action(
            action="update_schedule",
            resource="schedule",
            resource_id=schedule.id,
            details=updates,
            audit=AuditContext(user_id=user_id),
        )
        await self.db.commit()
        await self.db.refresh(schedule)

        return schedule

    async def delete_schedule(self, schedule_id: UUID, user_id: UUID) -> bool:
        """
        Delete a schedule
        """
        schedule = await self.get_schedule(schedule_id)
        if not schedule:
            return False

        await self.db.delete(schedule)
        await self.audit_service.log_action(
            action="delete_schedule",
            resource="schedule",
            resource_id=schedule_id,
            audit=AuditContext(user_id=user_id),
        )
        await self.db.commit()

        return True

    async def check_due_schedules(self) -> list[Schedule]:
        """
        Check for schedules that are due to run.
        This method should be called by a periodic Celery task.
        """
        now = datetime.now(UTC)

        # Find active schedules where next_run_at <= now
        result = await self.db.execute(
            select(Schedule)
            .where(Schedule.is_active)
            .where(Schedule.next_run_at <= now)
            .order_by(Schedule.next_run_at.asc())
            .with_for_update(skip_locked=True)
        )
        due_schedules = list(result.scalars().all())

        # For each due schedule, update next_run_at immediately to prevent double execution
        # Locked rows are skipped so concurrent schedulers won't claim the same schedule.
        for schedule in due_schedules:
            schedule.last_run_at = now

            # Calculate next run
            iter = croniter(schedule.cron_expression, now)
            schedule.next_run_at = iter.get_next(datetime)

        await self.db.commit()

        return due_schedules
