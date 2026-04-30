"use client";

import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import Link from "next/link";
import {
  Activity,
  ArrowLeft,
  Ban,
  CheckCircle2,
  Clock,
  RefreshCw,
  Search,
  StopCircle,
  XCircle,
} from "lucide-react";

import { executionRunsApi } from "@/lib/api/execution-runs";
import { executionsApi } from "@/lib/api/executions";
import type { ExecutionRunReasonBucket } from "@/types/execution-run";
import type { Execution } from "@/types/execution";
import { EXECUTION_STATUS_COLORS, getDisplayStatus } from "@/types/execution";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { cn } from "@/lib/utils";
import { toast } from "sonner";
import { ExecutionRunErrorSummaryCard } from "./ExecutionRunErrorSummaryCard";
import { useExecutionRunRealtime } from "@/hooks/useExecutionRunRealtime";
import { ExecutionRunMonitoringTable } from "./ExecutionRunMonitoringTable";
import { ExecutionRunDeviceSheet } from "./ExecutionRunDeviceSheet";
import { AIReviewButton } from "./AIReviewButton";
import { AIReviewSection } from "./AIReviewSection";
import { formatRunScopeSummary } from "@/lib/execution-run-display";

interface ExecutionRunDetailProps {
  runId: string;
}

const statusLabels: Record<string, string> = {
  pending: "Pending",
  running: "Running",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
};

const triggerLabels: Record<string, string> = {
  manual: "Manual",
  schedule: "Scheduled",
};

const RUN_PAGE_SIZE = 100;
const EMPTY_EXECUTIONS: Execution[] = [];

const normalizeGroupValue = (value?: string | null) => {
  const trimmed = value?.trim();
  return trimmed && trimmed.length > 0 ? trimmed : "Unassigned";
};

