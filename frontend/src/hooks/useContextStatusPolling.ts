import { useCallback, useEffect, useRef, useState } from "react";

import { aiApi, type AgentRunResult } from "@/lib/api/ai";

type ContextStatusMode = "rag" | "full" | "agent";

interface UseContextStatusPollingOptions {
  aiMode: ContextStatusMode;
  contextId: string | null;
  agentContextId: string | null;
  contextLoaded: boolean;
  agentResult: Pick<AgentRunResult, "run_id" | "current_context_tokens"> | null;
  onUsedTokensChange: (value: number) => void;
  onCachedTokensChange: (value: number) => void;
  onAgentContextInvalid?: () => void;
}

export function useContextStatusPolling({
  aiMode,
  contextId,
  agentContextId,
  contextLoaded,
  agentResult,
  onUsedTokensChange,
  onCachedTokensChange,
  onAgentContextInvalid,
}: UseContextStatusPollingOptions) {
  const [maxContextTokens, setMaxContextTokens] = useState<number | null>(null);
  const [agentCanCompress, setAgentCanCompress] = useState<boolean | null>(null);
  const agentRequestIdRef = useRef(0);
  const contextRequestIdRef = useRef(0);
  const onAgentContextInvalidRef = useRef(onAgentContextInvalid);

  useEffect(() => {
    onAgentContextInvalidRef.current = onAgentContextInvalid;
  }, [onAgentContextInvalid]);

  const clearContextStatus = useCallback(() => {
    agentRequestIdRef.current += 1;
    contextRequestIdRef.current += 1;
    setMaxContextTokens(null);
    setAgentCanCompress(null);
  }, []);

  const markAgentCompressionUnavailable = useCallback(() => {
    setAgentCanCompress(false);
  }, []);

  const refreshAgentContextStatus = useCallback(async (
    targetContextId?: string | null,
    options?: { syncTokens?: boolean },
  ) => {
    const activeContextId = targetContextId || agentContextId || contextId;
    if (aiMode !== "agent" || !activeContextId) {
      clearContextStatus();
      return;
    }
    const requestId = ++agentRequestIdRef.current;

    try {
      const status = await aiApi.getAgentContextStatus(activeContextId);
      if (requestId !== agentRequestIdRef.current) {
        return;
      }
      if (status.is_active === false) {
        onUsedTokensChange(0);
        setMaxContextTokens(null);
        setAgentCanCompress(null);
        onAgentContextInvalidRef.current?.();
        return;
      }
      if (options?.syncTokens !== false) {
        onUsedTokensChange(status.used_tokens);
      }
      setMaxContextTokens(status.max_tokens);
      setAgentCanCompress(status.can_compress);
    } catch {
      if (requestId !== agentRequestIdRef.current) {
        return;
      }
      console.debug("Failed to refresh agent context status", activeContextId);
      setAgentCanCompress(null);
      setMaxContextTokens(null);
    }
  }, [
    agentContextId,
    aiMode,
    clearContextStatus,
    contextId,
    onUsedTokensChange,
  ]);

  const refreshContextStatus = useCallback(async (
    targetContextId?: string | null,
  ) => {
    const activeContextId = targetContextId || contextId;
    if (aiMode === "agent" || !activeContextId || !contextLoaded) {
      contextRequestIdRef.current += 1;
      setMaxContextTokens(null);
      return;
    }
    const requestId = ++contextRequestIdRef.current;

    try {
      const status = await aiApi.getContextStatus(activeContextId);
      if (requestId !== contextRequestIdRef.current) {
        return;
      }
      onUsedTokensChange(status.used_tokens);
      onCachedTokensChange(status.cached_tokens);
      setMaxContextTokens(status.max_tokens);
    } catch {
      if (requestId !== contextRequestIdRef.current) {
        return;
      }
      console.debug("Failed to refresh context status", activeContextId);
      setMaxContextTokens(null);
    }
  }, [
    aiMode,
    contextId,
    contextLoaded,
    onCachedTokensChange,
    onUsedTokensChange,
  ]);

  useEffect(() => {
    if (aiMode !== "agent") {
      clearContextStatus();
      return;
    }

    const activeContextId = agentContextId || contextId;
    if (!activeContextId) {
      agentRequestIdRef.current += 1;
      setMaxContextTokens(null);
      setAgentCanCompress(null);
      return;
    }

    refreshAgentContextStatus(activeContextId, {
      syncTokens: !agentResult?.run_id || agentResult.current_context_tokens <= 0,
    }).catch(() => {});
  }, [
    agentContextId,
    agentResult?.current_context_tokens,
    agentResult?.run_id,
    aiMode,
    clearContextStatus,
    contextId,
    refreshAgentContextStatus,
  ]);

  useEffect(() => {
    if (aiMode === "agent") {
      return;
    }

    if (!contextLoaded || !contextId) {
      setMaxContextTokens(null);
      return;
    }

    refreshContextStatus(contextId).catch(() => {});
  }, [aiMode, contextId, contextLoaded, refreshContextStatus]);

  return {
    maxContextTokens,
    agentCanCompress,
    refreshAgentContextStatus,
    refreshContextStatus,
    clearContextStatus,
    markAgentCompressionUnavailable,
  };
}
