"use client";

import { useState, useEffect, useMemo } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { tasksApi } from "@/lib/api/tasks";
import type { Task, ExecuteTaskRequest, DeviceTarget } from "@/types/task";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { toast } from "sonner";
import {
  Loader2,
  Play,
  CheckCircle2,
  XCircle,
  Clock,
  AlertCircle,
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  Server,
  RefreshCw,
  WifiOff,
} from "lucide-react";
import { DeviceSelector } from "./DeviceSelector";
import { CredentialSelector } from "@/components/credentials/CredentialSelector";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  useTaskExecution,
  type DeviceExecutionStatus,
} from "@/hooks/useTaskExecution";

type ExecutionTargetState =
  | "loading"
  | "missing_targets_for_filter"
  | "filter_to_zero"
  | "no_override_selected"
  | "system_task"
  | "device_task";

export function deriveExecutionTargetState({
  task,
  executionMode,
  selectedOverrideDeviceObjects,
  targetsData,
  isLoadingTargets,
}: {
  task: Task | null;
  executionMode: string;
  selectedOverrideDeviceObjects: DeviceTarget[];
  targetsData: { direct_devices: DeviceTarget[]; group_devices: DeviceTarget[] } | null;
  isLoadingTargets: boolean;
}): ExecutionTargetState {
  // Not loaded yet - prevent misidentifying as system_task
  if (executionMode !== "custom" && (isLoadingTargets || !targetsData)) {
    return "loading";
  }

  const hasFilter = Boolean(task?.target_device_types?.length);

  // Build candidate list based on execution mode
  const candidates = executionMode === "custom"
    ? selectedOverrideDeviceObjects
    : targetsData
      ? [...targetsData.direct_devices, ...targetsData.group_devices]
      : [];

  // Custom mode with empty selection
  if (executionMode === "custom" && candidates.length === 0) {
    if (hasFilter) return "missing_targets_for_filter";
    return "no_override_selected";
  }

  if (hasFilter && candidates.length === 0) {
    return "missing_targets_for_filter";
  }

  if (hasFilter && candidates.length > 0) {
    const hasMatch = candidates.some(d => task!.target_device_types!.includes(d.device_type));
    if (!hasMatch) return "filter_to_zero";
  }

  if (candidates.length === 0 && !hasFilter) {
    return "system_task";
  }

  return "device_task";
}

interface TaskExecutorProps {
  open: boolean;
  onClose: () => void;
  task: Task | null;
}

