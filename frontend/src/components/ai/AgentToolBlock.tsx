import { useMemo } from "react";
import { Bot, Check, Loader2, Wrench } from "lucide-react";

import { type AgentPart, type AgentProgress } from "@/hooks/useAgentChat";

import { MarkdownRenderer } from "./MarkdownRenderer";

function formatDurationMs(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${Math.round(ms)}ms`;
}

export function AgentToolBlock({
  progress,
  parts,
}: {
  progress: AgentProgress[];
  parts: AgentPart[];
}) {
  const { toolPairs, batchCounts } = useMemo(() => {
    const latestBatch = [...progress]
      .reverse()
      .find((entry) => entry.type === "tool_start" || entry.type === "tool_complete");
    const toolEvts = progress.filter(
      (entry) => entry.type === "tool_start" || entry.type === "tool_complete",
    );

    const completeById = new Map<string, AgentProgress>();
    for (const event of toolEvts) {
      if (event.type !== "tool_complete") continue;
      const data = event.data as Record<string, unknown>;
      if (data.tool_use_id) {
        completeById.set(String(data.tool_use_id), event);
      }
    }

    const completeByName = new Map<string, AgentProgress>();
    for (const event of toolEvts) {
      if (event.type !== "tool_complete") continue;
      const data = event.data as Record<string, unknown>;
      if (data.tool_use_id || !data.tool_name) continue;
      const name = String(data.tool_name);
      if (!completeByName.has(name)) {
        completeByName.set(name, event);
      }
    }

    const pairs: {
      name: string;
      startIdx: number;
      complete?: AgentProgress;
    }[] = [];

    toolEvts.forEach((event, index) => {
      if (event.type !== "tool_start") return;

      const data = event.data as Record<string, unknown>;
      const name = String(data.tool_name);
      const toolUseId = data.tool_use_id ? String(data.tool_use_id) : null;
      const complete = toolUseId
        ? completeById.get(toolUseId)
        : completeByName.get(name);

      if (!toolUseId && complete) {
        completeByName.delete(name);
      }

      pairs.push({ name, startIdx: index, complete });
    });

    return {
      toolPairs: pairs,
      batchCounts: latestBatch?.data as Record<string, unknown> | undefined,
    };
  }, [progress]);

  const totalCount =
    typeof batchCounts?.total_count === "number" ? batchCounts.total_count : undefined;
  const completedCount =
    typeof batchCounts?.completed_count === "number" ? batchCounts.completed_count : undefined;
  const runningCount =
    typeof batchCounts?.running_count === "number" ? batchCounts.running_count : undefined;
  const runningToolPairs = toolPairs.filter((pair) => !pair.complete);
  const runningToolCount = runningToolPairs.length;
  const hasStreamingText = parts.some(
    (p) => p.type === "text" && p.isStreaming,
  );
  const activityLabel =
    typeof totalCount === "number" &&
    typeof completedCount === "number" &&
    typeof runningCount === "number"
      ? hasStreamingText
        ? `Completed ${completedCount}/${totalCount} • Generating response...`
        : runningCount > 0
          ? `Completed ${completedCount}/${totalCount} • Running ${runningCount} tool call${runningCount === 1 ? "" : "s"}...`
          : `Completed ${completedCount}/${totalCount} • Planning next step...`
      : runningToolCount > 0
        ? `Running ${runningToolCount} tool call${runningToolCount === 1 ? "" : "s"}...`
        : hasStreamingText
          ? "Generating response..."
          : toolPairs.length > 0
            ? "Analyzing tool results and planning next step..."
            : "Planning tool calls...";

  return (
    <div className="flex items-start gap-3 px-4 py-3">
      <div className="flex-shrink-0 w-8 h-8 rounded-lg flex items-center justify-center bg-green-500/20 text-green-600 dark:text-green-500">
        <Bot className="w-4 h-4" />
      </div>

      <div
        className="flex-1 min-w-0 space-y-1"
        role="log"
        aria-label="Agent tool activity"
        aria-live="polite"
        aria-relevant="additions text"
      >
        {/* Chronological rendering from parts */}
        {parts.map((part, idx) => {
          if (part.type === "text" && part.content) {
            const isLive = part.isStreaming;
            return isLive ? (
              <div
                key={`part-${idx}`}
                data-testid="agent-text-container"
                className="mt-2 rounded-2xl bg-muted/30 px-4 py-3"
              >
                <MarkdownRenderer content={part.content} isStreaming />
              </div>
            ) : (
              <MarkdownRenderer key={`part-${idx}`} content={part.content} />
            );
          }
          if (part.type === "tool_calls") {
            return (
              <div key={`part-${idx}`}>
                {part.calls.map((call) => (
                  <div
                    key={call.tool_use_id}
                    className="flex items-center gap-1.5 text-xs text-muted-foreground px-1.5 py-0.5 -ml-1.5"
                  >
                    <Check className="w-3 h-3 flex-shrink-0 text-muted-foreground/60" />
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
            );
          }
          return null;
        })}

        {/* Running tools — current iteration, not yet completed */}
        {runningToolPairs.map((pair) => (
          <div
            key={`running-${pair.startIdx}`}
            className="flex items-center gap-1.5 text-xs text-muted-foreground px-1.5 py-0.5 -ml-1.5"
          >
            <Loader2 className="w-3 h-3 animate-spin flex-shrink-0" />
            <Wrench className="w-3 h-3 flex-shrink-0" />
            <span>Running {pair.name}...</span>
          </div>
        ))}

        <div
          data-testid="agent-activity-status"
          role="status"
          aria-label="Agent activity status"
          aria-live="polite"
          aria-atomic="true"
          className="flex items-center gap-2 text-xs text-muted-foreground px-1.5 py-1.5 -ml-1.5"
        >
          <Loader2 className="w-3 h-3 animate-spin flex-shrink-0" />
          <span>{activityLabel}</span>
        </div>
      </div>
    </div>
  );
}
