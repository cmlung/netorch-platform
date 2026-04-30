"""
AI Assistant API endpoints

Provides AI-powered network operations assistance with device configuration
analysis, troubleshooting, and recommendations.
"""

import asyncio
import base64
import json
from collections.abc import AsyncIterable
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.sse import EventSourceResponse, ServerSentEvent
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request as StarletteRequest

from app.core.celery_app import celery_app
from app.core.database import get_db
from app.core.deps import PermissionChecker
from app.core.logging import logger
from app.core.redis import get_redis
from app.models.user import User
from app.schemas.ai import (
    AGENT_MAX_CONTEXT_TOKENS,
    DEFAULT_KEEP_RECENT_CONTEXT_EXCHANGES,
    AgentChatRequest,
    AgentContextStatusResponse,
    AgentRunResult,
    AgentStartResponse,
    AttachmentParam,
    ChatRequest,
    ChatResponse,
    CompressContextRequest,
    CompressContextResponse,
    ContextStatusResponse,
    LoadContextRequest,
    LoadContextResponse,
    TokenCountRequest,
    TokenCountResponse,
)
from app.services.agent_compaction import (
    compact_history,
    estimate_tokens,
    has_compactable_history,
)
from app.services.agent_context_service import (
    CONTEXT_ACCESS_DENIED_MESSAGE,
    AgentContextService,
)
from app.services.agent_redis_keys import (
    AGENT_ACTIVE_RUN_PREFIX,
    AGENT_CANCELLED_PREFIX,
    AGENT_CELERY_TASK_PREFIX,
    AGENT_CONTEXT_MAPPING_PREFIX,
    AGENT_OWNER_PREFIX,
    AGENT_OWNER_TTL_SECONDS,
    AGENT_RUN_PREFIX,
    AGENT_RUN_TTL_SECONDS,
)
from app.services.ai_service import AIService
from app.services.websocket_service import WebSocketService
from app.tasks.agent_tasks import (
    CANCEL_IF_NO_RESULT_LUA,
    agent_chat_task,
    build_result,
)

MAX_IMAGE_DECODED_BYTES = 5 * 1024 * 1024
MAX_TEXT_BYTES = 1 * 1024 * 1024
MAX_TOTAL_ATTACHMENT_BYTES = 10 * 1024 * 1024


def validate_attachment_payloads(attachments: list[AttachmentParam] | None) -> None:
    """Validate attachment data sizes (defense-in-depth, after schema validation)."""
    if not attachments:
        return

    total_bytes = 0
    for attachment in attachments:
        if attachment.type == "image":
            try:
                decoded = base64.b64decode(attachment.data, validate=True)
            except Exception as exc:
                raise ValueError(
                    f"Invalid base64 data in image attachment: {attachment.filename}"
                ) from exc
            if len(decoded) > MAX_IMAGE_DECODED_BYTES:
                raise ValueError(f"Image '{attachment.filename}' exceeds 5MB")
            total_bytes += len(attachment.data)
        else:
            byte_length = len(attachment.data.encode("utf-8"))
            if byte_length > MAX_TEXT_BYTES:
                raise ValueError(f"Text attachment '{attachment.filename}' exceeds 1MB")
            total_bytes += byte_length

    if total_bytes > MAX_TOTAL_ATTACHMENT_BYTES:
        raise ValueError("Total attachment payload exceeds 10MB")


router = APIRouter()


async def _verify_run_owner(
    redis: Redis, run_id: str, user_id: str
) -> None:
    """Verify the current user owns this agent run. Raises 403 if not."""
    owner = await redis.get(f"{AGENT_OWNER_PREFIX}{run_id}")
    if owner is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent run not found: {run_id}",
        )
    if owner != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this agent run.",
        )


