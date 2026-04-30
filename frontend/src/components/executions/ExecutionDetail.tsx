"use client";

import dynamic from "next/dynamic";
import { useEffect, useState, useRef, useMemo } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { executionsApi } from "@/lib/api/executions";
import { configsApi } from "@/lib/api/configs";
import type { Execution } from "@/types/execution";
import { getDisplayStatus } from "@/types/execution";
import type { ExecutionUpdate } from "@/types/execution";
import { createExecutionWebSocket } from "@/lib/websocket";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import Link from "next/link";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { toast } from "sonner";
import {
  CheckCircle,
  AlertCircle,
  Loader2,
  MinusCircle,
  RotateCw,
  XCircle,
  Server,
  FileCode,
  ChevronRight,
  ChevronDown,
  ChevronUp,
  Download,
  ExternalLink,
  Copy,
} from "lucide-react";
import { format } from "date-fns";
import Ansi from "ansi-to-react";
import { ConfigDiffSummary } from "./ConfigDiffSummary";

interface ExecutionDetailProps {
  executionId: string;
}

const MonacoConfigDiffPreview = dynamic(
  () =>
    import("./MonacoConfigDiffPreview").then(
      (mod) => mod.MonacoConfigDiffPreview
    ),
  {
    ssr: false,
    loading: () => (
      <div className="flex items-center gap-2 rounded-md border bg-muted/30 px-3 py-2 text-xs text-muted-foreground">
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
        Loading Monaco diff preview...
      </div>
    ),
  }
);

// Highlight keywords in output
const highlightKeywords = (text: string) => {
  const keywords = [
    { pattern: /\b(error|failed|failure|err)\b/gi, className: "text-red-500 font-semibold" },
    { pattern: /\b(success|succeed|successful|succeeded|ok|passed)\b/gi, className: "text-green-500 font-semibold" },
    { pattern: /\b(warning|warn)\b/gi, className: "text-yellow-500 font-semibold" },
  ];

  let result = text;
  keywords.forEach(({ pattern, className }) => {
    result = result.replace(pattern, (match) => `<span class="${className}">${match}</span>`);
  });
  return result;
};

