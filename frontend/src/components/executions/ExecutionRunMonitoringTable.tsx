"use client";

import { useMemo, useState } from "react";
import { format, formatDistanceToNow } from "date-fns";
import {
  AlertCircle,
  Ban,
  CheckCircle2,
  ChevronRight,
  Clock,
  Loader2,
  MinusCircle,
} from "lucide-react";

import type { Execution } from "@/types/execution";
import { EXECUTION_STATUS_COLORS, getDisplayStatus } from "@/types/execution";
import { groupExecutionsByRegionSite } from "@/types/execution-grouping";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { cn } from "@/lib/utils";

interface ExecutionRunMonitoringTableProps {
  executions: Execution[];
  onSelectExecution: (execution: Execution) => void;
}

const formatDuration = (duration?: number) => {
  if (!duration) return "-";
  if (duration < 60) return `${duration}s`;
  const minutes = Math.floor(duration / 60);
  const seconds = duration % 60;
  return `${minutes}m ${seconds}s`;
};

const getStatusIcon = (status: Execution["status"]) => {
  switch (status) {
    case "pending":
      return <Clock className="h-4 w-4" />;
    case "running":
      return <Loader2 className="h-4 w-4 animate-spin" />;
    case "completed":
      return <CheckCircle2 className="h-4 w-4" />;
    case "failed":
      return <AlertCircle className="h-4 w-4" />;
    case "skipped":
      return <MinusCircle className="h-4 w-4" />;
    case "cancelled":
      return <Ban className="h-4 w-4" />;
    default:
      return <Clock className="h-4 w-4" />;
  }
};

const getStatusLabel = (status: Execution["status"]) => {
  return status.charAt(0).toUpperCase() + status.slice(1);
};

const buildStatusCounts = (executions: Execution[]) => {
  return executions.reduce(
    (acc, execution) => {
      const status = getDisplayStatus(execution);
      acc.total += 1;
      acc[status] += 1;
      return acc;
    },
    {
      total: 0,
      pending: 0,
      running: 0,
      completed: 0,
      failed: 0,
      cancelled: 0,
      skipped: 0,
    }
  );
};

