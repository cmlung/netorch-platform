"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import { useChatAutoScroll } from "@/hooks/useChatAutoScroll";
import { useStreamingChat } from "@/hooks/useStreamingChat";
import { useAgentChat } from "@/hooks/useAgentChat";
import { useContextStatusPolling } from "@/hooks/useContextStatusPolling";
import { createChatMessageId } from "./messageIds";
import { ContextGauge } from "./ContextGauge";
import { ContextWarningBanner } from "./ContextWarningBanner";
import { DeviceContextPanel } from "./DeviceContextPanel";
import { AgentCancellingIndicator } from "./AgentCancellingIndicator";
import { AgentToolBlock } from "./AgentToolBlock";
import { ChatMessage, type Message } from "./ChatMessage";
import { ChatInput } from "./ChatInput";
import { ThinkingIndicator } from "./ThinkingIndicator";
import { buildChatExportFile, type ChatExportFormat } from "./chatExport";
import { RAGModeToggle, type AIMode } from "./RAGModeToggle";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import {
  Bot,
  Settings2,
  Trash2,
  RotateCcw,
  Minimize2,
  Download,
  PanelLeftClose,
  PanelLeft,
  Sparkles,
} from "lucide-react";
import { toast } from "sonner";
import { aiApi, type Attachment } from "@/lib/api/ai";

interface Device {
  id: string;
  hostname: string;
  ip_address: string;
  device_type: string;
}

/** Opus 4.6 model context window — used as display max for the gauge.
 *  The backend's operational guard (900K) is a separate concern. */
const MODEL_CONTEXT_WINDOW = 1_000_000;

// Session storage key for persisting chat state
const SESSION_STORAGE_KEY = "netorch-ai-chat-state";

interface PersistedState {
  messages: Message[];
  contextId: string | null;
  loadedDevices: Device[];
  contextLoaded: boolean;
  usedTokens: number;
  cachedTokens: number;
  selectedDeviceIds: string[];
  selectedGroupIds: string[];
  aiMode: AIMode;
}

function loadPersistedState(): Partial<PersistedState> {
  if (typeof window === "undefined") return {};
  try {
    const stored = sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (stored) {
      const parsed = JSON.parse(stored);
      // Restore Date objects for messages
      if (parsed.messages) {
        parsed.messages = parsed.messages.map((m: Message & { timestamp: string }) => ({
          ...m,
          timestamp: new Date(m.timestamp),
        }));
      }
      return parsed;
    }
  } catch (e) {
    console.error("Failed to load persisted chat state:", e);
  }
  return {};
}

function getContextWarningText(
  aiMode: AIMode,
  contextPercentage: number | null,
  agentCanCompress: boolean | null,
) {
  if (contextPercentage === null) {
    return aiMode === "agent"
      ? "Checking context status..."
      : "Context status unavailable.";
  }

  if (aiMode !== "agent") {
    return contextPercentage >= 95
      ? "Context nearly full. Compress to continue."
      : "Context usage is high. Consider compressing.";
  }

  if (contextPercentage >= 95) {
    if (agentCanCompress === true) {
      return "Context nearly full. Compress to continue.";
    }
    if (agentCanCompress === false) {
      return "Context nearly full. Start a new conversation to continue.";
    }
    return "Context nearly full.";
  }

  if (agentCanCompress === true) {
    return "Context usage is high. Consider compressing.";
  }
  if (agentCanCompress === false) {
    return "Context usage is high. Compression is unavailable for the remaining recent history.";
  }
  return "Context usage is high.";
}

