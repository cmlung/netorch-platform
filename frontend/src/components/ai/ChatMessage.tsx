"use client";

import { cn } from "@/lib/utils";
import { Bot, User, Copy, Check, AlertCircle, Terminal } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useState } from "react";
import { MarkdownRenderer } from "./MarkdownRenderer";
import { AgentRichMessage } from "./AgentRichMessage";
import { getMessageTranscriptText } from "./agentTranscript";
import type { AgentSegment } from "@/hooks/useAgentChat";

export interface Message {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  timestamp: Date;
  tokenCount?: number;
  isError?: boolean;
  /** Agent mode: structured segments (text + tool blocks) for rich display */
  segments?: AgentSegment[];
}

interface ChatMessageProps {
  message: Message;
  /** Whether this message is currently being streamed */
  isStreaming?: boolean;
}

export function ChatMessage({ message, isStreaming = false }: ChatMessageProps) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    await navigator.clipboard.writeText(
      getMessageTranscriptText(message.content, message.segments),
    );
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const isUser = message.role === "user";
  const isSystem = message.role === "system";

  if (isSystem) {
    return (
      <div className="flex justify-center my-4">
        <div
          className={cn(
            "flex items-center gap-2 px-4 py-2 rounded-full",
            "bg-muted/50 border",
            "text-xs text-muted-foreground"
          )}
        >
          <Terminal className="w-3 h-3" />
          {message.content}
        </div>
      </div>
    );
  }

  return (
    <div
      className={cn(
        "group flex gap-3 py-4 px-4",
        isUser ? "flex-row-reverse" : "flex-row"
      )}
    >
      {/* Avatar */}
      <div
        className={cn(
          "flex-shrink-0 w-8 h-8 rounded-lg flex items-center justify-center",
          isUser
            ? "bg-primary/20 text-primary"
            : message.isError
            ? "bg-destructive/20 text-destructive"
            : "bg-green-500/20 text-green-600 dark:text-green-500"
        )}
      >
        {isUser ? (
          <User className="w-4 h-4" />
        ) : message.isError ? (
          <AlertCircle className="w-4 h-4" />
        ) : (
          <Bot className="w-4 h-4" />
        )}
      </div>

      {/* Message Content */}
      <div
        className={cn(
          "flex-1 min-w-0 max-w-[80%] space-y-2",
          isUser ? "items-end" : "items-start"
        )}
      >
        <div
          className={cn(
            "rounded-2xl px-4 py-3 overflow-hidden",
            isUser
              ? "bg-primary/10 border border-primary/30 ml-auto"
              : message.isError
              ? "bg-destructive/10 border border-destructive/30"
              : "bg-muted/50 border"
          )}
        >
          {isUser ? (
            /* User messages: plain text, no markdown rendering needed */
            <div className="text-sm leading-relaxed whitespace-pre-wrap text-foreground">
              {message.content}
            </div>
          ) : message.segments && message.segments.length > 0 ? (
            /* Assistant messages with segments: rich agent execution view */
            <AgentRichMessage segments={message.segments} />
          ) : (
            /* Assistant messages: full markdown rendering via Streamdown */
            <MarkdownRenderer
              content={message.content}
              isStreaming={isStreaming}
              className="overflow-x-auto"
            />
          )}
        </div>

        {/* Meta info */}
        <div
          className={cn(
            "flex items-center gap-2 px-2 text-[10px] text-muted-foreground",
            isUser ? "justify-end" : "justify-start"
          )}
        >
          <span>
            {message.timestamp.toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
            })}
          </span>
          {message.tokenCount && (
            <>
              <span>•</span>
              <span className="font-mono">{message.tokenCount} tokens</span>
            </>
          )}
          <Button
            variant="ghost"
            size="sm"
            onClick={handleCopy}
            className="h-5 px-1.5 opacity-0 group-hover:opacity-100 transition-opacity"
          >
            {copied ? (
              <Check className="w-3 h-3 text-green-600 dark:text-green-500" />
            ) : (
              <Copy className="w-3 h-3" />
            )}
          </Button>
        </div>
      </div>
    </div>
  );
}
