import type { AgentSegment, AgentToolCallInfo } from "@/hooks/useAgentChat";

function formatDurationMs(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${Math.round(ms)}ms`;
}

function serializeToolCalls(calls: AgentToolCallInfo[]): string {
  if (calls.length === 0) return "";

  const label = calls.length === 1 ? "1 tool call" : `${calls.length} tool calls`;
  const lines = calls.map((call) => {
    const toolName = call.tool_name || call.tool_use_id || "unknown_tool";
    return call.duration_ms != null
      ? `- ${toolName} (${formatDurationMs(call.duration_ms)})`
      : `- ${toolName}`;
  });

  return [label, ...lines].join("\n");
}

export function serializeAgentSegmentsToText(segments: AgentSegment[]): string {
  const blocks = segments.flatMap((segment) => {
    if (segment.type === "text") {
      return segment.content.trim() ? [segment.content] : [];
    }

    const toolText = serializeToolCalls(segment.calls);
    return toolText ? [toolText] : [];
  });

  return blocks.join("\n\n").trim();
}

export function getMessageTranscriptText(
  content: string,
  segments?: AgentSegment[],
): string {
  if (segments && segments.length > 0) {
    const transcript = serializeAgentSegmentsToText(segments);
    if (transcript) return transcript;
  }

  return content;
}
