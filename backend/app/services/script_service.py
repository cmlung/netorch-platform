"""
Script management service

Provides script CRUD operations, listing with filtering, and file upload handling.
"""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select
from sqlalchemy import update as sql_update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit_context import AuditContext
from app.core.db_utils import escape_like_term
from app.executors.security import SecurityValidator
from app.models.script import Script, ScriptVersion
from app.models.user import User
from app.services.audit_service import AuditService


class ScriptService:
    """Service for script management operations"""

    def __init__(self, db: AsyncSession):
        """
        Initialize script service

        Args:
            db: Database session
        """
        self.db = db
        self.audit_service = AuditService(db)

    async def create_script(
        self,
        name: str,
        script_type: str,
        content: str,
        file_extension: str,
        created_by: UUID,
        description: str | None = None,
        tags: list | None = None,
        is_public: bool = False,
        *,
        audit: AuditContext | None = None,
    ) -> Script:
        """
        Create a new script

        Args:
            name: Script name
            script_type: Type of script (python, ansible)
            content: Script content
            file_extension: File extension (.py, .yml, .yaml, .ios)
            created_by: User ID who created the script
            description: Script description (optional)
            tags: List of tags (optional)
            is_public: Whether the script is public (default: False)

        Returns:
            Created Script object
        """
        # Security Validation (only for Python scripts)
        if script_type == "python":
            is_safe, error_msg = SecurityValidator.validate(content)
            if not is_safe:
                # Log security violation and commit before raising,
                # otherwise get_db() rollback on HTTPException would discard the audit.
                await self.audit_service.log_action(
                    action="security_violation",
                    resource="script",
                    details={"error": error_msg, "script_snippet": content[:200]},
                    audit=audit,
                )
                await self.db.commit()
                raise HTTPException(status_code=400, detail=error_msg)

        script = Script(
            name=name,
            script_type=script_type,
            content=content,
            file_extension=file_extension,
            created_by=created_by,
            description=description,
            tags=tags or [],
            is_public=is_public,
        )

        self.db.add(script)
        await self.audit_service.log_action(
            action="create",
            resource="script",
            resource_id=script.id,
            details={"name": name, "script_type": script_type},
            audit=audit,
        )

        # Create initial version (v1)
        version = ScriptVersion(
            script_id=script.id,
            version_number=1,
            content=content,
            change_message="Initial creation",
            created_by=created_by,
        )
        self.db.add(version)
        await self.db.commit()
        await self.db.refresh(script)

        return script

    async def get_script(self, script_id: UUID) -> Script | None:
        """
        Get script by ID

        Args:
            script_id: Script UUID

        Returns:
            Script object if found, None otherwise
        """
        result = await self.db.execute(
            select(Script)
            .options(selectinload(Script.creator), selectinload(Script.updater))
            .where(Script.id == script_id)
        )
        return result.scalar_one_or_none()

    async def update_script(
        self,
        script_id: UUID,
        expected_version: int,
        name: str | None = None,
        description: str | None = None,
        content: str | None = None,
        tags: list | None = None,
        is_public: bool | None = None,
        change_message: str | None = None,
        *,
        audit: AuditContext | None = None,
    ) -> tuple[Script | None, bool]:
        """
        Update script with atomic optimistic locking.

        Args:
            script_id: Script UUID
            expected_version: Expected version for optimistic locking
            name: New name (optional)
            description: New description (optional)
            content: New content (optional)
            tags: New tags (optional)
            is_public: New public status (optional)
            user_id: User performing the update
            change_message: Commit message for version history

        Returns:
            Tuple of (Updated Script, is_conflict)
            - If success: (script, False)
            - If conflict: (current_script, True)
            - If not found: (None, False)
        """

        # First, get the current script to check if it exists and get old data
        old_script = await self.get_script(script_id)
        if not old_script:
            return None, False

        # Check if there are any actual changes
        has_changes = False
        update_values = {"version": Script.version + 1}

        if name is not None and name != old_script.name:
            update_values["name"] = name
            has_changes = True

        if description is not None and description != old_script.description:
            update_values["description"] = description
            has_changes = True

        content_changed = False
        if content is not None and content != old_script.content:
            # Security Validation for updates (only for Python scripts)
            if old_script.script_type == "python":
                is_safe, error_msg = SecurityValidator.validate(content)
                if not is_safe:
                    # Commit before raising so get_db() rollback won't discard the audit.
                    await self.audit_service.log_action(
                        action="security_violation",
                        resource="script",
                        resource_id=script_id,
                        details={"error": error_msg, "script_snippet": content[:200]},
                        audit=audit,
                    )
                    await self.db.commit()
                    raise HTTPException(status_code=400, detail=error_msg)
            update_values["content"] = content
            content_changed = True
            has_changes = True

        if tags is not None and tags != old_script.tags:
            update_values["tags"] = tags
            has_changes = True

        if is_public is not None and is_public != old_script.is_public:
            update_values["is_public"] = is_public
            has_changes = True

        # If no changes, return current script without incrementing version
        if not has_changes:
            return old_script, False

        # Set updated_by
        user_id = audit.user_id if audit else None
        if user_id is not None:
            update_values["updated_by"] = user_id

        # Atomic update with optimistic locking
        result = await self.db.execute(
            sql_update(Script)
            .where(Script.id == script_id)
            .where(Script.version == expected_version)
            .values(**update_values)
        )

        # Check if update succeeded
        if result.rowcount == 0:
            # Conflict: version mismatch
            await self.db.rollback()
            current_script = await self.get_script(script_id)
            return current_script, True

        # Create new version if content changed
        if content_changed:
            latest_version = (
                await self.db.scalar(
                    select(func.max(ScriptVersion.version_number)).where(
                        ScriptVersion.script_id == script_id
                    )
                )
                or 0
            )

            new_version = ScriptVersion(
                script_id=script_id,
                version_number=latest_version + 1,
                content=content,
                change_message=change_message or "Updated script content",
                created_by=user_id,
            )
            self.db.add(new_version)

        # Audit log
        await self.audit_service.log_action(
            action="update",
            resource="script",
            resource_id=script_id,
            details={
                "old_version": expected_version,
                "new_version": expected_version + 1,
                "content_changed": content_changed,
            },
            audit=audit,
        )

        # Single commit for all operations
        await self.db.commit()

        # Expire session cache to force reload from database
        self.db.expire_all()

        # Refresh and return updated script
        updated_script = await self.get_script(script_id)
        return updated_script, False

    async def delete_script(
        self,
        script_id: UUID,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Delete a script

        Args:
            script_id: Script UUID

        Returns:
            True if script was deleted, False if script not found
        """
        script = await self.get_script(script_id)
        if not script:
            return False

        await self.db.delete(script)
        await self.audit_service.log_action(
            action="delete",
            resource="script",
            resource_id=script_id,
            details={"name": script.name},
            audit=audit,
        )
        await self.db.commit()

        return True

    async def list_scripts(
        self,
        skip: int = 0,
        limit: int = 100,
        script_type: str | None = None,
        search_query: str | None = None,
        tags: list[str] | None = None,
        is_public: bool | None = None,
        created_by: UUID | None = None,
    ) -> tuple[list[Script], int]:
        """
        List scripts with optional filtering
        """
        from sqlalchemy.orm import aliased

        creator_alias = aliased(User)
        updater_alias = aliased(User)

        # Base query with joins for filtering
        query = (
            select(Script)
            .outerjoin(creator_alias, Script.created_by == creator_alias.id)
            .outerjoin(updater_alias, Script.updated_by == updater_alias.id)
        )

        # Eager load relationships for display
        query = query.options(selectinload(Script.creator), selectinload(Script.updater))

        # Build filter conditions
        conditions = []

        if script_type:
            conditions.append(Script.script_type == script_type)

        if search_query:
            # Escape SQL LIKE wildcards
            search_escaped = escape_like_term(search_query)
            search_pattern = f"%{search_escaped}%"

            conditions.append(
                or_(
                    Script.name.ilike(search_pattern, escape="\\"),
                    Script.description.ilike(search_pattern, escape="\\"),
                    creator_alias.username.ilike(search_pattern, escape="\\"),
                    creator_alias.email.ilike(search_pattern, escape="\\"),
                    updater_alias.username.ilike(search_pattern, escape="\\"),
                    updater_alias.email.ilike(search_pattern, escape="\\"),
                )
            )

        if is_public is not None:
            conditions.append(Script.is_public == is_public)

        if created_by:
            conditions.append(Script.created_by == created_by)

        # Apply filters to query
        if conditions:
            query = query.where(and_(*conditions))

        # Get total count
        # Create a separate count query with the same joins and filters
        count_query = (
            select(func.count())
            .select_from(Script)
            .outerjoin(creator_alias, Script.created_by == creator_alias.id)
            .outerjoin(updater_alias, Script.updated_by == updater_alias.id)
        )
        if conditions:
            count_query = count_query.where(and_(*conditions))

        total_count = await self.db.scalar(count_query) or 0

        # Apply pagination
        query = query.offset(skip).limit(limit)
        query = query.order_by(Script.updated_at.desc())

        result = await self.db.execute(query)
        scripts = list(result.scalars().all())

        # In-memory tag filtering (MVP solution)
        if tags:
            filtered_scripts = []
            for script in scripts:
                script_tags = script.tags or []
                if any(tag in script_tags for tag in tags):
                    filtered_scripts.append(script)
            return filtered_scripts, total_count

        return scripts, total_count

    async def get_script_history(self, script_id: UUID) -> list[ScriptVersion]:
        """
        Get version history for a script
        """
        query = (
            select(ScriptVersion)
            .where(ScriptVersion.script_id == script_id)
            .order_by(ScriptVersion.version_number.desc())
            .options(selectinload(ScriptVersion.creator))
        )
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def rollback_script(
        self,
        script_id: UUID,
        version_number: int,
        *,
        audit: AuditContext | None = None,
    ) -> tuple[Script | None, bool]:
        """
        Rollback script to a specific version

        This creates a NEW version with the content of the old version.
        It does NOT delete history.

        Returns:
            Tuple of (Script, is_conflict)
        """
        # Get current script to get expected_version
        current_script = await self.get_script(script_id)
        if not current_script:
            return None, False

        # Get the target version
        target_version = await self.db.scalar(
            select(ScriptVersion).where(
                and_(
                    ScriptVersion.script_id == script_id,
                    ScriptVersion.version_number == version_number,
                )
            )
        )

        if not target_version:
            return None, False

        # Update script with old content
        return await self.update_script(
            script_id=script_id,
            expected_version=current_script.version,
            content=target_version.content,
            change_message=f"Rollback to version {version_number}",
            audit=audit,
        )
