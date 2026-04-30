"use client";

import { useMemo } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  GitCompare,
  Loader2,
  Server,
} from "lucide-react";

import type { Execution } from "@/types/execution";
import { EXECUTION_STATUS_COLORS, getDisplayStatus } from "@/types/execution";
import { executionsApi } from "@/lib/api/executions";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
} from "@/components/ui/sheet";
import { ConfigDiffSummary } from "./ConfigDiffSummary";

interface ExecutionRunDeviceSheetProps {
  executionId: string | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

const formatTimestamp = (value?: string) => {
  if (!value) return "-";
  return format(new Date(value), "PP p");
};

const getStatusLabel = (status: Execution["status"]) =>
  status.charAt(0).toUpperCase() + status.slice(1);

export function ExecutionRunDeviceSheet({
  executionId,
  open,
  onOpenChange,
}: ExecutionRunDeviceSheetProps) {
  const { data: execution, isLoading } = useQuery({
    queryKey: ["execution", executionId],
    queryFn: () => executionsApi.get(executionId!),
    enabled: open && !!executionId,
  });

  const displayStatus = useMemo(() => {
    if (!execution) return "pending" as const;
    return getDisplayStatus(execution);
  }, [execution]);

  const preConfigId =
    typeof execution?.output?.pre_config_id === "string"
      ? execution.output.pre_config_id
      : undefined;
  const postConfigId =
    typeof execution?.output?.post_config_id === "string"
      ? execution.output.post_config_id
      : undefined;
  const rollbackConfigId =
    typeof execution?.output?.rollback_config_id === "string"
      ? execution.output.rollback_config_id
      : undefined;
  const diffAvailable = !!preConfigId && !!(postConfigId || rollbackConfigId);

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="w-full sm:max-w-lg">
        <SheetHeader className="space-y-2">
          <SheetTitle>Execution Details</SheetTitle>
          <SheetDescription>
            {executionId ? (
              <span className="font-mono text-xs">{executionId}</span>
            ) : (
              "Select a device to view details."
            )}
          </SheetDescription>
        </SheetHeader>

        <div className="mt-6 space-y-4 overflow-y-auto max-h-[calc(100vh-120px)]">
          {isLoading ? (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" />
              Loading execution details...
            </div>
          ) : !execution ? (
            <div className="text-sm text-muted-foreground">
              No execution data available.
            </div>
          ) : (
            <>
              <Card>
                <CardHeader className="flex flex-row items-center justify-between">
                  <CardTitle className="text-sm font-medium text-muted-foreground">
                    Status
                  </CardTitle>
                  <Badge className={EXECUTION_STATUS_COLORS[displayStatus]}>
                    {getStatusLabel(displayStatus)}
                  </Badge>
                </CardHeader>
                <CardContent className="space-y-2 text-sm">
                  <div className="flex items-center gap-2">
                    <Server className="h-4 w-4 text-muted-foreground" />
                    <span className="font-medium">
                      {execution.device?.hostname ?? "Unknown Device"}
                    </span>
                  </div>
                  <div className="text-xs text-muted-foreground">
                    {execution.device?.ip_address ?? "No IP available"}
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="text-sm font-medium text-muted-foreground">
                    Timeline
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-2 text-sm">
                  <div className="flex items-center justify-between">
                    <span className="text-muted-foreground">Started</span>
                    <span>{formatTimestamp(execution.start_time)}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-muted-foreground">Ended</span>
                    <span>{formatTimestamp(execution.end_time)}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-muted-foreground">Retry Count</span>
                    <span>{execution.retry_count}</span>
                  </div>
                </CardContent>
              </Card>

              {/* Config Diff Summary - 只在有 diff 時顯示 */}
              {diffAvailable && preConfigId && (postConfigId || rollbackConfigId) && (
                <Card>
                  <CardHeader>
                    <CardTitle className="text-sm font-medium text-muted-foreground">
                      Config Snapshot
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <ConfigDiffSummary
                      preConfigId={preConfigId}
                      postConfigId={(postConfigId || rollbackConfigId)!}
                    />
                  </CardContent>
                </Card>
              )}

              {execution.error_message ? (
                <Card className="border-destructive/40">
                  <CardHeader className="flex flex-row items-center gap-2">
                    <AlertCircle className="h-4 w-4 text-destructive" />
                    <CardTitle className="text-sm font-medium text-destructive">
                      Error
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="text-sm text-destructive">
                    {execution.error_message}
                  </CardContent>
                </Card>
              ) : (
                <Card className="border-emerald-200/60 dark:border-emerald-900/40">
                  <CardHeader className="flex flex-row items-center gap-2">
                    <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                    <CardTitle className="text-sm font-medium">
                      No Errors Detected
                    </CardTitle>
                  </CardHeader>
                </Card>
              )}

              <Separator />

              <div className="grid gap-2">
                <Button asChild className="w-full">
                  <Link href={`/executions/${execution.id}`}>
                    Open Full Detail
                    <ExternalLink className="ml-2 h-4 w-4" />
                  </Link>
                </Button>
                {diffAvailable && (
                  <Button asChild variant="outline" className="w-full">
                    <Link href={`/executions/${execution.id}/diff`}>
                      Open Full Diff
                      <GitCompare className="ml-2 h-4 w-4" />
                    </Link>
                  </Button>
                )}
              </div>
            </>
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
}