async def _resolve_run_context_id(redis: Redis, run_id: str) -> str | None:
    """Resolve the context_id for a run from the direct mapping written at start time.

    The ``agent:context:{run_id}`` key is written in ``agent_chat`` before the
    Celery task is dispatched and shares the same TTL (7200 s) as other agent
    keys — well above the task hard limit (660 s).  If it is missing, the most
    likely cause is Redis eviction under memory pressure, in which case the
    agent context itself is also likely gone.  We log a warning and return None
    so the cancel flow can proceed gracefully (the cancel result will carry
    ``context_id=""``, which the frontend already handles).
    """
    context_id = await redis.get(f"{AGENT_CONTEXT_MAPPING_PREFIX}{run_id}")
    if not context_id:
        logger.warning(
            "agent:context:%s mapping missing; "
            "cancel result will lack context_id",
            run_id,
        )
    return context_id


def _analyze_agent_history(
    messages: list[dict],
    keep_recent: int = DEFAULT_KEEP_RECENT_CONTEXT_EXCHANGES,
) -> tuple[list[dict], int, int, int]:
    """Return compacted history plus before/after token estimates."""
    serialized_before = json.dumps(messages, ensure_ascii=False, default=str)
    compacted_messages = compact_history(
        messages,
        current_turn_start=len(messages),
        keep_recent_tools=keep_recent,
    )
    serialized_after = json.dumps(compacted_messages, ensure_ascii=False, default=str)
    tokens_before = estimate_tokens(serialized_before)
    tokens_after = estimate_tokens(serialized_after)
    tokens_saved = max(tokens_before - tokens_after, 0)
    return compacted_messages, tokens_before, tokens_after, tokens_saved


def _resolve_context_tokens(context: dict) -> int:
    """Extract or estimate token count from an agent context dict."""
    raw = context.get("current_context_tokens")
    if isinstance(raw, int) and raw >= 0:
        return raw
    return estimate_tokens(
        json.dumps(context.get("messages", []), ensure_ascii=False, default=str)
    )


def _build_agent_context_status(
    context_id: str | None,
    context: dict | None,
) -> AgentContextStatusResponse:
    """Build status for an agent context, including manual compression availability."""
    if not context_id or context is None:
        return AgentContextStatusResponse(
            context_id=None,
            is_active=False,
            used_tokens=0,
            max_tokens=AGENT_MAX_CONTEXT_TOKENS,
            percentage=0,
            can_continue=False,
            can_compress=False,
            message="No active agent context",
        )

    messages = context.get("messages", [])
    used_tokens = _resolve_context_tokens(context)

    percentage = (used_tokens / AGENT_MAX_CONTEXT_TOKENS) * 100
    can_continue = percentage < 95
    can_compress = has_compactable_history(
        messages,
        keep_recent_tools=DEFAULT_KEEP_RECENT_CONTEXT_EXCHANGES,
    )

    if can_continue:
        message = "Context active"
    elif can_compress:
        message = "Context nearly full. Compression is available."
    else:
        message = "Context nearly full. Start a new conversation to continue."

    return AgentContextStatusResponse(
        context_id=context_id,
        is_active=True,
        used_tokens=used_tokens,
        max_tokens=AGENT_MAX_CONTEXT_TOKENS,
        percentage=percentage,
        can_continue=can_continue,
        can_compress=can_compress,
        message=message,
    )


