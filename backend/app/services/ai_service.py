"""
AI Service for network operations assistant

Handles LLM interactions, context management, and device config analysis.
支援兩種模式：
1. Full context mode - 載入完整配置 (適合少量設備)
2. RAG mode - 使用向量檢索載入相關配置片段 (適合大量設備)
"""

import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import anthropic
from anthropic.types import TextBlockParam
from anthropic.types.message import Message as AnthropicMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.models.config_chunk import ConfigChunk
from app.models.device import Device, DeviceConfig
from app.models.group import DeviceGroup
from app.schemas.ai import (
    MAX_CONTEXT_TOKENS,
    NETWORK_OPS_SYSTEM_PROMPT,
    ChatResponse,
    CompressContextResponse,
    ContextStatusResponse,
    LoadContextResponse,
    TokenCountResponse,
    build_network_ops_system_blocks,
)
from app.services.anthropic_response_utils import collect_text_blocks
from app.services.vector_search_service import VectorSearchService

logger = logging.getLogger(__name__)

# Non-agent chat does not use tools and is rendered by a simpler SSE UI, so
# keep a tighter output cap to limit latency/cost.
NON_AGENT_CHAT_MAX_TOKENS = 16_000

CONTEXT_ACCESS_DENIED_MESSAGE = "Access denied: you do not own this context"


