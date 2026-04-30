"""
User management service

Provides user CRUD operations, authentication, session management,
and password reset functionality.
"""

import hmac
from datetime import UTC, datetime, timedelta
from uuid import UUID

from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit_context import AuditContext
from app.core.db_utils import escape_like_term
from app.models.role import Role, user_roles
from app.models.session import UserSession
from app.models.user import User
from app.services.audit_service import AuditService
from app.services.auth_service import auth_service

# Eager-load options for authenticate_user: roles -> permissions
_USER_WITH_PERMISSIONS = (
    selectinload(User.roles).selectinload(Role.permissions),
)


class UserService:
    """Service for user management operations"""

    def __init__(self, db: AsyncSession):
        """
        Initialize user service

        Args:
            db: Database session
        """
        self.db = db
        self.auth_service = auth_service
        self.audit_service = AuditService(db)

    async def create_user(
        self,
        username: str,
        email: str,
        password: str,
        is_active: bool = True,
        is_superuser: bool = False,
        *,
        default_role_name: str = "Viewer",
        audit: AuditContext | None = None,
    ) -> User:
        """
        Create a new user

        Args:
            username: Unique username
            email: Unique email address
            password: Plain text password (will be hashed)
            is_active: Whether user is active (default: True)
            is_superuser: Whether user is superuser (default: False)
            default_role_name: Role to auto-assign (default: "Viewer"). Skipped for superusers.

        Returns:
            Created User object

        Raises:
            ValueError: If username or email already exists
            Exception: If user creation fails
        """
        # Check if username already exists
        result = await self.db.execute(select(User).where(User.username == username))
        if result.scalar_one_or_none():
            raise ValueError(f"Username '{username}' already exists")

        # Check if email already exists
        result = await self.db.execute(select(User).where(User.email == email))
        if result.scalar_one_or_none():
            raise ValueError(f"Email '{email}' already exists")

        # Hash password
        hashed_password = self.auth_service.hash_password(password)

        # Create user
        user = User(
            username=username,
            email=email,
            hashed_password=hashed_password,
            is_active=is_active,
            is_superuser=is_superuser,
        )

        self.db.add(user)
        await self.db.flush()  # flush to get user.id before role assignment

        # Auto-assign default role for non-superuser users
        if not is_superuser and default_role_name:
            role_result = await self.db.execute(
                select(Role).where(Role.name == default_role_name)
            )
            default_role = role_result.scalar_one_or_none()
            if default_role:
                await self.db.execute(
                    user_roles.insert().values(
                        user_id=user.id, role_id=default_role.id
                    )
                )

        await self.audit_service.log_action(
            action="create",
            resource="user",
            resource_id=user.id,
            details={"username": username, "email": email, "is_superuser": is_superuser},
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(user)

        return user

    async def get_user(self, user_id: UUID) -> User | None:
        """
        Get user by ID

        Args:
            user_id: User UUID

        Returns:
            User object if found, None otherwise
        """
        result = await self.db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_user_by_username(self, username: str) -> User | None:
        """
        Get user by username

        Args:
            username: Username to search for

        Returns:
            User object if found, None otherwise
        """
        result = await self.db.execute(select(User).where(User.username == username))
        return result.scalar_one_or_none()

    async def get_user_by_email(self, email: str) -> User | None:
        """
        Get user by email

        Args:
            email: Email address to search for

        Returns:
            User object if found, None otherwise
        """
        result = await self.db.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    async def list_users(
        self,
        skip: int = 0,
        limit: int = 100,
        search: str | None = None,
        is_active: bool | None = None,
    ) -> tuple[list[User], int]:
        """
        List users with optional filtering

        Args:
            skip: Number of records to skip (for pagination)
            limit: Maximum number of records to return
            search: Search by username or email (None = no filter)
            is_active: Filter by active status (None = no filter)

        Returns:
            Tuple of (List[User], total_count)
        """
        from sqlalchemy import func
        from sqlalchemy.orm import selectinload

        query = select(User).options(selectinload(User.roles))
        count_query = select(func.count(User.id))

        # Apply search filter
        if search:
            # Escape SQL LIKE wildcards
            search_escaped = escape_like_term(search)
            search_filter = f"%{search_escaped}%"

            filter_cond = (User.username.ilike(search_filter, escape="\\")) | (
                User.email.ilike(search_filter, escape="\\")
            )
            query = query.where(filter_cond)
            count_query = count_query.where(filter_cond)

        # Apply active status filter
        if is_active is not None:
            query = query.where(User.is_active == is_active)
            count_query = count_query.where(User.is_active == is_active)

        # Get total count
        count_result = await self.db.execute(count_query)
        total = count_result.scalar_one()

        # Apply pagination
        query = query.offset(skip).limit(limit)

        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_user(
        self,
        user_id: UUID,
        username: str | None = None,
        email: str | None = None,
        is_active: bool | None = None,
        is_superuser: bool | None = None,
        *,
        audit: AuditContext | None = None,
    ) -> User | None:
        """
        Update user information

        Args:
            user_id: User UUID
            username: New username (optional)
            email: New email (optional)
            is_active: New active status (optional)
            is_superuser: New superuser status (optional)

        Returns:
            Updated User object if found, None otherwise

        Raises:
            ValueError: If new username or email already exists
        """
        user = await self.get_user(user_id)
        if not user:
            return None

        # Get old state
        import copy

        old_data = copy.deepcopy(self._get_user_audit_data(user))

        # Check if new username already exists
        if username and username != user.username:
            result = await self.db.execute(select(User).where(User.username == username))
            if result.scalar_one_or_none():
                raise ValueError(f"Username '{username}' already exists")
            user.username = username

        # Check if new email already exists
        if email and email != user.email:
            result = await self.db.execute(select(User).where(User.email == email))
            if result.scalar_one_or_none():
                raise ValueError(f"Email '{email}' already exists")
            user.email = email

        # Update other fields
        if is_active is not None:
            user.is_active = is_active

        if is_superuser is not None:
            user.is_superuser = is_superuser

        # Get new state
        new_data = self._get_user_audit_data(user)

        # Log action
        await self.audit_service.log_action(
            action="update",
            resource="user",
            resource_id=user.id,
            details={
                "old": old_data,
                "new": new_data,
            },
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(user)

        return user

    async def delete_user(
        self,
        user_id: UUID,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Delete a user

        Args:
            user_id: User UUID

        Returns:
            True if user was deleted, False if user not found
        """
        user = await self.get_user(user_id)
        if not user:
            return False

        await self.db.delete(user)
        await self.audit_service.log_action(
            action="delete",
            resource="user",
            resource_id=user_id,
            details={"username": user.username},
            audit=audit,
        )
        await self.db.commit()

        return True

    async def change_password(
        self,
        user_id: UUID,
        old_password: str,
        new_password: str,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Change user password

        Args:
            user_id: User UUID
            old_password: Current password for verification
            new_password: New password to set

        Returns:
            True if password was changed, False if user not found or old password incorrect

        Raises:
            ValueError: If old password is incorrect
        """
        user = await self.get_user(user_id)
        if not user:
            return False

        # Verify old password
        if not self.auth_service.verify_password(old_password, user.hashed_password):
            raise ValueError("Incorrect password")

        # Hash and set new password
        user.hashed_password = self.auth_service.hash_password(new_password)

        # Log action
        await self.audit_service.log_action(
            action="change_password",
            resource="user",
            resource_id=user.id,
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(user)

        return True

    async def authenticate_user(
        self,
        username: str,
        password: str,
    ) -> User | None:
        """Authenticate user with username (or email) and password.

        Uses two-query strategy: try username first, then email.
        Eager-loads roles.permissions so the caller can build
        AuthUserResponse.from_user() without additional queries.

        Args:
            username: Username or email
            password: Plain text password

        Returns:
            User object if authentication successful, None otherwise
        """
        # Try username first (exact match) with eager-loaded permissions
        result = await self.db.execute(
            select(User)
            .where(User.username == username)
            .options(*_USER_WITH_PERMISSIONS)
        )
        user = result.scalar_one_or_none()

        # If not found by username, try email
        if not user:
            result = await self.db.execute(
                select(User)
                .where(User.email == username)
                .options(*_USER_WITH_PERMISSIONS)
            )
            user = result.scalar_one_or_none()

        # If still not found or user is inactive, return None
        if not user or not user.is_active:
            return None

        # Verify password
        if not self.auth_service.verify_password(password, user.hashed_password):
            return None

        # Update last login time
        user.last_login = datetime.now(UTC)
        await self.db.commit()
        # No refresh needed: database.py uses expire_on_commit=False,
        # so eager-loaded roles.permissions survive the commit.

        return user

    async def create_session(
        self,
        user_id: UUID,
        token: str,
        expires_at: datetime,
        *,
        audit: AuditContext | None = None,
    ) -> UserSession:
        """
        Create a new user session

        Args:
            user_id: User UUID
            token: JWT token string
            expires_at: Token expiration timestamp
            audit: Audit context (ip_address/user_agent extracted for session record)

        Returns:
            Created UserSession object

        Raises:
            ValueError: If user not found
        """
        # Verify user exists
        user = await self.get_user(user_id)
        if not user:
            raise ValueError(f"User not found: {user_id}")

        # Create session
        session = UserSession(
            user_id=user_id,
            token=token,
            expires_at=expires_at,
            ip_address=audit.ip_address if audit else None,
            user_agent=audit.user_agent if audit else None,
        )

        self.db.add(session)
        await self.audit_service.log_action(
            action="login",
            resource="user",
            resource_id=user_id,
            details={"username": user.username, "email": user.email},
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(session)

        return session

    async def _find_session_by_token(
        self,
        token: str,
        active_only: bool,
    ) -> UserSession | None:
        """Find a session by token with a user-scoped fallback for asyncpg edge cases."""
        now = datetime.now(UTC)

        filters = [UserSession.token == token]
        if active_only:
            filters.append(UserSession.expires_at > now)

        result = await self.db.execute(
            select(UserSession).where(*filters).options(selectinload(UserSession.user))
        )
        session = result.scalar_one_or_none()
        if session is not None:
            return session

        # Fallback: load active sessions by user and compare token in Python.
        # This avoids rare DB-side string match misses while keeping exact-token authz.
        try:
            payload = self.auth_service.decode_token(token)
        except JWTError:
            if active_only:
                return None

            # For non-active lookups (e.g. logout), allow expired tokens
            # but keep signature verification intact.
            try:
                payload = jwt.decode(
                    token,
                    self.auth_service.secret_key,
                    algorithms=[self.auth_service.algorithm],
                    options={"verify_exp": False},
                )
            except JWTError:
                return None
        except ValueError:
            return None

        user_id_raw = payload.get("sub")
        if not user_id_raw:
            return None
        try:
            user_id = UUID(user_id_raw)
        except (ValueError, TypeError):
            return None

        fallback_filters = [UserSession.user_id == user_id]
        if active_only:
            fallback_filters.append(UserSession.expires_at > now)

        fallback_result = await self.db.execute(
            select(UserSession).where(*fallback_filters).options(selectinload(UserSession.user))
        )
        for candidate in fallback_result.scalars().all():
            if hmac.compare_digest(candidate.token, token):
                return candidate

        return None

    async def get_session_by_token(self, token: str) -> UserSession | None:
        """
        Get session by token

        Args:
            token: JWT token string

        Returns:
            UserSession object if found, None otherwise
        """
        return await self._find_session_by_token(token, active_only=False)

    async def get_valid_session_by_token(self, token: str) -> UserSession | None:
        """
        Get active (non-expired) session by token

        Args:
            token: JWT token string

        Returns:
            UserSession object if found and not expired, None otherwise
        """
        return await self._find_session_by_token(token, active_only=True)

    async def invalidate_session(
        self,
        token: str,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Invalidate a user session by token

        Args:
            token: JWT token string

        Returns:
            True if session was invalidated, False if session not found
        """
        session = await self.get_session_by_token(token)
        if not session:
            return False

        # 在刪除 session 前取得 audit 所需資訊，避免 delete 後 lazy load 觸發 DetachedInstanceError
        audit_user_id = session.user_id
        session_user = session.user
        audit_username = session_user.username if session_user else "Unknown"
        logout_audit = AuditContext(
            user_id=audit.user_id if audit and audit.user_id is not None else audit_user_id,
            ip_address=audit.ip_address if audit else None,
            user_agent=audit.user_agent if audit else None,
        )

        await self.db.delete(session)
        await self.db.flush()

        # Log action (flush only — committed together with delete)
        await self.audit_service.log_action(
            action="logout",
            resource="user",
            resource_id=audit_user_id,
            details={"username": audit_username},
            audit=logout_audit,
        )
        await self.db.commit()

        return True

    async def invalidate_user_sessions(self, user_id: UUID) -> int:
        """
        Invalidate all sessions for a user

        Args:
            user_id: User UUID

        Returns:
            Number of sessions invalidated
        """
        result = await self.db.execute(select(UserSession).where(UserSession.user_id == user_id))
        sessions = result.scalars().all()

        count = len(sessions)
        for session in sessions:
            await self.db.delete(session)

        await self.db.commit()

        return count

    async def request_password_reset(self, email: str) -> str | None:
        """
        Request password reset for a user

        Args:
            email: User email address

        Returns:
            Password reset token if user found, None otherwise

        Note:
            For security, this method does not reveal whether the email exists.
            The caller should always return a success message regardless.
        """
        user = await self.get_user_by_email(email)
        if not user:
            return None

        # Generate reset token (valid for 24 hours)
        reset_token = self.auth_service.create_reset_token(
            str(user.id), expires_delta=timedelta(hours=24)
        )

        return reset_token

    async def reset_password(self, token: str, new_password: str) -> bool:
        """
        Reset user password with reset token

        Args:
            token: Password reset token
            new_password: New password to set

        Returns:
            True if password was reset, False otherwise

        Raises:
            ValueError: If token is invalid or expired
        """
        # Verify reset token
        try:
            user_id_str = self.auth_service.verify_reset_token(token)
        except Exception as e:
            raise ValueError(f"Invalid or expired reset token: {e}")

        # Get user
        user_id = UUID(user_id_str)
        user = await self.get_user(user_id)
        if not user:
            raise ValueError("User not found")

        # Hash and set new password
        user.hashed_password = self.auth_service.hash_password(new_password)

        await self.db.commit()
        await self.db.refresh(user)

        # Invalidate all existing sessions for security
        await self.invalidate_user_sessions(user_id)

        return True

    async def activate_user(self, user_id: UUID) -> bool:
        """
        Activate a user account

        Args:
            user_id: User UUID

        Returns:
            True if user was activated, False if user not found
        """
        user = await self.get_user(user_id)
        if not user:
            return False

        user.is_active = True
        await self.db.commit()
        await self.db.refresh(user)

        return True

    async def deactivate_user(self, user_id: UUID) -> bool:
        """
        Deactivate a user account

        Args:
            user_id: User UUID

        Returns:
            True if user was deactivated, False if user not found
        """
        user = await self.get_user(user_id)
        if not user:
            return False

        user.is_active = False
        await self.db.commit()
        await self.db.refresh(user)

        # Invalidate all sessions when deactivating
        await self.invalidate_user_sessions(user_id)

        return True

    def _get_user_audit_data(self, user: User) -> dict:
        """
        Helper to get serializable user data for audit logs
        """
        return {
            "username": user.username,
            "email": user.email,
            "is_active": user.is_active,
            "is_superuser": user.is_superuser,
        }
