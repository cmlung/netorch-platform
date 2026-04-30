"""Shared Redis key prefixes and TTL constants for agent state.

Single source of truth for all agent-related Redis keys. Other modules should
import from here rather than defining their own prefixes.
"""

# ── Key prefixes ─────────────────────────────────────────────────────
AGENT_RUN_PREFIX = "agent:run:"
AGENT_CANCELLED_PREFIX = "agent:cancelled:"
AGENT_CONTEXT_PREFIX = "agent:ctx:"
AGENT_CONTEXT_REVISION_PREFIX = "agent:ctx_rev:"
AGENT_ACTIVE_RUN_PREFIX = "agent:active_run:"
AGENT_OWNER_PREFIX = "agent:owner:"
AGENT_CONTEXT_MAPPING_PREFIX = "agent:context:"
AGENT_CELERY_TASK_PREFIX = "agent:celery_task:"

# ── TTL (seconds) ────────────────────────────────────────────────────
# Default TTL: 2 hours (agent conversations are short-lived)
AGENT_CONTEXT_TTL_SECONDS = 7200
AGENT_RUN_TTL_SECONDS = 7200
AGENT_OWNER_TTL_SECONDS = 7200