class AIService:
    """Service for AI-powered network operations"""

    # Context cache (in production, use Redis)
    _contexts: dict[str, dict[str, Any]] = {}

    def __init__(self, db: AsyncSession):
        self.db = db
        self.client = anthropic.AsyncAnthropic(
            api_key=settings.anthropic_auth_token,
            base_url=settings.anthropic_base_url,
        )
        self.model = settings.anthropic_model

    def _require_context_owner(self, context_id: str, user_id: str) -> dict[str, Any]:
        """Verify the calling user owns the context. BOLA defense (D-09, D-10).

        Args:
            context_id: Context to check
            user_id: Calling user's ID

        Returns:
            Context dict if owner matches

        Raises:
            ValueError: Context not found
            PermissionError: User is not the context owner (fail-closed)
        """
        context = self._contexts.get(context_id)
        if context is None:
            raise ValueError(f"Context not found: {context_id}")
        if context.get("user_id") != user_id:
            raise PermissionError(CONTEXT_ACCESS_DENIED_MESSAGE)
        return context

    async def load_device_context(
        self,
        device_ids: list[str],
        group_ids: list[str],
        user_id: str = "",
    ) -> LoadContextResponse:
        """Load device configurations into context"""
        try:
            # Get all device IDs (including from groups) with UUID validation
            all_device_ids = await self._resolve_device_ids(device_ids, group_ids)

            if not all_device_ids:
                return LoadContextResponse(
                    success=False,
                    devices=[],
                    total_tokens=0,
                    cached_tokens=0,
                    message="No devices selected",
                )

            # Get devices with credentials and group credentials loaded
            result = await self.db.execute(
                select(Device)
                .options(
                    selectinload(Device.credentials),
                    selectinload(Device.groups).selectinload(DeviceGroup.credentials),
                )
                .where(Device.id.in_(all_device_ids))
            )
            devices = result.scalars().all()

            # Fetch running configs from devices
            configs = {}
            device_infos = []

            for device in devices:
                device_info = {
                    "id": str(device.id),
                    "hostname": device.hostname,
                    "ip_address": str(device.ip_address) if device.ip_address else None,
                    "device_type": device.device_type,
                }
                device_infos.append(device_info)

                # Try to fetch running config
                try:
                    config = await self._fetch_running_config(device)
                    configs[str(device.id)] = config
                except Exception as e:
                    logger.warning(f"Failed to fetch config for {device.hostname}: {e}")
                    configs[str(device.id)] = f"! Error fetching config: {e}"

            # Create context
            context_id = str(uuid4())
            context_content = self._build_context_content(device_infos, configs)

            # Count tokens (approximate)
            token_count = self._estimate_tokens(context_content)

            # Store context
            self._contexts[context_id] = {
                "id": context_id,
                "user_id": user_id,
                "created_at": datetime.now(UTC),
                "devices": device_infos,
                "configs": configs,
                "context_content": context_content,
                "token_count": token_count,
                "messages": [],
            }

            return LoadContextResponse(
                success=True,
                context_id=context_id,
                devices=device_infos,
                total_tokens=token_count,
                cached_tokens=token_count,  # Configs are cached
                message=f"Loaded {len(devices)} device configuration(s)",
            )

        except Exception as e:
            logger.error(f"Failed to load device context: {e}")
            return LoadContextResponse(
                success=False,
                devices=[],
                total_tokens=0,
                cached_tokens=0,
                message=f"Failed to load context: {str(e)}",
            )

    async def _fetch_running_config(self, device: Device) -> str:
        """
        Get running configuration for a device.

        Priority:
        1. Read from database (DeviceConfig) - instant, pre-cached
        2. Fall back to SSH if no cached config exists
        """
        # First, try to get cached config from database
        result = await self.db.execute(
            select(DeviceConfig)
            .where(DeviceConfig.device_id == device.id)
            .where(DeviceConfig.status == "success")
            .order_by(DeviceConfig.created_at.desc())
            .limit(1)
        )
        cached_config = result.scalar_one_or_none()

        if cached_config and cached_config.content:
            logger.debug(
                "Using cached config for %s from %s",
                device.hostname, cached_config.created_at,
            )
            return f"""! Device: {device.hostname}
! IP: {device.ip_address}
! Type: {device.device_type}
! Vendor: {device.vendor or 'Unknown'}
! Config Source: Database Cache
! Cached At: {cached_config.created_at.isoformat()}
!
{cached_config.content}
"""

        # No cached config - return message suggesting to run backup
        logger.warning(f"No cached config for {device.hostname}, suggesting backup")
        return f"""! Device: {device.hostname}
! IP: {device.ip_address}
! Type: {device.device_type}
! Vendor: {device.vendor or 'Unknown'}
! Status: NO CACHED CONFIG
!
! No configuration backup found in database.
! Please run "Backup Now" from the Dashboard to fetch device configs.
! This ensures fast context loading for AI analysis.
"""

    def _build_context_content(
        self,
        devices: list[dict],
        configs: dict[str, str],
    ) -> str:
        """Build the context content string"""
        sections = []

        for device in devices:
            device_id = device["id"]
            config = configs.get(device_id, "! No configuration available")

            section = f"""
================================================================================
Device: {device['hostname']}
IP: {device.get('ip_address', 'N/A')}
Type: {device.get('device_type', 'unknown')}
================================================================================
{config}
"""
            sections.append(section)

        return "\n".join(sections)

    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count (roughly 4 chars per token)"""
        return len(text) // 4

    async def _compress_configs(self, context: dict) -> dict[str, str] | None:
        """Compress device configs into summaries using Claude"""
        configs = context.get("configs", {})
        devices = context.get("devices", [])

        if not configs:
            return None

        # Check if configs are already compressed (look for summary marker)
        first_config = next(iter(configs.values()), "")
        if "! COMPRESSED SUMMARY" in first_config:
            return None  # Already compressed

        compressed = {}

        for device in devices:
            device_id = device["id"]
            config = configs.get(device_id, "")

            if not config or len(config) < 500:
                # Config too short, keep as is
                compressed[device_id] = config
                continue

            try:
                # Ask Claude to summarize this config
                summary_prompt = f"""\
Summarize this network device configuration \
into a concise technical summary.
Focus on:
1. Device identity (hostname, model hints, management IP)
2. Key interfaces and their configurations (IPs, VLANs, descriptions)
3. Routing protocols and configurations
4. Important services (NTP, SNMP, logging, AAA)
5. Security settings (ACLs, port-security)
6. Any notable or unusual configurations

Keep the summary under 2000 characters. Use bullet points.

Configuration:
{config}"""

                # 使用 Opus 4.5 進行壓縮（目前環境不支援 Sonnet 4.6）
                response = await self.client.messages.create(
                    model=settings.anthropic_model_fast,
                    max_tokens=1024,
                    messages=[{"role": "user", "content": summary_prompt}],
                )

                summary = self._extract_response_text(response.content)

                compressed[device_id] = f"""! Device: {device['hostname']}
