"""
Credential management service

Provides credential CRUD operations with encryption/decryption support,
credential masking for secure display, and device association management.
"""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit_context import AuditContext
from app.core.db_utils import escape_like_term
from app.models.credential import Credential
from app.models.group import DeviceGroup
from app.services.audit_service import AuditService
from app.services.encryption_service import encryption_service


class CredentialService:
    """Service for credential management operations with encryption support"""

    def __init__(self, db: AsyncSession):
        """
        Initialize credential service

        Args:
            db: Database session
        """
        self.db = db
        self.encryption_service = encryption_service
        self.audit_service = AuditService(db)

    async def create_credential(
        self,
        name: str,
        credential_type: str,
        username: str | None = None,
        password: str | None = None,
        ssh_key: str | None = None,
        api_token: str | None = None,
        metadata: dict | None = None,
        *,
        audit: AuditContext | None = None,
    ) -> Credential:
        """
        Create a new credential with encrypted sensitive data

        Args:
            name: Descriptive name for the credential
            credential_type: Type of credential (ssh_password, ssh_key, api_token, etc.)
            username: Username for authentication (optional)
            password: Plain text password (will be encrypted) (optional)
            ssh_key: Plain text SSH private key (will be encrypted) (optional)
            api_token: Plain text API token (will be encrypted) (optional)
            metadata: Additional credential information (optional)

        Returns:
            Created Credential object

        Raises:
            ValueError: If credential name already exists or invalid data
            Exception: If credential creation fails
        """
        # Check if name already exists
        result = await self.db.execute(select(Credential).where(Credential.name == name))
        if result.scalar_one_or_none():
            raise ValueError(f"Credential name '{name}' already exists")

        # Validate credential type has appropriate data
        if credential_type == "ssh_password" and not (username and password):
            raise ValueError("SSH password credential requires username and password")
        elif credential_type == "ssh_key" and not (username and ssh_key):
            raise ValueError("SSH key credential requires username and ssh_key")
        elif credential_type == "api_token" and not api_token:
            raise ValueError("API token credential requires api_token")
        elif credential_type == "username_password" and not (username and password):
            raise ValueError("Username/password credential requires username and password")

        # Encrypt sensitive data
        encrypted_password = None
        if password:
            encrypted_password = self.encryption_service.encrypt(password)

        encrypted_ssh_key = None
        if ssh_key:
            encrypted_ssh_key = self.encryption_service.encrypt(ssh_key)

        encrypted_api_token = None
        if api_token:
            encrypted_api_token = self.encryption_service.encrypt(api_token)

        # Create credential
        credential = Credential(
            name=name,
            credential_type=credential_type,
            username=username,
            encrypted_password=encrypted_password,
            encrypted_ssh_key=encrypted_ssh_key,
            encrypted_api_token=encrypted_api_token,
            credential_metadata=metadata,
        )

        self.db.add(credential)
        await self.audit_service.log_action(
            action="create",
            resource="credential",
            resource_id=credential.id,
            details={
                "name": name,
                "credential_type": credential_type,
                "username": username,
            },
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(credential)

        return credential

    async def get_credential(self, credential_id: UUID) -> Credential | None:
        """
        Get credential by ID

        Args:
            credential_id: Credential UUID

        Returns:
            Credential object if found, None otherwise

        Note:
            Sensitive data remains encrypted. Use get_decrypted_credential() to decrypt.
        """
        result = await self.db.execute(select(Credential).where(Credential.id == credential_id))
        return result.scalar_one_or_none()

    async def get_credential_by_name(self, name: str) -> Credential | None:
        """
        Get credential by name

        Args:
            name: Credential name to search for

        Returns:
            Credential object if found, None otherwise

        Note:
            Sensitive data remains encrypted. Use get_decrypted_credential() to decrypt.
        """
        result = await self.db.execute(select(Credential).where(Credential.name == name))
        return result.scalar_one_or_none()

    async def list_credentials(
        self,
        skip: int = 0,
        limit: int = 100,
        search: str | None = None,
        credential_type: str | None = None,
        service_name: str | None = None,
    ) -> tuple[list[Credential], int]:
        """
        List credentials with optional filtering

        Args:
            skip: Number of records to skip (for pagination)
            limit: Maximum number of records to return
            search: Search by credential name (optional)
            credential_type: Filter by credential type (optional)

        Returns:
            Tuple of (List[Credential], total_count)
        """
        query = select(Credential)
        count_query = select(func.count(Credential.id))

        # Apply search filter
        if search and search.strip():
            # Escape SQL LIKE wildcards
            search_escaped = escape_like_term(search.strip())
            query = query.where(Credential.name.ilike(f"%{search_escaped}%", escape="\\"))
            count_query = count_query.where(
                Credential.name.ilike(f"%{search_escaped}%", escape="\\")
            )

        # Apply type filter
        if credential_type:
            query = query.where(Credential.credential_type == credential_type)
            count_query = count_query.where(Credential.credential_type == credential_type)

        # Apply service_name filter (from metadata)
        if service_name:
            # Filter by service_name in metadata using JSON operator
            # We cast to String to ensure comparison works correctly across dialects
            query = query.where(
                Credential.credential_metadata["service_name"].as_string() == service_name
            )
            count_query = count_query.where(
                Credential.credential_metadata["service_name"].as_string() == service_name
            )

        # Get total count
        count_result = await self.db.execute(count_query)
        total = count_result.scalar_one()

        # Apply pagination
        query = query.offset(skip).limit(limit)

        result = await self.db.execute(query)
        credentials = list(result.scalars().all())

        return credentials, total

    async def update_credential(
        self,
        credential_id: UUID,
        name: str | None = None,
        credential_type: str | None = None,
        username: str | None = None,
        password: str | None = None,
        ssh_key: str | None = None,
        api_token: str | None = None,
        metadata: dict | None = None,
        *,
        audit: AuditContext | None = None,
    ) -> Credential | None:
        """
        Update credential information

        Args:
            credential_id: Credential UUID
            name: New name (optional)
            credential_type: New credential type (optional)
            username: New username (optional)
            password: New plain text password (will be encrypted) (optional)
            ssh_key: New plain text SSH key (will be encrypted) (optional)
            api_token: New plain text API token (will be encrypted) (optional)
            metadata: New metadata (optional)

        Returns:
            Updated Credential object if found, None otherwise

        Raises:
            ValueError: If new name already exists
        """
        credential = await self.get_credential(credential_id)
        if not credential:
            return None

        # Prepare old data (masked)
        old_data = self.mask_credential(credential)

        # Check if new name already exists
        if name and name != credential.name:
            result = await self.db.execute(select(Credential).where(Credential.name == name))
            if result.scalar_one_or_none():
                raise ValueError(f"Credential name '{name}' already exists")
            credential.name = name

        # Update credential type
        if credential_type is not None:
            credential.credential_type = credential_type

        # Update username
        if username is not None:
            credential.username = username

        # Update password (encrypt if provided)
        if password is not None:
            credential.encrypted_password = self.encryption_service.encrypt(password)

        # Update SSH key (encrypt if provided)
        if ssh_key is not None:
            credential.encrypted_ssh_key = self.encryption_service.encrypt(ssh_key)

        # Update API token (encrypt if provided)
        if api_token is not None:
            credential.encrypted_api_token = self.encryption_service.encrypt(api_token)

        # Update metadata
        if metadata is not None:
            credential.credential_metadata = metadata

        # Prepare new data (masked)
        new_data = self.mask_credential(credential)

        # Log action
        await self.audit_service.log_action(
            action="update",
            resource="credential",
            resource_id=credential.id,
            details={
                "old": old_data,
                "new": new_data,
            },
            audit=audit,
        )
        await self.db.commit()
        await self.db.refresh(credential)

        return credential

    async def delete_credential(
        self,
        credential_id: UUID,
        *,
        audit: AuditContext | None = None,
    ) -> bool:
        """
        Delete a credential

        Args:
            credential_id: Credential UUID

        Returns:
            True if credential was deleted, False if credential not found
        """
        credential = await self.get_credential(credential_id)
        if not credential:
            return False

        await self.db.delete(credential)
        await self.audit_service.log_action(
            action="delete",
            resource="credential",
            resource_id=credential_id,
            details={"name": credential.name, "credential_type": credential.credential_type},
            audit=audit,
        )
        await self.db.commit()

        return True

    async def get_decrypted_credential(
        self,
        credential_id: UUID,
    ) -> dict | None:
        """
        Get credential with decrypted sensitive data

        Args:
            credential_id: Credential UUID

        Returns:
            Dictionary with decrypted credential data if found, None otherwise
            Format:
            {
                "id": UUID,
                "name": str,
                "credential_type": str,
                "username": str (optional),
                "password": str (optional, decrypted),
                "ssh_key": str (optional, decrypted),
                "api_token": str (optional, decrypted),
                "metadata": dict (optional),
                "created_at": datetime,
                "updated_at": datetime,
            }

        Raises:
            Exception: If decryption fails

        Warning:
            This method returns sensitive data in plain text.
            Use only when necessary and handle the result securely.
        """
        credential = await self.get_credential(credential_id)
        if not credential:
            return None

        # Build result dictionary
        result = {
            "id": credential.id,
            "name": credential.name,
            "credential_type": credential.credential_type,
            "username": credential.username,
            "metadata": credential.credential_metadata,
            "created_at": credential.created_at,
            "updated_at": credential.updated_at,
        }

        # Decrypt sensitive data if present
        if credential.encrypted_password:
            result["password"] = self.encryption_service.decrypt(credential.encrypted_password)

        if credential.encrypted_ssh_key:
            result["ssh_key"] = self.encryption_service.decrypt(credential.encrypted_ssh_key)

        if credential.encrypted_api_token:
            result["api_token"] = self.encryption_service.decrypt(credential.encrypted_api_token)

        return result

    def mask_credential(self, credential: Credential) -> dict:
        """
        Get credential with masked sensitive data for safe display

        Args:
            credential: Credential object

        Returns:
            Dictionary with masked credential data
            Format:
            {
                "id": UUID,
                "name": str,
                "credential_type": str,
                "username": str (optional),
                "password": str (masked, e.g., "********"),
                "ssh_key": str (masked, e.g., "********"),
                "api_token": str (masked, e.g., "********"),
                "metadata": dict (optional),
                "created_at": datetime,
                "updated_at": datetime,
            }

        Note:
            This method is safe for API responses and UI display.
            Sensitive values are replaced with "********".
        """
        result = {
            "id": str(credential.id),
            "name": credential.name,
            "credential_type": credential.credential_type,
            "username": credential.username,
            "metadata": credential.credential_metadata,
            "created_at": credential.created_at.isoformat() if credential.created_at else None,
            "updated_at": credential.updated_at.isoformat() if credential.updated_at else None,
        }

        # Mask sensitive data if present
        if credential.encrypted_password:
            result["password"] = "********"

        if credential.encrypted_ssh_key:
            result["ssh_key"] = "********"

        if credential.encrypted_api_token:
            result["api_token"] = "********"

        return result

    async def list_credentials_masked(
        self,
        skip: int = 0,
        limit: int = 100,
        search: str | None = None,
        credential_type: str | None = None,
        service_name: str | None = None,
    ) -> tuple[list[dict], int]:
        """
        List credentials with masked sensitive data

        Args:
            skip: Number of records to skip (for pagination)
            limit: Maximum number of records to return
            This method is safe for API responses and UI display.
        """
        credentials, total = await self.list_credentials(
            skip=skip,
            limit=limit,
            search=search,
            credential_type=credential_type,
            service_name=service_name,
        )

        return [self.mask_credential(cred) for cred in credentials], total

    async def get_credential_masked(self, credential_id: UUID) -> dict | None:
        """
        Get credential with masked sensitive data

        Args:
            credential_id: Credential UUID

        Returns:
            Dictionary with masked credential data if found, None otherwise

        Note:
            This method is safe for API responses and UI display.
        """
        credential = await self.get_credential(credential_id)
        if not credential:
            return None

        return self.mask_credential(credential)

    async def get_credential_associations(self, credential_id: UUID) -> dict | None:
        """
        Get all associations for a credential (groups and direct devices).

        Args:
            credential_id: Credential UUID

        Returns:
            Dictionary with association information:
            {
                "credential": {...},  # Masked credential data
                "groups": [
                    {
                        "id": str,
                        "name": str,
                        "description": str,
                        "device_count": int,
                        "group_type": str  # "site" or "region"
                    }
                ],
                "direct_devices": [
                    {
                        "id": str,
                        "hostname": str,
                        "ip_address": str,
                        "site_id": str,
                        "region": str
                    }
                ],
                "summary": {
                    "total_groups": int,
                    "total_direct_devices": int,
                    "total_devices_via_groups": int
                }
            }

        Returns None if credential not found.
        """
        # Get credential with relationships
        result = await self.db.execute(
            select(Credential)
            .options(
                selectinload(Credential.devices),
                selectinload(Credential.groups).selectinload(DeviceGroup.devices),
            )
            .where(Credential.id == credential_id)
        )
        credential = result.scalar_one_or_none()

        if not credential:
            return None

        # Build groups list with device count
        groups_data = []
        total_devices_via_groups = 0
        for group in credential.groups:
            device_count = len(group.devices) if group.devices else 0
            total_devices_via_groups += device_count
            variables = group.variables or {}
            groups_data.append(
                {
                    "id": str(group.id),
                    "name": group.name,
                    "description": group.description,
                    "device_count": device_count,
                    "group_type": variables.get("group_type", "manual"),
                    "region": variables.get("region"),
                    "site_id": variables.get("site_id"),
                }
            )

        # Build direct devices list
        direct_devices_data = []
        for device in credential.devices:
            direct_devices_data.append(
                {
                    "id": str(device.id),
                    "hostname": device.hostname,
                    "ip_address": device.ip_address,
                    "site_id": device.site_id,
                    "region": device.region,
                    "is_active": device.is_active,
                }
            )

        return {
            "credential": self.mask_credential(credential),
            "groups": groups_data,
            "direct_devices": direct_devices_data,
            "summary": {
                "total_groups": len(groups_data),
                "total_direct_devices": len(direct_devices_data),
                "total_devices_via_groups": total_devices_via_groups,
            },
        }