@router.post(
    "/context/load",
    response_model=LoadContextResponse,
    summary="Load device context",
    description="Load device configurations into AI context for analysis",
)
async def load_context(
    request: LoadContextRequest,
    current_user: User = Depends(PermissionChecker("ai", "read")),
    _perm_device: User = Depends(PermissionChecker("device", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Load device configurations into the AI context.

    - **device_ids**: List of device IDs to load
    - **group_ids**: List of group IDs (all devices in groups will be loaded)
    - **use_rag**: Use RAG mode (default: True) - significantly reduces token usage

    Returns context ID and token usage information.
    """
    ai_service = AIService(db)
    user_id = str(current_user.id)

    if request.use_rag:
        # RAG 模式：只載入相關配置片段
        result = await ai_service.load_device_context_rag(
            device_ids=request.device_ids,
            group_ids=request.group_ids,
            query_hint=request.query_hint,
            user_id=user_id,
        )
        mode = "rag"
        # 從 context 取得 chunk_count
        context = ai_service._contexts.get(result.context_id)
        indexed_chunks = context.get("chunk_count") if context else None
    else:
        # 傳統模式：載入完整配置
        result = await ai_service.load_device_context(
            device_ids=request.device_ids,
            group_ids=request.group_ids,
            user_id=user_id,
        )
        mode = "full"
        indexed_chunks = None

    if not result.success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.message,
        )

    # 構建回應
    return LoadContextResponse(
        success=result.success,
        context_id=result.context_id,
        devices=result.devices,
        total_tokens=result.total_tokens,
        cached_tokens=result.cached_tokens,
        message=result.message,
        mode=mode,
        indexed_chunks=indexed_chunks,
    )


@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Send chat message",
    description="Send a message to the AI assistant and get a response",
)
async def chat(
    request: ChatRequest,
    current_user: User = Depends(PermissionChecker("ai", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Send a chat message to the AI assistant.

    - **message**: The user's message/question
    - **context_id**: ID of existing context (optional)
    - **device_ids**: Device IDs for new context (if context_id not provided)
    - **group_ids**: Group IDs for new context (if context_id not provided)
    - **use_rag**: Use RAG mode (default: True) - retrieves only relevant config chunks

    Returns AI response and token usage.
    """
    ai_service = AIService(db)
    user_id = str(current_user.id)

    try:
        if request.use_rag:
            # RAG 模式：使用向量檢索只載入相關配置片段
            result = await ai_service.chat_with_rag(
                message=request.message,
                device_ids=request.device_ids,
                group_ids=request.group_ids,
                context_id=request.context_id,
                user_id=user_id,
            )
        else:
            # 傳統模式：載入完整配置
            result = await ai_service.chat(
                message=request.message,
                context_id=request.context_id,
                device_ids=request.device_ids,
                group_ids=request.group_ids,
                user_id=user_id,
            )
        return result
    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you do not own this context",
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.exception("AI chat endpoint failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="AI service error",
        )


@router.post(
    "/chat/stream",
    response_class=EventSourceResponse,
    summary="Send chat message (streaming)",
)
async def chat_stream(
    request: ChatRequest,
    raw_request: StarletteRequest,
    current_user: User = Depends(PermissionChecker("ai", "read")),
    db: AsyncSession = Depends(get_db),
) -> AsyncIterable[ServerSentEvent]:
    """
    Send a chat message and receive AI response as Server-Sent Events.

    Events:
    - **text_delta**: Incremental text token
    - **message_complete**: Final metadata (tokens, context_id)
    - **error**: Error information
    """
    ai_service = AIService(db)
    user_id = str(current_user.id)

    if request.use_rag:
        event_gen = ai_service.chat_with_rag_stream(
            message=request.message,
            device_ids=request.device_ids,
            group_ids=request.group_ids,
            context_id=request.context_id,
            disconnect_check=raw_request.is_disconnected,
            user_id=user_id,
        )
    else:
        event_gen = ai_service.chat_stream(
            message=request.message,
            context_id=request.context_id,
            device_ids=request.device_ids,
            group_ids=request.group_ids,
            disconnect_check=raw_request.is_disconnected,
            user_id=user_id,
        )

    async for event in event_gen:
        yield ServerSentEvent(data=event["data"], event=event["event"])


@router.post(
    "/context/compress",
    response_model=CompressContextResponse,
    summary="Compress context",
    description="Compress conversation history to free up context space",
)
async def compress_context(
    request: CompressContextRequest,
    current_user: User = Depends(PermissionChecker("ai", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Compress the conversation history to save context space.

    - **context_id**: ID of the context to compress
    - **keep_recent**: Number of recent exchanges to keep (default: 2)

    Returns summary and tokens saved.
    """
    ai_service = AIService(db)
    user_id = str(current_user.id)

    try:
        result = await ai_service.compress_context(
            context_id=request.context_id,
            keep_recent=request.keep_recent,
            user_id=user_id,
        )
        return result
    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you do not own this context",
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except Exception as e:
        logger.exception("Context compression failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Compression error",
        )


@router.get(
    "/context/status",
    response_model=ContextStatusResponse,
    summary="Get context status",
    description="Get current context status and token usage",
)
async def get_context_status(
    context_id: str | None = None,
    current_user: User = Depends(PermissionChecker("ai", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get the current status of an AI context.

    - **context_id**: ID of the context (optional)

    Returns token usage and availability.
    """
    ai_service = AIService(db)
    try:
        return await ai_service.get_context_status(
            context_id,
            user_id=str(current_user.id),
        )
    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you do not own this context",
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )


@router.post(
    "/tokens/count",
    response_model=TokenCountResponse,
    summary="Count tokens",
    description="Count tokens for given content",
)
async def count_tokens(
    request: TokenCountRequest,
    _perm: User = Depends(PermissionChecker("ai", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Count tokens for the given content.

    - **content**: Text content to count tokens for
    - **include_system_prompt**: Whether to include system prompt in count

    Returns token count and percentage of max.
    """
    ai_service = AIService(db)
    return await ai_service.count_tokens(
        content=request.content,
        include_system_prompt=request.include_system_prompt,
    )


@router.get(
    "/rag/status",
    summary="Get RAG status",
    description="Check if RAG is ready for the selected devices",
)
async def get_rag_status(
    device_ids: str | None = None,
    group_ids: str | None = None,
    _perm: User = Depends(PermissionChecker("ai", "read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Check RAG indexing status for selected devices.

    - **device_ids**: Comma-separated device IDs
    - **group_ids**: Comma-separated group IDs

    Returns indexing status and chunk availability.
    """
    ai_service = AIService(db)

    device_id_list = device_ids.split(",") if device_ids else None
    group_id_list = group_ids.split(",") if group_ids else None

    return await ai_service.get_rag_status(
        device_ids=device_id_list,
        group_ids=group_id_list,
    )


@router.delete(
    "/context/{context_id}",
    summary="Clear context",
    description="Clear a context from memory",
)
async def clear_context(
    context_id: str,
    current_user: User = Depends(PermissionChecker("ai", "execute")),
    db: AsyncSession = Depends(get_db),
):
    """
    Clear a context from memory.

    - **context_id**: ID of the context to clear

    Returns success status.
    """
    ai_service = AIService(db)
    try:
        success = ai_service.clear_context(context_id, user_id=str(current_user.id))
    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you do not own this context",
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Context not found",
        )

    return {"success": True, "message": "Context cleared"}


# ── Agent Mode Endpoints ─────────────────────────────────────────────


@router.post(
    "/agent/chat",
    response_model=AgentStartResponse,
    summary="Start agent mode chat (Tool Use)",
    description=(
        "Submit a question to the AI agent. Returns run_id immediately. "
        "Subscribe to WebSocket /ws/agent/{run_id} for real-time progress."
    ),
)
async def agent_chat(
    request: AgentChatRequest,
    current_user: User = Depends(PermissionChecker("ai", "execute")),
):
    """
    Start an agent mode chat using Anthropic API Tool Use.

    Unlike /chat which requires pre-loaded device context, the agent
    automatically discovers and queries devices as needed.

    Returns run_id immediately. Progress is streamed via WebSocket.
    Final result can also be polled via GET /ai/agent/run/{run_id}.
    """
    run_id = str(uuid4())
    user_id = str(current_user.id)

    redis = get_redis()
    try:
        # Validate context_id ownership if client provides one (continuation)
        if request.context_id:
            ctx_service = AgentContextService(redis)
            try:
                ctx = await ctx_service.load_context_for_user(
                    request.context_id, user_id
                )
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=CONTEXT_ACCESS_DENIED_MESSAGE,
                )
            if ctx is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Agent context not found: {request.context_id}",
                )
            context_id = request.context_id
        else:
            context_id = str(uuid4())

        # Validate attachment payloads BEFORE writing any Redis state.
        # If validation fails (422), no orphaned keys are left behind.
        try:
            validate_attachment_payloads(request.attachments)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        # Write ownership BEFORE dispatching task — if Redis fails here,
        # no task is dispatched (clean failure). Reverse order risks an
        # orphaned task whose result is unreachable (no ownership key).
        await redis.set(
            f"{AGENT_OWNER_PREFIX}{run_id}",
            user_id,
            ex=AGENT_OWNER_TTL_SECONDS,
        )

        # Store run_id → context_id mapping (used by cancel to populate result)
        await redis.set(
            f"{AGENT_CONTEXT_MAPPING_PREFIX}{run_id}",
            context_id,
            ex=AGENT_OWNER_TTL_SECONDS,
        )

        # Mark this run as the only allowed context writer for this conversation.
        await redis.set(
            f"{AGENT_ACTIVE_RUN_PREFIX}{context_id}",
            run_id,
            ex=AGENT_OWNER_TTL_SECONDS,
        )

        attachments_raw = (
            [attachment.model_dump() for attachment in request.attachments]
            if request.attachments
            else None
        )

        # Dispatch Celery task (non-blocking) — pass user_id for context creation
        celery_result = agent_chat_task.delay(
            run_id=run_id,
            context_id=context_id,
            user_id=user_id,
            message=request.message,
            attachments=attachments_raw,
        )

        # Store celery_task_id mapping (for cancel support)
        await redis.set(
            f"{AGENT_CELERY_TASK_PREFIX}{run_id}",
            celery_result.id,
            ex=AGENT_OWNER_TTL_SECONDS,
        )
    finally:
        await redis.aclose()

    return AgentStartResponse(
        run_id=run_id,
        context_id=context_id,
        message="Agent task started. Subscribe to WebSocket for progress.",
    )


@router.post(
    "/agent/context/compress",
    response_model=CompressContextResponse,
    summary="Compress agent context",
    description="Compress Redis-backed agent conversation history to free up context space.",
)
async def compress_agent_context(
    request: CompressContextRequest,
    current_user: User = Depends(PermissionChecker("ai", "execute")),
):
    """Compress agent mode context stored in Redis."""
    redis = get_redis()
    try:
        ctx_service = AgentContextService(redis)
        try:
            context = await ctx_service.load_context_for_user(
                request.context_id,
                str(current_user.id),
            )
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=CONTEXT_ACCESS_DENIED_MESSAGE,
            )

        if context is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Agent context not found: {request.context_id}",
            )

        messages = context.get("messages", [])
        if not messages:
            return CompressContextResponse(
                success=True,
                summary="Nothing to compress.",
                tokens_before=0,
                tokens_after=0,
                tokens_saved=0,
            )

        compacted_messages, tokens_before, tokens_after, tokens_saved = (
            _analyze_agent_history(messages, request.keep_recent)
        )

        context["messages"] = compacted_messages
        context["current_context_tokens"] = tokens_after
        save_status = await ctx_service.save_context_if_idle(
            request.context_id,
            context,
            expected_revision=int(context.get("revision", 0)),
        )
        if save_status == "busy":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Agent context is currently being updated by an active run. "
                    "Try again after it finishes."
                ),
            )
        if save_status == "stale":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Agent context changed while compression was in progress. "
                    "Refresh and try again."
                ),
            )

        if tokens_saved == 0:
            summary = "Nothing to compress. Recent agent history is already compact."
        else:
            summary = (
                "Compressed older agent tool results and kept recent context intact."
            )

        return CompressContextResponse(
            success=True,
            summary=summary,
            tokens_before=tokens_before,
            tokens_after=tokens_after,
            tokens_saved=tokens_saved,
        )
    finally:
        await redis.aclose()


