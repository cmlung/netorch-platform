import { useState, useEffect, useCallback } from "react";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  solarwindsApi,
  SolarWindsSyncStatusResponse,
  SolarWindsSyncSummary,
} from "@/lib/api/solarwinds";
import {
  extractSummaries,
  formatSyncResultForToast,
} from "@/lib/solarwinds-format";

interface UseSolarWindsSyncOptions {
  onSuccess?: (summaries: SolarWindsSyncSummary[]) => void;
  onError?: (error: string) => void;
  pollInterval?: number;
}

export function useSolarWindsSync(options: UseSolarWindsSyncOptions = {}) {
  const { onSuccess, onError, pollInterval = 2000 } = options;
  const [taskId, setTaskId] = useState<string | null>(null);
  const [status, setStatus] = useState<SolarWindsSyncStatusResponse | null>(
    null
  );
  const [isPolling, setIsPolling] = useState(false);

  // Start sync mutation
  const syncMutation = useMutation({
    mutationFn: (sourceId?: string) => solarwindsApi.sync(sourceId),
    onSuccess: (result) => {
      setTaskId(result.task_id);
      setIsPolling(true);
      const target = result.source_id
        ? `Source ${result.source_id}`
        : "All Sources";
      toast.loading(`SolarWinds sync started (${target})`, {
        id: `sync-${result.task_id}`,
        description: "Fetching devices from SolarWinds...",
      });
    },
    onError: (error: Error) => {
      toast.error("Failed to start sync", {
        description: error.message,
      });
      onError?.(error.message);
    },
  });

  // Poll for status
  useEffect(() => {
    if (!taskId || !isPolling) return;

    const pollStatus = async () => {
      try {
        const result = await solarwindsApi.getSyncStatus(taskId);
        setStatus(result);

        if (result.ready) {
          setIsPolling(false);

          if (result.successful) {
            // Extract summaries using shared utility
            const summaries = extractSummaries(result.result);

            toast.success("SolarWinds sync completed", {
              id: `sync-${taskId}`,
              description: formatSyncResultForToast(summaries),
              duration: 10000,
            });

            onSuccess?.(summaries);
          } else {
            toast.error("SolarWinds sync failed", {
              id: `sync-${taskId}`,
              description: result.error || "Unknown error occurred",
              duration: 10000,
            });
            onError?.(result.error || "Unknown error");
          }
        }
      } catch (error) {
        console.error("Failed to poll sync status:", error);
        // Don't stop polling on transient errors
      }
    };

    const intervalId = setInterval(pollStatus, pollInterval);
    // Poll immediately
    pollStatus();

    return () => {
      clearInterval(intervalId);
      // If we're still polling when unmounting, dismiss the loading toast
      // to prevent orphaned toasts that never get replaced
      if (taskId) {
        toast.dismiss(`sync-${taskId}`);
      }
    };
  }, [taskId, isPolling, pollInterval, onSuccess, onError]);

  const startSync = useCallback(
    (sourceId?: string) => {
      syncMutation.mutate(sourceId);
    },
    [syncMutation]
  );

  const reset = useCallback(() => {
    setTaskId(null);
    setStatus(null);
    setIsPolling(false);
  }, []);

  return {
    startSync,
    reset,
    taskId,
    status,
    isPolling,
    isPending: syncMutation.isPending || isPolling,
    lastSyncTime: status?.result?.summary?.sync_completed_at
      ? new Date(status.result.summary.sync_completed_at)
      : null,
  };
}
