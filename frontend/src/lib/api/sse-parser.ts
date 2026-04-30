/**
 * Lightweight SSE event parser.
 *
 * Parses raw text/event-stream format into structured events.
 * Zero dependencies — uses only native string operations.
 *
 * SSE format:
 *   event: <type>\n
 *   data: <payload>\n
 *   \n  (blank line = event boundary)
 */

export interface SSEEvent {
  event: string;
  data: string;
}

/**
 * Parse SSE event blocks from a text buffer.
 *
 * @returns Parsed events and any remaining incomplete text.
 */
export function parseSSEEvents(buffer: string): {
  events: SSEEvent[];
  remaining: string;
} {
  const events: SSEEvent[] = [];
  const blocks = buffer.split("\n\n");

  // Last element might be incomplete — keep as remaining
  const remaining = blocks.pop() || "";

  for (const block of blocks) {
    if (!block.trim()) continue;

    let eventType = "message";
    let data = "";

    for (const line of block.split("\n")) {
      if (line.startsWith(":")) continue; // SSE comment (keepalive)
      if (line.startsWith("event: ")) eventType = line.slice(7);
      else if (line.startsWith("data: ")) data += (data ? "\n" : "") + line.slice(6);
      else if (line.startsWith("event:")) eventType = line.slice(6);
      else if (line.startsWith("data:")) data += (data ? "\n" : "") + line.slice(5);
    }

    if (data || eventType !== "message") {
      events.push({ event: eventType, data });
    }
  }

  return { events, remaining };
}
