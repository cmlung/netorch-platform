"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  aiApi,
  type AgentRunResult,
  type AgentStartResponse,
  type Attachment,
} from "@/lib/api/ai";
import {
  createAgentWebSocket,
  WebSocketClient,
  WebSocketStatus,
} from "@/lib/websocket";

export interface AgentProgress {
  type: "thinking" | "text_delta" | "tool_start" | "tool_complete" | "complete";
  data: Record<string, unknown>;
}

export interface AgentToolCallInfo {
  tool_use_id: string;
  tool_name: string;
  duration_ms?: number;
}

export type AgentSegment =
  | { type: "text"; content: string }
  | { type: "tool_calls"; calls: AgentToolCallInfo[] };

export type AgentPart =
  | { type: "text"; content: string; isStreaming?: boolean }
  | { type: "tool_calls"; calls: AgentToolCallInfo[] };

const POLL_INTERVAL_MS = 3000;
const POLL_MAX_ATTEMPTS = 200; // 3s x 200 = 10 min max

function makeTerminalResult(
  runId: string,
  resultStatus: AgentRunResult["status"],
  response: string,
  contextId: string,
): AgentRunResult {
  return {
    run_id: runId,
    status: resultStatus,
    response,
    context_id: contextId,
    input_tokens: 0,
    output_tokens: 0,
    total_tokens: 0,
    current_context_tokens: 0,
    tool_calls: [],
    loop_iterations: 0,
  };
}

