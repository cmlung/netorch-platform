import { useEffect, useState } from "react";

import { createExecutionRunWebSocket } from "@/lib/websocket";

export interface ExecutionRunRealtimeUpdate {
  status?: string;
  target_total?: number;
  success_count?: number;
  failed_count?: number;
  running_count?: number;
  pending_count?: number;
  cancelled_count?: number;
  started_at?: string | null;
  ended_at?: string | null;
  updated_at?: string | null;
}

/**
 * Hook for real-time execution run updates via WebSocket.
 *
 * @param runId - The run ID to subscribe to
 * @param enabled - Whether to enable WebSocket connection (default: true).
 *                  Set to false for terminal states (completed, failed, cancelled)
 *                  to avoid unnecessary connection attempts.
 */
export function useExecutionRunRealtime(
  runId: string | null,
  enabled: boolean = true
) {
  const [update, setUpdate] = useState<ExecutionRunRealtimeUpdate | null>(null);

  useEffect(() => {
    // Don't connect if no runId or explicitly disabled
    if (!runId || !enabled) {
      return;
    }

    const ws = createExecutionRunWebSocket(runId);
    const unsubscribe = ws.on<ExecutionRunRealtimeUpdate>("run_status", (payload) => {
      setUpdate(payload);
    });

    ws.connect();

    return () => {
      unsubscribe();
      ws.disconnect();
    };
  }, [runId, enabled]);

  return update;
}