export function ExecutionRunMonitoringTable({
  executions,
  onSelectExecution,
}: ExecutionRunMonitoringTableProps) {
  const [expandedRegions, setExpandedRegions] = useState<Set<string>>(
    () => new Set()
  );

  const grouped = useMemo(
    () => groupExecutionsByRegionSite(executions),
    [executions]
  );

  // Auto-expand all regions on initial load or when data changes
  useMemo(() => {
    if (grouped.length > 0 && expandedRegions.size === 0) {
      setExpandedRegions(new Set(grouped.map((g) => g.region)));
    }
  }, [grouped, expandedRegions.size]);

  const toggleRegion = (region: string) => {
    setExpandedRegions((prev) => {
      const next = new Set(prev);
      if (next.has(region)) next.delete(region);
      else next.add(region);
      return next;
    });
  };

  if (executions.length === 0) {
    return (
      <div className="rounded-lg border border-dashed p-6 text-sm text-muted-foreground">
        No devices match the current filters.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {grouped.map((regionGroup) => {
        const regionCounts = buildStatusCounts(
          regionGroup.sites.flatMap((s) => s.devices)
        );
        const regionCompleted =
          regionCounts.completed + regionCounts.failed + regionCounts.cancelled;
        const regionPercent = regionCounts.total
          ? Math.round((regionCompleted / regionCounts.total) * 100)
          : 0;
        const isExpanded = expandedRegions.has(regionGroup.region);

        return (
          <Card key={regionGroup.region} className="border overflow-hidden">
            <div
              className="p-4 cursor-pointer hover:bg-muted/50 transition-colors"
              onClick={() => toggleRegion(regionGroup.region)}
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <ChevronRight
                    className={cn(
                      "h-4 w-4 transition-transform",
                      isExpanded && "rotate-90"
                    )}
                  />
                  <div>
                    <div className="font-semibold">{regionGroup.region}</div>
                    <div className="text-xs text-muted-foreground">
                      {regionGroup.sites.length} sites · {regionCounts.total} devices
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <div className="flex flex-wrap gap-1.5">
                    {regionCounts.completed > 0 && (
                      <Badge className={EXECUTION_STATUS_COLORS.completed}>
                        {regionCounts.completed}
                      </Badge>
                    )}
                    {regionCounts.failed > 0 && (
                      <Badge className={EXECUTION_STATUS_COLORS.failed}>
                        {regionCounts.failed}
                      </Badge>
                    )}
                    {regionCounts.running > 0 && (
                      <Badge className={EXECUTION_STATUS_COLORS.running}>
                        {regionCounts.running}
                      </Badge>
                    )}
                    {regionCounts.pending > 0 && (
                      <Badge className={EXECUTION_STATUS_COLORS.pending}>
                        {regionCounts.pending}
                      </Badge>
                    )}
                  </div>
                  <div className="hidden sm:flex items-center gap-2 min-w-[100px]">
                    <div className="h-2 w-full rounded-full bg-muted overflow-hidden">
                      <div
                        className="h-full rounded-full bg-green-500 transition-all duration-300"
                        style={{ width: `${regionPercent}%` }}
                      />
                    </div>
                    <span className="text-xs text-muted-foreground w-8">
                      {regionPercent}%
                    </span>
                  </div>
                </div>
              </div>
            </div>

            {isExpanded && (
              <div className="border-t">
                <Accordion type="multiple" className="divide-y">
                  {regionGroup.sites.map((siteGroup) => {
                    const counts = buildStatusCounts(siteGroup.devices);
                    const completed =
                      counts.completed + counts.failed + counts.cancelled;
                    const percent = counts.total
                      ? Math.round((completed / counts.total) * 100)
                      : 0;
                    const statusBadges = [
                      { key: "running", label: "Running", value: counts.running },
                      { key: "pending", label: "Pending", value: counts.pending },
                      { key: "completed", label: "Completed", value: counts.completed },
                      { key: "failed", label: "Failed", value: counts.failed },
                      { key: "cancelled", label: "Cancelled", value: counts.cancelled },
                    ].filter((item) => item.value > 0);

                    return (
                      <AccordionItem
                        key={`${regionGroup.region}-${siteGroup.siteId}`}
                        value={`${regionGroup.region}-${siteGroup.siteId}`}
                        className="border-none"
                      >
                        <AccordionTrigger className="px-4 py-3 hover:no-underline">
                          <div className="flex w-full flex-wrap items-center justify-between gap-4">
                            <div className="flex flex-col items-start gap-1">
                              <span className="text-sm font-semibold text-foreground">
                                {siteGroup.siteId}
                              </span>
                              <span className="text-xs text-muted-foreground">
                                {counts.total} devices · {percent}% complete
                              </span>
                            </div>
                            <div className="flex flex-wrap items-center gap-2">
                              {statusBadges.map((item) => (
                                <Badge
                                  key={item.key}
                                  className={
                                    EXECUTION_STATUS_COLORS[
                                      item.key as keyof typeof EXECUTION_STATUS_COLORS
                                    ]
                                  }
                                >
                                  {item.label} {item.value}
                                </Badge>
                              ))}
                            </div>
                          </div>
                        </AccordionTrigger>
                        <AccordionContent className="px-4 pb-4">
                          <div className="rounded-md border">
                            <Table>
                              <TableHeader>
                                <TableRow>
                                  <TableHead>Status</TableHead>
                                  <TableHead>Device</TableHead>
                                  <TableHead>Task</TableHead>
                                  <TableHead>Started</TableHead>
                                  <TableHead>Duration</TableHead>
                                  <TableHead className="text-right">Retry</TableHead>
                                </TableRow>
                              </TableHeader>
                              <TableBody>
                                {siteGroup.devices.map((execution) => {
                                  const displayStatus = getDisplayStatus(execution);
                                  return (
                                    <TableRow
                                      key={execution.id}
                                      className="cursor-pointer hover:bg-muted/50"
                                      onClick={() => onSelectExecution(execution)}
                                    >
                                      <TableCell>
                                        <Badge
                                          className={
                                            EXECUTION_STATUS_COLORS[displayStatus]
                                          }
                                        >
                                          <span className="flex items-center gap-1">
                                            {getStatusIcon(displayStatus)}
                                            {getStatusLabel(displayStatus)}
                                          </span>
                                        </Badge>
                                      </TableCell>
                                      <TableCell>
                                        <div className="flex flex-col">
                                          <span className="text-sm font-medium">
                                            {execution.device?.hostname ??
                                              "Unknown Device"}
                                          </span>
                                          {execution.device?.ip_address ? (
                                            <span className="text-xs text-muted-foreground">
                                              {execution.device.ip_address}
                                            </span>
                                          ) : null}
                                        </div>
                                      </TableCell>
                                      <TableCell>
                                        <span className="text-sm text-muted-foreground">
                                          {execution.task?.name ??
                                            execution.task_id.slice(0, 8)}
                                        </span>
                                      </TableCell>
                                      <TableCell>
                                        {execution.start_time ? (
                                          <div className="flex flex-col">
                                            <span className="text-sm">
                                              {format(
                                                new Date(execution.start_time),
                                                "MMM dd, HH:mm:ss"
                                              )}
                                            </span>
                                            <span className="text-xs text-muted-foreground">
                                              {formatDistanceToNow(
                                                new Date(execution.start_time),
                                                { addSuffix: true }
                                              )}
                                            </span>
                                          </div>
                                        ) : (
                                          <span className="text-sm text-muted-foreground">
                                            -
                                          </span>
                                        )}
                                      </TableCell>
                                      <TableCell>
                                        <span className="text-sm text-muted-foreground">
                                          {formatDuration(execution.duration)}
                                        </span>
                                      </TableCell>
                                      <TableCell className="text-right">
                                        {execution.retry_count > 0 ? (
                                          <Badge variant="outline">
                                            {execution.retry_count}
                                          </Badge>
                                        ) : (
                                          <span className="text-sm text-muted-foreground">
                                            -
                                          </span>
                                        )}
                                      </TableCell>
                                    </TableRow>
                                  );
                                })}
                              </TableBody>
                            </Table>
                          </div>
                        </AccordionContent>
                      </AccordionItem>
                    );
                  })}
                </Accordion>
              </div>
            )}
          </Card>
        );
      })}
    </div>
  );
}