@router.get(
    "/agent/context/status",
    response_model=AgentContextStatusResponse,
    summary="Get agent context status",
    description=(
        "Get current Redis-backed agent context status and whether manual "
        "compression is available."
    ),
)
async def get_agent_context_status(
    context_id: str | None = None,
    current_user: User = Depends(PermissionChecker("ai", "read")),
):
    """Return current status for an agent mode context."""
    if not context_id:
        return _build_agent_context_status(None, None)

    redis = get_redis()
    try:
        ctx_service = AgentContextService(redis)
        try:
            context = await ctx_service.load_context_for_user(
                context_id,
                str(current_user.id),
            )
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=CONTEXT_ACCESS_DENIED_MESSAGE,
            )

        # If context doesn't exist yet, check if a run is actively
        # initializing it.  Use the same semantics as the Lua guard in
        # save_context_if_idle(): the active_run marker is only meaningful
        # when neither a terminal result nor a cancel marker exists for
        # that run_id.  Stale markers from completed/cancelled runs are
        # ignored — they do NOT indicate an active writer.
        if context is None and await ctx_service.get_initializing_run_id(context_id):
            return AgentContextStatusResponse(
                context_id=context_id,
                is_active=True,
                used_tokens=0,
                max_tokens=AGENT_MAX_CONTEXT_TOKENS,
                percentage=0,
                can_continue=True,
                can_compress=False,
                message="Agent context initializing",
            )

        return _build_agent_context_status(context_id, context)
    finally:
        await redis.aclose()


