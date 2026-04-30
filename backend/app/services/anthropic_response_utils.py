"""Helpers for parsing Anthropic response content blocks."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any


def collect_text_blocks(content: Sequence[Any]) -> list[str]:
    """Collect text payloads from Anthropic content blocks in order."""
    text_blocks: list[str] = []
    for block in content:
        block_type = getattr(block, "type", None)
        text = getattr(block, "text", None)
        if not isinstance(text, str):
            continue

        # Some mocked or legacy blocks may omit `type`; treat them as text blocks.
        if isinstance(block_type, str) and block_type != "text":
            continue

        text_blocks.append(text)
    return text_blocks