export function ExecutionRunDetail({ runId }: ExecutionRunDetailProps) {
  const queryClient = useQueryClient();
  const [selectedReason, setSelectedReason] = useState<string | null>(null);
  const [filters, setFilters] = useState({
    region: "all",
    site: "all",
    status: "all",
    search: "",
  });
  const [selectedExecutionId, setSelectedExecutionId] = useState<string | null>(
    null
  );
  const [isSheetOpen, setIsSheetOpen] = useState(false);

  const { data: run, isLoading } = useQuery({
    queryKey: ["execution-run", runId],
    queryFn: () => executionRunsApi.get(runId),
    // Poll run status while running as fallback for WebSocket
    // This ensures UI updates even if WebSocket misses the final state
    refetchInterval: (query) => {
      const currentStatus = query.state.data?.status;
      return currentStatus === "running" ? 3000 : false;
    },
  });

  // Only enable WebSocket for running state to avoid connection errors for terminal states
  const isRunning = run?.status === "running";
  const realtimeUpdate = useExecutionRunRealtime(runId, isRunning);

  useEffect(() => {
    if (!realtimeUpdate) return;

    queryClient.setQueryData(
      ["execution-run", runId],
      (old: typeof run | undefined) => {
        if (!old) return old;
        return {
          ...old,
          ...realtimeUpdate,
        };
      }
    );
  }, [queryClient, realtimeUpdate, runId]);

  const retryFailedMutation = useMutation({
    mutationFn: () => executionRunsApi.retryFailed(runId),
    onSuccess: (newRun) => {
      toast.success("Retry started");
      queryClient.invalidateQueries({ queryKey: ["execution-run", runId] });
      queryClient.invalidateQueries({ queryKey: ["execution-runs"] });
      if (newRun?.id) {
        queryClient.invalidateQueries({ queryKey: ["execution-run", newRun.id] });
      }
    },
    onError: (error: any) => {
      toast.error(error?.message || "Failed to retry run");
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => executionRunsApi.cancel(runId),
    onSuccess: () => {
      toast.success("Cancel request sent");
      queryClient.invalidateQueries({ queryKey: ["execution-run", runId] });
      queryClient.invalidateQueries({ queryKey: ["execution-runs"] });
    },
    onError: (error: any) => {
      toast.error(error?.message || "Failed to cancel run");
    },
  });

  const { data: executionsData, isLoading: isExecutionsLoading } = useQuery({
    queryKey: ["executions", { run_id: runId, page_size: RUN_PAGE_SIZE }],
    queryFn: async () => {
      const firstPage = await executionsApi.list({
        run_id: runId,
        page: 1,
        page_size: RUN_PAGE_SIZE,
      });

      const totalPages = firstPage.pagination?.total_pages ?? 1;
      if (totalPages <= 1) {
        return firstPage;
      }

      const remainingPages = Array.from(
        { length: totalPages - 1 },
        (_, index) => index + 2
      );

      const additionalPages = await Promise.all(
        remainingPages.map((page) =>
          executionsApi.list({ run_id: runId, page, page_size: RUN_PAGE_SIZE })
        )
      );

      return {
        ...firstPage,
        data: [
          ...firstPage.data,
          ...additionalPages.flatMap((response) => response.data ?? []),
        ],
      };
    },
    enabled: !!runId,
    // Keep polling while running, and do one final refetch when run ends
    refetchInterval: run?.status === "running" ? 5000 : false,
  });

  // Final refetch when run transitions to terminal state to ensure UI consistency
  useEffect(() => {
    if (run?.status && run.status !== "running") {
      queryClient.invalidateQueries({
        queryKey: ["executions", { run_id: runId, page_size: RUN_PAGE_SIZE }],
      });
    }
  }, [run?.status, runId, queryClient]);

  const executions = executionsData?.data ?? EMPTY_EXECUTIONS;

  const regionOptions = useMemo(() => {
    const regions = new Set<string>();
    executions.forEach((execution) => {
      regions.add(normalizeGroupValue(execution.device?.region ?? null));
    });
    return Array.from(regions).sort();
  }, [executions]);

  const siteOptions = useMemo(() => {
    const sites = new Set<string>();
    executions.forEach((execution) => {
      const region = normalizeGroupValue(execution.device?.region ?? null);
      if (filters.region !== "all" && region !== filters.region) {
        return;
      }
      sites.add(normalizeGroupValue(execution.device?.site_id ?? null));
    });
    return Array.from(sites).sort();
  }, [executions, filters.region]);

  const filteredExecutions = useMemo(() => {
    const searchTerm = filters.search.trim().toLowerCase();
    return executions.filter((execution) => {
      const region = normalizeGroupValue(execution.device?.region ?? null);
      const siteId = normalizeGroupValue(execution.device?.site_id ?? null);

      if (filters.region !== "all" && region !== filters.region) {
        return false;
      }
      if (filters.site !== "all" && siteId !== filters.site) {
        return false;
      }
      if (
        filters.status !== "all" &&
        getDisplayStatus(execution) !== filters.status
      ) {
        return false;
      }

      if (searchTerm) {
        const haystack = [
          execution.device?.hostname,
          execution.device?.ip_address,
          execution.task?.name,
          execution.task_id,
        ]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(searchTerm)) {
          return false;
        }
      }

      if (
        selectedReason &&
        execution.status_reason_code !== selectedReason
      ) {
        return false;
      }

      return true;
    });
  }, [executions, filters, selectedReason]);

  const progress = useMemo(() => {
    if (!run) {
      return { percent: 0, completed: 0 };
    }
    const completed =
      run.success_count + run.failed_count + run.cancelled_count;
    const total = run.target_total || 0;
    const percent = total > 0 ? Math.round((completed / total) * 100) : 0;
    return { percent, completed };
  }, [run]);

  if (isLoading) {
    return <div>Loading...</div>;
  }

  if (!run) {
    return <div className="text-sm text-muted-foreground">Run not found.</div>;
  }

  const summaryItems = [
    {
      label: "Total",
      value: run.target_total,
      icon: Activity,
    },
    {
      label: "Succeeded",
      value: run.success_count,
      icon: CheckCircle2,
    },
    {
      label: "Failed",
      value: run.failed_count,
      icon: XCircle,
    },
    {
      label: "Running",
      value: run.running_count,
      icon: RefreshCw,
    },
    {
      label: "Pending",
      value: run.pending_count,
      icon: Clock,
    },
    {
      label: "Cancelled",
      value: run.cancelled_count,
      icon: Ban,
    },
  ];

  const statusLabel = statusLabels[run.status] ?? run.status;
  const triggerLabel = triggerLabels[run.trigger_type] ?? run.trigger_type;
  const scopeSummary = formatRunScopeSummary(run);
  const canRetryFailed = run.failed_count > 0;
  const canCancelRunning = run.pending_count > 0 || run.running_count > 0;

  return (
    <div className="space-y-6">
      {/* Back Link */}
      <Link
        href="/executions/runs"
        className="inline-flex items-center gap-2 text-sm font-medium text-muted-foreground hover:text-foreground transition-colors"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Runs
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-2">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold">
              {run.task?.name || "Run"}
            </h1>
            <Badge className={EXECUTION_STATUS_COLORS[run.status] ?? ""}>
              {statusLabel}
            </Badge>
          </div>
          <div className="text-sm text-muted-foreground">
            <span className="font-medium text-foreground">Scope</span>{" "}
            {scopeSummary}
          </div>
          <div className="text-xs text-muted-foreground">
            <span className="font-medium text-foreground">Run ID</span>{" "}
            <span className="font-mono">{run.id}</span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {run.task_id ? (
            <Button asChild variant="outline">
              <Link href={`/tasks/${run.task_id}`}>View Task</Link>
            </Button>
          ) : null}
          <AIReviewButton
            runId={runId}
            runStatus={run.status}
            deviceCount={run.target_total}
          />
          {canRetryFailed ? (
            <AlertDialog>
              <AlertDialogTrigger asChild>
                <Button
                  variant="outline"
                  disabled={retryFailedMutation.isPending}
                >
                  <RefreshCw className="mr-2 h-4 w-4" />
                  Retry Failed
                </Button>
              </AlertDialogTrigger>
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle>Retry Failed Executions</AlertDialogTitle>
                  <AlertDialogDescription>
                    This will create a new run to retry all failed executions. Continue?
                  </AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                  <AlertDialogCancel>Cancel</AlertDialogCancel>
                  <AlertDialogAction onClick={() => retryFailedMutation.mutate()}>
                    Retry
                  </AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
          ) : null}
          {canCancelRunning ? (
            <AlertDialog>
              <AlertDialogTrigger asChild>
                <Button
                  variant="destructive"
                  disabled={cancelMutation.isPending}
                >
                  <StopCircle className="mr-2 h-4 w-4" />
                  Cancel Running
                </Button>
              </AlertDialogTrigger>
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle>Cancel Running Executions</AlertDialogTitle>
                  <AlertDialogDescription>
                    This will cancel all running executions in this run. This action cannot be undone.
                  </AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                  <AlertDialogCancel>Go Back</AlertDialogCancel>
                  <AlertDialogAction
                    onClick={() => cancelMutation.mutate()}
                    className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
                  >
                    Cancel Executions
                  </AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
          ) : null}
        </div>
      </div>

      <div className="text-sm font-semibold text-foreground">Run Overview</div>

      <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
        {summaryItems.map((item) => (
          <Card key={item.label} className="p-4">
            <div className="flex items-center justify-between mb-1">
              <span className="text-xs font-medium text-muted-foreground">
                {item.label}
              </span>
              <item.icon className={cn(
                "h-4 w-4",
                item.label === "Succeeded" && "text-green-500",
                item.label === "Failed" && "text-red-500",
                item.label === "Running" && "text-blue-500 animate-spin",
                item.label !== "Succeeded" && item.label !== "Failed" && item.label !== "Running" && "text-muted-foreground"
              )} />
            </div>
            <div className={cn(
              "text-2xl font-semibold",
              item.label === "Succeeded" && "text-green-600",
              item.label === "Failed" && "text-red-500",
              item.label === "Running" && "text-blue-500"
            )}>
              {item.value}
            </div>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg font-semibold">Progress</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex items-center justify-between text-sm text-muted-foreground">
            <span>
              Completed {progress.completed} of {run.target_total}
            </span>
            <span>{progress.percent}%</span>
          </div>
          <Progress value={progress.percent} />
          <Separator />
          <div className="flex flex-wrap gap-4 text-sm">
            <div>
              <span className="text-muted-foreground">Trigger:</span> {triggerLabel}
            </div>
            <div>
              <span className="text-muted-foreground">Created:</span>{" "}
              {format(new Date(run.created_at), "PP p")}
            </div>
            {run.started_at ? (
              <div>
                <span className="text-muted-foreground">Started:</span>{" "}
                {format(new Date(run.started_at), "PP p")}
              </div>
            ) : null}
            {run.ended_at ? (
              <div>
                <span className="text-muted-foreground">Ended:</span>{" "}
                {format(new Date(run.ended_at), "PP p")}
              </div>
            ) : null}
          </div>
        </CardContent>
      </Card>

      <ExecutionRunErrorSummaryCard
        buckets={run.reason_buckets || []}
        selectedReason={selectedReason}
        onSelect={(bucket: ExecutionRunReasonBucket) =>
          setSelectedReason(bucket.reason_code)
        }
        onClear={() => setSelectedReason(null)}
      />

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle className="text-lg font-semibold">Device Monitoring</CardTitle>
            <Badge variant="outline">
              {filteredExecutions.length} of {executions.length} devices
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-end">
            <div className="relative w-full lg:max-w-sm">
              <Search className="absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                placeholder="Search devices, tasks, or IPs..."
                className="pl-8"
                value={filters.search}
                onChange={(event) =>
                  setFilters((prev) => ({
                    ...prev,
                    search: event.target.value,
                  }))
                }
              />
            </div>

            <Select
              value={filters.region}
              onValueChange={(value) =>
                setFilters((prev) => ({
                  ...prev,
                  region: value,
                  site: "all",
                }))
              }
            >
              <SelectTrigger className="w-full lg:w-[200px]">
                <SelectValue placeholder="Region" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Regions</SelectItem>
                {regionOptions.map((region) => (
                  <SelectItem key={region} value={region}>
                    {region}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            <Select
              value={filters.site}
              onValueChange={(value) =>
                setFilters((prev) => ({ ...prev, site: value }))
              }
            >
              <SelectTrigger className="w-full lg:w-[200px]">
                <SelectValue placeholder="Site" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Sites</SelectItem>
                {siteOptions.map((site) => (
                  <SelectItem key={site} value={site}>
                    {site}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            <Select
              value={filters.status}
              onValueChange={(value) =>
                setFilters((prev) => ({ ...prev, status: value }))
              }
            >
              <SelectTrigger className="w-full lg:w-[200px]">
                <SelectValue placeholder="Status" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Status</SelectItem>
                <SelectItem value="pending">Pending</SelectItem>
                <SelectItem value="running">Running</SelectItem>
                <SelectItem value="completed">Completed</SelectItem>
                <SelectItem value="failed">Failed</SelectItem>
                <SelectItem value="cancelled">Cancelled</SelectItem>
                <SelectItem value="skipped">Skipped</SelectItem>
              </SelectContent>
            </Select>
          </div>

          {selectedReason ? (
            <div className="text-xs text-muted-foreground">
              Reason filter: {selectedReason}
            </div>
          ) : null}

          {isExecutionsLoading ? (
            <div className="text-sm text-muted-foreground">Loading devices...</div>
          ) : (
            <ExecutionRunMonitoringTable
              executions={filteredExecutions}
              onSelectExecution={(execution) => {
                setSelectedExecutionId(execution.id);
                setIsSheetOpen(true);
              }}
            />
          )}
        </CardContent>
      </Card>

      {/* AI Review Section */}
      <div id="ai-review-section">
        <AIReviewSection runId={runId} runStatus={run.status} />
      </div>

      <ExecutionRunDeviceSheet
        executionId={selectedExecutionId}
        open={isSheetOpen}
        onOpenChange={setIsSheetOpen}
      />
    </div>
  );
}
