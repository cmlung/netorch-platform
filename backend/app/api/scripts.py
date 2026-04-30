"""
Script management API endpoints
"""

import math
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit_context import AuditContext
from app.core.deps import PermissionChecker, get_audit_context, get_db
from app.models.user import User
from app.schemas.script import (
    Pagination,
    ScriptCreate,
    ScriptListResponse,
    ScriptResponse,
    ScriptUpdate,
    ScriptVersionResponse,
)
from app.services.script_service import ScriptService

router = APIRouter()
ALLOWED_SCRIPT_UPLOAD_EXTENSIONS = {".py", ".yml", ".yaml", ".ios", ".conf", ".cfg", ".txt"}
ALLOWED_SCRIPT_UPLOAD_EXTENSIONS_TEXT = ", ".join(sorted(ALLOWED_SCRIPT_UPLOAD_EXTENSIONS))


@router.post("/", response_model=ScriptResponse, status_code=status.HTTP_201_CREATED)
async def create_script(
    script_in: ScriptCreate,
    _perm: User = Depends(PermissionChecker("script", "create")),
    db: AsyncSession = Depends(get_db),
    audit: AuditContext = Depends(get_audit_context),
):
    """
    Create a new script
    """
    service = ScriptService(db)
    return await service.create_script(
        name=script_in.name,
        script_type=script_in.script_type,
        content=script_in.content,
        file_extension=script_in.file_extension,
        created_by=audit.user_id,
        description=script_in.description,
        tags=script_in.tags,
        is_public=True,  # Force public
        audit=audit,
    )


@router.post("/upload", response_model=ScriptResponse, status_code=status.HTTP_201_CREATED)
async def upload_script(
    file: UploadFile = File(...),
    name: str | None = Form(None),
    description: str | None = Form(None),
    script_type: str = Form(...),
    tags: str | None = Form(None),  # Comma-separated tags
    is_public: bool = Form(True),  # Default True
    _perm: User = Depends(PermissionChecker("script", "create")),
    db: AsyncSession = Depends(get_db),
    audit: AuditContext = Depends(get_audit_context),
):
    """
    Upload a script file
    """
    # Validate file extension
    filename = file.filename or ""
    ext = "." + filename.split(".")[-1] if "." in filename else ""

    if ext not in ALLOWED_SCRIPT_UPLOAD_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file extension. Supported: {ALLOWED_SCRIPT_UPLOAD_EXTENSIONS_TEXT}",
        )

    # Read content
    content_bytes = await file.read()
    try:
        content = content_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content must be UTF-8 encoded text",
        )

    # Parse tags
    tag_list = []
    if tags:
        tag_list = [t.strip() for t in tags.split(",") if t.strip()]

    # Use filename as name if not provided
    script_name = name or filename

    service = ScriptService(db)
    return await service.create_script(
        name=script_name,
        script_type=script_type,
        content=content,
        file_extension=ext,
        created_by=audit.user_id,
        description=description,
        tags=tag_list,
        is_public=True,  # Force public
        audit=audit,
    )


@router.get("/{script_id}", response_model=ScriptResponse)
async def get_script(
    script_id: UUID,
    db: AsyncSession = Depends(get_db),
    _perm: User = Depends(PermissionChecker("script", "read")),
):
    """
    Get script by ID
    """
    service = ScriptService(db)
    script = await service.get_script(script_id)
    if not script:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Script not found")

    # Public scripts are visible to everyone
    # We removed the private check as requested

    return script


@router.put("/{script_id}", response_model=ScriptResponse)
async def update_script(
    script_id: UUID,
    script_in: ScriptUpdate,
    request_obj: Request,
    current_user: User = Depends(PermissionChecker("script", "update")),
    db: AsyncSession = Depends(get_db),
    audit: AuditContext = Depends(get_audit_context),
):
    """
    Update a script with optimistic locking
    """
    service = ScriptService(db)
    script = await service.get_script(script_id)
    if not script:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Script not found")

    # Only creator or admin can update
    is_admin = current_user.is_superuser or any(role.name == "admin" for role in current_user.roles)
    if not is_admin and script.created_by != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    updated_script, is_conflict = await service.update_script(
        script_id=script_id,
        expected_version=script_in.expected_version,
        name=script_in.name,
        description=script_in.description,
        content=script_in.content,
        tags=script_in.tags,
        is_public=script_in.is_public,
        change_message=script_in.change_message,
        audit=audit,
    )

    if updated_script is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Script not found")

    if is_conflict:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "success": False,
                "error": {
                    "code": "VERSION_CONFLICT",
                    "message": "This script has been modified by someone else",
                    "details": {
                        "current_version": updated_script.version,
                        "current_data": ScriptResponse.model_validate(updated_script).model_dump(
                            mode="json"
                        ),
                    },
                    "request_id": getattr(request_obj.state, "request_id", None),
                },
            },
        )

    return updated_script