export function ExecutionDetail({ executionId }: ExecutionDetailProps) {
  const queryClient = useQueryClient();
  const [logs, setLogs] = useState<string>("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [isScriptExpanded, setIsScriptExpanded] = useState(false);
  const [isMonacoDiffExpanded, setIsMonacoDiffExpanded] = useState(false);
  const logsViewportRef = useRef<HTMLDivElement>(null);
  const wsRef = useRef<ReturnType<typeof createExecutionWebSocket> | null>(
    null
  );

  // Fetch execution details
  const { data: execution, isLoading } = useQuery({
    queryKey: ["execution", executionId],
    queryFn: () => executionsApi.get(executionId),
  });

  const preConfigId =
    typeof execution?.output?.pre_config_id === "string"
      ? execution.output.pre_config_id
      : undefined;
  const preConfigError =
    typeof execution?.output?.pre_config_error === "string"
      ? execution.output.pre_config_error
      : undefined;
  const rollbackError =
    typeof execution?.output?.rollback_error === "string"
      ? execution.output.rollback_error
      : undefined;
  const postConfigId =
    typeof execution?.output?.post_config_id === "string"
      ? execution.output.post_config_id
      : undefined;
  const rollbackConfigId =
    typeof execution?.output?.rollback_config_id === "string"
      ? execution.output.rollback_config_id
      : undefined;
  const diffRightId = postConfigId ?? rollbackConfigId;
  const hasDiffPair = !!preConfigId && !!diffRightId;
  const configUnchanged = hasDiffPair && preConfigId === diffRightId;
  const hasDetailedDiff = hasDiffPair && !configUnchanged;
  const diffUnavailableReason = preConfigError
    ? "Diff is unavailable because pre-change capture failed."
    : preConfigId && !diffRightId
      ? "Diff is unavailable because no post-execution config is available."
      : null;

  const shouldLoadMonacoPreview =
    isMonacoDiffExpanded && hasDetailedDiff;

  const {
    data: preConfigPreview,
    isLoading: isPreConfigPreviewLoading,
    isError: isPreConfigPreviewError,
  } = useQuery({
    queryKey: ["config", preConfigId],
    queryFn: () => configsApi.get(preConfigId!),
    enabled: shouldLoadMonacoPreview,
  });

  const {
    data: postOrRollbackConfigPreview,
    isLoading: isPostConfigPreviewLoading,
    isError: isPostConfigPreviewError,
  } = useQuery({
    queryKey: ["config", diffRightId],
    queryFn: () => configsApi.get(diffRightId!),
    enabled: shouldLoadMonacoPreview,
  });
  const isMonacoPreviewLoading =
    isPreConfigPreviewLoading || isPostConfigPreviewLoading;
  const hasMonacoPreviewError =
    isPreConfigPreviewError || isPostConfigPreviewError;

  // Fetch execution logs
  const { data: initialLogs } = useQuery({
    queryKey: ["execution-logs", executionId],
    queryFn: () => executionsApi.getLogs(executionId),
    enabled: !!execution,
  });

  // Retry execution mutation
  const retryMutation = useMutation({
    mutationFn: executionsApi.retry,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["execution", executionId] });
      queryClient.invalidateQueries({ queryKey: ["executions"] });
      toast.success("Execution retried successfully");
    },
    onError: (error: any) => {
      toast.error(error.message || "Failed to retry execution");
    },
  });

  // Cancel execution mutation
  const cancelMutation = useMutation({
    mutationFn: executionsApi.cancel,
    onSuccess: async () => {
      queryClient.setQueryData(
        ["execution", executionId],
        (old: Execution | undefined) => {
          if (!old) return old;
          return {
            ...old,
            status: "cancelled" as const,
            error_message: "Execution cancelled by user",
            end_time: new Date().toISOString(),
          };
        }
      );

      toast.success("Execution cancelled successfully");

      await new Promise((resolve) => setTimeout(resolve, 500));
      queryClient.invalidateQueries({ queryKey: ["execution", executionId] });
      queryClient.invalidateQueries({ queryKey: ["executions"] });
    },
    onError: (error: any) => {
      toast.error(error.message || "Failed to cancel execution");
    },
  });

  // Setup WebSocket for real-time updates
  useEffect(() => {
    if (!execution) return;

    if (execution.status === "running" || execution.status === "pending") {
      setIsStreaming(true);

      const ws = createExecutionWebSocket(executionId);
      wsRef.current = ws;

      ws.on<ExecutionUpdate>("status", (data) => {
        if (data.type === "status") {
          queryClient.invalidateQueries({
            queryKey: ["execution", executionId],
          });
        }
      });

      ws.on<ExecutionUpdate>("log", (data) => {
        if (data.type === "log") {
          setLogs((prev) => prev + data.message + "\n");
        }
      });

      ws.connect();

      return () => {
        ws.disconnect();
        wsRef.current = null;
        setIsStreaming(false);
      };
    } else {
      if (initialLogs) {
        setLogs(initialLogs);
      }
    }
  }, [execution, executionId, initialLogs, queryClient]);

  // Auto-scroll logs area to bottom only while streaming
  useEffect(() => {
    if (isStreaming && logsViewportRef.current) {
      const viewport = logsViewportRef.current;
      viewport.scrollTo({ top: viewport.scrollHeight, behavior: "smooth" });
    }
  }, [logs, isStreaming]);

  const handleRetry = () => {
    if (
      confirm(
        `Are you sure you want to retry this execution? This will create a new execution.`
      )
    ) {
      retryMutation.mutate(executionId);
    }
  };

  const handleCancel = () => {
    if (
      confirm(
        `Are you sure you want to cancel this execution? This action cannot be undone.`
      )
    ) {
      cancelMutation.mutate(executionId);
    }
  };

  const handleDownloadLogs = () => {
    if (!logs) return;
    const blob = new Blob([logs], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `execution-${executionId.slice(0, 8)}-logs.txt`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const formatDuration = (duration?: number) => {
    if (!duration) return "N/A";
    if (duration < 60) return `${duration}s`;
    const minutes = Math.floor(duration / 60);
    const seconds = duration % 60;
    return `${minutes}m ${seconds}s`;
  };

  // Build device location string
  const deviceLocation = useMemo(() => {
    if (!execution?.device) return null;
    const parts: string[] = [];
    if (execution.device.device_type) parts.push(execution.device.device_type);
    if (execution.device.region) parts.push(execution.device.region);
    if (execution.device.site_id) parts.push(execution.device.site_id);
    return parts.length > 0 ? parts.join(" · ") : null;
  }, [execution?.device]);

  // Highlighted output
  const highlightedOutput = useMemo(() => {
    if (!execution?.output) return null;
    const outputStr = JSON.stringify(execution.output, null, 2);
    return highlightKeywords(outputStr);
  }, [execution?.output]);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center p-8">
        <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
      </div>
    );
  }

  if (!execution) {
    return (
      <div className="rounded-lg border border-destructive bg-destructive/10 p-4">
        <p className="text-sm text-destructive">Execution not found</p>
      </div>
    );
  }

  const displayStatus = getDisplayStatus(execution);

  return (
    <div className="space-y-6">
      {/* Action Buttons */}
      <div className="flex items-center justify-end gap-2">
        {(execution.status === "failed" ||
          displayStatus === "cancelled") && (
          <Button
            onClick={handleRetry}
            disabled={retryMutation.isPending}
            variant="outline"
            size="sm"
          >
            {retryMutation.isPending ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <RotateCw className="mr-2 h-4 w-4" />
            )}
            Retry
          </Button>
        )}
        {execution.status === "running" && (
          <Button
            onClick={handleCancel}
            disabled={cancelMutation.isPending}
            variant="destructive"
            size="sm"
          >
            {cancelMutation.isPending ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <XCircle className="mr-2 h-4 w-4" />
            )}
            Cancel
          </Button>
        )}
      </div>

      {/* Two-Column Layout */}
      <div className="grid lg:grid-cols-3 gap-6">
        {/* Left Column: Main Info (2/3) */}
        <div className="lg:col-span-2 space-y-6">
          {/* Device & Task Card */}
          <Card>
            <CardHeader className="border-b">
              <CardTitle className="text-lg font-semibold">Device & Task</CardTitle>
            </CardHeader>
            <CardContent className="p-4">
              <div className="grid sm:grid-cols-2 gap-4">
                {/* Device */}
                <div className="space-y-1">
                  <div className="text-xs text-muted-foreground">Device</div>
                  {execution.device ? (
                    <>
                      <div className="flex items-center gap-2">
                        <Server className="h-4 w-4 text-muted-foreground" />
                        <Link
                          href={`/devices/${execution.device.id}`}
                          className="font-medium text-primary hover:underline"
                        >
                          {execution.device.hostname}
                        </Link>
                      </div>
                      {execution.device.ip_address && (
                        <div className="text-xs text-muted-foreground font-mono">
                          {execution.device.ip_address}
                        </div>
                      )}
                      {deviceLocation && (
                        <div className="text-xs text-muted-foreground">
                          {deviceLocation}
                        </div>
                      )}
                    </>
                  ) : execution.device_id ? (
                    <div className="text-sm text-muted-foreground truncate">
                      {execution.device_id.substring(0, 8)}...
                    </div>
                  ) : (
                    <div className="text-sm text-muted-foreground">N/A</div>
                  )}
                </div>
                {/* Task */}
                <div className="space-y-1">
                  <div className="text-xs text-muted-foreground">Task</div>
                  {execution.task ? (
                    <>
                      <div className="flex items-center gap-2">
                        <FileCode className="h-4 w-4 text-muted-foreground" />
                        <Link
                          href={`/tasks/${execution.task.id}`}
                          className="font-medium text-primary hover:underline"
                        >
                          {execution.task.name}
                        </Link>
                      </div>
                      {execution.task.task_type && (
                        <div className="text-xs text-muted-foreground">
                          Type: {execution.task.task_type}
                        </div>
                      )}
                    </>
                  ) : (
                    <div className="text-sm text-muted-foreground truncate">
                      {execution.task_id.substring(0, 8)}...
                    </div>
                  )}
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Config Snapshots */}
          <Card>
            <CardHeader className="border-b">
              <CardTitle className="text-lg font-semibold">Config Snapshots</CardTitle>
            </CardHeader>
            <CardContent className="p-4">
              <div className="grid sm:grid-cols-3 gap-4">
                {/* Pre-change */}
                <div className="p-3 rounded-lg border bg-muted/30">
                  <div className="text-xs text-muted-foreground mb-1">Pre-change</div>
                  <div className="flex items-center gap-2">
                    {preConfigId ? (
                      <span className="inline-flex items-center gap-1 text-xs text-green-600">
                        <CheckCircle className="h-3 w-3" />
                        Available
                      </span>
                    ) : preConfigError ? (
                      <span className="inline-flex items-center gap-1 text-xs text-red-500">
                        <AlertCircle className="h-3 w-3" />
                        Failed
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                        <MinusCircle className="h-3 w-3" />
                        N/A
                      </span>
                    )}
                  </div>
                  {preConfigId && (
                    <Link
                      href={`/configs/${preConfigId}`}
                      className="mt-2 text-xs text-primary hover:underline block"
                    >
                      View Config
                    </Link>
                  )}
                </div>
                {/* Post-change */}
                <div className="p-3 rounded-lg border bg-muted/30">
                  <div className="text-xs text-muted-foreground mb-1">Post-change</div>
                  <div className="flex items-center gap-2">
                    {postConfigId ? (
                      <span className="inline-flex items-center gap-1 text-xs text-green-600">
                        <CheckCircle className="h-3 w-3" />
                        Available
                      </span>
                    ) : rollbackConfigId ? (
                      <span className="inline-flex items-center gap-1 text-xs text-yellow-600">
                        <RotateCw className="h-3 w-3" />
                        Rollback
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                        <MinusCircle className="h-3 w-3" />
                        N/A
                      </span>
                    )}
                  </div>
                  {(postConfigId || rollbackConfigId) && (
                    <Link
                      href={`/configs/${postConfigId || rollbackConfigId}`}
                      className="mt-2 text-xs text-primary hover:underline block"
                    >
                      View Config
                    </Link>
                  )}
                </div>
                {/* Diff */}
                <div className="p-3 rounded-lg border bg-muted/30">
                  <div className="text-xs text-muted-foreground mb-1">Diff</div>
                  <div className="flex items-center gap-2">
                    {configUnchanged ? (
                      <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                        <MinusCircle className="h-3 w-3" />
                        No Changes
                      </span>
                    ) : hasDiffPair ? (
                      <span className="inline-flex items-center gap-1 text-xs text-green-600">
                        <CheckCircle className="h-3 w-3" />
                        Available
                      </span>
                    ) : preConfigError ? (
                      <span className="inline-flex items-center gap-1 text-xs text-red-500">
                        <AlertCircle className="h-3 w-3" />
                        Unavailable
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                        <MinusCircle className="h-3 w-3" />
                        N/A
                      </span>
                    )}
                  </div>
                  {hasDiffPair && (
                    <Link
                      href={`/executions/${execution.id}/diff`}
                      className="mt-1 text-xs text-primary hover:underline inline-flex items-center gap-1"
                    >
                      Open Full Diff Page
                      <ExternalLink className="h-3 w-3" />
                    </Link>
                  )}
                </div>
              </div>
              {diffUnavailableReason && (
                <div className="mt-3 text-xs text-red-500">
                  {diffUnavailableReason}
                </div>
              )}
              {hasDetailedDiff && (
                <div className="mt-4 border-t pt-4">
                  <div className="mb-2 text-xs font-medium text-muted-foreground">
                    Diff Summary
                  </div>
                  <ConfigDiffSummary preConfigId={preConfigId} postConfigId={diffRightId} />
                </div>
              )}
              {hasDetailedDiff && (
                <div className="mt-4 border-t pt-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="text-xs font-medium text-muted-foreground">
                      Detailed Preview
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() =>
                        setIsMonacoDiffExpanded((prev) => !prev)
                      }
                    >
                      {isMonacoDiffExpanded ? "Hide Monaco Preview" : "Show Monaco Preview"}
                      {isMonacoDiffExpanded ? (
                        <ChevronUp className="ml-1.5 h-3.5 w-3.5" />
                      ) : (
                        <ChevronDown className="ml-1.5 h-3.5 w-3.5" />
                      )}
                    </Button>
                  </div>

                  {isMonacoDiffExpanded &&
                    (isMonacoPreviewLoading ? (
                      <div className="flex items-center gap-2 rounded-md border bg-muted/30 px-3 py-2 text-xs text-muted-foreground">
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        Loading Monaco diff preview...
                      </div>
                    ) : hasMonacoPreviewError ? (
                      <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                        Unable to load Monaco diff preview.
                      </div>
                    ) : typeof preConfigPreview?.content === "string" &&
                      typeof postOrRollbackConfigPreview?.content === "string" ? (
                      <MonacoConfigDiffPreview
                        originalContent={preConfigPreview.content}
                        modifiedContent={postOrRollbackConfigPreview.content}
                        originalLabel="Pre-change Config"
                        modifiedLabel={postConfigId ? "Post-change Config" : "Rollback Config"}
                      />
                    ) : (
                      <div className="rounded-md border bg-muted/30 px-3 py-2 text-xs text-muted-foreground">
                        Monaco diff preview is not available.
                      </div>
                    ))}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Executed Script (Collapsible) */}
          {(execution as any).script_content && (
            <Card>
              <div
                className="p-6 border-b cursor-pointer hover:bg-muted/50 transition-colors"
                onClick={() => setIsScriptExpanded(!isScriptExpanded)}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <CardTitle className="text-lg font-semibold">Executed Script</CardTitle>
                    <ChevronRight
                      className={`h-4 w-4 text-muted-foreground transition-transform ${
                        isScriptExpanded ? "rotate-90" : ""
                      }`}
                    />
                    {(execution as any).script_name && (
                      <span className="text-xs text-muted-foreground">
                        {(execution as any).script_name}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    {(execution as any).script_version && (
                      <Badge variant="outline" className="text-xs">
                        v{(execution as any).script_version}
                      </Badge>
                    )}
                    {(execution as any).script_id && (
                      <Link
                        href={`/scripts/${(execution as any).script_id}`}
                        className="text-xs text-primary hover:underline flex items-center gap-1"
                        onClick={(e) => e.stopPropagation()}
                      >
                        View in Scripts
                        <ExternalLink className="h-3 w-3" />
                      </Link>
                    )}
                  </div>
                </div>
              </div>
              {isScriptExpanded && (
                <CardContent className="p-4 border-b">
                  <div className="text-xs text-muted-foreground mb-2 flex items-center justify-between">
                    <span>Snapshot captured at execution time</span>
                    <button
                      onClick={() => {
                        navigator.clipboard.writeText((execution as any).script_content);
                        toast.success("Script copied to clipboard");
                      }}
                      className="text-primary hover:underline"
                    >
                      Copy Script
                    </button>
                  </div>
                  <ScrollArea className="h-[300px] w-full rounded-lg bg-gray-900 p-4">
                    <pre className="text-xs font-mono text-gray-100 whitespace-pre-wrap">
                      {(execution as any).script_content}
                    </pre>
                  </ScrollArea>
                </CardContent>
              )}
            </Card>
          )}

          {/* Execution Logs */}
          <Card>
            <div className="p-6 border-b">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <CardTitle className="text-lg font-semibold">Execution Logs</CardTitle>
                  {isStreaming && (
                    <Badge variant="outline" className="text-xs">
                      <Loader2 className="mr-1 h-3 w-3 animate-spin" />
                      Streaming
                    </Badge>
                  )}
                </div>
                <div className="flex items-center gap-1">
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      if (logs) {
                        navigator.clipboard.writeText(logs);
                        toast.success("Logs copied to clipboard");
                      }
                    }}
                    disabled={!logs}
                  >
                    <Copy className="h-4 w-4 mr-1" />
                    Copy
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={handleDownloadLogs}
                    disabled={!logs}
                  >
                    <Download className="h-4 w-4 mr-1" />
                    Download
                  </Button>
                </div>
              </div>
            </div>
            <CardContent className="p-4">
              <ScrollArea viewportRef={logsViewportRef} className="h-[300px] w-full rounded-lg border bg-gray-900 p-4">
                <div className="text-sm font-mono whitespace-pre-wrap text-white">
                  {logs ? (
                    <Ansi linkify={false}>
                      {logs.replace(/\\n/g, "\n").replace(/\\t/g, "\t")}
                    </Ansi>
                  ) : (
                    <span className="text-gray-400">
                      No logs available
                    </span>
                  )}
                </div>
              </ScrollArea>
            </CardContent>
          </Card>
        </div>

        {/* Right Column: Metadata (1/3) */}
        <div className="space-y-6">
          {/* Status Card with color */}
          {displayStatus === "completed" && (
            <Card className="border-emerald-200 bg-emerald-50 dark:border-emerald-800 dark:bg-emerald-950">
              <CardContent className="p-4 flex items-center gap-3">
                <div className="p-2 rounded-full bg-emerald-100 dark:bg-emerald-900">
                  <CheckCircle className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
                </div>
                <div>
                  <div className="font-semibold text-emerald-800 dark:text-emerald-200">Completed Successfully</div>
                  <div className="text-xs text-emerald-600 dark:text-emerald-400">No errors detected</div>
                </div>
              </CardContent>
            </Card>
          )}
          {displayStatus === "failed" && (
            <Card className="border-red-200 bg-red-50 dark:border-red-800 dark:bg-red-950">
              <CardContent className="p-4 flex items-center gap-3">
                <div className="p-2 rounded-full bg-red-100 dark:bg-red-900">
                  <AlertCircle className="h-5 w-5 text-red-600 dark:text-red-400" />
                </div>
                <div>
                  <div className="font-semibold text-red-800 dark:text-red-200">Execution Failed</div>
                  <div className="text-xs text-red-600 dark:text-red-400">See error details below</div>
                </div>
              </CardContent>
            </Card>
          )}
          {displayStatus === "running" && (
            <Card className="border-blue-200 bg-blue-50 dark:border-blue-800 dark:bg-blue-950">
              <CardContent className="p-4 flex items-center gap-3">
                <div className="p-2 rounded-full bg-blue-100 dark:bg-blue-900">
                  <Loader2 className="h-5 w-5 text-blue-600 dark:text-blue-400 animate-spin" />
                </div>
                <div>
                  <div className="font-semibold text-blue-800 dark:text-blue-200">Running</div>
                  <div className="text-xs text-blue-600 dark:text-blue-400">Execution in progress</div>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Timeline Card (includes Duration & Retry) */}
          <Card>
            <CardHeader className="border-b">
              <CardTitle className="text-lg font-semibold">Timeline</CardTitle>
            </CardHeader>
            <CardContent className="p-4 space-y-3 text-sm">
              <div className="flex justify-between">
                <span className="text-muted-foreground">Created</span>
                <span className="font-mono text-xs">
                  {format(new Date(execution.created_at), "MMM dd, HH:mm:ss")}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Started</span>
                <span className="font-mono text-xs">
                  {execution.start_time
                    ? format(new Date(execution.start_time), "MMM dd, HH:mm:ss")
                    : "Not started"}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Ended</span>
                <span className="font-mono text-xs">
                  {execution.end_time
                    ? format(new Date(execution.end_time), "MMM dd, HH:mm:ss")
                    : "In progress"}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Duration</span>
                <span className="font-medium">{formatDuration(execution.duration)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Retry Count</span>
                <span>{execution.retry_count}</span>
              </div>
            </CardContent>
          </Card>

          {/* Run Context Card */}
          <Card>
            <CardHeader className="border-b">
              <CardTitle className="text-lg font-semibold">Run Context</CardTitle>
            </CardHeader>
            <CardContent className="p-4 space-y-3 text-sm">
              <div className="flex justify-between">
                <span className="text-muted-foreground">Run ID</span>
                {execution.run_id ? (
                  <Link
                    href={`/executions/runs/${execution.run_id}`}
                    className="font-mono text-xs text-primary hover:underline"
                  >
                    {execution.run_id.slice(0, 8)}
                  </Link>
                ) : (
                  <span className="text-xs text-muted-foreground">-</span>
                )}
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Trigger</span>
                <span>{execution.triggered_by ? "Manual" : "System"}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Triggered By</span>
                <span>
                  {execution.user
                    ? execution.user.username
                    : execution.triggered_by || "System"}
                </span>
              </div>
            </CardContent>
          </Card>

          {/* Error Message Card */}
          {execution.error_message && (
            <Card className="border-destructive/50">
              <CardHeader className="border-b">
                <CardTitle className="text-lg font-semibold flex items-center gap-2 text-destructive">
                  <AlertCircle className="h-4 w-4" />
                  Error Message
                </CardTitle>
              </CardHeader>
              <CardContent className="p-4">
                <div className="rounded-md bg-destructive/10 p-3">
                  <p className="text-sm text-destructive font-mono whitespace-pre-wrap">
                    {execution.error_message}
                  </p>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Pre-config Error */}
          {preConfigError && (
            <Card className="border-destructive/50">
              <CardHeader className="border-b">
                <CardTitle className="text-lg font-semibold flex items-center gap-2 text-destructive">
                  <AlertCircle className="h-4 w-4" />
                  Pre-change config capture failed
                </CardTitle>
              </CardHeader>
              <CardContent className="p-4">
                <div className="rounded-md bg-destructive/10 p-3">
                  <p className="text-sm text-destructive font-mono whitespace-pre-wrap">
                    {preConfigError}
                  </p>
                  <p className="mt-2 text-xs text-destructive/80">
                    Diff is unavailable because pre-change capture failed.
                  </p>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Rollback Error */}
          {rollbackError && (
            <Card className="border-destructive/50">
              <CardHeader className="border-b">
                <CardTitle className="text-lg font-semibold flex items-center gap-2 text-destructive">
                  <AlertCircle className="h-4 w-4" />
                  Rollback failed
                </CardTitle>
              </CardHeader>
              <CardContent className="p-4">
                <div className="rounded-md bg-destructive/10 p-3">
                  <p className="text-sm text-destructive font-mono whitespace-pre-wrap">
                    {rollbackError}
                  </p>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Output Card with keyword highlighting */}
          {execution.output && Object.keys(execution.output).length > 0 && (
            <Card>
              <CardHeader className="border-b">
                <CardTitle className="text-lg font-semibold">Output</CardTitle>
              </CardHeader>
              <CardContent className="p-4">
                <ScrollArea className="h-[200px] w-full rounded-md bg-muted p-3">
                  <pre
                    className="text-xs font-mono whitespace-pre-wrap"
                    dangerouslySetInnerHTML={{ __html: highlightedOutput || "" }}
                  />
                </ScrollArea>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
