"use client";

import { useCallback, useState, useRef, useEffect } from "react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import {
  Send,
  Paperclip,
  StopCircle,
} from "lucide-react";
import type { Attachment } from "@/lib/api/ai";
import { AttachmentPreview } from "./AttachmentPreview";
import { useAttachments } from "./useAttachments";

interface ChatInputProps {
  onSend: (message: string, attachments?: Attachment[]) => void;
  isLoading: boolean;
  isContextReady: boolean;
  onStop?: () => void;
  placeholder?: string;
}

const ACCEPTED_FILE_TYPES = [
  "image/jpeg",
  "image/png",
  "image/gif",
  "image/webp",
  ".txt",
  ".md",
  ".log",
  ".csv",
  ".json",
  ".yaml",
  ".yml",
  ".conf",
  ".cfg",
].join(",");

// Module-level constants
const HISTORY_STORAGE_KEY = "netorch-prompt-history";
const HISTORY_MAX_SIZE = 50;

function loadHistory(): string[] {
  if (typeof window === "undefined") return [];
  try {
    const stored = localStorage.getItem(HISTORY_STORAGE_KEY);
    if (!stored) return [];
    const parsed = JSON.parse(stored);
    if (!Array.isArray(parsed) || !parsed.every((x) => typeof x === "string")) {
      return [];
    }
    return parsed;
  } catch {
    return [];
  }
}

function saveHistory(history: string[]): void {
  try {
    localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(history.slice(-HISTORY_MAX_SIZE)));
  } catch {
    // localStorage full or unavailable — ignore
  }
}

