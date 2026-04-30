"""
Credential Management API endpoints

Provides credential CRUD operations with encryption and masking support.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit_context import AuditContext
from app.core.database import get_db
from app.core.deps import PermissionChecker, get_audit_context
from app.models.user import User
from app.schemas.credential import (
    CreateCredentialRequest,
    CredentialListResponse,
    CredentialResponse,
    MessageResponse,
    UpdateCredentialRequest,
)
from app.services.credential_service import CredentialService

router = APIRouter()


@router.get(
    "",
    response_model=CredentialListResponse,
    summary="List credentials",
    description="List all credentials with pagination and filtering (sensitive data masked)",
)
async def list_credentials(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=200, description="Items per page"),
    search: str | None = Query(None, description="Search by credential name"),
    credential_type: str | None = Query(None, description="Filter by credential type"),
    service_name: str | None = Query(None, description="Filter by service name (for API tokens)"),
    _perm: User = Depends(PermissionChecker("credential", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    List all credentials with pagination and filtering

    - **page**: Page number (starts from 1)
    - **page_size**: Number of items per page (1-200)
    - **search**: Search by credential name (optional)
    - **credential_type**: Filter by credential type (optional)

    Returns paginated list of credentials with masked sensitive data.
    """
    credential_service = CredentialService(db)

    # Calculate skip
    skip = (page - 1) * page_size

    # Get credentials with masked data and total count
    credentials_masked, total = await credential_service.list_credentials_masked(
        skip=skip,
        limit=page_size,
        search=search,
        credential_type=credential_type,
        service_name=service_name,
    )

    # Calculate total pages
    total_pages = (total + page_size - 1) // page_size

    return CredentialListResponse(
        credentials=[CredentialResponse(**cred) for cred in credentials_masked],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post(
    "",
    response_model=CredentialResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create credential",
    description="Create a new credential with encrypted sensitive data",
)
async def create_credential(
    request: CreateCredentialRequest,
    _perm: User = Depends(PermissionChecker("credential", "create")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new credential

    - **name**: Descriptive name for the credential (unique)
    - **credential_type**: Type of credential (ssh_password, ssh_key, api_token, username_password)
    - **username**: Username for authentication (optional)
    - **password**: Plain text password (will be encrypted) (optional)
    - **ssh_key**: Plain text SSH private key (will be encrypted) (optional)
    - **api_token**: Plain text API token (will be encrypted) (optional)
    - **metadata**: Additional credential information (optional)

    Returns the created credential with masked sensitive data.
    """
    credential_service = CredentialService(db)

    try:
        credential = await credential_service.create_credential(
            name=request.name,
            credential_type=request.credential_type,
            username=request.username,
            password=request.password,
            ssh_key=request.ssh_key,
            api_token=request.api_token,
            metadata=request.metadata,
            audit=audit,
        )

        # Return masked credential
        masked_cred = credential_service.mask_credential(credential)
        return CredentialResponse(**masked_cred)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get(
    "/{credential_id}",
    response_model=CredentialResponse,
    summary="Get credential details",
    description="Get detailed information about a specific credential (sensitive data masked)",
)
async def get_credential(
    credential_id: UUID,
    _perm: User = Depends(PermissionChecker("credential", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get credential details by ID

    - **credential_id**: Credential UUID

    Returns credential information with masked sensitive data.
    """
    credential_service = CredentialService(db)

    masked_cred = await credential_service.get_credential_masked(credential_id)

    if not masked_cred:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Credential not found: {credential_id}",
        )

    return CredentialResponse(**masked_cred)


@router.put(
    "/{credential_id}",
    response_model=CredentialResponse,
    summary="Update credential",
    description="Update credential information",
)
async def update_credential(
    credential_id: UUID,
    request: UpdateCredentialRequest,
    _perm: User = Depends(PermissionChecker("credential", "update")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Update credential information

    - **credential_id**: Credential UUID
    - **name**: New name (optional)
    - **credential_type**: New credential type (optional)
    - **username**: New username (optional)
    - **password**: New plain text password (will be encrypted) (optional)
    - **ssh_key**: New plain text SSH key (will be encrypted) (optional)
    - **api_token**: New plain text API token (will be encrypted) (optional)
    - **metadata**: New metadata (optional)

    Returns the updated credential with masked sensitive data.
    """
    credential_service = CredentialService(db)

    try:
        updated_credential = await credential_service.update_credential(
            credential_id=credential_id,
            name=request.name,
            credential_type=request.credential_type,
            username=request.username,
            password=request.password,
            ssh_key=request.ssh_key,
            api_token=request.api_token,
            metadata=request.metadata,
            audit=audit,
        )

        if not updated_credential:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Credential not found: {credential_id}",
            )

        # Return masked credential
        masked_cred = credential_service.mask_credential(updated_credential)
        return CredentialResponse(**masked_cred)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.delete(
    "/{credential_id}",
    response_model=MessageResponse,
    summary="Delete credential",
    description="Delete a credential",
)
async def delete_credential(
    credential_id: UUID,
    _perm: User = Depends(PermissionChecker("credential", "delete")),
    audit: AuditContext = Depends(get_audit_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Delete a credential

    - **credential_id**: Credential UUID

    Permanently deletes the credential.
    """
    credential_service = CredentialService(db)

    success = await credential_service.delete_credential(
        credential_id,
        audit=audit,
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Credential not found: {credential_id}",
        )

    return MessageResponse(message="Credential successfully deleted")


@router.get(
    "/{credential_id}/associations",
    summary="Get credential associations",
    description="Get all groups and devices associated with a credential",
)
async def get_credential_associations(
    credential_id: UUID,
    _perm: User = Depends(PermissionChecker("credential", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get all associations for a credential

    - **credential_id**: Credential UUID

    Returns:
    - **groups**: List of groups with device counts
    - **direct_devices**: List of devices directly associated
    - **summary**: Total counts

    This endpoint is useful for understanding the scope of a credential
    and which devices will be affected if the credential is modified or deleted.
    """
    credential_service = CredentialService(db)

    associations = await credential_service.get_credential_associations(credential_id)

    if not associations:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Credential not found: {credential_id}",
        )

    return associations
