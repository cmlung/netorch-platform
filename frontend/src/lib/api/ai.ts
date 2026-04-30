/**
 * AI Assistant API client
 *
 * Provides methods for interacting with the AI assistant backend.
 */

import apiClient, { streamFetch } from "../api";
import { parseSSEEvents } from "./sse-parser";

export interface LoadContextRequest {
  device_ids: string[];
  group_ids: string[];
  use_rag?: boolean;
  query_hint?: string;
}

export interface LoadContextResponse {
  success: boolean;
  context_id: string | null;
  devices: Array<{
    id: string;
    hostname: string;
    ip_address: string | null;
    device_type: string;
  }>;
  total_tokens: number;
  cached_tokens: number;
  message: string;
  mode?: "full" | "rag";
  indexed_chunks?: number | null;
}

export interface ChatRequest {
  message: string;
  context_id?: string;
  device_ids?: string[];
  group_ids?: string[];
  use_rag?: boolean;
}

export interface ChatResponse {
  response: string;
  context_id: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cached_tokens: number;
}

export interface CompressContextRequest {
  context_id: string;
  keep_recent?: number;
}

export interface CompressContextResponse {
  success: boolean;
  summary: string;
  tokens_before: number;
  tokens_after: number;
  tokens_saved: number;
}

export interface ContextStatusResponse {
  context_id: string | null;
  is_active: boolean;
  device_count: number;
  used_tokens: number;
  cached_tokens: number;
  max_tokens: number;
  percentage: number;
  can_continue: boolean;
  message: string;
}

export interface TokenCountRequest {
  content: string;
  include_system_prompt?: boolean;
}

export interface TokenCountResponse {
  tokens: number;
  max_tokens: number;
  percentage: number;
}

export interface StreamCompleteData {
  context_id: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cached_tokens: number;
  stop_reason: string;
}

export type StreamEvent =
  | { event: "text_delta"; data: { text: string } }
  | { event: "message_complete"; data: StreamCompleteData }
  | { event: "error"; data: { message: string } };

export interface Attachment {
  type: "image" | "text_file";
  filename: string;
  media_type: string;
  data: string;
}

export interface AgentChatRequest {
  message: string;
  context_id?: string;
  attachments?: Attachment[];
}

export interface AgentStartResponse {
  run_id: string;
  context_id: string;
  message: string;
}

export interface ToolCallInfo {
  tool_name: string;
  tool_input: Record<string, unknown>;
  duration_ms: number | null;
}

export interface AgentRunResult {
  run_id: string;
  status: "completed" | "failed" | "cancelled" | "context_overflow" | "refusal" | "unexpected_stop";
  response: string;
  context_id: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  current_context_tokens: number;
  tool_calls: ToolCallInfo[];
  loop_iterations: number;
}

export interface AgentContextStatusResponse {
  context_id: string | null;
  is_active: boolean;
  used_tokens: number;
  max_tokens: number;
  percentage: number;
  can_continue: boolean;
  can_compress: boolean;
  message: string;
}