export function ChatInput({
  onSend,
  isLoading,
  isContextReady,
  onStop,
  placeholder = "Ask about your network devices...",
}: ChatInputProps) {
  const [input, setInput] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [isDragOver, setIsDragOver] = useState(false);
  const {
    attachments,
    error: attachmentError,
    addFiles,
    removeAttachment,
    clearAll,
  } = useAttachments();

  // Prompt history — lazy init from localStorage
  const historyRef = useRef<string[] | null>(null);
  if (historyRef.current === null) {
    historyRef.current = loadHistory();
  }
  const [historyIndex, setHistoryIndex] = useState(-1);
  const savedInputRef = useRef("");

  // Auto-resize textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${Math.min(
        textareaRef.current.scrollHeight,
        200
      )}px`;
    }
  }, [input]);

  const handleSubmit = () => {
    if (!input.trim() || isLoading || !isContextReady) return;
    const trimmed = input.trim();
    const history = historyRef.current!;
    if (history.length === 0 || history[history.length - 1] !== trimmed) {
      history.push(trimmed);
      if (history.length > HISTORY_MAX_SIZE) {
        history.splice(0, history.length - HISTORY_MAX_SIZE);
      }
      saveHistory(history);
    }
    onSend(trimmed, attachments.length > 0 ? attachments : undefined);
    setInput("");
    clearAll();
    setHistoryIndex(-1);
    savedInputRef.current = "";
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.nativeEvent.isComposing) return;

    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
      return;
    }

    const history = historyRef.current!;
    if (history.length === 0) return;

    if (e.key === "ArrowUp") {
      const textarea = textareaRef.current;
      if (textarea) {
        const textBeforeCursor = input.slice(0, textarea.selectionStart);
        if (textBeforeCursor.includes("\n")) return;
      }
      e.preventDefault();
      if (historyIndex === -1) savedInputRef.current = input;
      const newIndex = Math.min(historyIndex + 1, history.length - 1);
      setHistoryIndex(newIndex);
      setInput(history[history.length - 1 - newIndex]);
    }

    if (e.key === "ArrowDown") {
      if (historyIndex < 0) return;
      const textarea = textareaRef.current;
      if (textarea) {
        const textAfterCursor = input.slice(textarea.selectionStart);
        if (textAfterCursor.includes("\n")) return;
      }
      e.preventDefault();
      const newIndex = historyIndex - 1;
      setHistoryIndex(newIndex);
      setInput(newIndex < 0 ? savedInputRef.current : history[history.length - 1 - newIndex]);
    }
  };

  return (
    <div className="space-y-3">
      {/* Attachment error */}
      {attachmentError && (
        <div className="px-3 text-xs text-destructive">{attachmentError}</div>
      )}

      {/* Input Area */}
      <div
        className={cn(
          "relative flex flex-col rounded-xl border bg-muted/50",
          "focus-within:border-primary/50 focus-within:bg-muted",
          "transition-all duration-200",
          isDragOver && "border-primary bg-primary/5",
          !isContextReady && "opacity-50 pointer-events-none"
        )}
        onDragOver={(event) => {
          event.preventDefault();
          setIsDragOver(true);
        }}
        onDragLeave={() => setIsDragOver(false)}
        onDrop={async (event) => {
          event.preventDefault();
          setIsDragOver(false);
          await addFiles(Array.from(event.dataTransfer.files));
        }}
        onPaste={async (event) => {
          const items = Array.from(event.clipboardData.items);
          const imageItems = items.filter((item) => item.type.startsWith("image/"));
          if (imageItems.length === 0) return;
          const hasTextItem = items.some(
            (item) => item.kind === "string" || item.type.startsWith("text/")
          );
          if (!hasTextItem) {
            event.preventDefault();
          }
          const files = imageItems
            .map((item) => item.getAsFile())
            .filter((f): f is File => f !== null);
          if (files.length > 0) {
            await addFiles(files);
          }
        }}
      >
        {/* Attachment previews */}
        <AttachmentPreview attachments={attachments} onRemove={removeAttachment} />

        <div className="flex items-end gap-2 p-3">
          {/* Hidden file input */}
          <input
            ref={fileInputRef}
            type="file"
            className="hidden"
            multiple
            accept={ACCEPTED_FILE_TYPES}
            onChange={async (event) => {
              const files = Array.from(event.target.files ?? []);
              if (files.length > 0) {
                await addFiles(files);
              }
              event.target.value = "";
            }}
          />

          {/* Attach Button */}
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="h-8 w-8 text-muted-foreground hover:text-foreground flex-shrink-0"
            onClick={() => fileInputRef.current?.click()}
            aria-label="Attach files"
            disabled={isLoading || !isContextReady}
          >
            <Paperclip className="w-4 h-4" />
          </Button>

          {/* Textarea */}
          <Textarea
            ref={textareaRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={
              !isContextReady
                ? "Load device context first..."
                : isLoading
                ? "AI is generating a response..."
                : placeholder
            }
            disabled={!isContextReady || isLoading}
            className={cn(
              "flex-1 min-h-[40px] max-h-[200px] py-2 px-1",
              "bg-transparent border-0 resize-none",
              "text-foreground placeholder:text-muted-foreground",
              "focus:ring-0 focus-visible:ring-0 focus-visible:ring-offset-0"
            )}
            rows={1}
          />

          {/* Send/Stop Button */}
          {isLoading ? (
            <Button
              type="button"
              variant="ghost"
              size="icon"
              onClick={onStop}
              className="h-10 w-10 rounded-lg bg-destructive/20 text-destructive hover:bg-destructive/30 flex-shrink-0"
              aria-label="Stop generation"
            >
              <StopCircle className="w-5 h-5" />
            </Button>
          ) : (
            <Button
              type="button"
              onClick={handleSubmit}
              disabled={!input.trim() || !isContextReady}
              aria-label="Send message"
              className={cn(
                "h-10 w-10 rounded-lg flex-shrink-0",
                "bg-primary hover:bg-primary/90",
                "disabled:bg-muted disabled:text-muted-foreground",
                "transition-all duration-200"
              )}
            >
              <Send className="w-4 h-4" />
            </Button>
          )}
        </div>
      </div>

      {/* Helper text */}
      <div className="px-2 text-[10px] text-muted-foreground">
        <span>
          Press <kbd className="px-1 py-0.5 rounded bg-muted font-mono">Enter</kbd> to send,{" "}
          <kbd className="px-1 py-0.5 rounded bg-muted font-mono">Shift+Enter</kbd> for new line,{" "}
          <kbd className="px-1 py-0.5 rounded bg-muted font-mono">↑↓</kbd> for history
        </span>
      </div>
    </div>
  );
}