@router.delete(
    "/agent/context/{context_id}",
    summary="Clear agent context",
    description="Delete a Redis-backed agent conversation context.",
)
async def clear_agent_context(
    context_id: str,
    current_user: User = Depends(PermissionChecker("ai", "execute")),
):
    """Delete an agent mode context after verifying ownership."""
    redis = get_redis()
    try:
        ctx_service = AgentContextService(redis)
        try:
            context = await ctx_service.load_context_for_user(
                context_id,
                str(current_user.id),
            )
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=CONTEXT_ACCESS_DENIED_MESSAGE,
            )

        if context is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Agent context not found: {context_id}",
            )

        await ctx_service.delete_context(context_id)
        return {"success": True, "message": "Agent context cleared"}
    finally:
        await redis.aclose()


@router.get(
    "/agent/run/{run_id}",
    response_model=AgentRunResult,
    summary="Get agent run result",
    description="Poll for agent run result (fallback when WebSocket unavailable).",
)
async def get_agent_run_result(
    run_id: str,
    current_user: User = Depends(PermissionChecker("ai", "read")),
):
    """
    Get the result of a completed agent run.

    This is a polling fallback — prefer WebSocket /ws/agent/{run_id}
    for real-time updates. Only the user who created the run can access it.
    """
    redis = get_redis()
    try:
        # Verify ownership first
        await _verify_run_owner(redis, run_id, str(current_user.id))

        raw = await redis.get(f"{AGENT_RUN_PREFIX}{run_id}")
    finally:
        await redis.aclose()

    if raw is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent run still in progress: {run_id}",
        )

    result = json.loads(raw)
    return AgentRunResult(**result)


