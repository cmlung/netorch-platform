"""
Task management service

Provides task CRUD operations, target device management, and execution triggering.
"""

from uuid import UUID

from sqlalchemy import String, func, literal_column, select, union
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit_context import AuditContext
from app.core.db_utils import escape_like_term
from app.core.logging import logger
from app.models.credential import Credential
from app.models.device import Device
from app.models.group import DeviceGroup, device_group_members
from app.models.script import Script, ScriptVersion
from app.models.task import Task, TaskVersion, task_devices, task_groups
from app.services.audit_service import AuditService


class NoExecutableTargetsError(Exception):
    """Raised when target_device_types filter eliminates all devices."""

    pass


class TaskService:
    """Service for task management operations"""

    def __init__(self, db: AsyncSession):
        """
        Initialize task service

        Args:
            db: Database session
        """
        self.db = db
        self.audit_service = AuditService(db)

    async def create_task(
        self,
        name: str,
        task_type: str,
        script_content: str | None = None,
        created_by: UUID = None,
        script_id: UUID | None = None,
        parameters: dict | None = None,
        timeout: int = 3600,
        retry_policy: dict | None = None,
        rollback_script: str | None = None,
        device_ids: list[UUID] | None = None,
        group_ids: list[UUID] | None = None,
        credential_id: UUID | None = None,
        target_device_types: list[str] | None = None,
        *,
        audit: AuditContext | None = None,
    ) -> Task:
        """
        Create a new task

        Args:
            name: Task name
            task_type: Type of task (ansible, python, ios_command)
            script_content: Script or playbook content (optional if script_id provided)
            created_by: User ID who creates the task
            script_id: Script Library ID (optional)
            parameters: Task parameters (optional)
            timeout: Execution timeout in seconds (default: 3600)
            retry_policy: Retry configuration (optional)
            rollback_script: Rollback script content (optional)
            device_ids: List of device UUIDs to target (optional)
            group_ids: List of device group UUIDs to target (optional)
            credential_id: Default credential ID (optional)

        Returns:
            Created Task object

        Raises:
            ValueError: If task name already exists or invalid device/group IDs
        """
        # Check if task name already exists
        result = await self.db.execute(select(Task).where(Task.name == name))
        if result.scalar_one_or_none():
            raise ValueError(f"Task name '{name}' already exists")

        # Handle script_id if provided
        if script_id:
            script_result = await self.db.execute(select(Script).where(Script.id == script_id))
            script = script_result.scalar_one_or_none()
            if not script:
                raise ValueError(f"Script not found: {script_id}")

            script_content = script.content
            if task_type != script.script_type:
                raise ValueError(
                    f"Task type '{task_type}' does not match script type '{script.script_type}'"
                )

        if not script_content:
            raise ValueError("Script content is required if script_id is not provided")

        # Verify credential if provided
        if credential_id:
            cred_result = await self.db.execute(
                select(Credential).where(Credential.id == credential_id)
            )
            if not cred_result.scalar_one_or_none():
                raise ValueError(f"Credential not found: {credential_id}")

        # Create task
        task = Task(
            name=name,
            task_type=task_type,
            script_content=script_content,
            script_id=script_id,
            parameters=parameters,
            timeout=timeout,
            retry_policy=retry_policy,
            rollback_script=rollback_script,
            created_by=created_by,
            credential_id=credential_id,
            target_device_types=target_device_types or None,
        )

        self.db.add(task)
        await self.db.flush()  # Flush to get task ID

        # Associate devices if provided
        if device_ids:
            logger.debug(
                "task_devices_setting",
                device_count=len(device_ids),
                device_ids=[str(d) for d in device_ids],
            )
            await self._set_task_devices(task, device_ids)
        else:
            logger.debug("task_devices_skipped")

        # Associate groups if provided
        if group_ids:
            logger.debug(
                "task_groups_setting",
                group_count=len(group_ids),
                group_ids=[str(g) for g in group_ids],
            )
            await self._set_task_groups(task, group_ids)
        else:
            logger.debug("task_groups_skipped")

        await self.db.commit()

        # Reload task with all relationships to avoid lazy loading issues
        result = await self.db.execute(
            select(Task)
            .where(Task.id == task.id)
            .options(
                selectinload(Task.devices),
                selectinload(Task.groups),
                selectinload(Task.creator),
                selectinload(Task.script),
                selectinload(Task.credential),
            )
        )
        task = result.scalar_one()

        # Log action
        await self.audit_service.log_action(
            action="create",
            resource="task",
            resource_id=task.id,
            details={"name": name, "task_type": task_type},
            audit=audit,
        )

        # Create initial version (v1) - do this after commit to ensure relationships are loaded
        try:
            # Find latest script version if script_id is present
            script_version_id = None
            if script_id:
                result = await self.db.execute(
                    select(ScriptVersion)
                    .where(ScriptVersion.script_id == script_id)
                    .order_by(ScriptVersion.version_number.desc())
                    .limit(1)
                )
                latest_script_version = result.scalar_one_or_none()
                if latest_script_version:
                    script_version_id = latest_script_version.id

            configuration = await self._get_task_audit_data(task)

            version = TaskVersion(
                task_id=task.id,
                version_number=1,
                configuration=configuration,
                script_version_id=script_version_id,
                created_by=created_by,
            )
            self.db.add(version)
            await self.db.commit()
        except Exception as e:
            logger.error(
                "task_version_creation_failed",
                error_type=type(e).__name__,
                error_message=str(e),
                exc_info=True,
            )
            # Don't fail the whole operation if version creation fails
            await self.db.rollback()

        return task

    async def get_task(self, task_id: UUID) -> Task | None:
        """
        Get task by ID

        Args:
            task_id: Task UUID

        Returns:
            Task object if found, None otherwise
        """
        result = await self.db.execute(
            select(Task)
            .where(Task.id == task_id)
            .options(
                selectinload(Task.devices),
                selectinload(Task.groups).selectinload(DeviceGroup.devices),
                selectinload(Task.creator),
                selectinload(Task.script),
                selectinload(Task.credential),
            )
        )
        return result.scalar_one_or_none()

    async def list_tasks(
        self,
        skip: int = 0,
        limit: int = 100,
        task_type: str | None = None,
        created_by: UUID | None = None,
        search: str | None = None,
    ) -> tuple[list[Task], int]:
        """
        List tasks with optional filtering and return total count

        Args:
            skip: Number of records to skip (for pagination)
            limit: Maximum number of records to return
            task_type: Filter by task type (optional)
            created_by: Filter by creator user ID (optional)
            search: Search term for task name (optional)

        Returns:
            Tuple of (List[Task], total_count)
        """
        # Base query for items
        query = select(Task).options(
            selectinload(Task.devices),
            selectinload(Task.groups),
            selectinload(Task.creator),
            selectinload(Task.script),
            selectinload(Task.credential),
        )

        # Base query for count
        count_query = select(func.count(Task.id))

        # Apply filters to both queries
        if task_type:
            query = query.where(Task.task_type == task_type)
            count_query = count_query.where(Task.task_type == task_type)

        if created_by:
            query = query.where(Task.created_by == created_by)
            count_query = count_query.where(Task.created_by == created_by)

        if search:
            # Escape SQL LIKE wildcards
            search_escaped = escape_like_term(search)
            search_filter = Task.name.ilike(f"%{search_escaped}%", escape="\\")
            query = query.where(search_filter)
            count_query = count_query.where(search_filter)

        # Get total count
        count_result = await self.db.execute(count_query)
        total = count_result.scalar_one()

        # Apply pagination to items query
        query = query.offset(skip).limit(limit)

        # Order by created_at desc
        query = query.order_by(Task.created_at.desc())

        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_task(
        self,
        task_id: UUID,
        name: str | None = None,
        task_type: str | None = None,
        script_content: str | None = None,
        script_id: UUID | None = None,
        parameters: dict | None = None,
        timeout: int | None = None,
        retry_policy: dict | None = None,
        rollback_script: str | None = None,
        device_ids: list[UUID] | None = None,
        group_ids: list[UUID] | None = None,
        credential_id: UUID | None = None,
        target_device_types: list[str] | None = None,
        user_id: UUID | None = None,
        *,
        audit: AuditContext | None = None,
    ) -> Task | None:
        """
        Update task information

        Args:
            task_id: Task UUID
            name: New task name (optional)
            task_type: New task type (optional)
            script_content: New script content (optional)
            script_id: New script ID (optional)
            parameters: New parameters (optional)
            timeout: New timeout (optional)
            retry_policy: New retry policy (optional)
            rollback_script: New rollback script (optional)
            device_ids: New list of device UUIDs (optional)
            group_ids: New list of group UUIDs (optional)
            credential_id: New default credential ID (optional)

        Returns:
            Updated Task object if found, None otherwise

        Raises:
            ValueError: If new task name already exists
        """
        task = await self.get_task(task_id)
        if not task:
            return None

        # Get old state
        import copy

        old_data = copy.deepcopy(await self._get_task_audit_data(task))

        # Check if new name already exists
        if name and name != task.name:
            result = await self.db.execute(select(Task).where(Task.name == name))
            if result.scalar_one_or_none():
                raise ValueError(f"Task name '{name}' already exists")
            task.name = name

        # Update other fields
        if task_type is not None:
            task.task_type = task_type

        # Handle script_id update
        if script_id is not None:
            script_result = await self.db.execute(select(Script).where(Script.id == script_id))
            script = script_result.scalar_one_or_none()
            if not script:
                raise ValueError(f"Script not found: {script_id}")

            task.script_id = script_id
            task.script_content = script.content
            # Update task type if needed
            if task.task_type != script.script_type:
                # If task_type was passed, we checked it above (wait, we set it above)
                # If task_type was NOT passed, we should probably update it to match script?
                # If task_type WAS passed, we should check consistency.
                if task_type and task_type != script.script_type:
                    raise ValueError(
                        f"Task type '{task_type}' does not match script type '{script.script_type}'"
                    )
                task.task_type = script.script_type

        # If script_content is provided explicitly, it overrides script_id content.
        # It may also clear script_id to make this task detached from script library.
        # For now, let's say explicit content update clears script_id to indicate "detached"
        if script_content is not None:
            task.script_content = script_content
            # Only clear script_id if we didn't just set it
            if script_id is None:
                task.script_id = None

        if parameters is not None:
            task.parameters = parameters

        if timeout is not None:
            task.timeout = timeout

        if retry_policy is not None:
            task.retry_policy = retry_policy

        if rollback_script is not None:
            task.rollback_script = rollback_script

        if credential_id is not None:
            # Verify credential exists
            cred_result = await self.db.execute(
                select(Credential).where(Credential.id == credential_id)
            )
            if not cred_result.scalar_one_or_none():
                raise ValueError(f"Credential not found: {credential_id}")
            task.credential_id = credential_id

        # Update target device types filter
        # None = don't modify; [] = clear to NULL; ["cisco_ios", ...] = set filter
        if target_device_types is not None:
            task.target_device_types = target_device_types or None

        # Update device associations if provided
        if device_ids is not None:
            await self._set_task_devices(task, device_ids)

        # Update group associations if provided
        if group_ids is not None:
            await self._set_task_groups(task, group_ids)

        await self.db.commit()

        # Reload task with all relationships to avoid lazy loading issues
        # We need to reload to get the new state of relationships AND updated_at
        # Using execution_options(populate_existing=True) to force refresh from DB
        result = await self.db.execute(
            select(Task)
            .where(Task.id == task.id)
            .options(
                selectinload(Task.devices),
                selectinload(Task.groups).selectinload(DeviceGroup.devices),
                selectinload(Task.creator),
                selectinload(Task.script),
                selectinload(Task.credential),
            )
            .execution_options(populate_existing=True)
        )
        task = result.scalar_one()

        # Get new state
        new_data = await self._get_task_audit_data(task)

        # Log action
        await self.audit_service.log_action(
            action="update",
            resource="task",
            resource_id=task.id,
            details={
                "old": old_data,
                "new": new_data,
            },
            audit=audit,
        )

        # Create new version
        # Get latest version number
        latest_version = (
            await self.db.scalar(
                select(func.max(TaskVersion.version_number)).where(TaskVersion.task_id == task.id)
            )
            or 0
        )

        # Find latest script version if script_id is present
        script_version_id = None
        if task.script_id:
            # TODO: If we implement pinning, we should use the pinned version here.
            # For now, we just grab the latest available version of the script.
            # If task is updated, should we snapshot the current pinned script version?
            # Yes, let's snapshot the latest script version.
            latest_script_version_id = await self.db.scalar(
                select(ScriptVersion.id)
                .where(ScriptVersion.script_id == task.script_id)
                .order_by(ScriptVersion.version_number.desc())
                .limit(1)
            )
            script_version_id = latest_script_version_id

        new_version = TaskVersion(
            task_id=task.id,
            version_number=latest_version + 1,
            configuration=new_data,
            script_version_id=script_version_id,
            created_by=user_id,
        )
        self.db.add(new_version)
        await self.db.commit()

        return task

    async def delete_task(
        self,
        task_id: UUID,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Delete a task

        Args:
            task_id: Task UUID

        Returns:
            True if task was deleted, False if task not found
        """
        task = await self.get_task(task_id)
        if not task:
            return False

        await self.db.delete(task)
        await self.audit_service.log_action(
            action="delete",
            resource="task",
            resource_id=task_id,
            details={"name": task.name},
            audit=audit,
        )
        await self.db.commit()

        return True

    async def get_task_targets(self, task_id: UUID) -> tuple[list[Device], list[Device]]:
        """
        Get all target devices for a task

        Args:
            task_id: Task UUID

        Returns:
            Tuple of (direct_devices, group_devices)
            - direct_devices: Devices directly assigned to task
            - group_devices: Devices from assigned groups

        Raises:
            ValueError: If task not found
        """
        task = await self.get_task(task_id)
        if not task:
            raise ValueError(f"Task not found: {task_id}")

        # Get directly assigned devices
        direct_devices = task.devices

        # Get devices from groups
        group_devices = []
        for group in task.groups:
            group_devices.extend(group.devices)

        return direct_devices, group_devices

    async def resolve_execution_targets(
        self,
        task_id: UUID,
        override_device_ids: list[UUID] | None = None,
        override_group_ids: list[UUID] | None = None,
    ) -> list[Device]:
        """
        Resolve the final list of target devices for execution.

        Uses SQL-level queries to resolve devices from task_devices, task_groups,
        and device_group_members tables. When the task has target_device_types set,
        applies a WHERE device_type IN (...) filter at the SQL level.

        If overrides are provided, they take precedence over task defaults.

        Args:
            task_id: Task UUID
            override_device_ids: Optional list of device IDs to override task defaults
            override_group_ids: Optional list of group IDs to override task defaults

        Returns:
            List of unique Device objects

        Raises:
            ValueError: If task not found
            NoExecutableTargetsError: If target_device_types filter eliminates all devices
        """
        # Load the task to get target_device_types
        task_result = await self.db.execute(
            select(Task).where(Task.id == task_id)
        )
        task = task_result.scalar_one_or_none()
        if not task:
            raise ValueError(f"Task not found: {task_id}")

        target_device_type_filter = task.target_device_types

        if not override_device_ids and not override_group_ids:
            # Use task defaults — SQL-level resolution
            # Direct devices
            direct_q = (
                select(Device.id)
                .join(task_devices, Device.id == task_devices.c.device_id)
                .where(task_devices.c.task_id == task_id)
            )
            # Group devices
            group_q = (
                select(Device.id)
                .join(device_group_members, Device.id == device_group_members.c.device_id)
                .join(task_groups, device_group_members.c.group_id == task_groups.c.group_id)
                .where(task_groups.c.task_id == task_id)
            )
            # Union to deduplicate
            all_device_ids_q = union(direct_q, group_q).subquery()
            device_query = select(Device).where(Device.id.in_(select(all_device_ids_q)))
        else:
            # Handle overrides
            device_id_conditions = []
            if override_device_ids:
                device_id_conditions.append(Device.id.in_(override_device_ids))
            if override_group_ids:
                group_device_ids = (
                    select(device_group_members.c.device_id)
                    .where(device_group_members.c.group_id.in_(override_group_ids))
                )
                device_id_conditions.append(Device.id.in_(group_device_ids))

            if len(device_id_conditions) == 1:
                device_query = select(Device).where(device_id_conditions[0])
            else:
                from sqlalchemy import or_
                device_query = select(Device).where(or_(*device_id_conditions))

        # Apply target_device_types filter at SQL level
        if target_device_type_filter:
            device_query = device_query.where(
                Device.device_type.in_(target_device_type_filter)
            )

        result = await self.db.execute(device_query)
        devices = list(result.scalars().all())

        # Defense-in-depth: raise if filter eliminated all targets
        if not devices and target_device_type_filter:
            raise NoExecutableTargetsError(
                f"No devices match target_device_types filter "
                f"{target_device_type_filter} for task {task_id}"
            )

        return devices

    async def resolve_preview(
        self,
        task_id: UUID,
        include_devices: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> dict:
        """
        Preview resolved execution targets using a CTE-based query.

        Returns stats (total + by_type breakdown) and optionally a paginated
        device list with source information (direct or group name).

        Args:
            task_id: Task UUID
            include_devices: Whether to include paginated device list
            offset: Pagination offset for device list
            limit: Pagination limit for device list

        Returns:
            dict with "summary" (total, by_type) and optional "devices" list

        Raises:
            ValueError: If task not found
        """
        # Verify task exists and get target_device_types
        task_result = await self.db.execute(
            select(Task).where(Task.id == task_id)
        )
        task = task_result.scalar_one_or_none()
        if not task:
            raise ValueError(f"Task not found: {task_id}")

        target_device_type_filter = task.target_device_types

        # Build CTE: resolved devices with source
        # Direct devices
        direct_cte = (
            select(
                Device.id.label("device_id"),
                Device.hostname,
                Device.ip_address,
                Device.device_type,
                literal_column("'direct'").label("source"),
            )
            .join(task_devices, Device.id == task_devices.c.device_id)
            .where(task_devices.c.task_id == task_id)
        )

        # Group devices — join through to get group name as source
        group_cte = (
            select(
                Device.id.label("device_id"),
                Device.hostname,
                Device.ip_address,
                Device.device_type,
                DeviceGroup.name.label("source"),
            )
            .join(device_group_members, Device.id == device_group_members.c.device_id)
            .join(task_groups, device_group_members.c.group_id == task_groups.c.group_id)
            .join(DeviceGroup, task_groups.c.group_id == DeviceGroup.id)
            .where(task_groups.c.task_id == task_id)
        )

        # Union both (not UNION ALL — we want dedup on device_id but source may differ;
        # use UNION ALL to keep all sources, the frontend can handle duplicates)
        resolved = union(direct_cte, group_cte).cte("resolved")

        # Apply device_type filter
        base_query = select(resolved)
        if target_device_type_filter:
            base_query = base_query.where(
                resolved.c.device_type.in_(target_device_type_filter)
            )

        # Stats: total count and by_type breakdown
        # Use distinct device_id for total count
        count_q = select(
            func.count(func.distinct(resolved.c.device_id))
        ).select_from(resolved)
        if target_device_type_filter:
            count_q = count_q.where(
                resolved.c.device_type.in_(target_device_type_filter)
            )
        total_result = await self.db.execute(count_q)
        total = total_result.scalar_one()

        # by_type breakdown using distinct device_id per type
        by_type_q = (
            select(
                resolved.c.device_type,
                func.count(func.distinct(resolved.c.device_id)),
            )
            .select_from(resolved)
            .group_by(resolved.c.device_type)
        )
        if target_device_type_filter:
            by_type_q = by_type_q.where(
                resolved.c.device_type.in_(target_device_type_filter)
            )
        by_type_result = await self.db.execute(by_type_q)
        by_type = dict(by_type_result.all())

        result: dict = {
            "summary": {
                "total": total,
                "by_type": by_type,
            }
        }

        # Optionally include paginated device list
        if include_devices:
            devices_q = (
                select(
                    resolved.c.device_id,
                    resolved.c.hostname,
                    resolved.c.ip_address,
                    resolved.c.device_type,
                    resolved.c.source,
                )
                .order_by(resolved.c.hostname)
                .offset(offset)
                .limit(limit)
            )
            if target_device_type_filter:
                devices_q = devices_q.where(
                    resolved.c.device_type.in_(target_device_type_filter)
                )
            devices_result = await self.db.execute(devices_q)
            result["devices"] = [
                {
                    "id": str(row.device_id),
                    "hostname": row.hostname,
                    "ip_address": row.ip_address,
                    "device_type": row.device_type,
                    "source": row.source,
                }
                for row in devices_result.all()
            ]

        return result

    async def resolve_preview_stateless(
        self,
        device_ids: list[str],
        group_ids: list[str],
        device_types: list[str] | None = None,
        include_devices: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> dict:
        """
        Stateless resolve-preview (PRD design).

        Does NOT require a task_id — accepts device_ids/group_ids/device_types
        directly. Works for both create and edit task scenarios.
        """
        from uuid import UUID as _UUID

        parsed_device_ids = [_UUID(d) for d in device_ids if d]
        parsed_group_ids = [_UUID(g) for g in group_ids if g]

        # Short-circuit on empty input
        if not parsed_device_ids and not parsed_group_ids:
            return {"total": 0, "vendor_breakdown": {}, "devices": []}

        # Build CTE: resolved devices with source
        parts = []

        if parsed_device_ids:
            direct_cte = (
                select(
                    Device.id.label("device_id"),
                    Device.hostname,
                    func.cast(Device.ip_address, String).label("ip_address"),
                    Device.device_type,
                    literal_column("'direct'").label("source"),
                )
                .where(Device.id.in_(parsed_device_ids))
                .where(Device.is_active.is_(True))
            )
            parts.append(direct_cte)

        if parsed_group_ids:
            group_cte = (
                select(
                    Device.id.label("device_id"),
                    Device.hostname,
                    func.cast(Device.ip_address, String).label("ip_address"),
                    Device.device_type,
                    DeviceGroup.name.label("source"),
                )
                .join(device_group_members, Device.id == device_group_members.c.device_id)
                .join(DeviceGroup, device_group_members.c.group_id == DeviceGroup.id)
                .where(DeviceGroup.id.in_(parsed_group_ids))
                .where(Device.is_active.is_(True))
            )
            parts.append(group_cte)

        if not parts:
            return {"total": 0, "vendor_breakdown": {}, "devices": []}

        resolved = union(*parts).cte("resolved") if len(parts) > 1 else parts[0].cte("resolved")

        # Apply device_type filter
        filter_types = [dt for dt in (device_types or []) if dt]

        # Stats
        count_q = select(func.count(func.distinct(resolved.c.device_id))).select_from(resolved)
        if filter_types:
            count_q = count_q.where(resolved.c.device_type.in_(filter_types))
        total = (await self.db.execute(count_q)).scalar_one()

        # Vendor breakdown
        by_type_q = (
            select(resolved.c.device_type, func.count(func.distinct(resolved.c.device_id)))
            .select_from(resolved)
            .group_by(resolved.c.device_type)
        )
        if filter_types:
            by_type_q = by_type_q.where(resolved.c.device_type.in_(filter_types))
        vendor_breakdown = dict((await self.db.execute(by_type_q)).all())

        result: dict = {"total": total, "vendor_breakdown": vendor_breakdown, "devices": []}

        if include_devices:
            devices_q = (
                select(
                    resolved.c.device_id,
                    resolved.c.hostname,
                    resolved.c.ip_address,
                    resolved.c.device_type,
                    resolved.c.source,
                )
                .order_by(resolved.c.hostname)
                .offset(offset)
                .limit(limit)
            )
            if filter_types:
                devices_q = devices_q.where(resolved.c.device_type.in_(filter_types))
            devices_result = await self.db.execute(devices_q)
            result["devices"] = [
                {
                    "id": str(row.device_id),
                    "hostname": row.hostname,
                    "ip_address": row.ip_address,
                    "device_type": row.device_type,
                    "source": row.source,
                }
                for row in devices_result.all()
            ]

        return result

    async def build_target_snapshot(
        self,
        task: Task,
        target_devices: list[Device],
        target_total: int,
        override_group_ids: list[UUID] | None = None,
        include_task_groups: bool = True,
    ) -> dict:
        """
        建立 execution run 的 target_snapshot。

        Args:
            task: Task 物件
            target_devices: 最終目標裝置
            target_total: run target_total
            override_group_ids: 覆寫的 group IDs
            include_task_groups: 是否包含 task 既有群組
        """
        regions = sorted({device.region for device in target_devices if device.region})
        site_ids = sorted({device.site_id for device in target_devices if device.site_id})

        group_names: list[str] = []
        if override_group_ids:
            result = await self.db.execute(
                select(DeviceGroup).where(DeviceGroup.id.in_(override_group_ids))
            )
            group_names = sorted({group.name for group in result.scalars().all()})
        elif include_task_groups and task.groups:
            group_names = sorted({group.name for group in task.groups})

        return {
            "regions": regions,
            "site_ids": site_ids,
            "groups": group_names,
            "device_count": target_total,
        }

    async def _set_task_devices(self, task: Task, device_ids: list[UUID]) -> None:
        """
        Set task device associations

        Args:
            task: Task object
            device_ids: List of device UUIDs

        Raises:
            ValueError: If any device ID is invalid
        """
        # Verify all devices exist first
        for device_id in device_ids:
            result = await self.db.execute(select(Device).where(Device.id == device_id))
            device = result.scalar_one_or_none()
            if not device:
                raise ValueError(f"Device not found: {device_id}")

        # Delete existing associations directly from the association table
        from app.models.task import task_devices

        await self.db.execute(task_devices.delete().where(task_devices.c.task_id == task.id))

        # Insert new associations directly into the association table
        if device_ids:
            await self.db.execute(
                task_devices.insert(),
                [{"task_id": task.id, "device_id": device_id} for device_id in device_ids],
            )

    async def _set_task_groups(self, task: Task, group_ids: list[UUID]) -> None:
        """
        Set task group associations

        Args:
            task: Task object
            group_ids: List of group UUIDs

        Raises:
            ValueError: If any group ID is invalid
        """
        # Verify all groups exist first
        for group_id in group_ids:
            result = await self.db.execute(select(DeviceGroup).where(DeviceGroup.id == group_id))
            group = result.scalar_one_or_none()
            if not group:
                raise ValueError(f"Device group not found: {group_id}")

        # Delete existing associations directly from the association table
        from app.models.task import task_groups

        await self.db.execute(task_groups.delete().where(task_groups.c.task_id == task.id))

        if group_ids:
            await self.db.execute(
                task_groups.insert(),
                [{"task_id": task.id, "group_id": group_id} for group_id in group_ids],
            )

    async def _get_task_audit_data(self, task: Task) -> dict:
        """
        Helper to get serializable task data for audit logs
        """
        # Ensure relationships are loaded if not already
        # (In update_task we reload, but good to be safe or just rely on what we have)

        targets = []
        if task.devices:
            targets.extend([d.hostname for d in task.devices])
        if task.groups:
            targets.extend([g.name for g in task.groups])

        return {
            "name": task.name,
            "task_type": task.task_type,
            "script_id": str(task.script_id) if task.script_id else None,
            "timeout": task.timeout,
            "retry_policy": task.retry_policy,
            "targets": sorted(targets),
            "parameters": task.parameters,
            "credential_id": str(task.credential_id) if task.credential_id else None,
            "target_device_types": task.target_device_types,
        }

    async def get_task_history(self, task_id: UUID) -> list[TaskVersion]:
        """
        Get version history for a task
        """
        query = (
            select(TaskVersion)
            .where(TaskVersion.task_id == task_id)
            .order_by(TaskVersion.version_number.desc())
            .options(selectinload(TaskVersion.creator), selectinload(TaskVersion.script_version))
        )
        result = await self.db.execute(query)
        return list(result.scalars().all())