! IP: {device.get('ip_address', 'N/A')}
! Type: {device.get('device_type', 'unknown')}
! COMPRESSED SUMMARY (original config preserved in database)
!
{summary}
"""
                logger.info(f"Compressed config for {device['hostname']}")

            except Exception as e:
                logger.error(f"Failed to compress config for {device['hostname']}: {e}")
                # Keep original config on error
                compressed[device_id] = config

        return compressed

    # ==================== Chat Preparation ====================
    # Shared by streaming and non-streaming chat flows.

    async def _prepare_full_chat(
        self,
        message: str,
        context_id: str | None,
        device_ids: list[str] | None,
        group_ids: list[str] | None,
        user_id: str = "",
    ) -> tuple[list[TextBlockParam], list[dict], dict, str]:
        """
        Prepare context, system prompt, and messages for full-context chat.

        Returns:
            (system_content, messages, context, context_id)

        Raises:
            ValueError: if no context available and no device/group IDs provided.
            PermissionError: if user does not own the context.
        """
        if context_id and context_id in self._contexts:
            context = self._require_context_owner(context_id, user_id)
        else:
            if not device_ids and not group_ids:
                raise ValueError("No context available. Please load device context first.")

            load_result = await self.load_device_context(
                device_ids=device_ids or [],
                group_ids=group_ids or [],
                user_id=user_id,
            )
            if not load_result.success:
                raise ValueError(load_result.message)

            # 直接使用回傳的 context_id，避免 class-level _contexts 的競態問題
            context_id = load_result.context_id
            context = self._contexts[context_id]

        extra_text = f"""## Device Configurations in Context

The following device configurations have been loaded for your analysis:

{context['context_content']}

---
End of device configurations. Respond to user queries based on these configs.
"""
        system_content = build_network_ops_system_blocks(extra_text=extra_text)
        messages = [
            {"role": msg["role"], "content": msg["content"]}
            for msg in context["messages"]
        ]
        messages.append({"role": "user", "content": message})

        return system_content, messages, context, context_id

    async def _prepare_rag_chat(
        self,
        message: str,
        device_ids: list[str] | None,
        group_ids: list[str] | None,
        context_id: str | None,
        max_chunks: int = 50,
        max_context_tokens: int = 30000,
        user_id: str = "",
    ) -> tuple[list[TextBlockParam], list[dict], dict, str]:
        """
        Prepare context, system prompt, and messages for RAG chat.

        Returns:
            (system_content, messages, context, context_id)

        Raises:
            ValueError: if no devices selected.
            PermissionError: if user does not own the context.
        """
        if context_id and context_id in self._contexts:
            context = self._require_context_owner(context_id, user_id)
            all_device_ids: list[UUID] = []
            for did in context.get("device_ids", []):
                try:
                    all_device_ids.append(UUID(did))
                except ValueError:
                    logger.warning(f"Invalid device ID in context: {did}")
            if not all_device_ids:
                all_device_ids = await self._resolve_device_ids(device_ids, group_ids)
        else:
            all_device_ids = await self._resolve_device_ids(device_ids, group_ids)
            context_id = str(uuid4())
            context = {
                "id": context_id,
                "user_id": user_id,
                "created_at": datetime.now(UTC),
                "mode": "rag",
                "device_ids": [str(d) for d in all_device_ids],
                "messages": [],
                "token_count": 0,
            }
            self._contexts[context_id] = context

        if not all_device_ids:
            raise ValueError("No devices selected for RAG query")

        vector_service = VectorSearchService(self.db)
        rag_context = await vector_service.build_rag_context(
            query=message,
            device_ids=all_device_ids,
            max_chunks=max_chunks,
            max_tokens=max_context_tokens,
        )

        extra_text = f"""## Relevant Configuration Sections (RAG Retrieved)

The following configuration sections were retrieved based on your query.
These are the most relevant parts of the device configurations:

{rag_context}