export function useAgentChat() {
  const [isLoading, setIsLoading] = useState(false);
  const [isCancelling, setIsCancelling] = useState(false);
  const [progress, setProgress] = useState<AgentProgress[]>([]);
  const [result, setResult] = useState<AgentRunResult | null>(null);
  const [contextId, setContextId] = useState<string | null>(null);
  // Streaming text accumulated from text_delta events — resets each iteration
  const [streamingText, setStreamingText] = useState("");
  const streamingTextRef = useRef("");
  const [segments, setSegments] = useState<AgentSegment[]>([]);
  const [pendingToolCallsSnapshot, setPendingToolCallsSnapshot] = useState<AgentToolCallInfo[]>([]);

  const wsRef = useRef<WebSocketClient | null>(null);
  const runIdRef = useRef<string | null>(null);
  const pendingToolCallsRef = useRef<AgentToolCallInfo[]>([]);
  const pollTimerRef = useRef<NodeJS.Timeout | null>(null);
  const fallbackTimerRef = useRef<NodeJS.Timeout | null>(null);

  // Derived: combine finalized segments + live streaming text + pending completed tools.
  // This is the single chronological rendering source for AgentToolBlock.
  // Only reads state (not refs) during render — React Compiler compatible.
  const parts: AgentPart[] = [...segments];
  if (streamingText) {
    parts.push({ type: "text", content: streamingText, isStreaming: true });
  }
  if (pendingToolCallsSnapshot.length > 0) {
    parts.push({ type: "tool_calls", calls: pendingToolCallsSnapshot });
  }

  // Cleanup on unmount：關閉 WebSocket 連線並清除 polling timer，
  // 避免元件卸載後繼續更新已 unmount 的 state。
  useEffect(() => {
    return () => {
      wsRef.current?.disconnect();
      if (pollTimerRef.current) clearTimeout(pollTimerRef.current);
      if (fallbackTimerRef.current) clearTimeout(fallbackTimerRef.current);
    };
  }, []);

  const flushSegments = useCallback(() => {
    const newSegs: AgentSegment[] = [];
    if (streamingTextRef.current) {
      newSegs.push({ type: "text", content: streamingTextRef.current });
      streamingTextRef.current = "";
    }
    const pendingCalls = pendingToolCallsRef.current;
    if (pendingCalls.length > 0) {
      newSegs.push({ type: "tool_calls", calls: [...pendingCalls] });
      pendingToolCallsRef.current = [];
      setPendingToolCallsSnapshot([]);
    }
    if (newSegs.length > 0) {
      setSegments((prev) => [...prev, ...newSegs]);
    }
    setStreamingText("");
  }, []);

  /** Poll GET /ai/agent/run/{run_id} until result available */
  const startPolling = useCallback((runId: string) => {
    let attempts = 0;
    const poll = async () => {
      attempts++;
      try {
        const data = await aiApi.getAgentResult(runId);
        flushSegments();
        setIsCancelling(false);
        setResult(data);
        setIsLoading(false);
        return;
      } catch (err: unknown) {
        const status =
          err && typeof err === "object" && "response" in err
            ? (err as { response?: { status?: number } }).response?.status
            : undefined;

        if (status === 404 && attempts < POLL_MAX_ATTEMPTS) {
          pollTimerRef.current = setTimeout(poll, POLL_INTERVAL_MS);
        } else if (status === 404) {
          setResult(makeTerminalResult(
            runId, "failed",
            "Polling timeout — unable to retrieve agent result. Please try again.", "",
          ));
          setIsCancelling(false);
          setIsLoading(false);
        } else {
          const errMsg =
            status === 401 || status === 403
              ? "Authentication failed or access denied. Please log in again."
              : `Agent query failed (HTTP ${status ?? "unknown"})`;
          setResult(makeTerminalResult(runId, "failed", errMsg, ""));
          setIsCancelling(false);
          setIsLoading(false);
        }
      }
    };
    pollTimerRef.current = setTimeout(poll, POLL_INTERVAL_MS);
  }, [flushSegments]);

  const stopPolling = useCallback(() => {
    if (pollTimerRef.current) {
      clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    if (fallbackTimerRef.current) {
      clearTimeout(fallbackTimerRef.current);
      fallbackTimerRef.current = null;
    }
  }, []);

  const sendMessage = useCallback(
    async (message: string, attachments?: Attachment[]) => {
      setIsLoading(true);
      setIsCancelling(false);
      setProgress([]);
      setResult(null);
      setStreamingText("");
      streamingTextRef.current = "";
      setSegments([]);
      pendingToolCallsRef.current = [];
      setPendingToolCallsSnapshot([]);
      stopPolling();
      wsRef.current?.disconnect();

      try {
        // 1. Start agent task (non-blocking)
        const startResp: AgentStartResponse = await aiApi.startAgentChat({
          message,
          context_id: contextId || undefined,
          attachments: attachments && attachments.length > 0 ? attachments : undefined,
        });
        setContextId(startResp.context_id);
        runIdRef.current = startResp.run_id;

        // 2. Subscribe to WebSocket for real-time progress
        let wsReceivedComplete = false;
        let fallbackArmed = false;

        const WS_FALLBACK_BUFFER_MS = 5_000;

        const ws = createAgentWebSocket(startResp.run_id, {
          onOpen: () => {
            if (fallbackTimerRef.current) {
              clearTimeout(fallbackTimerRef.current);
              fallbackTimerRef.current = null;
            }
            fallbackArmed = false;
          },
          onClose: () => {
            if (!wsReceivedComplete && !fallbackArmed) {
              fallbackArmed = true;
              fallbackTimerRef.current = setTimeout(() => {
                if (!wsReceivedComplete && ws.getStatus() === WebSocketStatus.DISCONNECTED) {
                  startPolling(startResp.run_id);
                }
              }, WS_FALLBACK_BUFFER_MS);
            }
          },
        });
        wsRef.current = ws;

        ws.on<AgentProgress["data"]>("thinking", (data) => {
          flushSegments();
          setProgress((prev) => [...prev, { type: "thinking", data }]);
        });
        ws.on<{ text: string; iteration: number }>("text_delta", (data) => {
          streamingTextRef.current += data.text;
          setStreamingText(streamingTextRef.current);
        });
        ws.on<AgentProgress["data"]>("tool_start", (data) => {
          setProgress((prev) => [...prev, { type: "tool_start", data }]);
        });
        ws.on<AgentProgress["data"]>("tool_complete", (data) => {
          setProgress((prev) => [...prev, { type: "tool_complete", data }]);
          const d = data as Record<string, unknown>;
          const newCall: AgentToolCallInfo = {
            tool_use_id: String(d.tool_use_id ?? ""),
            tool_name: String(d.tool_name ?? ""),
            duration_ms: typeof d.duration_ms === "number" ? d.duration_ms : undefined,
          };
          pendingToolCallsRef.current.push(newCall);
          setPendingToolCallsSnapshot([...pendingToolCallsRef.current]);
        });
        ws.on<AgentRunResult>("complete", (data) => {
          wsReceivedComplete = true;
          stopPolling();
          flushSegments();
          setIsCancelling(false);
          setResult(data);
          setIsLoading(false);
          ws.disconnect();
        });

        ws.connect();
      } catch (err) {
        setIsLoading(false);
        throw err;
      }
    },
    [contextId, stopPolling, startPolling, flushSegments],
  );

  const reset = useCallback(() => {
    wsRef.current?.disconnect();
    stopPolling();
    runIdRef.current = null;
    setIsLoading(false);
    setIsCancelling(false);
    setProgress([]);
    setResult(null);
    setContextId(null);
    setStreamingText("");
    streamingTextRef.current = "";
    setSegments([]);
    pendingToolCallsRef.current = [];
    setPendingToolCallsSnapshot([]);
  }, [stopPolling]);

  const stop = useCallback(async () => {
    wsRef.current?.disconnect();
    stopPolling();

    const runId = runIdRef.current;
    if (!runId) {
      flushSegments();
      setIsLoading(false);
      setIsCancelling(false);
      return;
    }

    setIsCancelling(true);
    setIsLoading(true);

    try {
      const resp = await aiApi.cancelAgentRun(runId);
      if (resp.message?.includes("already completed")) {
        // Backend says the run had already finished — fetch the real result.
        try {
          const real = await aiApi.getAgentResult(runId);
          setResult(real);
        } catch {
          setResult(makeTerminalResult(
            runId, "failed",
            "Agent run already completed, but the final result could not be retrieved.",
            contextId ?? "",
          ));
        }
      } else {
        setResult(makeTerminalResult(
          runId, "cancelled",
          "Agent execution was cancelled by user.",
          contextId ?? "",
        ));
      }
      runIdRef.current = null;
    } catch {
      // Cancel request failed — backend task may still be running.
      flushSegments();
      setResult(null);
      setIsCancelling(false);
      setIsLoading(true);
      // Keep runIdRef so user can retry cancel.
      // Fall back to polling to eventually get the real result.
      startPolling(runId);
      return;
    }

    flushSegments();
    setIsCancelling(false);
    setIsLoading(false);
  }, [stopPolling, startPolling, contextId, flushSegments]);

  return {
    sendMessage,
    stop,
    reset,
    isLoading,
    isCancelling,
    progress,
    result,
    contextId,
    streamingText,
    segments,
    parts,
  };
}
