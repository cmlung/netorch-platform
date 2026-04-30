from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.device import Device
from app.models.execution import Execution
from app.models.execution_run import ExecutionRun


class ExecutionRunService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_runs(
        self,
        skip: int = 0,
        limit: int = 20,
        status: str | None = None,
        task_id: UUID | None = None,
        trigger_type: str | None = None,
    ) -> tuple[list[ExecutionRun], int]:
        query = select(ExecutionRun)
        count_query = select(func.count(ExecutionRun.id))

        if status:
            query = query.where(ExecutionRun.status == status)
            count_query = count_query.where(ExecutionRun.status == status)
        if task_id:
            query = query.where(ExecutionRun.task_id == task_id)
            count_query = count_query.where(ExecutionRun.task_id == task_id)
        if trigger_type:
            query = query.where(ExecutionRun.trigger_type == trigger_type)
            count_query = count_query.where(ExecutionRun.trigger_type == trigger_type)

        total_result = await self.db.execute(count_query)
        total = total_result.scalar_one()

        result = await self.db.execute(
            query
            .options(
                selectinload(ExecutionRun.task),
                selectinload(ExecutionRun.user),
            )
            .order_by(ExecutionRun.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        runs = list(result.scalars().all())

        return runs, total

    async def get_run_detail(self, run_id: UUID) -> ExecutionRun | None:
        result = await self.db.execute(
            select(ExecutionRun)
            .where(ExecutionRun.id == run_id)
            .options(
                selectinload(ExecutionRun.task),
                selectinload(ExecutionRun.user),
            )
        )
        return result.scalar_one_or_none()

    async def get_reason_buckets(self, run_id: UUID) -> list[dict]:
        reason_code = func.coalesce(Execution.status_reason_code, "unknown").label("reason_code")
        fingerprint = func.coalesce(Execution.error_fingerprint, "unknown").label(
            "error_fingerprint"
        )
        result = await self.db.execute(
            select(
                reason_code,
                fingerprint,
                func.count(Execution.id),
            )
            .where(
                Execution.run_id == run_id,
                Execution.status == "failed",
            )
            .group_by(
                reason_code,
                fingerprint,
            )
        )

        return [
            {
                "reason_code": reason_code,
                "error_fingerprint": fingerprint,
                "count": count,
            }
            for reason_code, fingerprint, count in result.all()
        ]

    async def get_run_targets(self, run_id: UUID):
        return []

    async def cancel_running(self, run_id: UUID, user_id: UUID) -> int | None:
        run = await self.db.get(ExecutionRun, run_id)
        if not run:
            return None

        result = await self.db.execute(
            select(Execution)
            .where(
                Execution.run_id == run_id,
                Execution.status.in_(["pending", "running"]),
            )
            .options(selectinload(Execution.task))
        )
        executions = list(result.scalars().all())

        if not executions:
            return 0

        now = datetime.now(UTC)
        for execution in executions:
            execution.status = "cancelled"
            execution.error_message = "Execution cancelled by user"
            execution.end_time = now
            if execution.start_time:
                execution.duration = int(
                    (execution.end_time - execution.start_time).total_seconds()
                )

            if execution.task:
                from app.tasks.execution_tasks import cancel_execution

                cancel_execution.delay(
                    execution_id=str(execution.id),
                    task_type=execution.task.task_type,
                )

        await self.db.commit()
        await self.recompute_counters(run_id)

        return len(executions)

    async def retry_failed(self, run_id: UUID, user_id: UUID) -> ExecutionRun | None:
        run = await self.db.get(ExecutionRun, run_id)
        if not run:
            return None

        result = await self.db.execute(
            select(Execution).where(
                Execution.run_id == run_id,
                Execution.status == "failed",
            )
        )
        failed_executions = list(result.scalars().all())

        if not failed_executions:
            raise ValueError("沒有可重試的失敗 execution")

        target_total = len(failed_executions)
        target_snapshot: dict = dict(run.target_snapshot) if run.target_snapshot else {}
        device_ids = [execution.device_id for execution in failed_executions if execution.device_id]
        if device_ids:
            result = await self.db.execute(select(Device).where(Device.id.in_(device_ids)))
            devices = list(result.scalars().all())
            regions = sorted({device.region for device in devices if device.region})
            site_ids = sorted({device.site_id for device in devices if device.site_id})
            target_snapshot["regions"] = regions
            target_snapshot["site_ids"] = site_ids
        target_snapshot["device_count"] = target_total
        new_run = ExecutionRun(
            task_id=run.task_id,
            triggered_by=user_id,
            trigger_type="manual",
            target_total=target_total,
            pending_count=target_total,
            target_snapshot=target_snapshot,
        )
        self.db.add(new_run)
        await self.db.commit()

        executions_data: list[dict[str, str | None]] = []
        for execution in failed_executions:
            new_execution_id = uuid4()
            new_execution = Execution(
                id=new_execution_id,
                task_id=execution.task_id,
                run_id=new_run.id,
                device_id=execution.device_id,
                status="pending",
                retry_count=execution.retry_count + 1,
                triggered_by=user_id,
                created_at=datetime.now(UTC),
                script_content=execution.script_content,
            )
            self.db.add(new_execution)
            executions_data.append(
                {
                    "device_id": str(execution.device_id) if execution.device_id else None,
                    "execution_id": str(new_execution_id),
                }
            )

        await self.db.commit()

        from app.tasks.execution_tasks import execute_batch_tasks

        execute_batch_tasks.delay(
            task_id=str(run.task_id),
            executions=executions_data,
            triggered_by=str(user_id),
        )

        # 重新載入以確保 task/user relationship 可用於序列化
        result = await self.db.execute(
            select(ExecutionRun)
            .where(ExecutionRun.id == new_run.id)
            .options(
                selectinload(ExecutionRun.task),
                selectinload(ExecutionRun.user),
            )
        )
        return result.scalar_one()

    async def recompute_counters(self, run_id: UUID) -> None:
        run = await self.db.get(ExecutionRun, run_id)
        if not run:
            return

        result = await self.db.execute(
            select(Execution.status, func.count(Execution.id))
            .where(Execution.run_id == run_id)
            .group_by(Execution.status)
        )
        counts = {status: count for status, count in result.all()}

        run.pending_count = counts.get("pending", 0)
        run.running_count = counts.get("running", 0)
        run.success_count = counts.get("completed", 0)
        run.failed_count = counts.get("failed", 0)
        run.cancelled_count = counts.get("cancelled", 0)

        self._update_run_status(run)
        await self.db.commit()

    async def apply_status_transition(
        self,
        run_id: UUID,
        old_status: str,
        new_status: str,
    ) -> None:
        """Apply atomic status transition with concurrent-safe counter updates.

        Uses SQL-level atomic increment/decrement to prevent race conditions
        when multiple workers update the same run simultaneously.
        """
        if old_status == new_status:
            return

        delta = {
            "pending": 0,
            "running": 0,
            "completed": 0,
            "failed": 0,
            "cancelled": 0,
        }
        if old_status in delta:
            delta[old_status] -= 1
        if new_status in delta:
            delta[new_status] += 1

        # Atomic SQL update with RETURNING to get updated values
        stmt = (
            update(ExecutionRun)
            .where(ExecutionRun.id == run_id)
            .values(
                pending_count=func.greatest(
                    ExecutionRun.pending_count + delta["pending"], 0
                ),
                running_count=func.greatest(
                    ExecutionRun.running_count + delta["running"], 0
                ),
                success_count=ExecutionRun.success_count + delta["completed"],
                failed_count=ExecutionRun.failed_count + delta["failed"],
                cancelled_count=ExecutionRun.cancelled_count + delta["cancelled"],
            )
            .returning(
                ExecutionRun.target_total,
                ExecutionRun.success_count,
                ExecutionRun.failed_count,
                ExecutionRun.running_count,
                ExecutionRun.pending_count,
                ExecutionRun.cancelled_count,
                ExecutionRun.started_at,
            )
        )

        result = await self.db.execute(stmt)
        row = result.one_or_none()
        if not row:
            return

        # Determine correct status based on updated counters
        total = row.target_total
        finished = row.success_count + row.failed_count + row.cancelled_count
        running = row.running_count

        new_run_status = None
        updates: dict = {}

        if finished >= total and total > 0:
            # All executions completed
            if row.failed_count > 0:
                new_run_status = "failed"
            elif row.cancelled_count == total:
                new_run_status = "cancelled"
            else:
                new_run_status = "completed"
            updates["ended_at"] = datetime.now(UTC)
        elif running > 0:
            new_run_status = "running"
            if not row.started_at:
                updates["started_at"] = datetime.now(UTC)
        else:
            new_run_status = "pending"

        # Update status if changed
        if new_run_status:
            updates["status"] = new_run_status

        if updates:
            await self.db.execute(
                update(ExecutionRun)
                .where(ExecutionRun.id == run_id)
                .values(**updates)
            )

        await self.db.commit()

    async def get_run_snapshot(self, run_id: UUID) -> dict[str, Any] | None:
        result = await self.db.execute(
            select(
                ExecutionRun.id,
                ExecutionRun.status,
                ExecutionRun.target_total,
                ExecutionRun.success_count,
                ExecutionRun.failed_count,
                ExecutionRun.running_count,
                ExecutionRun.pending_count,
                ExecutionRun.cancelled_count,
                ExecutionRun.started_at,
                ExecutionRun.ended_at,
                ExecutionRun.updated_at,
            ).where(ExecutionRun.id == run_id)
        )
        row = result.one_or_none()
        if row is None:
            return None

        values = row._mapping
        return {
            "id": values["id"],
            "status": values["status"],
            "target_total": values["target_total"],
            "success_count": values["success_count"],
            "failed_count": values["failed_count"],
            "running_count": values["running_count"],
            "pending_count": values["pending_count"],
            "cancelled_count": values["cancelled_count"],
            "started_at": values["started_at"],
            "ended_at": values["ended_at"],
            "updated_at": values["updated_at"],
        }

    def _update_run_status(self, run: ExecutionRun) -> None:
        """Update run status based on current counters. Operates on loaded ORM object."""
        total = run.target_total
        finished = run.success_count + run.failed_count + run.cancelled_count

        if finished >= total and total > 0:
            if run.failed_count > 0:
                run.status = "failed"
            elif run.cancelled_count == total:
                run.status = "cancelled"
            else:
                run.status = "completed"
            run.ended_at = datetime.now(UTC)
        elif run.running_count > 0:
            run.status = "running"
            if not run.started_at:
                run.started_at = datetime.now(UTC)
        else:
            run.status = "pending"
