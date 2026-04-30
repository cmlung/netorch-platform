"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { formatDistanceToNow } from "date-fns";
import {
  AlertCircle,
  Ban,
  CheckCircle2,
  Clock,
  Loader2,
} from "lucide-react";

import { executionRunsApi } from "@/lib/api/execution-runs";
import type { ExecutionRun, ExecutionRunStatus } from "@/types/execution-run";
import { EXECUTION_STATUS_COLORS } from "@/types/execution";
import { formatRunScopeSummary } from "@/lib/execution-run-display";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { PaginationFooter } from "@/components/ui/pagination-footer";
import { getStoredPageSize, setStoredPageSize } from "@/lib/pagination";
import { usePageOverflowCorrection } from "@/lib/use-page-overflow-correction";

const triggerLabels: Record<string, string> = {
  manual: "Manual",
  schedule: "Scheduled",
};

const statusLabels: Record<ExecutionRunStatus, string> = {
  pending: "Pending",
  running: "Running",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
};

const statusIcons: Record<ExecutionRunStatus, JSX.Element> = {
  pending: <Clock className="h-3 w-3" />,
  running: <Loader2 className="h-3 w-3 animate-spin" />,
  completed: <CheckCircle2 className="h-3 w-3" />,
  failed: <AlertCircle className="h-3 w-3" />,
  cancelled: <Ban className="h-3 w-3" />,
};

const STORAGE_KEY = "netorch-execution-runs-page-size";

const resolveStatusColor = (
  status: ExecutionRunStatus
): keyof typeof EXECUTION_STATUS_COLORS => {
  return status as keyof typeof EXECUTION_STATUS_COLORS;
};

export function ExecutionRunList() {
  const router = useRouter();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(() => getStoredPageSize(STORAGE_KEY));

  const { data, isLoading } = useQuery({
    queryKey: ["execution-runs", { page, page_size: pageSize }],
    queryFn: () => executionRunsApi.list({ page, page_size: pageSize }),
    staleTime: 0,
    refetchOnMount: "always",
    refetchInterval: (query) => {
      const runs = query.state.data?.data;
      const hasActiveRuns = runs?.some(
        (r: ExecutionRun) => r.status === "running" || r.status === "pending"
      );
      return hasActiveRuns ? 5000 : false;
    },
  });

  const handlePageSizeChange = (newSize: number) => {
    setStoredPageSize(STORAGE_KEY, newSize);
    setPageSize(newSize);
    setPage(1);
  };

  usePageOverflowCorrection(page, data?.pagination?.total_pages, setPage);

  if (isLoading) {
    return <div>Loading...</div>;
  }

  return (
    <div className="space-y-3">
      {data?.data?.length === 0 && (
        <div className="flex items-center justify-center h-32 border rounded-lg">
          <p className="text-muted-foreground">No runs found</p>
        </div>
      )}
      {data?.data?.map((run: ExecutionRun) => {
        const completed =
          run.success_count + run.failed_count + run.cancelled_count;
        const totalTargets = run.target_total || 0;
        const percent =
          totalTargets > 0 ? Math.round((completed / totalTargets) * 100) : 0;
        const startedAt = run.started_at || run.created_at;
        const scopeSummary = formatRunScopeSummary(run);
        const statusColor =
          EXECUTION_STATUS_COLORS[resolveStatusColor(run.status)];

        return (
          <Card
            key={run.id}
            className="border cursor-pointer hover:border-muted-foreground/50 transition-colors"
            onClick={() => router.push(`/executions/runs/${run.id}`)}
          >
            <CardContent className="p-4">
              <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                <div className="min-w-0 space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-foreground">
                      {run.task?.name || "Run"}
                    </span>
                    <Badge variant="outline" className="text-xs">
                      {triggerLabels[run.trigger_type] || "Manual"}
                    </Badge>
                    <Badge className={statusColor}>
                      <span className="flex items-center gap-1">
                        {statusIcons[run.status]}
                        {statusLabels[run.status]}
                      </span>
                    </Badge>
                  </div>
                  <div className="text-xs text-muted-foreground">
                    <span className="font-medium text-foreground">Scope</span>{" "}
                    {scopeSummary}
                  </div>
                  <div className="text-xs text-muted-foreground">
                    <span className="font-medium text-foreground">Started</span>{" "}
                    {formatDistanceToNow(new Date(startedAt), {
                      addSuffix: true,
                    })}
                  </div>
                </div>

                <div className="w-full space-y-2 lg:max-w-sm">
                  <div className="flex items-center justify-between text-xs text-muted-foreground">
                    <span>
                      {completed}/{totalTargets} completed
                    </span>
                    <span>{percent}%</span>
                  </div>
                  <div className="h-2 w-full rounded-full bg-muted overflow-hidden">
                    <div
                      className="h-full rounded-full bg-green-500 transition-all duration-300"
                      style={{ width: `${percent}%` }}
                    />
                  </div>
                  <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs">
                    <span className="text-muted-foreground">Total {totalTargets}</span>
                    {run.success_count > 0 && (
                      <span className="text-green-600">Success {run.success_count}</span>
                    )}
                    {run.failed_count > 0 && (
                      <span className="text-red-500">Failed {run.failed_count}</span>
                    )}
                    {run.running_count > 0 && (
                      <span className="text-blue-500">Running {run.running_count}</span>
                    )}
                    {run.pending_count > 0 && (
                      <span className="text-muted-foreground">Pending {run.pending_count}</span>
                    )}
                  </div>
                </div>

                <div className="flex items-center justify-end">
                  <span className="text-sm text-muted-foreground">
                    View Run →
                  </span>
                </div>
              </div>
            </CardContent>
          </Card>
        );
      })}

      {/* Pagination Footer */}
      {data?.pagination && (
        <PaginationFooter
          page={data.pagination.page}
          pageSize={data.pagination.page_size}
          total={data.pagination.total}
          totalPages={data.pagination.total_pages}
          onPageChange={setPage}
          onPageSizeChange={handlePageSizeChange}
          noun="runs"
        />
      )}
    </div>
  );
}