export function TaskExecutor({ open, onClose, task }: TaskExecutorProps) {
  const [isExecuting, setIsExecuting] = useState(false);

  // Override state
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [executionMode, setExecutionMode] = useState<"default" | "custom">(
    "default"
  );
  const [selectedOverrideDevices, setSelectedOverrideDevices] = useState<
    string[]
  >([]);
  const [selectedOverrideDeviceObjects, setSelectedOverrideDeviceObjects] =
    useState<DeviceTarget[]>([]);
  const [selectedCredentialId, setSelectedCredentialId] = useState<string | undefined>(undefined);
  const [autoBackup, setAutoBackup] = useState(false);

  const queryClient = useQueryClient();

  // Use custom hook for execution monitoring
  const {
    executionStarted,
    deviceStatuses,
    progress,
    connectionStatus,
    lastError,
    failedDeviceIds,
    startMonitoring,
    resetExecution,
    closeConnection,
    reconnect,
  } = useTaskExecution();

  // Reset state when dialog opens
  useEffect(() => {
    if (open) {
      setIsExecuting(false);
      resetExecution();
      setShowAdvanced(false);
      setExecutionMode("default");
      setSelectedOverrideDevices([]);
      setSelectedOverrideDeviceObjects([]);
      setSelectedCredentialId(task?.credential_id || undefined);
      setAutoBackup(false);
    }
  }, [open, resetExecution, task]);

  // Fetch task targets
  const { data: targetsData, isLoading: isLoadingTargets } = useQuery({
    queryKey: ["task-targets", task?.id],
    queryFn: () => tasksApi.getTargets(task!.id),
    enabled: !!task && open,
  });

  // Derive execution target state enum
  const executionTargetState = useMemo(
    () => deriveExecutionTargetState({ task, executionMode, selectedOverrideDeviceObjects, targetsData: targetsData ?? null, isLoadingTargets }),
    [task, executionMode, selectedOverrideDeviceObjects, targetsData, isLoadingTargets]
  );

  // Check if execution is complete
  useEffect(() => {
    if (executionStarted && progress.total > 0) {
      const isComplete =
        progress.completed + progress.failed === progress.total;
      if (isComplete && isExecuting) {
        setIsExecuting(false);
        if (progress.failed === 0) {
          toast.success("Task execution completed successfully");
        } else {
          toast.warning(
            `Task execution completed with ${progress.failed} failures`
          );
        }
      }
    }
  }, [progress, executionStarted, isExecuting]);

  // Execute task mutation
  const executeMutation = useMutation({
    mutationFn: (data: ExecuteTaskRequest) => {
      // If custom mode is selected, override device_ids
      const payload = { ...data };
      if (executionMode === "custom" && selectedOverrideDevices.length > 0) {
        payload.device_ids = selectedOverrideDevices;
      }
      // Add credential_id if selected
      if (selectedCredentialId) {
        payload.credential_id = selectedCredentialId;
      }
      return tasksApi.execute(task!.id, payload);
    },
    onSuccess: (response) => {
      toast.success(
        `Task execution started: ${response.execution_count} executions created`
      );

      // Use backend resolved_devices as authoritative monitor list
      let targetsToMonitor: DeviceTarget[] = [];
      if (response.resolved_devices && response.resolved_devices.length > 0) {
        targetsToMonitor = response.resolved_devices.map(d => ({
          ...d,
          source: "resolved",
        }));
      }

      // Backward-compatible fallback: derive targets from current UI selection
      // when backend response doesn't include resolved_devices.
      if (targetsToMonitor.length === 0) {
        const localCandidates =
          executionMode === "custom"
            ? selectedOverrideDeviceObjects
            : targetsData
              ? [...targetsData.direct_devices, ...targetsData.group_devices]
              : [];

        const targetTypes = task?.target_device_types ?? [];
        const filteredCandidates =
          targetTypes.length > 0
            ? localCandidates.filter((d) => targetTypes.includes(d.device_type))
            : localCandidates;

        targetsToMonitor = Array.from(
          new Map(filteredCandidates.map((d) => [d.id, d])).values()
        );
      }

      // If no resolved devices and no device type filter, this is a true System Task
      if (
        targetsToMonitor.length === 0 &&
        !task?.target_device_types?.length &&
        executionMode !== "custom"
      ) {
        targetsToMonitor = [
          {
            id: "system",
            hostname: "System Task",
            ip_address: "localhost",
            device_type: "system",
            source: "system",
          },
        ];
      }

      // Start monitoring via WebSocket
      startMonitoring(task!.id, targetsToMonitor, response.run_id);

      // Refresh executions list
      setTimeout(() => {
        queryClient.refetchQueries({ queryKey: ["executions"] });
      }, 500);
    },
    onError: (error: any) => {
      toast.error(error.message || "Failed to execute task");
      setIsExecuting(false);
    },
  });

  const handleExecute = () => {
    if (!task) return;

    setIsExecuting(true);
    executeMutation.mutate({ auto_backup: autoBackup });
  };

  const handleClose = () => {
    closeConnection();

    // Invalidate executions query to force refresh
    queryClient.invalidateQueries({ queryKey: ["executions"] });

    setIsExecuting(false);
    resetExecution();

    // Reset override state
    setShowAdvanced(false);
    setExecutionMode("default");
    setSelectedOverrideDevices([]);

    onClose();
  };

  // Retry failed devices handler
  const handleRetryFailed = () => {
    if (!task || failedDeviceIds.length === 0) return;

    setIsExecuting(true);

    // Get failed device objects
    const failedDevices = deviceStatuses
      .filter((ds) => ds.status === "failed")
      .map((ds) => ds.device);

    // Execute only for failed devices
    tasksApi
      .execute(task.id, {
        device_ids: failedDeviceIds,
        credential_id: selectedCredentialId,
        auto_backup: autoBackup,
      })
      .then((response) => {
        toast.success(
          `Retry started: ${response.execution_count} executions created`
        );
        const resolvedRetryTargets =
          response.resolved_devices?.map((d) => ({
            ...d,
            source: "resolved" as const,
          })) ?? [];

        // Prefer backend resolved_devices; fallback to current failed device list.
        startMonitoring(
          task.id,
          resolvedRetryTargets.length > 0 ? resolvedRetryTargets : failedDevices,
          response.run_id
        );
        queryClient.refetchQueries({ queryKey: ["executions"] });
      })
      .catch((error: Error) => {
        toast.error(error.message || "Failed to retry execution");
        setIsExecuting(false);
      });
  };

  // Check if execution is complete and has failures
  const isExecutionComplete =
    executionStarted &&
    progress.total > 0 &&
    progress.completed + progress.failed === progress.total;
  const hasFailures = progress.failed > 0;

  const getStatusIcon = (status: DeviceExecutionStatus["status"]) => {
    switch (status) {
      case "pending":
        return <Clock className="h-4 w-4 text-gray-500" />;
      case "running":
        return <Loader2 className="h-4 w-4 text-blue-500 animate-spin" />;
      case "completed":
        return <CheckCircle2 className="h-4 w-4 text-green-500" />;
      case "failed":
        return <XCircle className="h-4 w-4 text-red-500" />;
      default:
        return <AlertCircle className="h-4 w-4 text-gray-500" />;
    }
  };

  const getStatusBadgeColor = (status: DeviceExecutionStatus["status"]) => {
    switch (status) {
      case "pending":
        return "bg-gray-500 hover:bg-gray-600";
      case "running":
        return "bg-blue-500 hover:bg-blue-600";
      case "completed":
        return "bg-green-500 hover:bg-green-600";
      case "failed":
        return "bg-red-500 hover:bg-red-600";
      default:
        return "bg-gray-500 hover:bg-gray-600";
    }
  };

  const progressPercentage =
    progress.total > 0
      ? ((progress.completed + progress.failed) / progress.total) * 100
      : 0;

  // Calculate display statuses
  const getDisplayStatuses = (): DeviceExecutionStatus[] => {
    if (executionStarted) {
      return deviceStatuses;
    }

    let targets: DeviceTarget[] = [];
    if (executionMode === "custom") {
      targets = selectedOverrideDeviceObjects;
    } else if (targetsData) {
      targets = [...targetsData.direct_devices, ...targetsData.group_devices];
    }

    return targets.map((device) => ({
      device,
      status: "pending" as const,
    }));
  };

  const displayStatuses = getDisplayStatuses();

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="max-w-3xl max-h-[80vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Execute Task: {task?.name}</DialogTitle>
          <DialogDescription>
            {!executionStarted
              ? "Review target devices and start execution"
              : "Monitoring task execution progress"}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-6">
          {/* Loading state */}
          {isLoadingTargets && (
            <div className="flex items-center justify-center py-8">
              <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
            </div>
          )}

          {/* Target devices summary */}
          {!isLoadingTargets && targetsData && (
            <>
              <div className="space-y-2">
                <h3 className="text-sm font-medium">Target Summary</h3>
                <div className="grid grid-cols-2 gap-4 text-sm">
                  <div>
                    <span className="text-muted-foreground">
                      Direct Devices:
                    </span>{" "}
                    <span className="font-medium">
                      {targetsData.direct_devices.length}
                    </span>
                  </div>
                  <div>
                    <span className="text-muted-foreground">
                      Group Devices:
                    </span>{" "}
                    <span className="font-medium">
                      {targetsData.group_devices.length}
                    </span>
                  </div>
                  <div className="col-span-2">
                    <span className="text-muted-foreground">
                      Total Devices:
                    </span>{" "}
                    <span className="font-medium">
                      {targetsData.total_devices}
                    </span>
                  </div>
                </div>
              </div>

              {/* Device type filter hint */}
              {!executionStarted && task?.target_device_types && task.target_device_types.length > 0 && (
                <div className="flex items-center gap-2 p-3 rounded-md bg-amber-50 border border-amber-200 dark:bg-amber-950/20 dark:border-amber-800">
                  <AlertCircle className="h-4 w-4 text-amber-600 dark:text-amber-400 flex-shrink-0" />
                  <div className="text-sm">
                    <span className="font-medium text-amber-800 dark:text-amber-300">
                      Device Type Filter active:
                    </span>{" "}
                    <span className="text-amber-700 dark:text-amber-400">
                      Only executing{" "}
                      {task.target_device_types.map((dt) => (
                        <Badge key={dt} variant="outline" className="mx-0.5 text-xs">
                          {dt}
                        </Badge>
                      ))}{" "}
                      devices
                    </span>
                  </div>
                </div>
              )}

              {/* Advanced Options (Overrides) */}
              {!executionStarted && (
                <div className="border rounded-md p-4 space-y-4">
                  <button
                    onClick={() => setShowAdvanced(!showAdvanced)}
                    className="flex items-center gap-2 text-sm font-medium w-full text-left hover:text-primary transition-colors"
                  >
                    {showAdvanced ? (
                      <ChevronDown className="h-4 w-4" />
                    ) : (
                      <ChevronRight className="h-4 w-4" />
                    )}
                    Advanced Options (Overrides)
                  </button>

                  {showAdvanced && (
                    <div className="space-y-4 pt-2 animate-in slide-in-from-top-2 duration-200">
                      
                      {/* Credential Selection */}
                      <div className="space-y-2">
                        <CredentialSelector
                          label="Override Credential (Optional)"
                          placeholder="Select a credential to use for this execution..."
                          value={selectedCredentialId}
                          onSelect={setSelectedCredentialId}
                        />
                        <p className="text-xs text-muted-foreground">
                          Select a credential to inject as CREDENTIAL_API_TOKEN. Required for service tasks like Mist API.
                        </p>
                      </div>

                      <div className="border-t pt-4"></div>

                      <RadioGroup
                        value={executionMode}
                        onValueChange={(v) =>
                          setExecutionMode(v as "default" | "custom")
                        }
                        className="flex flex-col space-y-1"
                      >
                        <div className="flex items-center space-x-2">
                          <RadioGroupItem value="default" id="mode-default" />
                          <Label htmlFor="mode-default">
                            Default Targets (Run on configured devices)
                          </Label>
                        </div>
                        <div className="flex items-center space-x-2">
                          <RadioGroupItem value="custom" id="mode-custom" />
                          <Label htmlFor="mode-custom">
                            Custom Selection (Override targets)
                          </Label>
                        </div>
                      </RadioGroup>

                      {executionMode === "custom" && (
                        <div className="pl-6 pt-2">
                          <DeviceSelector
                            selectedDeviceIds={selectedOverrideDevices}
                            selectedDeviceObjects={
                              selectedOverrideDeviceObjects
                            }
                            onSelect={(ids, objects) => {
                              setSelectedOverrideDevices(ids);
                              // Map DisplayDevice to DeviceTarget
                              const targets: DeviceTarget[] = objects.map(
                                (obj) => ({
                                  id: obj.id,
                                  hostname: obj.hostname,
                                  ip_address: obj.ip_address,
                                  device_type: obj.device_type,
                                  source: "manual", // Add required source field
                                })
                              );
                              setSelectedOverrideDeviceObjects(targets);
                            }}
                          />
                          {selectedOverrideDevices.length === 0 && (
                            <p className="text-xs text-destructive mt-2">
                              Please select at least one device.
                            </p>
                          )}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Automatic Backup Switch (Disabled/Coming Soon) */}
                  {showAdvanced && (
                    <div className="flex items-center space-x-2 pt-2 border-t">
                      <Switch id="auto-backup" disabled checked={false} />
                      <div className="grid gap-1.5 leading-none">
                        <Label
                          htmlFor="auto-backup"
                          className="text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70"
                        >
                          Automatic Backup
                        </Label>
                        <p className="text-xs text-muted-foreground">
                          Automatically backup device configuration after
                          execution (Disabled)
                        </p>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Connection error banner */}
              {connectionStatus === "error" && lastError && (
                <div className="flex items-center justify-between p-3 rounded-md bg-destructive/10 border border-destructive/20">
                  <div className="flex items-center gap-2 text-destructive">
                    <WifiOff className="h-4 w-4" />
                    <span className="text-sm">{lastError}</span>
                  </div>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={reconnect}
                    className="text-destructive border-destructive/50 hover:bg-destructive/10"
                  >
                    <RefreshCw className="h-3 w-3 mr-1" />
                    Reconnect
                  </Button>
                </div>
              )}

              {/* Progress bar (shown during execution) */}
              {executionStarted && (
                <div className="space-y-2">
                  <div className="flex items-center justify-between text-sm">
                    <span className="font-medium">Execution Progress</span>
                    <span className="text-muted-foreground">
                      {progress.completed + progress.failed} / {progress.total}
                    </span>
                  </div>
                  <Progress value={progressPercentage} className="h-2" />
                  <div className="flex items-center gap-4 text-xs">
                    <div className="flex items-center gap-1">
                      <div className="h-2 w-2 rounded-full bg-blue-500" />
                      <span>Running: {progress.running}</span>
                    </div>
                    <div className="flex items-center gap-1">
                      <div className="h-2 w-2 rounded-full bg-green-500" />
                      <span>Completed: {progress.completed}</span>
                    </div>
                    <div className="flex items-center gap-1">
                      <div className="h-2 w-2 rounded-full bg-red-500" />
                      <span>Failed: {progress.failed}</span>
                    </div>
                    <div className="flex items-center gap-1">
                      <div className="h-2 w-2 rounded-full bg-gray-500" />
                      <span>Pending: {progress.pending}</span>
                    </div>
                  </div>
                </div>
              )}

              {/* Device execution status list */}
              <div className="space-y-2">
                <h3 className="text-sm font-medium">Device Status</h3>
                <ScrollArea className="h-[300px] rounded-md border">
                  <div className="p-4 space-y-2">
                    {executionTargetState === "loading" ? (
                      <div className="flex items-center justify-center gap-2 py-8 text-sm text-muted-foreground">
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Loading targets...
                      </div>
                    ) : executionTargetState === "missing_targets_for_filter" ? (
                      <div className="text-center py-8 text-sm space-y-2">
                        <AlertTriangle className="h-8 w-8 text-amber-600 mx-auto" />
                        <p className="font-medium text-amber-700">Device type filter requires targets</p>
                        <p className="text-muted-foreground text-xs">
                          This task has a device type filter but no device or group targets configured.
                        </p>
                      </div>
                    ) : executionTargetState === "filter_to_zero" ? (
                      <div className="text-center py-8 text-sm space-y-2">
                        <XCircle className="h-8 w-8 text-destructive mx-auto" />
                        <p className="text-destructive font-medium">No matching devices</p>
                        <p className="text-muted-foreground text-xs">
                          Device type filter [{task?.target_device_types?.join(", ")}] eliminated all resolved devices.
                        </p>
                      </div>
                    ) : executionTargetState === "no_override_selected" ? (
                      <div className="text-center py-8 text-sm space-y-2">
                        <Server className="h-8 w-8 text-muted-foreground mx-auto" />
                        <p className="text-muted-foreground font-medium">No devices selected</p>
                        <p className="text-muted-foreground text-xs">
                          Select at least one device above to execute in custom mode.
                        </p>
                      </div>
                    ) : executionTargetState === "system_task" ? (
                      <div className="text-center text-muted-foreground py-8 text-sm">
                        System Task — no target devices required
                      </div>
                    ) : (
                      displayStatuses.map((ds, index) => (
                        <div
                          key={index}
                          className="flex items-center justify-between p-2 rounded-lg border bg-card hover:bg-accent/50 transition-colors"
                        >
                          <div className="flex items-center gap-3 flex-1">
                            <Server className="h-4 w-4 text-muted-foreground" />
                            <div className="flex-1">
                              <div className="font-medium text-sm">
                                {ds.device.hostname}
                              </div>
                              <div className="text-xs text-muted-foreground">
                                {ds.device.ip_address} • {ds.device.device_type}
                              </div>
                              {ds.error && (
                                <div className="text-xs text-destructive mt-1">
                                  {ds.error}
                                </div>
                              )}
                            </div>
                          </div>
                          <div className="flex items-center gap-2">
                            {getStatusIcon(ds.status)}
                            <Badge
                              variant="default"
                              className={getStatusBadgeColor(ds.status)}
                            >
                              {ds.status}
                            </Badge>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </ScrollArea>
              </div>
            </>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={handleClose}>
            {executionStarted ? "Close" : "Cancel"}
          </Button>
          {/* Retry Failed Devices button - shown when execution complete with failures */}
          {isExecutionComplete && hasFailures && !isExecuting && (
            <Button
              variant="destructive"
              onClick={handleRetryFailed}
            >
              <RefreshCw className="mr-2 h-4 w-4" />
              Retry Failed ({progress.failed})
            </Button>
          )}
          {!executionStarted && (
            <Button
              onClick={handleExecute}
              disabled={
                isExecuting ||
                executionTargetState === "loading" ||
                executionTargetState === "missing_targets_for_filter" ||
                executionTargetState === "filter_to_zero" ||
                executionTargetState === "no_override_selected"
              }
            >
              {isExecuting && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
              <Play className="mr-2 h-4 w-4" />
              Execute Task
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
