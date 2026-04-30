"""Shared helpers for agent context compaction and token estimation."""

from __future__ import annotations

import json

# Compaction only triggers when last API call's input_tokens exceeds this.
# Below this threshold, full history is preserved for maximum context quality.
# Anthropic's clear_tool_uses_20250919 default is 100K (designed for 200K
# context window models, i.e. 50% of capacity).  We use 200K because:
# - Opus 4.6 has a 1M context window; 100K = only 10% utilisation, too early.
# - 200K sits at the Bedrock long-context pricing cliff (>200K = 2× input cost),
#   so compacting here avoids sustained high-cost operation.
# - 200K / 800K operational guard = 25%, giving ample headroom before warnings.
COMPACT_TRIGGER_TOKENS = 200_000

# How many recent tool-result messages to keep intact (not summarize).
# Matches Anthropic's clear_tool_uses_20250919 default keep value (3 tool uses).
# NOTE: The HTTP manual-compression endpoint uses a separate default
# (DEFAULT_KEEP_RECENT_CONTEXT_EXCHANGES = 2 in schemas/ai.py) because
# user-initiated compression is intentionally more aggressive than the
# automatic in-loop compaction here.
KEEP_RECENT_TOOLS = 3

# Max chars for summarized tool results (~200 tokens at 4 chars/token).
SUMMARY_MAX_CHARS = 800

# Rough token estimation ratio (1 token ≈ 4 chars for English/JSON).
# Known limitation: this underestimates token usage for CJK-heavy text because
# those languages often tokenize closer to 1-2 chars/token. We currently use
# this only as a cheap local heuristic for compaction/gauge estimates, not as a
# hard safety boundary.
CHARS_PER_TOKEN = 4


def estimate_tokens(text: str) -> int:
    """Rough local token estimate (no API call). Conservative for English/JSON."""
    return len(text) // CHARS_PER_TOKEN + 1