---
Note: Only relevant configuration sections are shown. If you need more context,
ask specifically about the section or device you're interested in.
"""
        system_content = build_network_ops_system_blocks(extra_text=extra_text)
        messages = [
            {"role": msg["role"], "content": msg["content"]}
            for msg in context["messages"]
        ]
        messages.append({"role": "user", "content": message})

        # Store rag_context on context for token estimation in _finalize
        context["_rag_context"] = rag_context

        return system_content, messages, context, context_id

    def _finalize_chat(
        self,
        context: dict,
        context_id: str,
        message: str,
        response: AnthropicMessage,
    ) -> dict:
        """
        Store conversation history and compute token metadata.

        Returns:
            metadata dict for message_complete event / ChatResponse.
        """
        assistant_content = self._extract_response_text(response.content)
        context["messages"].append({"role": "user", "content": message})
        context["messages"].append({"role": "assistant", "content": assistant_content})

        input_tokens = response.usage.input_tokens
        output_tokens = response.usage.output_tokens

        # RAG mode: estimate token count from retrieved context.
        # For RAG, total_tokens = input + output only (input_tokens from Anthropic
        # already includes the system prompt / RAG context, so adding context_tokens
        # would double-count). For full-context mode, context["token_count"] represents
        # pre-loaded device configs that ARE separately tracked.
        rag_context = context.pop("_rag_context", None)
        is_rag = rag_context is not None
        if is_rag:
            context_tokens = self._estimate_tokens(rag_context)
            context["token_count"] = context_tokens

        return {
            "context_id": context_id,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": (
                input_tokens + output_tokens
                if is_rag
                else context["token_count"] + input_tokens + output_tokens
            ),
            "cached_tokens": context["token_count"],
            "stop_reason": response.stop_reason,
        }

    @staticmethod
    def _extract_response_text(content: list[Any]) -> str:
        """Return concatenated text blocks from an Anthropic response."""
        text_blocks = collect_text_blocks(content)
        if text_blocks:
            return "".join(text_blocks)

        logger.warning(
            "anthropic_response_missing_text_block",
            content_types=[getattr(block, "type", "unknown") for block in content],
        )
        return ""

    async def chat(
        self,
        message: str,
        context_id: str | None = None,
        device_ids: list[str] | None = None,
        group_ids: list[str] | None = None,
        user_id: str = "",
    ) -> ChatResponse:
        """Send a chat message and get a response"""
        system_content, messages, context, context_id = await self._prepare_full_chat(
            message, context_id, device_ids, group_ids, user_id=user_id,
        )

        try:
            async with self.client.messages.stream(
                model=self.model,
                max_tokens=NON_AGENT_CHAT_MAX_TOKENS,
                system=system_content,
                messages=messages,
            ) as stream:
                response = await stream.get_final_message()

            meta = self._finalize_chat(context, context_id, message, response)

            return ChatResponse(
                response=self._extract_response_text(response.content),
                context_id=meta["context_id"],
                input_tokens=meta["input_tokens"],
                output_tokens=meta["output_tokens"],
                total_tokens=meta["total_tokens"],
                cached_tokens=meta["cached_tokens"],
            )

        except Exception as e:
            logger.error(f"Chat API error: {e}")
            raise

    async def chat_stream(
        self,
        message: str,
        context_id: str | None = None,
        device_ids: list[str] | None = None,
        group_ids: list[str] | None = None,
        disconnect_check: Callable[[], Awaitable[bool]] | None = None,
        user_id: str = "",
    ):
        """
        Streaming chat — yields dicts with event type and data.

        Args:
            disconnect_check: Optional async callable (e.g. request.is_disconnected)
                that returns True when the client has disconnected. When detected,
                the Anthropic stream is closed immediately to stop token generation
                and avoid wasted API cost.

        Yields:
            {"event": "text_delta", "data": {"text": "..."}}
            {"event": "message_complete", "data": {...}}
            {"event": "error", "data": {"message": "..."}}
        """
        try:
            system_content, messages, context, context_id = await self._prepare_full_chat(
                message, context_id, device_ids, group_ids, user_id=user_id,
            )
        except ValueError as e:
            yield {"event": "error", "data": {"message": str(e)}}
            return

        try:
            async with self.client.messages.stream(
                model=self.model,
                max_tokens=NON_AGENT_CHAT_MAX_TOKENS,
                system=system_content,
                messages=messages,
            ) as stream:
                async for text in stream.text_stream:
                    # Check client disconnect before yielding each chunk.
                    # On disconnect, exit the async with block — this triggers
                    # stream cleanup and stops Anthropic token generation.
                    if disconnect_check and await disconnect_check():
                        logger.info("Client disconnected, closing Anthropic stream")
                        return

                    yield {"event": "text_delta", "data": {"text": text}}

                response = await stream.get_final_message()

            meta = self._finalize_chat(context, context_id, message, response)
            yield {"event": "message_complete", "data": meta}

        except anthropic.RateLimitError as e:
            logger.warning(f"Rate limit hit during streaming: {e}")
            yield {
                "event": "error",
                "data": {"message": "API 速率限制，請稍後重試"},
            }
        except anthropic.APIConnectionError as e:
            logger.error(f"API connection error during streaming: {e}")
            yield {
                "event": "error",
                "data": {"message": "無法連線至 AI 服務，請檢查網路連線"},
            }
        except Exception as e:
            logger.error(f"Streaming chat error: {e}")
            yield {"event": "error", "data": {"message": str(e)}}

    async def compress_context(
        self,
        context_id: str,
        keep_recent: int = 2,
        user_id: str = "",
    ) -> CompressContextResponse:
        """Compress conversation history AND device configs to save context space"""
        context = self._require_context_owner(context_id, user_id)
        messages = context["messages"]

        tokens_before = context["token_count"] + self._estimate_tokens(
            "\n".join(m["content"] for m in messages)
        )

        # If few messages but context is full, compress the configs instead
        if len(messages) < 4:
            # Compress device configs
            logger.info("Compressing device configurations...")
            compressed_configs = await self._compress_configs(context)

            if compressed_configs:
                # Update context with compressed configs
                context["configs"] = compressed_configs
                context["context_content"] = self._build_context_content(
                    context["devices"], compressed_configs
                )
                new_token_count = self._estimate_tokens(context["context_content"])
                tokens_saved = context["token_count"] - new_token_count
                context["token_count"] = new_token_count

                return CompressContextResponse(
                    success=True,
                    summary=f"Compressed {len(context['devices'])} device configs.",
                    tokens_before=tokens_before,
                    tokens_after=new_token_count,
                    tokens_saved=tokens_saved,
                )
            else:
                return CompressContextResponse(
                    success=True,
                    summary="Configs are already compressed or cannot be compressed further.",
                    tokens_before=tokens_before,
                    tokens_after=tokens_before,
                    tokens_saved=0,
                )

        # Calculate messages to compress (keep the most recent exchanges)
        keep_count = keep_recent * 2  # Each exchange = 1 user + 1 assistant
        if keep_count > 0 and len(messages) > keep_count:
            messages_to_compress = messages[:-keep_count]
        else:
            messages_to_compress = []

        # If no messages to compress, try compressing configs instead
        if not messages_to_compress:
            logger.info("Not enough messages to compress, trying to compress configs instead...")
            compressed_configs = await self._compress_configs(context)

            if compressed_configs:
                context["configs"] = compressed_configs
                context["context_content"] = self._build_context_content(
                    context["devices"], compressed_configs
                )
                new_token_count = self._estimate_tokens(context["context_content"])
                tokens_saved = context["token_count"] - new_token_count
                context["token_count"] = new_token_count

                return CompressContextResponse(
                    success=True,
                    summary=f"Compressed {len(context['devices'])} device configs.",
                    tokens_before=tokens_before,
                    tokens_after=new_token_count + self._estimate_tokens(
                        "\n".join(m["content"] for m in messages)
                    ),
                    tokens_saved=tokens_saved,
                )
            else:
                return CompressContextResponse(
                    success=True,
                    summary="Nothing to compress. Configs already compressed, history minimal.",
                    tokens_before=tokens_before,
                    tokens_after=tokens_before,
                    tokens_saved=0,
                )

        # Calculate tokens for messages to compress
        messages_tokens_before = self._estimate_tokens(
            "\n".join(m["content"] for m in messages_to_compress)
        )

        # Ask Claude to summarize the conversation history
        conversation_text = "\n".join(f'{m["role"]}: {m["content"]}' for m in messages_to_compress)
        summary_prompt = f"""\
