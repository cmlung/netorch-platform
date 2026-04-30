"use client";

import { useState, useCallback, useEffect, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { configsApi, BatchStatusResponse } from "@/lib/api/configs";
import { isNotFoundError } from "@/lib/api-errors";
import { toast } from "sonner";
import { formatBackupProgress, formatBackupResult } from "@/lib/backup-format";

const STORAGE_KEY = "backup-batch-active";
const DEFAULT_TIMEOUT_MS = 1_800_000; // Fallback only — real value comes from batch-status API

interface UseConfigBackupOptions {
  /** Called when batch reaches a terminal state (completed, with or without
   *  partial failures). Inspect `status.failed` to distinguish full success
   *  from partial failure. */
  onComplete?: (status: BatchStatusResponse) => void;
  /** Called for infrastructure-level failures only: polling errors (e.g.
   *  404 when the Redis tracking key has expired after ~45 min of idle).
   *  NOT called for partial backup failures (failed > 0). */
  onError?: (error: string) => void;
  pollInterval?: number;
}

export function useConfigBackup(options: UseConfigBackupOptions = {}) {
  const { onComplete, onError, pollInterval = 2000 } = options;
  const queryClient = useQueryClient();
  const [batchId, setBatchId] = useState<string | null>(null);

  // Stable callback refs (React 18 pattern — useEffectEvent is React 19.2+)
  const onCompleteRef = useRef(onComplete);
  const onErrorRef = useRef(onError);
  onCompleteRef.current = onComplete;
  onErrorRef.current = onError;

  // Recover active batch from sessionStorage on mount
  useEffect(() => {
    const saved = sessionStorage.getItem(STORAGE_KEY);
    if (!saved) return;
    try {
      const { batchId: savedId, startedAt, timeoutMs } = JSON.parse(saved);
      if (typeof savedId !== "string" || !Number.isFinite(startedAt)) {
        sessionStorage.removeItem(STORAGE_KEY);
        return;
      }
      const effectiveTimeout = typeof timeoutMs === "number" ? timeoutMs : DEFAULT_TIMEOUT_MS;
      if (Date.now() - startedAt > effectiveTimeout) {
        sessionStorage.removeItem(STORAGE_KEY);
        return;
      }
      setBatchId(savedId);
      toast.loading("Resuming backup progress...", {
        id: `backup-${savedId}`,
        description: "Reconnecting...",
      });
    } catch {
      sessionStorage.removeItem(STORAGE_KEY);
    }
  }, []);

  // Synchronous guard against double-click (React state updates are async)
  const inFlightRef = useRef(false);

  // Start backup mutation
  const backupMutation = useMutation({
    mutationFn: () => configsApi.backupAll(),
    onSuccess: (result) => {
      if (!result.batch_id) {
        sessionStorage.removeItem(STORAGE_KEY);
        if (result.device_count > 0) {
          toast.success(`Triggered backup for ${result.device_count} devices`, {
            description: "Progress tracking unavailable",
          });
        } else {
          toast.success("No devices to backup");
        }
        queryClient.invalidateQueries({ queryKey: ["config-backup", "summary"] });
        return;
      }
      setBatchId(result.batch_id);
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify({
        batchId: result.batch_id,
        startedAt: Date.now(),
        timeoutMs: DEFAULT_TIMEOUT_MS, // Updated to real value on first poll response
      }));
      toast.loading(`Config backup started for ${result.device_count} devices`, {
        id: `backup-${result.batch_id}`,
        description: "Processing...",
        duration: DEFAULT_TIMEOUT_MS + 60_000, // Safety net: auto-dismiss after timeout + 1min buffer
      });
    },
    onError: (error: Error) => {
      toast.error("Failed to start backup", { description: error.message });
      onErrorRef.current?.(error.message);
    },
    onSettled: () => {
      inFlightRef.current = false;
    },
  });

  // Poll batch status via TanStack Query refetchInterval (v5 function form)
  // structuralSharing (default true) prevents re-renders on unchanged poll data
  const { data: status, error: pollError } = useQuery({
    queryKey: ["backup-batch-status", batchId],
    queryFn: () => configsApi.getBatchStatus(batchId!),
    enabled: !!batchId,
    refetchInterval: (query) => {
      if (query.state.data?.ready || query.state.error) return false;
      return pollInterval;
    },
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: true,
    retry: false,
  });

  // Update toast with intermediate polling progress
  useEffect(() => {
    if (!status || !batchId || status.ready) return;
    toast.loading(`Config backup in progress`, {
      id: `backup-${batchId}`,
      description: formatBackupProgress({
        total: status.total,
        success: status.success,
        failed: status.failed,
        pending: status.pending,
      }),
    });
  }, [status, status?.success, status?.failed, status?.total, batchId, status?.ready]);

  // Sync real timeout from API into sessionStorage (first poll response)
  const timeoutSyncedRef = useRef(false);
  useEffect(() => {
    if (!status?.timeout_seconds || !batchId || timeoutSyncedRef.current) return;
    timeoutSyncedRef.current = true;
    const saved = sessionStorage.getItem(STORAGE_KEY);
    if (saved) {
      try {
        const parsed = JSON.parse(saved);
        parsed.timeoutMs = status.timeout_seconds * 1000;
        sessionStorage.setItem(STORAGE_KEY, JSON.stringify(parsed));
      } catch { /* ignore parse errors */ }
    }
  }, [status?.timeout_seconds, batchId]);

  // Handle completion (toast + cleanup)
  const prevReadyRef = useRef(false);
  useEffect(() => {
    if (!status?.ready || !batchId) return;

    // Defensive: if BE sends an unknown status (e.g. stale old-version BE
    // still emitting legacy timeout status during BE→FE deploy window), refuse to
    // treat as terminal AND do not mark prevReadyRef — leaves the slot
    // open so the next poll (after BE finishes deploying, or the TanStack
    // Query refetches for any reason) can still fire the terminal logic.
    // This is a minimum runtime gate replacing operator-discipline-only
    // deploy ordering. Trade-off: if this branch fires, refetchInterval
    // stops on ready=true and UI shows loading toast with no terminal
    // until BE deploy completes and next poll cycle triggers — acceptable
    // degraded state vs false success toast.
    if (status.status !== "running" && status.status !== "completed") {
      return;
    }

    if (prevReadyRef.current) return;
    prevReadyRef.current = true;

    sessionStorage.removeItem(STORAGE_KEY);

    const description = formatBackupResult({
      total: status.total,
      success: status.success,
      failed: status.failed,
      pending: status.pending,
    });

    if (status.failed > 0) {
      toast.error("Config backup completed with errors", {
        id: `backup-${batchId}`, description, duration: 10000,
      });
    } else {
      toast.success("Config backup completed", {
        id: `backup-${batchId}`, description, duration: 10000,
      });
    }
    onCompleteRef.current?.(status);

    queryClient.invalidateQueries({ queryKey: ["config-backup", "summary"] });
    setBatchId(null);
    // Intentional deps: queryClient is stable per provider, formatBackupResult is a module import,
    // onCompleteRef/onErrorRef are refs. Only reactive state values listed below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status?.ready, status?.status, batchId, queryClient]);

  // Handle polling error (404 expired vs infrastructure outage)
  const prevErrorRef = useRef(false);
  useEffect(() => {
    if (!pollError || !batchId || prevErrorRef.current) return;
    prevErrorRef.current = true;
    sessionStorage.removeItem(STORAGE_KEY);
    if (isNotFoundError(pollError)) {
      toast.error("Config backup tracking lost", {
        id: `backup-${batchId}`,
        description: "Batch expired or unavailable. Check device backup status manually.",
        duration: 10000,
      });
      onErrorRef.current?.("Batch tracking lost");
    } else {
      toast.error("Config backup status unavailable", {
        id: `backup-${batchId}`,
        description: "Tracking service temporarily unavailable. Check again shortly.",
        duration: 10000,
      });
      onErrorRef.current?.("Batch status unavailable");
    }
    setBatchId(null);
  }, [pollError, batchId]);

  const isPolling = !!batchId && !status?.ready && !pollError;

  const { mutate, isPending: isMutating } = backupMutation;
  const startBackup = useCallback(() => {
    if (inFlightRef.current || isMutating || isPolling) return;
    inFlightRef.current = true;
    prevReadyRef.current = false;
    prevErrorRef.current = false;
    timeoutSyncedRef.current = false;
    mutate();
  }, [mutate, isMutating, isPolling]);

  const reset = useCallback(() => {
    if (batchId) {
      toast.dismiss(`backup-${batchId}`);
      queryClient.removeQueries({ queryKey: ["backup-batch-status", batchId] });
    }
    setBatchId(null);
    prevReadyRef.current = false;
    prevErrorRef.current = false;
    timeoutSyncedRef.current = false;
    sessionStorage.removeItem(STORAGE_KEY);
  }, [batchId, queryClient]);

  return {
    startBackup,
    reset,
    batchId,
    status: status ?? null,
    data: backupMutation.data ?? null,
    isPolling,
    isPending: isMutating || isPolling,
  };
}
