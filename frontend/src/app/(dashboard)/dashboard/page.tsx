"use client";

import { useAuth } from "@/hooks/useAuth";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import {
  Server,
  PlayCircle,
  Activity,
  TrendingUp,
  ArrowRight,
  Clock,
  CheckCircle,
  XCircle,
  AlertCircle,
  Loader2,
  RefreshCcw,
} from "lucide-react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { devicesApi } from "@/lib/api/devices";
import { groupsApi } from "@/lib/api/groups";
import { tasksApi } from "@/lib/api/tasks";
import { executionsApi } from "@/lib/api/executions";
import { executionRunsApi } from "@/lib/api/execution-runs";
import { solarwindsSyncRunsApi } from "@/lib/api/solarwinds-sync-runs";
import { useSolarWindsSync } from "@/hooks/useSolarWindsSync";
import { formatSyncResult } from "@/lib/solarwinds-format";
import { configsApi } from "@/lib/api/configs";
import { useConfigBackup } from "@/hooks/useConfigBackup";
import { EXECUTION_STATUS_COLORS } from "@/types/execution";
import { formatDistanceToNow } from "date-fns";
import { formatRunScopeSummary } from "@/lib/execution-run-display";
import { HardDrive } from "lucide-react";

export default function DashboardPage() {
  const { user } = useAuth();
  const router = useRouter();

  // Fetch statistics (only active devices)
  const { data: devicesData } = useQuery({
    queryKey: ["devices", "active", 1, 1],
    queryFn: () => devicesApi.list({ page: 1, page_size: 1, is_active: true }),
    refetchInterval: 5000,
    refetchOnWindowFocus: true,
    staleTime: 0,
    refetchOnMount: true,
  });

  const { data: groupsData } = useQuery({
    queryKey: ["groups", 1, 1],
    queryFn: () => groupsApi.list({ page: 1, page_size: 1 }),
    refetchInterval: 5000,
    refetchOnWindowFocus: true,
    staleTime: 0,
    refetchOnMount: true,
  });

  const { data: tasksData } = useQuery({
    queryKey: ["tasks", 1, 1],
    queryFn: () => tasksApi.list({ page: 1, page_size: 1 }),
    refetchInterval: 5000,
    refetchOnWindowFocus: true,
    staleTime: 0,
    refetchOnMount: true,
  });

  const { data: recentExecutions } = useQuery({
    queryKey: ["executions", "recent"],
    queryFn: () => executionsApi.list({ page: 1, page_size: 10 }),
    refetchInterval: 5000,
    refetchOnWindowFocus: true,
    staleTime: 0,
    refetchOnMount: true,
  });

  const { data: recentRuns } = useQuery({
    queryKey: ["execution-runs", "recent"],
    queryFn: () => executionRunsApi.list({ page: 1, page_size: 6 }),
    refetchInterval: 5000,
    refetchOnWindowFocus: true,
    staleTime: 0,
    refetchOnMount: true,
  });

  const { data: completedExecutions } = useQuery({
    queryKey: ["executions", "completed"],
    queryFn: () =>
      executionsApi.list({ status: "completed", page: 1, page_size: 1 }),
    refetchInterval: 5000,
    refetchOnWindowFocus: true,
    staleTime: 0,
    refetchOnMount: true,
  });

  const { data: failedExecutions } = useQuery({
    queryKey: ["executions", "failed"],
    queryFn: () =>
      executionsApi.list({ status: "failed", page: 1, page_size: 1 }),
    refetchInterval: 5000,
    refetchOnWindowFocus: true,
    staleTime: 0,
    refetchOnMount: true,
  });

  const { data: runningExecutions } = useQuery({
    queryKey: ["executions", "running"],
    queryFn: () =>
      executionsApi.list({ status: "running", page: 1, page_size: 1 }),
    refetchInterval: 5000,
    refetchOnWindowFocus: true,
    staleTime: 0,
    refetchOnMount: true,
  });

  const { data: latestSyncData, isLoading: isLatestSyncLoading } = useQuery({
    queryKey: ["solarwinds-sync", "latest"],
    queryFn: () => solarwindsSyncRunsApi.getLatest(),
    refetchInterval: 5000,
    refetchOnWindowFocus: true,
    staleTime: 0,
    refetchOnMount: true,
  });

  const { startSync, isPending: isSyncPending } = useSolarWindsSync();

  // Config Backup
  const { data: backupSummaryData, isLoading: isBackupSummaryLoading } = useQuery({
    queryKey: ["config-backup", "summary"],
    queryFn: () => configsApi.getBackupSummary(),
    refetchInterval: 10000,
    refetchOnWindowFocus: true,
    staleTime: 0,
    refetchOnMount: true,
  });

  const { startBackup, isPending: isBackupPending } = useConfigBackup();

  const totalDevices = devicesData?.pagination?.total || 0;
  const totalGroups = groupsData?.total || 0;
  const totalTasks = tasksData?.pagination?.total || 0;
  const totalCompleted = completedExecutions?.pagination?.total || 0;
  const totalFailed = failedExecutions?.pagination?.total || 0;
  const totalRunning = runningExecutions?.pagination?.total || 0;
  const totalExecutions = totalCompleted + totalFailed + totalRunning;

  const successRate =
    totalExecutions > 0
      ? Math.round((totalCompleted / totalExecutions) * 100)
      : 0;

  const getStatusBadgeColor = (
    status: string
  ): keyof typeof EXECUTION_STATUS_COLORS => {
    return (status as keyof typeof EXECUTION_STATUS_COLORS) || "pending";
  };

  const runStatusLabels: Record<string, string> = {
    pending: "Pending",
    running: "Running",
    completed: "Completed",
    failed: "Failed",
    cancelled: "Cancelled",
  };

  const latestSync = latestSyncData?.data ?? null;
  const syncStatus = latestSync?.status ?? "unknown";
  const syncTime = latestSync?.finished_at || latestSync?.started_at || null;

  const syncStatusConfig: Record<
    string,
    { label: string; className: string; icon: JSX.Element }
  > = {
    queued: {
      label: "Queued",
      className: "bg-yellow-500/10 text-yellow-500 border-yellow-500/20",
      icon: <Clock className="h-3 w-3" />,
    },
    running: {
      label: "Running",
      className: "bg-blue-500/10 text-blue-500 border-blue-500/20",
      icon: <Loader2 className="h-3 w-3 animate-spin" />,
    },
    success: {
      label: "Success",
      className: "bg-green-500/10 text-green-500 border-green-500/20",
      icon: <CheckCircle className="h-3 w-3" />,
    },
    failed: {
      label: "Failed",
      className: "bg-red-500/10 text-red-500 border-red-500/20",
      icon: <XCircle className="h-3 w-3" />,
    },
    unknown: {
      label: "Unknown",
      className: "bg-muted text-muted-foreground border-border",
      icon: <AlertCircle className="h-3 w-3" />,
    },
  };

  const resolvedSyncStatus =
    syncStatusConfig[syncStatus] || syncStatusConfig.unknown;

  return (
    <div className="container py-8 space-y-8">
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-3xl font-bold tracking-tight">Dashboard</h1>
        <p className="text-base text-muted-foreground mt-2">
          Welcome back, {user?.username}!
        </p>
      </div>

      {/* Key Metrics - Clickable cards */}
      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-4">
        {/* Infrastructure */}
        <Card
          className="hover:shadow-lg hover:border-primary/50 transition-all cursor-pointer group"
          onClick={() => router.push("/devices")}
        >
          <CardHeader className="flex flex-row items-center justify-between pb-3">
            <CardTitle className="text-xs font-medium text-muted-foreground uppercase tracking-wider group-hover:text-foreground transition-colors">
              Devices
            </CardTitle>
            <div className="flex items-center gap-2">
              <Server className="h-4 w-4 text-muted-foreground group-hover:text-primary transition-colors" />
              <ArrowRight className="h-3 w-3 text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity" />
            </div>
          </CardHeader>
          <CardContent className="space-y-1">
            <div className="text-2xl font-bold">{totalDevices}</div>
            <p className="text-sm text-muted-foreground">
              {totalGroups} {totalGroups === 1 ? "group" : "groups"}
            </p>
          </CardContent>
        </Card>

        {/* Tasks */}
        <Card
          className="hover:shadow-lg hover:border-primary/50 transition-all cursor-pointer group"
          onClick={() => router.push("/tasks")}
        >
          <CardHeader className="flex flex-row items-center justify-between pb-3">
            <CardTitle className="text-xs font-medium text-muted-foreground uppercase tracking-wider group-hover:text-foreground transition-colors">
              Tasks
            </CardTitle>
            <div className="flex items-center gap-2">
              <PlayCircle className="h-4 w-4 text-muted-foreground group-hover:text-primary transition-colors" />
              <ArrowRight className="h-3 w-3 text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity" />
            </div>
          </CardHeader>
          <CardContent className="space-y-1">
            <div className="text-2xl font-bold">{totalTasks}</div>
            <p className="text-sm text-muted-foreground">
              {totalExecutions}{" "}
              {totalExecutions === 1 ? "execution" : "executions"}
            </p>
          </CardContent>
        </Card>

        {/* Active Executions */}
        <Card
          className="hover:shadow-lg hover:border-blue-500/50 transition-all cursor-pointer group"
          onClick={() => router.push("/executions?status=running")}
        >
          <CardHeader className="flex flex-row items-center justify-between pb-3">
            <CardTitle className="text-xs font-medium text-muted-foreground uppercase tracking-wider group-hover:text-foreground transition-colors">
              Active Now
            </CardTitle>
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-blue-500 group-hover:scale-110 transition-transform" />
              <ArrowRight className="h-3 w-3 text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity" />
            </div>
          </CardHeader>
          <CardContent className="space-y-1">
            <div className="text-2xl font-bold text-blue-500">
              {totalRunning}
            </div>
            <p className="text-sm text-muted-foreground">
              {totalRunning === 1 ? "task" : "tasks"} running
            </p>
          </CardContent>
        </Card>

        {/* Success Rate */}
        <Card
          className="hover:shadow-lg hover:border-green-500/50 transition-all cursor-pointer group"
          onClick={() => router.push("/executions")}
        >
          <CardHeader className="flex flex-row items-center justify-between pb-3">
            <CardTitle className="text-xs font-medium text-muted-foreground uppercase tracking-wider group-hover:text-foreground transition-colors">
              Success Rate
            </CardTitle>
            <div className="flex items-center gap-2">
              <TrendingUp className="h-4 w-4 text-green-500 group-hover:scale-110 transition-transform" />
              <ArrowRight className="h-3 w-3 text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity" />
            </div>
          </CardHeader>
          <CardContent className="space-y-1">
            <div className="text-2xl font-bold text-green-500">
              {successRate}%
            </div>
            <p className="text-sm text-muted-foreground">
              {totalCompleted} / {totalExecutions} successful
            </p>
          </CardContent>
        </Card>
      </div>

      {/* SolarWinds Sync Status (Compact Row) */}
      <Card className="border-primary/20">
        <CardContent className="py-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1">
              <div className="text-sm font-semibold">SolarWinds Sync Status</div>
              <div className="text-xs text-muted-foreground">
                Latest result across sources
              </div>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => startSync()}
              disabled={isSyncPending}
            >
              {isSyncPending ? (
                <Loader2 className="h-4 w-4 mr-2 animate-spin" />
              ) : (
                <RefreshCcw className="h-4 w-4 mr-2" />
              )}
              Sync Now
            </Button>
          </div>
          <div className="mt-3">
            {isLatestSyncLoading ? (
              <div className="flex items-center gap-2 text-xs text-muted-foreground">
                <Loader2 className="h-4 w-4 animate-spin" />
                Loading latest sync status...
              </div>
            ) : latestSync ? (
              <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <Badge
                  variant="outline"
                  className={resolvedSyncStatus.className}
                >
                  <span className="flex items-center gap-1">
                    {resolvedSyncStatus.icon}
                    {resolvedSyncStatus.label}
                  </span>
                </Badge>
                <span>
                  {syncTime
                    ? `Last updated ${formatDistanceToNow(
                        new Date(syncTime),
                        { addSuffix: true }
                      )}`
                    : "Last updated time unavailable"}
                </span>
                <span className="text-muted-foreground/60">•</span>
                <span className="truncate">
                  {syncStatus === "failed" && latestSync.error_message
                    ? `Error: ${latestSync.error_message}`
                    : formatSyncResult(latestSync.summary)}
                </span>
              </div>
            ) : (
              <div className="flex items-center gap-3 text-xs text-muted-foreground">
                <Clock className="h-4 w-4 opacity-50" />
                <span>No syncs yet</span>
                <span className="text-muted-foreground/60">•</span>
                <span>Run your first sync to populate devices</span>
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Config Backup Status (Compact Row) */}
      <Card className="border-primary/20">
        <CardContent className="py-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1">
              <div className="text-sm font-semibold flex items-center gap-2">
                <HardDrive className="h-4 w-4" />
                Config Backup Status
              </div>
              <div className="text-xs text-muted-foreground">
                Latest backup status across all devices
              </div>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => startBackup()}
              disabled={isBackupPending}
            >
              {isBackupPending ? (
                <Loader2 className="h-4 w-4 mr-2 animate-spin" />
              ) : (
                <RefreshCcw className="h-4 w-4 mr-2" />
              )}
              Backup Now
            </Button>
          </div>
          <div className="mt-3">
            {isBackupSummaryLoading ? (
              <div className="flex items-center gap-2 text-xs text-muted-foreground">
                <Loader2 className="h-4 w-4 animate-spin" />
                Loading backup status...
              </div>
            ) : backupSummaryData?.data ? (
              <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                {backupSummaryData.data.success_count > 0 && (
                  <Badge
                    variant="outline"
                    className="bg-green-500/10 text-green-500 border-green-500/20"
                  >
                    <span className="flex items-center gap-1">
                      <CheckCircle className="h-3 w-3" />
                      {backupSummaryData.data.success_count} success
                    </span>
                  </Badge>
                )}
                {backupSummaryData.data.failed_count > 0 && (
                  <Badge
                    variant="outline"
                    className="bg-red-500/10 text-red-500 border-red-500/20"
                  >
                    <span className="flex items-center gap-1">
                      <XCircle className="h-3 w-3" />
                      {backupSummaryData.data.failed_count} failed
                    </span>
                  </Badge>
                )}
                {backupSummaryData.data.pending_count > 0 && (
                  <Badge
                    variant="outline"
                    className="bg-yellow-500/10 text-yellow-500 border-yellow-500/20"
                  >
                    <span className="flex items-center gap-1">
                      <Loader2 className="h-3 w-3 animate-spin" />
                      {backupSummaryData.data.pending_count} pending
                    </span>
                  </Badge>
                )}
                {backupSummaryData.data.devices_without_backup > 0 && (
                  <Badge
                    variant="outline"
                    className="bg-muted text-muted-foreground border-border"
                  >
                    <span className="flex items-center gap-1">
                      <AlertCircle className="h-3 w-3" />
                      {backupSummaryData.data.devices_without_backup} not yet backed up
                    </span>
                  </Badge>
                )}
                <span className="text-muted-foreground/60">•</span>
                <span>
                  {backupSummaryData.data.latest_backup_at
                    ? `Last backup ${formatDistanceToNow(
                        new Date(backupSummaryData.data.latest_backup_at),
                        { addSuffix: true }
                      )}`
                    : "No backups yet"}
                </span>
                <span className="text-muted-foreground/60">•</span>
                <span>
                  {backupSummaryData.data.devices_with_backup} / {backupSummaryData.data.total_devices} devices
                </span>
              </div>
            ) : (
              <div className="flex items-center gap-3 text-xs text-muted-foreground">
                <HardDrive className="h-4 w-4 opacity-50" />
                <span>No backups yet</span>
                <span className="text-muted-foreground/60">•</span>
                <span>Run your first backup to capture device configs</span>
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Recent Runs */}
        <Card>
          <CardHeader className="pb-4">
            <div className="flex items-center justify-between">
              <div>
                <CardTitle className="text-lg font-semibold">
                  Recent Runs
                </CardTitle>
                <CardDescription className="text-sm mt-1">
                  Latest batch runs across tasks
                </CardDescription>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => router.push("/executions/runs")}
              >
                View All
                <ArrowRight className="h-4 w-4 ml-2" />
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            {!recentRuns?.data || recentRuns.data.length === 0 ? (
              <div className="text-center py-12 text-muted-foreground">
                <Clock className="h-12 w-12 mx-auto mb-4 opacity-50" />
                <p className="text-base">No runs yet</p>
                <Button
                  variant="link"
                  className="mt-2"
                  onClick={() => router.push("/tasks")}
                >
                  Run your first task
                </Button>
              </div>
            ) : (
              <div className="space-y-2">
                {recentRuns.data.map((run) => {
                  const completed =
                    run.success_count + run.failed_count + run.cancelled_count;
                  const totalTargets = run.target_total || 0;
                  const percent =
                    totalTargets > 0
                      ? Math.round((completed / totalTargets) * 100)
                      : 0;
                  const startedAt = run.started_at || run.created_at;
                  const scopeSummary = formatRunScopeSummary(run);

                  return (
                    <div
                      key={run.id}
                      className="flex items-start gap-4 p-4 border rounded-lg hover:bg-accent cursor-pointer transition-colors"
                      onClick={() => router.push(`/executions/runs/${run.id}`)}
                    >
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 mb-2">
                          <p className="font-medium text-sm truncate">
                            {run.task?.name || "Run"}
                          </p>
                          <Badge
                            className={
                              EXECUTION_STATUS_COLORS[
                                getStatusBadgeColor(run.status)
                              ]
                            }
                          >
                            <span className="flex items-center gap-1">
                              {run.status === "running" && (
                                <Loader2 className="h-3 w-3 animate-spin" />
                              )}
                              {run.status === "completed" && (
                                <CheckCircle className="h-3 w-3" />
                              )}
                              {run.status === "failed" && (
                                <AlertCircle className="h-3 w-3" />
                              )}
                              {run.status === "cancelled" && (
                                <XCircle className="h-3 w-3" />
                              )}
                              {run.status === "pending" && (
                                <Clock className="h-3 w-3" />
                              )}
                              {runStatusLabels[run.status] ?? run.status}
                            </span>
                          </Badge>
                        </div>
                        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                          <span className="truncate max-w-[260px]">
                            Scope: {scopeSummary}
                          </span>
                          <span className="text-muted-foreground/40">•</span>
                          <span className="whitespace-nowrap">
                            Started{" "}
                            {formatDistanceToNow(new Date(startedAt), {
                              addSuffix: true,
                            })}
                          </span>
                        </div>
                        <div className="mt-3 space-y-1">
                          <div className="flex items-center justify-between text-xs text-muted-foreground">
                            <span>
                              {completed}/{totalTargets} completed
                            </span>
                            <span>{percent}%</span>
                          </div>
                          <Progress value={percent} className="h-2" />
                        </div>
                      </div>
                      <ArrowRight className="h-4 w-4 text-muted-foreground flex-shrink-0" />
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Recent Executions */}
        <Card>
          <CardHeader className="pb-4">
            <div className="flex items-center justify-between">
              <div>
                <CardTitle className="text-lg font-semibold">
                  Recent Executions
                </CardTitle>
                <CardDescription className="text-sm mt-1">
                  Latest task execution history
                </CardDescription>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => router.push("/executions")}
              >
                View All
                <ArrowRight className="h-4 w-4 ml-2" />
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            {!recentExecutions?.data || recentExecutions.data.length === 0 ? (
              <div className="text-center py-12 text-muted-foreground">
                <Clock className="h-12 w-12 mx-auto mb-4 opacity-50" />
                <p className="text-base">No executions yet</p>
                <Button
                  variant="link"
                  className="mt-2"
                  onClick={() => router.push("/tasks")}
                >
                  Create your first task
                </Button>
              </div>
            ) : (
              <div className="space-y-2">
                {recentExecutions.data.map((execution) => (
                  <div
                    key={execution.id}
                    className="flex items-center gap-4 p-4 border rounded-lg hover:bg-accent cursor-pointer transition-colors"
                    onClick={() => router.push(`/executions/${execution.id}`)}
                  >
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-2">
                        <p className="font-medium text-sm truncate">
                          {execution.task?.name || "Unknown Task"}
                        </p>
                        <Badge
                          className={
                            EXECUTION_STATUS_COLORS[
                              getStatusBadgeColor(execution.status)
                            ]
                          }
                        >
                          <span className="flex items-center gap-1">
                            {execution.status === "running" && (
                              <Loader2 className="h-3 w-3 animate-spin" />
                            )}
                            {execution.status === "completed" && (
                              <CheckCircle className="h-3 w-3" />
                            )}
                            {execution.status === "failed" && (
                              <AlertCircle className="h-3 w-3" />
                            )}
                            {execution.status === "cancelled" && (
                              <XCircle className="h-3 w-3" />
                            )}
                            {execution.status === "pending" && (
                              <Clock className="h-3 w-3" />
                            )}
                            {execution.status}
                          </span>
                        </Badge>
                      </div>
                      <div className="flex items-center gap-2 text-sm text-muted-foreground">
                        {execution.device && (
                          <>
                            <span className="truncate max-w-[150px]">
                              {execution.device.hostname}
                            </span>
                            <span className="text-muted-foreground/40">•</span>
                          </>
                        )}
                        {execution.duration !== undefined && (
                          <>
                            <span className="whitespace-nowrap">
                              {execution.duration}s
                            </span>
                            <span className="text-muted-foreground/40">•</span>
                          </>
                        )}
                        <span className="whitespace-nowrap">
                          {formatDistanceToNow(new Date(execution.created_at), {
                            addSuffix: true,
                          })}
                        </span>
                      </div>
                    </div>
                    <ArrowRight className="h-4 w-4 text-muted-foreground flex-shrink-0" />
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