@router.delete(
    "/agent/run/{run_id}",
    summary="Cancel agent run",
    description="Revoke the Celery task and publish cancellation to WebSocket.",
)
async def cancel_agent_run(
    run_id: str,
    current_user: User = Depends(PermissionChecker("ai", "execute")),
):
    """
    Cancel a running agent task. Only the run owner can cancel.

    - Verifies run ownership (403 if not owner)
    - Looks up celery_task_id from the mapping
    - Calls celery_app.control.revoke(terminate=True)
    - Publishes 'complete' with status='cancelled' to WebSocket
    """
    redis = get_redis()
    stored = 0
    try:
        # Verify ownership first
        await _verify_run_owner(redis, run_id, str(current_user.id))

        # Check if already completed
        existing = await redis.get(f"{AGENT_RUN_PREFIX}{run_id}")
        if existing:
            return {"message": "Agent run already completed", "run_id": run_id}

        # Set cancellation marker BEFORE revoke — prevents worker from
        # overwriting 'cancelled' result with a late-arriving terminal write
        await redis.set(
            f"{AGENT_CANCELLED_PREFIX}{run_id}", "1", ex=AGENT_RUN_TTL_SECONDS
        )

        # Revoke the Celery task
        celery_task_id = await redis.get(f"{AGENT_CELERY_TASK_PREFIX}{run_id}")
        if celery_task_id:
            await asyncio.to_thread(
                celery_app.control.revoke, celery_task_id, terminate=True
            )

        # Retrieve real context_id for this run. Normally this comes from the
        # direct run->context mapping written at start time; if that key is
        # missing, fall back to reverse lookup via agent:active_run:*.
        real_context_id = await _resolve_run_context_id(redis, run_id)
        ctx_service = AgentContextService(redis)
        existing_context = (
            await ctx_service.load_context(real_context_id)
            if real_context_id
            else None
        )
        current_context_tokens = (
            _resolve_context_tokens(existing_context)
            if isinstance(existing_context, dict)
            else 0
        )

        # Publish cancellation to WebSocket so frontend gets notified
        cancel_result = build_result(
            run_id=run_id, status="cancelled",
            response="Agent task cancelled by user.",
            context_id=real_context_id or "",
            input_tokens=0, output_tokens=0,
            tool_calls=[], loop_iterations=0,
            current_context_tokens=current_context_tokens,
        )

        # Lua CAS: only write cancelled result if no result exists yet.
        # If worker already wrote a completed result, Lua returns 0
        # and we skip broadcasting cancelled event to avoid inconsistency.
        stored = await redis.eval(
            CANCEL_IF_NO_RESULT_LUA,
            1,
            f"{AGENT_RUN_PREFIX}{run_id}",
            str(AGENT_RUN_TTL_SECONDS),
            json.dumps(cancel_result, default=str),
        )

        if stored:
            if real_context_id:
                if existing_context is None:
                    # Context was never persisted by the worker — create a
                    # minimal placeholder so the frontend can continue the
                    # conversation. expected_revision=0 is safe here because
                    # no prior writer has incremented the revision counter.
                    logger.debug(
                        "Creating minimal context for cancelled run %s "
                        "(context %s had no prior state)",
                        run_id,
                        real_context_id,
                    )
                    minimal_context = {
                        "id": real_context_id,
                        "user_id": str(current_user.id),
                        "created_at": datetime.now(UTC).isoformat(),
                        "mode": "agent",
                        "messages": [],
                        "token_count": 0,
                        "current_context_tokens": 0,
                    }
                    save_status = await ctx_service.save_context_if_idle(
                        real_context_id,
                        minimal_context,
                        expected_revision=0,
                    )
                    logger.debug(
                        "Cancelled run %s: minimal context save → %s",
                        run_id,
                        save_status,
                    )

            # CAS succeeded: broadcast cancelled event
            ws_service = WebSocketService()
            await ws_service.broadcast(f"agent:{run_id}", {
                "type": "complete",
                "run_id": run_id,
                "timestamp": datetime.now(UTC).isoformat(),
                "data": cancel_result,
            })
        else:
            logger.info(
                "Run %s already completed before cancel took effect", run_id
            )
    finally:
        await redis.aclose()

    if stored:
        return {"message": "Agent run cancelled", "run_id": run_id}
    return {"message": "Agent run already completed", "run_id": run_id}
