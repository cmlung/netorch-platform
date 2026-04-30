"use client";

import { useState } from "react";
import { ChevronRight, Wrench } from "lucide-react";

import type { AgentSegment, AgentToolCallInfo } from "@/hooks/useAgentChat";
import { MarkdownRenderer } from "./MarkdownRenderer";
import { cn } from "@/lib/utils";

function formatDurationMs(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${Math.round(ms)}ms`;
}

function ToolCallBlock({ calls }: { calls: AgentToolCallInfo[] }) {
  const [expanded, setExpanded] = useState(false);

  const label =
    calls.length === 1
      ? `1 tool call`
      : `${calls.length} tool calls`;

  return (
    <div className="my-1.5">
      <button
        type="button"
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors py-1 px-1.5 -ml-1.5 rounded"
      >
        <ChevronRight
          className={cn(
            "w-3 h-3 transition-transform",
            expanded && "rotate-90",
          )}
        />
        <Wrench className="w-3 h-3" />
        <span>{label}</span>
      </button>
      {expanded && (
        <div className="ml-5 space-y-0.5">
          {calls.map((call) => (
            <div
              key={call.tool_use_id}
              className="flex items-center gap-1.5 text-xs text-muted-foreground"
            >
              <Wrench className="w-3 h-3 flex-shrink-0" />
              <span>{call.tool_name}</span>
              {call.duration_ms != null && (
                <span className="text-muted-foreground/60">
                  ({formatDurationMs(call.duration_ms)})
                </span>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function AgentRichMessage({
  segments,
}: {
  segments: AgentSegment[];
}) {
  return (
    <div>
      {segments.map((segment, idx) => {
        if (segment.type === "text") {
          if (!segment.content) return null;
          return (
            <MarkdownRenderer
              key={`seg-${idx}`}
              content={segment.content}
            />
          );
        }
        return (
          <ToolCallBlock
            key={`seg-${idx}`}
            calls={segment.calls}
          />
        );
      })}
    </div>
  );
}