Please summarize the following conversation history concisely, \
preserving key technical details and conclusions:

{conversation_text}

Provide a summary that captures:
1. Main topics discussed
2. Key findings about the network configuration
3. Important recommendations made
4. Any unresolved issues"""

        try:
            # 使用 Opus 4.5 進行壓縮（目前環境不支援 Sonnet 4.6）
            response = await self.client.messages.create(
                model=settings.anthropic_model_fast,
                max_tokens=1024,
                messages=[{"role": "user", "content": summary_prompt}],
            )

            summary = self._extract_response_text(response.content)

            # Replace old messages with summary + recent messages
            recent_messages = messages[-keep_count:] if keep_count > 0 else []
            context["messages"] = [
                {"role": "system", "content": f"Previous conversation summary: {summary}"}
            ] + recent_messages

            tokens_after = self._estimate_tokens(summary)
            tokens_saved = messages_tokens_before - tokens_after

            return CompressContextResponse(
                success=True,
                summary=summary,
                tokens_before=tokens_before,
                tokens_after=tokens_before - tokens_saved,
                tokens_saved=tokens_saved,
            )

        except Exception as e:
            logger.error(f"Failed to compress context: {e}")
            raise

    async def count_tokens(
        self,
        content: str,
        include_system_prompt: bool = True,
    ) -> TokenCountResponse:
        """Count tokens for given content"""
        total_content = content
        if include_system_prompt:
            total_content = NETWORK_OPS_SYSTEM_PROMPT + "\n" + content

        tokens = self._estimate_tokens(total_content)
        percentage = (tokens / MAX_CONTEXT_TOKENS) * 100

        return TokenCountResponse(
            tokens=tokens,
            max_tokens=MAX_CONTEXT_TOKENS,
            percentage=percentage,
        )

    async def get_context_status(
        self,
        context_id: str | None = None,
        user_id: str = "",
    ) -> ContextStatusResponse:
        """Get current context status"""
        if not context_id or context_id not in self._contexts:
            return ContextStatusResponse(
                context_id=None,
                is_active=False,
                device_count=0,
                used_tokens=0,
                cached_tokens=0,
                max_tokens=MAX_CONTEXT_TOKENS,
                percentage=0,
                can_continue=False,
                message="No active context",
            )

        context = self._require_context_owner(context_id, user_id)

        # Calculate total tokens
        message_tokens = self._estimate_tokens(
            "\n".join(m["content"] for m in context["messages"])
        )
        total_tokens = context["token_count"] + message_tokens
        percentage = (total_tokens / MAX_CONTEXT_TOKENS) * 100
        can_continue = percentage < 95

        return ContextStatusResponse(
            context_id=context_id,
            is_active=True,
            device_count=len(context["devices"]),
            used_tokens=total_tokens,
            cached_tokens=context["token_count"],
            max_tokens=MAX_CONTEXT_TOKENS,
            percentage=percentage,
            can_continue=can_continue,
            message="Context active" if can_continue else "Context nearly full",
        )

    def clear_context(self, context_id: str, user_id: str = "") -> bool:
        """Clear a context from memory"""
        self._require_context_owner(context_id, user_id)
        del self._contexts[context_id]
        return True

    # ==================== RAG Mode Methods ====================

    async def chat_with_rag(
        self,
        message: str,
        device_ids: list[str] | None = None,
        group_ids: list[str] | None = None,
        context_id: str | None = None,
        max_chunks: int = 50,
        max_context_tokens: int = 30000,
        user_id: str = "",
    ) -> ChatResponse:
        """使用 RAG 進行對話"""
        system_content, messages, context, context_id = await self._prepare_rag_chat(
            message, device_ids, group_ids, context_id, max_chunks, max_context_tokens,
            user_id=user_id,
        )

        try:
            async with self.client.messages.stream(
                model=self.model,
                max_tokens=NON_AGENT_CHAT_MAX_TOKENS,
                system=system_content,
                messages=messages,
            ) as stream:
                response = await stream.get_final_message()

            meta = self._finalize_chat(context, context_id, message, response)

            logger.info(
                f"RAG chat 完成: input={meta['input_tokens']}, output={meta['output_tokens']}, "
                f"context=~{meta['cached_tokens']} tokens"
            )

            return ChatResponse(
                response=self._extract_response_text(response.content),
                context_id=meta["context_id"],
                input_tokens=meta["input_tokens"],
                output_tokens=meta["output_tokens"],
                total_tokens=meta["total_tokens"],
                cached_tokens=meta["cached_tokens"],
            )

        except Exception as e:
            logger.error(f"RAG Chat API error: {e}")
            raise

    async def chat_with_rag_stream(
        self,
        message: str,
        device_ids: list[str] | None = None,
        group_ids: list[str] | None = None,
        context_id: str | None = None,
        max_chunks: int = 50,
        max_context_tokens: int = 30000,
        disconnect_check: Callable[[], Awaitable[bool]] | None = None,
        user_id: str = "",
    ):
        """
        RAG streaming chat — yields dicts with event type and data.

        Args:
            disconnect_check: Optional async callable (e.g. request.is_disconnected)
                that returns True when the client has disconnected.
        """
        try:
            system_content, messages, context, context_id = await self._prepare_rag_chat(
                message, device_ids, group_ids, context_id, max_chunks, max_context_tokens,
                user_id=user_id,
            )
        except ValueError as e:
            yield {"event": "error", "data": {"message": str(e)}}
            return

        try:
            async with self.client.messages.stream(
                model=self.model,
                max_tokens=NON_AGENT_CHAT_MAX_TOKENS,
                system=system_content,
                messages=messages,
            ) as stream:
                async for text in stream.text_stream:
                    if disconnect_check and await disconnect_check():
                        logger.info("Client disconnected, closing Anthropic RAG stream")
                        return

                    yield {"event": "text_delta", "data": {"text": text}}

                response = await stream.get_final_message()

            meta = self._finalize_chat(context, context_id, message, response)
            yield {"event": "message_complete", "data": meta}

        except anthropic.RateLimitError as e:
            logger.warning(f"Rate limit hit during RAG streaming: {e}")
            yield {
                "event": "error",
                "data": {"message": "API 速率限制，請稍後重試"},
            }
        except anthropic.APIConnectionError as e:
            logger.error(f"API connection error during RAG streaming: {e}")
            yield {
                "event": "error",
                "data": {"message": "無法連線至 AI 服務，請檢查網路連線"},
            }
        except Exception as e:
            logger.error(f"RAG streaming chat error: {e}")
            yield {"event": "error", "data": {"message": str(e)}}

    async def load_device_context_rag(
        self,
        device_ids: list[str],
        group_ids: list[str],
        query_hint: str | None = None,
        user_id: str = "",
    ) -> LoadContextResponse:
        """
        RAG 模式載入設備 context

        不載入完整配置，而是根據 query_hint 預先檢索相關片段，
        或僅載入設備摘要資訊。

        Args:
            device_ids: 設備 ID 列表
            group_ids: 群組 ID 列表
            query_hint: 查詢提示 (可選，用於預先檢索相關配置)

        Returns:
            LoadContextResponse
        """
        try:
            # Resolve all device IDs
            all_device_ids = await self._resolve_device_ids(device_ids, group_ids)

            if not all_device_ids:
                return LoadContextResponse(
                    success=False,
                    devices=[],
                    total_tokens=0,
                    cached_tokens=0,
                    message="No devices selected",
                )

            # Get device info
            result = await self.db.execute(
                select(Device).where(Device.id.in_(all_device_ids))
            )
            devices = result.scalars().all()

            device_infos = []
            for device in devices:
                device_infos.append({
                    "id": str(device.id),
                    "hostname": device.hostname,
                    "ip_address": str(device.ip_address) if device.ip_address else None,
                    "device_type": device.device_type,
                })

            # Check if devices have indexed chunks
            chunk_count = await self._count_device_chunks(all_device_ids)

            # Create RAG context
            context_id = str(uuid4())
            context_content = ""

            if query_hint and chunk_count > 0:
                # Pre-fetch relevant chunks based on query hint
                vector_service = VectorSearchService(self.db)
                context_content = await vector_service.build_rag_context(
                    query=query_hint,
                    device_ids=all_device_ids,
                    max_chunks=15,
                    max_tokens=20000,
                )

            token_count = self._estimate_tokens(context_content) if context_content else 0

            # Store context
            self._contexts[context_id] = {
                "id": context_id,
                "user_id": user_id,
                "created_at": datetime.now(UTC),
                "mode": "rag",
                "devices": device_infos,
                "device_ids": [str(d) for d in all_device_ids],
                "context_content": context_content,
                "token_count": token_count,
                "messages": [],
                "chunk_count": chunk_count,
            }

            message = f"RAG context ready for {len(devices)} device(s)"
            if chunk_count == 0:
                message += " (No indexed chunks found. Run backup to index configs.)"
            else:
                message += f" ({chunk_count} indexed chunks available)"

            return LoadContextResponse(
                success=True,
                context_id=context_id,
                devices=device_infos,
                total_tokens=token_count,
                cached_tokens=token_count,
                message=message,
            )

        except Exception as e:
            logger.error(f"Failed to load RAG context: {e}")
            return LoadContextResponse(
                success=False,
                devices=[],
                total_tokens=0,
                cached_tokens=0,
                message=f"Failed to load RAG context: {str(e)}",
            )

    async def _resolve_device_ids(
        self,
        device_ids: list[str] | None,
        group_ids: list[str] | None,
    ) -> list[UUID]:
        """解析設備 ID，包含從群組展開"""
        all_device_ids: set[UUID] = set()

        if device_ids:
            for did in device_ids:
                try:
                    all_device_ids.add(UUID(did))
                except ValueError:
                    logger.warning(f"Invalid device ID: {did}")

        if group_ids:
            valid_group_ids: set[UUID] = set()
            for gid in group_ids:
                try:
                    valid_group_ids.add(UUID(gid))
                except ValueError:
                    logger.warning(f"Invalid group ID: {gid}")

            if valid_group_ids:
                result = await self.db.execute(
                    select(DeviceGroup)
                    .options(selectinload(DeviceGroup.devices))
                    .where(DeviceGroup.id.in_(list(valid_group_ids)))
                )
                groups = result.scalars().all()
                for group in groups:
                    for device in group.devices:
                        all_device_ids.add(device.id)

        return list(all_device_ids)

    async def _count_device_chunks(self, device_ids: list[UUID]) -> int:
        """計算設備已索引的 chunks 數量"""
        from sqlalchemy import func

        result = await self.db.execute(
            select(func.count(ConfigChunk.id))
            .where(ConfigChunk.device_id.in_(device_ids))
            .where(ConfigChunk.embedding.isnot(None))
        )
        return result.scalar() or 0

    async def get_rag_status(
        self,
        device_ids: list[str] | None = None,
        group_ids: list[str] | None = None,
    ) -> dict:
        """
        取得 RAG 索引狀態

        Returns:
            包含索引狀態的字典
        """
        all_device_ids = await self._resolve_device_ids(device_ids, group_ids)

        if not all_device_ids:
            return {
                "total_devices": 0,
                "indexed_devices": 0,
                "total_chunks": 0,
                "ready_for_rag": False,
                "message": "No devices selected",
            }

        # Count indexed chunks
        chunk_count = await self._count_device_chunks(all_device_ids)

        # Count devices with chunks
        from sqlalchemy import func

        result = await self.db.execute(
            select(func.count(func.distinct(ConfigChunk.device_id)))
            .where(ConfigChunk.device_id.in_(all_device_ids))
            .where(ConfigChunk.embedding.isnot(None))
        )
        indexed_devices = result.scalar() or 0

        return {
            "total_devices": len(all_device_ids),
            "indexed_devices": indexed_devices,
            "total_chunks": chunk_count,
            "ready_for_rag": chunk_count > 0,
            "message": (
                f"{indexed_devices}/{len(all_device_ids)} devices indexed, "
                f"{chunk_count} chunks available"
            ),
        }