export function AIChat() {
  // Load persisted state on mount
  const persisted = useRef(loadPersistedState());

  // Panel visibility
  const [showContextPanel, setShowContextPanel] = useState(true);

  // Device selection
  const [selectedDeviceIds, setSelectedDeviceIds] = useState<string[]>(
    persisted.current.selectedDeviceIds || []
  );
  const [selectedGroupIds, setSelectedGroupIds] = useState<string[]>(
    persisted.current.selectedGroupIds || []
  );

  // AI Mode (RAG vs Full)
  const [aiMode, setAIMode] = useState<AIMode>(
    persisted.current.aiMode || "rag"
  );

  // Context state
  const [isLoadingContext, setIsLoadingContext] = useState(false);
  const [contextLoaded, setContextLoaded] = useState(
    persisted.current.contextLoaded || false
  );
  const [loadedDevices, setLoadedDevices] = useState<Device[]>(
    persisted.current.loadedDevices || []
  );

  // Token tracking
  const [usedTokens, setUsedTokens] = useState(persisted.current.usedTokens || 0);
  const [cachedTokens, setCachedTokens] = useState(persisted.current.cachedTokens || 0);

  // Chat state
  const [messages, setMessages] = useState<Message[]>(persisted.current.messages || []);
  const [isLoading, setIsLoading] = useState(false);

  // Streaming chat hook
  const {
    streamingText,
    isStreaming,
    sendMessage: sendStreamingMessage,
    cancel: cancelStreaming,
    getPartialText,
    reset: resetStreaming,
  } = useStreamingChat();

  // Agent mode hook
  const {
    sendMessage: agentSend,
    stop: agentStop,
    reset: agentReset,
    isLoading: agentLoading,
    isCancelling: agentCancelling,
    progress: agentProgress,
    result: agentResult,
    contextId: agentContextId,
    streamingText: agentStreamingText,
    segments: agentSegments,
    parts: agentParts,
  } = useAgentChat();
  const isAgentBusy = aiMode === "agent" && (agentLoading || agentCancelling);

  // When agent result arrives, add it to messages.
  // Uses a stable id (`agent-{run_id}`) so follow-up updates for the same run
  // replace the existing assistant message instead of creating duplicates.
  useEffect(() => {
    if (!agentResult) return;
    const msgId = `agent-${agentResult.run_id}`;
    const assistantMessage: Message = {
      id: msgId,
      role: "assistant",
      content: agentResult.response,
      timestamp: new Date(),
      tokenCount: agentResult.output_tokens,
      isError: agentResult.status === "failed",
      segments: agentSegments.length > 0 ? agentSegments : undefined,
    };
    setMessages((prev) => {
      const idx = prev.findIndex((m) => m.id === msgId);
      if (idx >= 0) {
        const updated = [...prev];
        updated[idx] = assistantMessage;
        return updated;
      }
      return [...prev, assistantMessage];
    });
    setUsedTokens((prev) =>
      agentResult.current_context_tokens > 0 ? agentResult.current_context_tokens : prev
    );
  }, [agentResult, agentSegments]);

  // Dialogs
  const [showClearDialog, setShowClearDialog] = useState(false);
  const [showCompressDialog, setShowCompressDialog] = useState(false);

  // Context ID for API calls
  const [contextId, setContextId] = useState<string | null>(
    persisted.current.contextId || null
  );

  useEffect(() => {
    if (aiMode === "agent" && agentContextId && agentContextId !== contextId) {
      setContextId(agentContextId);
    }
  }, [aiMode, agentContextId, contextId]);

  const {
    maxContextTokens,
    agentCanCompress,
    refreshAgentContextStatus,
    clearContextStatus,
    markAgentCompressionUnavailable,
  } = useContextStatusPolling({
    aiMode,
    contextId,
    agentContextId,
    contextLoaded,
    agentResult,
    onUsedTokensChange: setUsedTokens,
    onCachedTokensChange: setCachedTokens,
    onAgentContextInvalid: () => {
      // Don't reset while agent is actively running — the context may not
      // exist in Redis yet because the Celery task hasn't persisted it.
      if (agentLoading) return;
      agentReset();
      setContextId(null);
      setCachedTokens(0);
    },
  });

  const { viewportRef: scrollViewportRef, stickToBottom } = useChatAutoScroll({
    messages,
    streamingText,
    agentStreamingText,
    isLoading,
    agentProgress,
  });

  // Persist state to sessionStorage (debounced via setTimeout in useEffect
  // to avoid side-effects during render that useDebounce would cause)
  useEffect(() => {
    const timer = setTimeout(() => {
      try {
        sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify({
          messages,
          contextId,
          loadedDevices,
          contextLoaded,
          usedTokens,
          cachedTokens,
          selectedDeviceIds,
          selectedGroupIds,
          aiMode,
        }));
      } catch (e) {
        console.error("Failed to persist chat state:", e);
      }
    }, 250);
    return () => clearTimeout(timer);
  }, [messages, contextId, loadedDevices, contextLoaded, usedTokens, cachedTokens, selectedDeviceIds, selectedGroupIds, aiMode]);

  // Load device context
  const handleLoadContext = useCallback(async () => {
    if (selectedDeviceIds.length === 0 && selectedGroupIds.length === 0) {
      toast.error("Please select at least one device or group");
      return;
    }

    setIsLoadingContext(true);

    // Add system message
    setMessages((prev) => [
      ...prev,
      {
        id: createChatMessageId("system"),
        role: "system",
        content: "Loading device configurations...",
        timestamp: new Date(),
      },
    ]);

    try {
      const result = await aiApi.loadContext({
        device_ids: selectedDeviceIds,
        group_ids: selectedGroupIds,
        use_rag: aiMode === "rag",
      });

      if (!result.success) {
        throw new Error(result.message);
      }

      // Normalize ip_address to non-null string
      setLoadedDevices(result.devices.map(d => ({
        ...d,
        ip_address: d.ip_address || "",
      })));
      setUsedTokens(result.total_tokens);
      setCachedTokens(result.cached_tokens);
      setContextLoaded(true);
      if (result.context_id) {
        setContextId(result.context_id);
      }

      // Update system message with mode info
      const modeInfo = result.mode === "rag"
        ? `RAG mode (${result.indexed_chunks || 0} indexed chunks available)`
        : "Full config mode";
      setMessages((prev) => {
        const updated = [...prev];
        const lastSystemIndex = updated.findLastIndex((m) => m.role === "system");
        if (lastSystemIndex !== -1) {
          updated[lastSystemIndex] = {
            ...updated[lastSystemIndex],
            content: `Loaded ${result.devices.length} device(s) using ${modeInfo}. Context ready.`,
          };
        }
        return updated;
      });

      toast.success(`Loaded ${result.devices.length} device(s) [${result.mode || "rag"} mode]`);
    } catch {
      toast.error("Failed to load device configurations");
      setMessages((prev) => {
        const updated = [...prev];
        const lastSystemIndex = updated.findLastIndex((m) => m.role === "system");
        if (lastSystemIndex !== -1) {
          updated[lastSystemIndex] = {
            ...updated[lastSystemIndex],
            content: "Failed to load device configurations.",
          };
        }
        return updated;
      });
    } finally {
      setIsLoadingContext(false);
    }
  }, [selectedDeviceIds, selectedGroupIds, aiMode]);

  // Send message (streaming or agent)
  const handleSendMessage = useCallback(async (content: string, attachments?: Attachment[]) => {
    stickToBottom();

    if (aiMode === "agent") {
      // Agent mode — no context loading needed
      const userMessage: Message = {
        id: createChatMessageId("user"),
        role: "user",
        content,
        timestamp: new Date(),
      };
      setMessages((prev) => [...prev, userMessage]);
      try {
        await agentSend(content, attachments);
      } catch (error: unknown) {
        let detailMessage = "Unknown error occurred";
        if (error && typeof error === "object") {
          const axiosError = error as { response?: { data?: { detail?: string } }; message?: string };
          detailMessage = axiosError.response?.data?.detail || axiosError.message || detailMessage;
        }
        const errorMessage: Message = {
          id: createChatMessageId("error"),
          role: "assistant",
          content: `Error: ${detailMessage}`,
          timestamp: new Date(),
          isError: true,
        };
        setMessages((prev) => [...prev, errorMessage]);
        toast.error(`Agent error: ${detailMessage}`);
      }
      return;
    }
    if (!contextLoaded || isLoading || isStreaming) return;

    const userMessage: Message = {
      id: createChatMessageId("user"),
      role: "user",
      content,
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, userMessage]);
    setIsLoading(true);

    try {
      const result = await sendStreamingMessage({
        message: content,
        context_id: contextId || undefined,
        device_ids: selectedDeviceIds.length > 0 ? selectedDeviceIds : loadedDevices.map(d => d.id),
        group_ids: selectedGroupIds,
        use_rag: aiMode === "rag",
      });

      if (result) {
        const assistantMessage: Message = {
          id: createChatMessageId("assistant"),
          role: "assistant",
          content: result.text,
          timestamp: new Date(),
          tokenCount: result.meta.output_tokens,
        };

        setMessages((prev) => [...prev, assistantMessage]);
        setUsedTokens(result.meta.total_tokens);
        setCachedTokens(result.meta.cached_tokens);

        if (result.meta.context_id !== contextId) {
          setContextId(result.meta.context_id);
        }
      } else {
        // Cancelled — preserve any partial streaming text
        const partial = getPartialText();
        if (partial) {
          setMessages((prev) => [
            ...prev,
            {
              id: createChatMessageId("assistant"),
              role: "assistant",
              content: partial,
              timestamp: new Date(),
            },
          ]);
          toast.info("Response cancelled");
        }
      }
    } catch (error: unknown) {
      let detailMessage = "Unknown error occurred";
      if (error && typeof error === "object") {
        const axiosError = error as { response?: { data?: { detail?: string } }; message?: string };
        detailMessage = axiosError.response?.data?.detail || axiosError.message || detailMessage;
      }

      const errorMessage: Message = {
        id: createChatMessageId("error"),
        role: "assistant",
        content: `Error: ${detailMessage}\n\nIf the backend was restarted, please click "Reset Session" from the settings menu and reload your device configurations.`,
        timestamp: new Date(),
        isError: true,
      };
      setMessages((prev) => [...prev, errorMessage]);
      toast.error(`Chat error: ${detailMessage}`);
    } finally {
      setIsLoading(false);
      resetStreaming();
    }
  }, [contextLoaded, isLoading, isStreaming, contextId, selectedDeviceIds, selectedGroupIds, loadedDevices, aiMode, sendStreamingMessage, getPartialText, resetStreaming, agentSend, stickToBottom]);

  // Stop generation
  const handleStop = useCallback(() => {
    cancelStreaming();
  }, [cancelStreaming]);

  // Clear chat
  const handleClearChat = useCallback(async () => {
    const activeAgentContextId = agentContextId || contextId;

    if (aiMode === "agent") {
      if (activeAgentContextId) {
        try {
          await aiApi.clearAgentContext(activeAgentContextId);
        } catch {
          // Ignore error, still clear locally
        }
      }
      agentReset();
    } else if (contextId) {
      try {
        await aiApi.clearContext(contextId);
      } catch {
        // Ignore error, still clear locally
      }
    }

    setMessages([]);
    setUsedTokens(aiMode === "agent" ? 0 : cachedTokens);
    setContextId(null);
    clearContextStatus();
    setShowClearDialog(false);
    toast.success("Chat cleared");
  }, [agentContextId, agentReset, aiMode, cachedTokens, clearContextStatus, contextId]);

  // Full reset (clear everything including device context)
  const handleFullReset = useCallback(() => {
    if (agentContextId) {
      aiApi.clearAgentContext(agentContextId).catch(() => {});
    } else if (aiMode === "agent" && contextId) {
      aiApi.clearAgentContext(contextId).catch(() => {});
    } else if (contextId) {
      aiApi.clearContext(contextId).catch(() => {});
    }

    // Reset agent hook state (clears stale contextId / progress / WS)
    agentReset();

    // Reset all state
    setMessages([]);
    setContextId(null);
    setLoadedDevices([]);
    setContextLoaded(false);
    setUsedTokens(0);
    setCachedTokens(0);
    clearContextStatus();
    setSelectedDeviceIds([]);
    setSelectedGroupIds([]);
    setAIMode("rag");

    // Clear sessionStorage
    try {
      sessionStorage.removeItem(SESSION_STORAGE_KEY);
    } catch (e) {
      console.error("Failed to clear session storage:", e);
    }

    toast.success("Session reset completely");
  }, [agentContextId, agentReset, aiMode, clearContextStatus, contextId]);

  // Compress context
  const handleCompressContext = useCallback(async () => {
    const activeContextId =
      aiMode === "agent" ? (agentContextId || contextId) : contextId;

    if (!activeContextId) {
      toast.error("No context to compress");
      return;
    }

    if (aiMode === "agent" && agentCanCompress !== true) {
      toast.info("Manual compression is unavailable for the remaining recent history.");
      return;
    }

    if (isAgentBusy) {
      toast.info("Wait for the active agent run to finish before compressing context.");
      return;
    }

    setShowCompressDialog(false);
    setIsLoading(true);

    // Show loading toast for long operation
    const loadingToast = toast.loading("Compressing context (this may take a moment for multiple devices)...");

    try {
      const result = await (aiMode === "agent"
        ? aiApi.compressAgentContext({
            context_id: activeContextId,
            keep_recent: 2,
          })
        : aiApi.compressContext({
            context_id: activeContextId,
            keep_recent: 2,
          }));

      toast.dismiss(loadingToast);

      if (!result.success) {
        throw new Error("Compression failed");
      }

      // Check if any tokens were actually saved
      if (result.tokens_saved === 0) {
        // No compression possible - show info message
        if (aiMode === "agent") {
          markAgentCompressionUnavailable();
        }
        toast.info(result.summary || "No messages to compress. Context is full due to device configurations.");
        return;
      }

      if (aiMode === "agent") {
        await refreshAgentContextStatus(activeContextId);
        // Show compression summary in the transcript so the user sees what happened
        setMessages((prev) => [
          ...prev,
          {
            id: createChatMessageId("system"),
            role: "system",
            content: result.summary,
            timestamp: new Date(),
          },
        ]);
      } else {
        // Replace old messages with summary
        setMessages([
          {
            id: createChatMessageId("system"),
            role: "system",
            content: result.summary,
            timestamp: new Date(),
          },
        ]);

        // Update token count
        setUsedTokens(result.tokens_after);
      }

      toast.success(`Context compressed. Saved ${result.tokens_saved} tokens.`);
    } catch (error: unknown) {
      toast.dismiss(loadingToast);
      // Extract error message from Axios error or generic Error
      let errorMessage = "Unknown error";
      if (error && typeof error === "object") {
        const axiosError = error as { response?: { data?: { detail?: string } }; message?: string };
        errorMessage = axiosError.response?.data?.detail || axiosError.message || errorMessage;
      }
      toast.error(`Failed to compress: ${errorMessage}`);
      console.error("Compress error:", error);
    } finally {
      setIsLoading(false);
    }
  }, [
    aiMode,
    agentCanCompress,
    agentContextId,
    contextId,
    isAgentBusy,
    markAgentCompressionUnavailable,
    refreshAgentContextStatus,
  ]);

  // Export chat
  const handleExportChat = useCallback((format: ChatExportFormat) => {
    const exportFile = buildChatExportFile(format, messages, loadedDevices);
    const blob = new Blob([exportFile.content], {
      type: exportFile.mimeType,
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `netorch-ai-chat-${Date.now()}.${exportFile.fileExtension}`;
    a.click();
    URL.revokeObjectURL(url);

    toast.success(`Chat exported as ${exportFile.fileExtension.toUpperCase()}`);
  }, [loadedDevices, messages]);

  // Agent mode: always show 1M (model context window) as gauge display max.
  // Non-agent mode: use backend-reported max (also 1M for non-agent).
  const displayMaxTokens = aiMode === "agent"
    ? MODEL_CONTEXT_WINDOW
    : (maxContextTokens ?? MODEL_CONTEXT_WINDOW);

  // Calculate context percentage for warning
  const contextPercentage =
    maxContextTokens && maxContextTokens > 0
      ? (usedTokens / maxContextTokens) * 100
      : null;
  const showAgentCompressAction = aiMode === "agent" ? agentCanCompress === true : true;
  const contextWarningText = getContextWarningText(
    aiMode,
    contextPercentage,
    agentCanCompress,
  );

  // Show thinking indicator from send until first streaming token arrives
  const lastMessageIsUser = messages.length > 0 && messages[messages.length - 1]?.role === "user";
  const isWaitingForResponse =
    aiMode !== "agent" && (isLoading || isStreaming) && !streamingText && lastMessageIsUser;
  const hasAgentVisibleActivity =
    agentProgress.some(
      (entry) => entry.type === "tool_start" || entry.type === "tool_complete",
    ) || agentParts.length > 0;
  const isAgentWaitingForFirstActivity =
    aiMode === "agent" &&
    agentLoading &&
    !agentCancelling &&
    !hasAgentVisibleActivity;
  const shouldShowAgentToolBlock =
    aiMode === "agent" &&
    agentLoading &&
    !agentCancelling &&
    !isAgentWaitingForFirstActivity;

  return (
    <div className="flex flex-1 min-h-0 overflow-hidden rounded-xl border bg-card">
      {/* Left Panel - Device Context (hidden in Agent mode) */}
      {showContextPanel && aiMode !== "agent" && (
        <div className="w-80 flex-shrink-0">
          <DeviceContextPanel
            selectedDeviceIds={selectedDeviceIds}
            selectedGroupIds={selectedGroupIds}
            onDeviceIdsChange={setSelectedDeviceIds}
            onGroupIdsChange={setSelectedGroupIds}
            onLoadContext={handleLoadContext}
            isLoadingContext={isLoadingContext}
            contextLoaded={contextLoaded}
            loadedDevices={loadedDevices}
          />
        </div>
      )}

      {/* Main Chat Area */}
      <div className="flex-1 min-w-0 flex flex-col bg-background">
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-3 border-b">
          <div className="flex items-center gap-3 min-w-0">
            <Button
              variant="ghost"
              size="icon"
              onClick={() => setShowContextPanel(!showContextPanel)}
              className="h-8 w-8 text-muted-foreground hover:text-foreground"
            >
              {showContextPanel ? (
                <PanelLeftClose className="w-4 h-4" />
              ) : (
                <PanelLeft className="w-4 h-4" />
              )}
            </Button>
            <div className="flex items-center gap-2">
              <div className="p-1.5 rounded-lg bg-primary/20">
                <Bot className="w-5 h-5 text-primary" />
              </div>
              <div>
                <h2 className="font-semibold text-foreground truncate">Network AI Assistant</h2>
                <p className="text-[10px] text-muted-foreground truncate">
                  Powered by Claude Opus 4.6 • Context-aware • Network Operations
                </p>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-3 flex-shrink-0">
            {/* RAG Mode Toggle */}
            <RAGModeToggle
              mode={aiMode}
              onModeChange={setAIMode}
              disabled={(aiMode !== "agent" && contextLoaded) || isLoadingContext}
            />

            {/* Divider */}
            <div className="h-6 w-px bg-border" />

            {/* Context Gauge */}
            <ContextGauge
              usedTokens={usedTokens}
              maxTokens={displayMaxTokens}
              operationalLimit={maxContextTokens}
              cachedTokens={cachedTokens}
            />

            {/* Settings Menu */}
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-8 w-8 text-muted-foreground hover:text-foreground"
                  aria-label="Chat settings"
                >
                  <Settings2 className="w-4 h-4" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-48">
                <DropdownMenuItem
                  onClick={() => setShowCompressDialog(true)}
                  disabled={
                    aiMode === "agent"
                      ? isAgentBusy
                        || !(agentContextId || contextId)
                        || agentCanCompress !== true
                      : !contextLoaded
                  }
                >
                  <Minimize2 className="w-4 h-4 mr-2" />
                  Compress Context
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  onClick={() => handleExportChat("json")}
                  disabled={messages.length === 0}
                >
                  <Download className="w-4 h-4 mr-2" />
                  Export JSON
                </DropdownMenuItem>
                <DropdownMenuItem
                  onClick={() => handleExportChat("text")}
                  disabled={messages.length === 0}
                >
                  <Download className="w-4 h-4 mr-2" />
                  Export Text
                </DropdownMenuItem>
                <DropdownMenuItem
                  onClick={() => handleExportChat("csv")}
                  disabled={messages.length === 0}
                >
                  <Download className="w-4 h-4 mr-2" />
                  Export CSV
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  onClick={() => setShowClearDialog(true)}
                  disabled={messages.length === 0}
                >
                  <Trash2 className="w-4 h-4 mr-2" />
                  Clear Chat
                </DropdownMenuItem>
                <DropdownMenuItem
                  onClick={handleFullReset}
                  className="text-destructive focus:text-destructive"
                >
                  <RotateCcw className="w-4 h-4 mr-2" />
                  Reset Session
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>

        {/* Messages Area */}
        <ScrollArea className="flex-1 min-w-0" viewportRef={scrollViewportRef}>
          <div className="min-h-full">
            {messages.length === 0 ? (
              <div className="flex flex-col items-center justify-center h-[400px] text-center px-4">
                <div className="p-4 rounded-2xl bg-gradient-to-br from-primary/10 to-blue-500/10 border mb-6">
                  <Sparkles className="w-12 h-12 text-primary" />
                </div>
                <h3 className="text-xl font-semibold text-foreground mb-2">
                  Network AI Assistant
                </h3>
                <p className="text-sm text-muted-foreground max-w-md mb-6">
                  {aiMode === "agent"
                    ? "Ask me anything about your network. I'll automatically discover and query devices as needed."
                    : "Select devices from the left panel and load their configurations. Then ask me anything about your network infrastructure."}
                </p>
              </div>
            ) : (
              <div className="py-4">
                {messages.map((message) => (
                  <ChatMessage key={message.id} message={message} />
                ))}
                {/* Thinking indicator — shown from send until first token arrives */}
                {isWaitingForResponse && <ThinkingIndicator />}
                {/* Streaming response bubble with cursor — shown once first token arrives */}
                {isStreaming && streamingText && (
                  <ChatMessage
                    message={{
                      id: "streaming",
                      role: "assistant",
                      content: streamingText,
                      timestamp: new Date(),
                    }}
                    isStreaming
                  />
                )}
                {isAgentWaitingForFirstActivity && <ThinkingIndicator />}
                {aiMode === "agent" && agentCancelling && <AgentCancellingIndicator />}
                {/* Agent mode: tool calls + streaming response */}
                {shouldShowAgentToolBlock && (
                  <AgentToolBlock
                    progress={agentProgress}
                    parts={agentParts}
                  />
                )}
              </div>
            )}
          </div>
        </ScrollArea>

        <ContextWarningBanner
          contextPercentage={contextPercentage}
          contextWarningText={contextWarningText}
          showCompressAction={showAgentCompressAction}
          isCompressDisabled={isAgentBusy}
          onCompress={() => setShowCompressDialog(true)}
        />

        {/* Input Area */}
        <div className="p-4 border-t">
          <ChatInput
            onSend={handleSendMessage}
            isLoading={aiMode === "agent" ? agentLoading : (isLoading || isStreaming)}
            isContextReady={aiMode === "agent" ? true : contextLoaded}
            onStop={aiMode === "agent" ? agentStop : handleStop}
          />
        </div>
      </div>

      {/* Clear Chat Dialog */}
      <AlertDialog open={showClearDialog} onOpenChange={setShowClearDialog}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Clear Chat History</AlertDialogTitle>
            <AlertDialogDescription>
              This will remove all messages from the current session. Device configurations will remain loaded.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={handleClearChat}>Clear</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* Compress Context Dialog */}
      <AlertDialog open={showCompressDialog} onOpenChange={setShowCompressDialog}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Compress Context</AlertDialogTitle>
            <AlertDialogDescription>
              {aiMode === "agent"
                ? "This will compact older agent tool results to free up context space. Recent history remains intact."
                : "This will summarize the conversation history to free up context space. The AI will retain key information from previous messages."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              onClick={handleCompressContext}
              disabled={aiMode === "agent" && (agentCanCompress !== true || isAgentBusy)}
            >
              <Minimize2 className="w-4 h-4 mr-2" />
              Compress
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