def summarize_json_dict(data: dict) -> str | None:
    """Summarize known JSON tool result structures. Returns None if unrecognized."""
    host = data.get("hostname") or data.get("device")

    if "results" in data and isinstance(data["results"], list) and "total" in data:
        results = data["results"]
        preview = results[:3]
        summary = {
            "total": data["total"],
            "has_more": data.get("has_more", False),
            "results_preview": preview,
        }
        if len(results) > 3:
            summary["_note"] = f"Showing 3 of {len(results)} returned items"
        result = json.dumps(summary, default=str)
        if len(result) <= SUMMARY_MAX_CHARS * 2:
            return result
        return result[:SUMMARY_MAX_CHARS] + "..."

    if "output" in data and host:
        output = str(data["output"])
        if len(output) > SUMMARY_MAX_CHARS:
            output = (
                output[: SUMMARY_MAX_CHARS // 2]
                + f"\n... [{len(output)} chars total] ...\n"
                + output[-200:]
            )
        summary = {
            "hostname": host,
            "command": data.get("command", ""),
            "output": output,
        }
        return json.dumps(summary, default=str)

    if "config" in data and host:
        config = str(data["config"])
        if len(config) > SUMMARY_MAX_CHARS:
            config = config[:SUMMARY_MAX_CHARS] + f"... [{len(config)} chars total]"
        summary = {
            "hostname": host,
            "cached_at": data.get("cached_at", ""),
            "config": config,
        }
        return json.dumps(summary, default=str)

    return None


def summarize_tool_result(content: str) -> str:
    """Summarize a tool result, preserving structure for JSON payloads."""
    if len(content) <= SUMMARY_MAX_CHARS:
        return content

    original_tokens = estimate_tokens(content)

    try:
        data = json.loads(content)
        if isinstance(data, dict):
            summary = summarize_json_dict(data)
            if summary is not None:
                return summary
    except (json.JSONDecodeError, TypeError):
        pass

    head = SUMMARY_MAX_CHARS // 2
    tail = 200
    return (
        content[:head]
        + f"\n... [~{original_tokens} tokens total, summarized in history] ...\n"
        + content[-tail:]
    )


def has_compactable_history(
    messages: list[dict],
    *,
    keep_recent_tools: int = KEEP_RECENT_TOOLS,
) -> bool:
    """Return True when older tool results can still be compacted."""
    tool_result_messages = [
        message
        for message in messages
        if (
            message.get("role") == "user"
            and isinstance(message.get("content"), list)
            and any(
                isinstance(block, dict) and block.get("type") == "tool_result"
                for block in message["content"]
            )
        )
    ]
    if len(tool_result_messages) <= keep_recent_tools:
        return False

    for message in tool_result_messages[:-keep_recent_tools]:
        for block in message["content"]:
            if (
                isinstance(block, dict)
                and block.get("type") == "tool_result"
                and isinstance(block.get("content"), str)
                and len(block["content"]) > SUMMARY_MAX_CHARS
            ):
                return True
    return False


def compact_history(
    messages: list[dict],
    current_turn_start: int,
    *,
    keep_recent_tools: int = KEEP_RECENT_TOOLS,
) -> list[dict]:
    """Compact old tool results using token-aware, structure-preserving strategy."""
    old_tool_indices = []
    for i in range(min(current_turn_start, len(messages))):
        msg = messages[i]
        if (
            msg.get("role") == "user"
            and isinstance(msg.get("content"), list)
            and any(
                isinstance(block, dict) and block.get("type") == "tool_result"
                for block in msg["content"]
            )
        ):
            old_tool_indices.append(i)

    if len(old_tool_indices) > keep_recent_tools:
        indices_to_compact = set(old_tool_indices[:-keep_recent_tools])
    else:
        indices_to_compact = set()

    compacted: list[dict] = []
    for i, msg in enumerate(messages):
        if i >= current_turn_start:
            compacted.append(msg)
        elif i in indices_to_compact:
            new_content = []
            for block in msg["content"]:
                if (
                    isinstance(block, dict)
                    and block.get("type") == "tool_result"
                    and isinstance(block.get("content"), str)
                    and len(block["content"]) > SUMMARY_MAX_CHARS
                ):
                    new_content.append({
                        **block,
                        "content": summarize_tool_result(block["content"]),
                    })
                else:
                    new_content.append(block)
            compacted.append({"role": "user", "content": new_content})
        else:
            compacted.append(msg)

    return compacted


# ── L2: Clear old tool results on context reload ────────────────────────
# Modeled after Anthropic's server-side clear_tool_uses_20250919 strategy.
# Bedrock gateway silently ignores context_management, so we do it client-side.
# Unlike compact_history() which summarizes (preserving JSON structure),
# this replaces old tool_result content with a short placeholder because
# Claude has already processed these results in prior turns.

CLEAR_KEEP_RECENT_TOOLS = 5


def clear_old_tool_results(
    messages: list[dict],
    *,
    keep_recent: int = CLEAR_KEEP_RECENT_TOOLS,
) -> list[dict]:
    """Clear old tool_result content from loaded history.

    Finds all user messages containing tool_result blocks, keeps the most
    recent ``keep_recent`` intact, and replaces older large results with
    a ``[Cleared: N chars]`` placeholder.

    Returns a new list; the original messages are not mutated.
    """
    tool_result_indices: list[int] = []
    for i, msg in enumerate(messages):
        if (
            msg.get("role") == "user"
            and isinstance(msg.get("content"), list)
            and any(
                isinstance(block, dict) and block.get("type") == "tool_result"
                for block in msg["content"]
            )
        ):
            tool_result_indices.append(i)

    if len(tool_result_indices) <= keep_recent:
        return list(messages)

    # keep_recent=0 means "clear all"; [:-0] would be [:0] (empty) in Python.
    if keep_recent == 0:
        indices_to_clear = set(tool_result_indices)
    else:
        indices_to_clear = set(tool_result_indices[:-keep_recent])

    result: list[dict] = []
    for i, msg in enumerate(messages):
        if i not in indices_to_clear:
            result.append(msg)
            continue

        new_content = []
        for block in msg["content"]:
            if not isinstance(block, dict) or block.get("type") != "tool_result":
                new_content.append(block)
                continue

            content = block.get("content")
            if isinstance(content, str) and len(content) > SUMMARY_MAX_CHARS:
                new_content.append({
                    **block,
                    "content": f"[Cleared: {len(content)} chars]",
                })
            elif isinstance(content, list):
                # Robustness only: tool_result content itself may be list-shaped.
                # This branch is not for user-authored attachments.
                content_str = json.dumps(content, ensure_ascii=False, default=str)
                if len(content_str) > SUMMARY_MAX_CHARS:
                    new_content.append({
                        **block,
                        "content": f"[Cleared: {len(content)} blocks, ~{len(content_str)} chars]",
                    })
                else:
                    new_content.append(block)
            else:
                new_content.append(block)
        result.append({"role": "user", "content": new_content})

    return result


# ── L2b: Clear old user attachment blocks on context reload ────────────
# Separate from tool_result clearing to keep single responsibility.
# Clears old image blocks and [Attachment: ...] text blocks from history,
# preserving the user's original prompt text.

ATTACHMENT_TEXT_PREFIX = "[Attachment: "
ATTACHMENT_CLEAR_KEEP_RECENT = 1


def _is_attachment_text_block(block: dict) -> bool:
    """Check if a content block is a text-format attachment with boundary markers."""
    return (
        isinstance(block, dict)
        and block.get("type") == "text"
        and isinstance(block.get("text"), str)
        and block["text"].startswith(ATTACHMENT_TEXT_PREFIX)
    )


def clear_old_user_attachment_blocks(
    messages: list[dict],
    *,
    keep_recent: int = ATTACHMENT_CLEAR_KEEP_RECENT,
) -> list[dict]:
    """Clear old user attachment blocks (images + text attachments) from history.

    Finds user messages containing image blocks or [Attachment:] text blocks,
    keeps the most recent ``keep_recent`` intact, and clears older ones:
    - image blocks are removed entirely
    - [Attachment: ...] text blocks are removed
    - Regular text blocks (user prompt) are preserved
    - A ``[Attachments cleared: N block(s)]`` placeholder is inserted

    Returns a new list; the original messages are not mutated.
    """
    attachment_message_indices = []
    for idx, message in enumerate(messages):
        content = message.get("content")
        if (
            message.get("role") == "user"
            and isinstance(content, list)
            and any(
                isinstance(block, dict)
                and (block.get("type") == "image" or _is_attachment_text_block(block))
                for block in content
            )
        ):
            attachment_message_indices.append(idx)

    if len(attachment_message_indices) <= keep_recent:
        return list(messages)

    if keep_recent == 0:
        indices_to_clear = set(attachment_message_indices)
    else:
        indices_to_clear = set(attachment_message_indices[:-keep_recent])
    result: list[dict] = []
    for idx, message in enumerate(messages):
        if idx not in indices_to_clear:
            result.append(message)
            continue

        kept_blocks: list[dict] = []
        removed = 0
        for block in message["content"]:
            if isinstance(block, dict) and block.get("type") == "image":
                removed += 1
                continue
            if _is_attachment_text_block(block):
                removed += 1
                continue
            kept_blocks.append(block)

        if removed:
            kept_blocks.insert(0, {
                "type": "text",
                "text": f"[Attachments cleared: {removed} block(s)]",
            })
        result.append({"role": "user", "content": kept_blocks})
    return result
