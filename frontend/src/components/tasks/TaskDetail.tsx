"use client";

import { useQuery } from "@tanstack/react-query";
import { tasksApi } from "@/lib/api/tasks";
import { Task, TASK_TYPES } from "@/types/task";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Loader2,
  FileCode,
  FileText,
  Terminal,
  Clock,
  RotateCw,
  Calendar,
} from "lucide-react";
import { format } from "date-fns";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

import { AuditLogTable } from "@/components/audit-logs/AuditLogTable";
import { ScheduleList } from "@/components/scheduling/ScheduleList";

interface TaskDetailProps {
  open: boolean;
  onClose: () => void;
  task: Task | null;
  initialTab?: string;
}

export function TaskDetail({ open, onClose, task, initialTab = "details" }: TaskDetailProps) {
  // Fetch full task details
  const { data: fullTask, isLoading } = useQuery({
    queryKey: ["task", task?.id],
    queryFn: () => tasksApi.get(task!.id),
    enabled: open && !!task,
  });

  const displayTask = fullTask || task;

  const getTaskTypeIcon = (type: string) => {
    switch (type) {
      case "ansible":
        return <FileCode className="h-5 w-5" />;
      case "python":
        return <FileText className="h-5 w-5" />;
      case "ios_command":
        return <Terminal className="h-5 w-5" />;
      default:
        return <FileCode className="h-5 w-5" />;
    }
  };

  const getTaskTypeBadgeColor = (type: string) => {
    switch (type) {
      case "ansible":
        return "border-blue-600 text-blue-600 hover:bg-blue-50";
      case "python":
        return "border-green-600 text-green-600 hover:bg-green-50";
      case "ios_command":
        return "border-amber-600 text-amber-600 hover:bg-amber-50";
      default:
        return "border-gray-500 text-gray-500 hover:bg-gray-50";
    }
  };

  if (!displayTask) return null;

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="max-w-4xl h-[90vh] flex flex-col p-0 gap-0">
        <div className="p-6 pb-4 shrink-0">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-3">
              {getTaskTypeIcon(displayTask.task_type)}
              {displayTask.name}
            </DialogTitle>
          </DialogHeader>
        </div>

        {isLoading ? (
          <div className="flex items-center justify-center p-8 flex-1">
            <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
          </div>
        ) : (
          <Tabs defaultValue={initialTab} className="w-full flex flex-col flex-1 min-h-0">
            <div className="px-6 pb-4 shrink-0">
              <TabsList className="grid w-full grid-cols-3">
                <TabsTrigger value="details">Details</TabsTrigger>
                <TabsTrigger value="schedules">Schedules</TabsTrigger>
                <TabsTrigger value="audit">Audit Logs</TabsTrigger>
              </TabsList>
            </div>

            <TabsContent value="details" className="mt-0 flex-1 min-h-0 flex flex-col data-[state=inactive]:hidden">
              <ScrollArea className="flex-1">
                <div className="space-y-6 p-6 pt-0">
                  {/* Basic Info */}
                  <div className="space-y-4">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium">Type:</span>
                      <Badge
                        variant="outline"
                        className={getTaskTypeBadgeColor(displayTask.task_type)}
                      >
                        {TASK_TYPES.find(t => t.value === displayTask.task_type)?.label || displayTask.task_type}
                      </Badge>
                    </div>

                    <div className="grid grid-cols-2 gap-4">
                      <div className="space-y-2">
                        <div className="flex items-center gap-2 text-sm text-muted-foreground">
                          <Clock className="h-4 w-4" />
                          <span>Timeout</span>
                        </div>
                        <p className="text-sm font-medium">
                          {displayTask.timeout}s
                        </p>
                      </div>

                      <div className="space-y-2">
                        <div className="flex items-center gap-2 text-sm text-muted-foreground">
                          <RotateCw className="h-4 w-4" />
                          <span>Retry Policy</span>
                        </div>
                        <p className="text-sm font-medium">
                          {displayTask.retry_policy
                            ? `Max: ${displayTask.retry_policy.max_retries || 0}, Interval: ${displayTask.retry_policy.interval || 0}s`
                            : "None"}
                        </p>
                      </div>

                      <div className="space-y-2">
                        <div className="flex items-center gap-2 text-sm text-muted-foreground">
                          <Calendar className="h-4 w-4" />
                          <span>Created</span>
                        </div>
                        <p className="text-sm font-medium">
                          {format(
                            new Date(displayTask.created_at),
                            "MMM dd, yyyy HH:mm:ss"
                          )}
                        </p>
                      </div>

                      <div className="space-y-2">
                        <div className="flex items-center gap-2 text-sm text-muted-foreground">
                          <Calendar className="h-4 w-4" />
                          <span>Updated</span>
                        </div>
                        <p className="text-sm font-medium">
                          {format(
                            new Date(displayTask.updated_at),
                            "MMM dd, yyyy HH:mm:ss"
                          )}
                        </p>
                      </div>

                      <div className="space-y-2">
                        <div className="flex items-center gap-2 text-sm text-muted-foreground">
                          <FileCode className="h-4 w-4" />
                          <span>Source</span>
                        </div>
                        <div className="flex items-center gap-2">
                          <Badge variant="outline">
                            {displayTask.script_id ? "Library" : "Inline"}
                          </Badge>
                          {displayTask.script && (
                            <span
                              className="text-sm font-medium truncate max-w-[150px]"
                              title={displayTask.script.name}
                            >
                              {displayTask.script.name}
                            </span>
                          )}
                        </div>
                      </div>
                    </div>
                  </div>

                  <Separator />

                  {/* Targets */}
                  {((displayTask.devices && displayTask.devices.length > 0) ||
                    (displayTask.groups && displayTask.groups.length > 0)) && (
                    <>
                      <div className="space-y-3">
                        <h3 className="text-sm font-medium">Targets</h3>

                        {displayTask.devices && displayTask.devices.length > 0 && (
                          <div className="space-y-2">
                            <p className="text-xs text-muted-foreground">
                              Devices ({displayTask.devices.length})
                            </p>
                            <div className="flex flex-wrap gap-2">
                              {displayTask.devices.map((device) => (
                                <Badge key={device.id} variant="secondary">
                                  {device.hostname} ({device.ip_address})
                                </Badge>
                              ))}
                            </div>
                          </div>
                        )}

                        {displayTask.groups && displayTask.groups.length > 0 && (
                          <div className="space-y-2">
                            <p className="text-xs text-muted-foreground">
                              Groups ({displayTask.groups.length})
                            </p>
                            <div className="flex flex-wrap gap-2">
                              {displayTask.groups.map((group) => (
                                <Badge key={group.id} variant="outline">
                                  {group.name}
                                </Badge>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                      <Separator />
                    </>
                  )}

                  {/* Script Content */}
                  <div className="space-y-2">
                    <h3 className="text-sm font-medium">Script Content</h3>
                    <div className="rounded-md bg-muted p-4">
                      <pre className="text-sm font-mono whitespace-pre-wrap">
                        {displayTask.script_content}
                      </pre>
                    </div>
                  </div>

                  {/* Parameters */}
                  {displayTask.parameters &&
                    Object.keys(displayTask.parameters).length > 0 && (
                      <>
                        <Separator />
                        <div className="space-y-2">
                          <h3 className="text-sm font-medium">Parameters</h3>
                          <div className="rounded-md bg-muted p-4">
                            <pre className="text-sm font-mono whitespace-pre-wrap">
                              {JSON.stringify(displayTask.parameters, null, 2)}
                            </pre>
                          </div>
                        </div>
                      </>
                    )}

                  {/* Rollback Script */}
                  {displayTask.rollback_script && (
                    <>
                      <Separator />
                      <div className="space-y-2">
                        <h3 className="text-sm font-medium">Rollback Script</h3>
                        <div className="rounded-md bg-muted p-4">
                          <pre className="text-sm font-mono whitespace-pre-wrap">
                            {displayTask.rollback_script}
                          </pre>
                        </div>
                      </div>
                    </>
                  )}
                </div>
              </ScrollArea>
            </TabsContent>

            <TabsContent value="schedules" className="mt-0 flex-1 min-h-0 flex flex-col data-[state=inactive]:hidden">
              <ScrollArea className="flex-1">
                <div className="p-6 pt-0">
                  <ScheduleList taskId={task!.id} />
                </div>
              </ScrollArea>
            </TabsContent>

            <TabsContent value="audit" className="mt-0 flex-1 min-h-0 flex flex-col data-[state=inactive]:hidden">
              <ScrollArea className="flex-1">
                <div className="p-6 pt-0">
                  <AuditLogTable 
                    resourceType="task" 
                    resourceId={task!.id} 
                    showFilters={false} 
                  />
                </div>
              </ScrollArea>
            </TabsContent>
          </Tabs>
        )}
      </DialogContent>
    </Dialog>
  );
}
