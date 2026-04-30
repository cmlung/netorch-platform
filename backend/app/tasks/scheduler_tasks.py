"""
Scheduler Tasks

Celery tasks for task scheduling.
"""

from celery import Task

from app.core.async_utils import run_async
from app.core.celery_app import celery_app
from app.core.database import AsyncSessionLocal
from app.core.logging import logger
from app.services.scheduler_service import SchedulerService


@celery_app.task(
    name="app.tasks.scheduler_tasks.check_due_schedules",
    bind=True,
)
def check_due_schedules(self: Task) -> dict:
    """
    Check for due schedules and trigger tasks.
    """
    return run_async(_check_due_schedules_impl(self))


async def _check_due_schedules_impl(celery_task: Task) -> dict:
    async with AsyncSessionLocal() as session:
        service = SchedulerService(session)

        try:
            # Check for due schedules
            due_schedules = await service.check_due_schedules()

            triggered_count = 0
            for schedule in due_schedules:
                logger.info(
                    "scheduled_task_triggering",
                    task_id=str(schedule.task_id),
                    schedule_id=str(schedule.id),
                    schedule_name=schedule.name,
                )

                # Resolve task targets - use same logic as manual execution
                from datetime import UTC, datetime
                from uuid import uuid4

                from app.models.execution import Execution
                from app.models.execution_run import ExecutionRun
                from app.services.task_service import NoExecutableTargetsError, TaskService

                task_service = TaskService(session)

                # Get task
                task = await task_service.get_task(schedule.task_id)
                if not task:
                    logger.error(
                        "scheduled_task_not_found",
                        task_id=str(schedule.task_id),
                        schedule_id=str(schedule.id),
                    )
                    continue

                # Get all target devices for this task (same as manual execution)
                try:
                    target_devices = await task_service.resolve_execution_targets(
                        task_id=schedule.task_id
                    )
                except NoExecutableTargetsError:
                    logger.warning(
                        "schedule_no_executable_targets",
                        task_id=str(schedule.task_id),
                        schedule_id=str(schedule.id),
                    )
                    continue  # skip this schedule, don't crash worker

                logger.info(
                    "schedule_targets_resolved",
                    task_id=str(schedule.task_id),
                    schedule_id=str(schedule.id),
                    target_count=len(target_devices),
                )

                if not target_devices:
                    # No targets - skip execution (same behavior as manual execution)
                    logger.warning(
                        "schedule_no_targets",
                        task_id=str(schedule.task_id),
                        schedule_id=str(schedule.id),
                    )
                    continue

                target_total = len(target_devices)
                target_snapshot = await task_service.build_target_snapshot(
                    task=task,
                    target_devices=target_devices,
                    target_total=target_total,
                )
                run = ExecutionRun(
                    task_id=task.id,
                    triggered_by=schedule.created_by,
                    trigger_type="schedule",
                    schedule_id=schedule.id,
                    target_total=target_total,
                    pending_count=target_total,
                    target_snapshot=target_snapshot,
                )
                session.add(run)
                await session.commit()
                await session.refresh(run)

                # Create execution records for each device (same as manual execution)
                executions_data = []
                for device in target_devices:
                    execution_id = uuid4()
                    execution = Execution(
                        id=execution_id,
                        task_id=task.id,
                        run_id=run.id,
                        device_id=device.id,
                        status="pending",
                        retry_count=0,
                        triggered_by=schedule.created_by,
                        created_at=datetime.now(UTC),
                        script_content=task.script_content,
                    )
                    session.add(execution)
                    executions_data.append(
                        {"device_id": str(device.id), "execution_id": str(execution_id)}
                    )

                await session.commit()

                # Trigger batch execution (same as manual execution)
                from app.tasks.execution_tasks import execute_batch_tasks

                execute_batch_tasks.delay(
                    task_id=str(task.id),
                    executions=executions_data,
                    triggered_by=str(schedule.created_by),
                )

                logger.info(
                    "schedule_batch_triggered",
                    task_id=str(task.id),
                    schedule_id=str(schedule.id),
                    device_count=len(target_devices),
                )
                triggered_count += 1

            return {
                "status": "success",
                "triggered_count": triggered_count,
                "schedules_checked": len(due_schedules),
            }

        except Exception as e:
            logger.error(
                "check_due_schedules_failed",
                error_type=type(e).__name__,
                error_message=str(e),
                exc_info=True,
            )
            raise