@router.get("/{script_id}/history", response_model=list[ScriptVersionResponse])
async def get_script_history(
    script_id: UUID,
    db: AsyncSession = Depends(get_db),
    _perm: User = Depends(PermissionChecker("script", "read")),
):
    """
    Get version history for a script
    """
    service = ScriptService(db)
    script = await service.get_script(script_id)
    if not script:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Script not found")

    return await service.get_script_history(script_id)


@router.post("/{script_id}/rollback", response_model=ScriptResponse)
async def rollback_script(
    script_id: UUID,
    request_obj: Request,
    version_number: int = Query(..., description="Version number to rollback to"),
    current_user: User = Depends(PermissionChecker("script", "update")),
    db: AsyncSession = Depends(get_db),
    audit: AuditContext = Depends(get_audit_context),
):
    """
    Rollback script to a specific version
    """
    service = ScriptService(db)
    script = await service.get_script(script_id)
    if not script:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Script not found")

    # Only creator or admin can rollback
    is_admin = current_user.is_superuser or any(role.name == "admin" for role in current_user.roles)
    if not is_admin and script.created_by != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    updated_script, is_conflict = await service.rollback_script(
        script_id=script_id,
        version_number=version_number,
        audit=audit,
    )

    if not updated_script:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Version {version_number} not found"
        )

    if is_conflict:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "success": False,
                "error": {
                    "code": "VERSION_CONFLICT",
                    "message": "This script has been modified by someone else during rollback",
                    "details": {
                        "current_version": updated_script.version,
                        "current_data": ScriptResponse.model_validate(updated_script).model_dump(
                            mode="json"
                        ),
                    },
                    "request_id": getattr(request_obj.state, "request_id", None),
                },
            },
        )

    return updated_script


@router.delete("/{script_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_script(
    script_id: UUID,
    current_user: User = Depends(PermissionChecker("script", "delete")),
    db: AsyncSession = Depends(get_db),
    audit: AuditContext = Depends(get_audit_context),
):
    """
    Delete a script
    """
    service = ScriptService(db)
    script = await service.get_script(script_id)
    if not script:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Script not found")

    # Only creator or admin can delete
    is_admin = current_user.is_superuser or any(role.name == "admin" for role in current_user.roles)

    if not is_admin and script.created_by != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    # Check usage (optional for MVP but good practice)
    # If script is used by tasks, maybe prevent delete or set null?
    # The DB FK is set to SET NULL, so deletion is safe DB-wise.
    # But maybe we want to warn? For MVP, just delete.

    # But maybe we want to warn? For MVP, just delete.

    await service.delete_script(script_id, audit=audit)


@router.get("/", response_model=ScriptListResponse)
async def list_scripts(
    skip: int = Query(0, ge=0, description="Number of items to skip"),
    limit: int = Query(20, ge=1, le=200, description="Items per page"),
    script_type: str | None = Query(None, description="Filter by script type"),
    search: str | None = Query(None, description="Search by script name"),
    tags: str | None = Query(None, description="Comma-separated tags"),
    is_public: bool | None = Query(None, description="Filter by public status"),
    mine_only: bool = Query(False, description="Filter by current user's scripts"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker("script", "read")),
):
    """
    List scripts
    """
    service = ScriptService(db)

    tag_list = None
    if tags:
        tag_list = [t.strip() for t in tags.split(",") if t.strip()]

    created_by = current_user.id if mine_only else None

    scripts, total_count = await service.list_scripts(
        skip=skip,
        limit=limit,
        script_type=script_type,
        search_query=search,
        tags=tag_list,
        is_public=is_public,
        created_by=created_by,
    )

    total_pages = math.ceil(total_count / limit) if limit > 0 else 0
    current_page = (skip // limit) + 1 if limit > 0 else 1

    return ScriptListResponse(
        success=True,
        data=scripts,
        pagination=Pagination(
            page=current_page, page_size=limit, total=total_count, total_pages=total_pages
        ),
    )