export const aiApi = {
  /**
   * Load device configurations into AI context
   * Uses extended timeout (5 minutes) since fetching configs from multiple devices takes time
   */
  loadContext: async (request: LoadContextRequest): Promise<LoadContextResponse> => {
    const response = await apiClient.post<LoadContextResponse>(
      "/ai/context/load",
      request,
      { timeout: 300000 } // 5 minutes timeout for fetching device configs
    );
    return response.data;
  },

  /**
   * Send a chat message to the AI assistant
   * Uses extended timeout (3 minutes) for LLM processing with large contexts
   */
  chat: async (request: ChatRequest): Promise<ChatResponse> => {
    const response = await apiClient.post<ChatResponse>(
      "/ai/chat",
      request,
      { timeout: 180000 } // 3 minutes timeout for LLM response
    );
    return response.data;
  },

  /**
   * Send a chat message and receive streaming SSE response.
   *
   * Uses streamFetch (shared auth transport) + ReadableStream.
   * Returns an AsyncGenerator that yields typed SSE events.
   */
  chatStream: async function* (
    request: ChatRequest,
    signal?: AbortSignal,
  ): AsyncGenerator<StreamEvent> {
    const response = await streamFetch("/ai/chat/stream", {
      method: "POST",
      body: JSON.stringify(request),
      signal,
    });

    if (!response.ok) {
      yield {
        event: "error",
        data: { message: `Stream failed: ${response.status} ${response.statusText}` },
      };
      return;
    }

    const contentType = response.headers.get("content-type") || "";
    if (!contentType.includes("text/event-stream")) {
      yield {
        event: "error",
        data: { message: `Expected text/event-stream but got: ${contentType}` },
      };
      return;
    }

    if (!response.body) {
      yield { event: "error", data: { message: "Response body is empty" } };
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let didComplete = false;

    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const { events, remaining } = parseSSEEvents(buffer);
        buffer = remaining;

        for (const event of events) {
          if (!event.data) continue;
          try {
            const data = JSON.parse(event.data);
            switch (event.event) {
              case "text_delta":
                yield { event: "text_delta", data: { text: data.text } };
                break;
              case "message_complete":
                didComplete = true;
                yield { event: "message_complete", data };
                break;
              case "error":
                yield {
                  event: "error",
                  data: { message: data.message || "Unknown streaming error" },
                };
                return;
            }
          } catch (e) {
            console.warn("SSE: skipping malformed JSON payload", e);
          }
        }
      }

      if (!didComplete) {
        yield {
          event: "error",
          data: { message: "Stream ended unexpectedly without completion signal" },
        };
      }
    } finally {
      reader.releaseLock();
    }
  },

  /**
   * Compress conversation context and device configs to save space
   * Uses extended timeout (5 minutes) for compressing multiple device configs
   */
  compressContext: async (
    request: CompressContextRequest
  ): Promise<CompressContextResponse> => {
    const response = await apiClient.post<CompressContextResponse>(
      "/ai/context/compress",
      request,
      { timeout: 300000 } // 5 minutes timeout for compressing multiple configs
    );
    return response.data;
  },

  /**
   * Compress Redis-backed agent conversation context
   */
  compressAgentContext: async (
    request: CompressContextRequest
  ): Promise<CompressContextResponse> => {
    const response = await apiClient.post<CompressContextResponse>(
      "/ai/agent/context/compress",
      request,
      { timeout: 300000 }
    );
    return response.data;
  },

  /**
   * Get current context status
   */
  getContextStatus: async (contextId?: string): Promise<ContextStatusResponse> => {
    const params = contextId ? { context_id: contextId } : {};
    const response = await apiClient.get<ContextStatusResponse>(
      "/ai/context/status",
      { params }
    );
    return response.data;
  },

  /**
   * Count tokens for given content
   */
  countTokens: async (request: TokenCountRequest): Promise<TokenCountResponse> => {
    const response = await apiClient.post<TokenCountResponse>(
      "/ai/tokens/count",
      request
    );
    return response.data;
  },

  /**
   * Clear a context from memory
   */
  clearContext: async (contextId: string): Promise<{ success: boolean; message: string }> => {
    const response = await apiClient.delete<{ success: boolean; message: string }>(
      `/ai/context/${contextId}`
    );
    return response.data;
  },

  /**
   * Clear a Redis-backed agent context
   */
  clearAgentContext: async (contextId: string): Promise<{ success: boolean; message: string }> => {
    const response = await apiClient.delete<{ success: boolean; message: string }>(
      `/ai/agent/context/${contextId}`
    );
    return response.data;
  },

  /** Start agent mode chat — returns run_id immediately (non-blocking) */
  startAgentChat: async (request: AgentChatRequest): Promise<AgentStartResponse> => {
    const response = await apiClient.post<AgentStartResponse>(
      "/ai/agent/chat",
      request,
    );
    return response.data;
  },

  /** Poll for agent run result (fallback when WebSocket unavailable) */
  getAgentResult: async (runId: string): Promise<AgentRunResult> => {
    const response = await apiClient.get<AgentRunResult>(
      `/ai/agent/run/${runId}`,
    );
    return response.data;
  },

  /** Get Redis-backed agent context status, including manual compression availability. */
  getAgentContextStatus: async (
    contextId?: string,
  ): Promise<AgentContextStatusResponse> => {
    const params = contextId ? { context_id: contextId } : {};
    const response = await apiClient.get<AgentContextStatusResponse>(
      "/ai/agent/context/status",
      { params },
    );
    return response.data;
  },

  /** Cancel a running agent task (revokes Celery task on backend).
   *  Returns the backend message so callers can distinguish
   *  "cancelled" from "already completed". */
  cancelAgentRun: async (
    runId: string,
  ): Promise<{ message: string; run_id: string }> => {
    const response = await apiClient.delete<{ message: string; run_id: string }>(
      `/ai/agent/run/${runId}`,
    );
    return response.data;
  },
};
