"use client";

import { useQuery } from "@tanstack/react-query";
import { tasksApi } from "@/lib/api/tasks";
import { useParams, useRouter } from "next/navigation";
import {
  Loader2,
  FileCode,
  FileText,
  Terminal,
  Clock,
  RotateCw,
  Calendar,
  ArrowLeft,
} from "lucide-react";
import { format } from "date-fns";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function TaskDetailPage() {
  const params = useParams();
  const router = useRouter();
  const taskId = params.taskId as string;

  const { data: task, isLoading, error } = useQuery({
    queryKey: ["task", taskId],
    queryFn: () => tasksApi.get(taskId),
  });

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
        return "bg-blue-500 hover:bg-blue-600";
      case "python":
        return "bg-green-500 hover:bg-green-600";
      case "ios_command":
        return "bg-amber-500 hover:bg-amber-600";
      default:
        return "bg-gray-500 hover:bg-gray-600";
    }
  };

  if (isLoading) {
    return (
      <div className="flex h-[50vh] items-center justify-center">
        <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
      </div>
    );
  }

  if (error || !task) {
    return (
      <div className="flex h-[50vh] flex-col items-center justify-center gap-4">
        <p className="text-destructive">Failed to load task details</p>
        <Button variant="outline" onClick={() => router.back()}>
          Go Back
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-6 p-6">
      {/* Header */}
      <div className="flex items-center gap-4">
        <Button variant="ghost" size="icon" onClick={() => router.back()}>
          <ArrowLeft className="h-4 w-4" />
        </Button>
        <div className="flex items-center gap-3">
          {getTaskTypeIcon(task.task_type)}
          <h1 className="text-2xl font-bold tracking-tight">{task.name}</h1>
        </div>
        <Badge
          variant="default"
          className={getTaskTypeBadgeColor(task.task_type)}
        >
          {task.task_type}
        </Badge>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        {/* Basic Info */}
        <Card>
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-2">
                <div className="flex items-center gap-2 text-sm text-muted-foreground">
                  <Clock className="h-4 w-4" />
                  <span>Timeout</span>
                </div>
                <p className="text-sm font-medium">{task.timeout}s</p>
              </div>

              <div className="space-y-2">
                <div className="flex items-center gap-2 text-sm text-muted-foreground">
                  <RotateCw className="h-4 w-4" />
                  <span>Retry Policy</span>
                </div>
                <p className="text-sm font-medium">
                  {task.retry_policy
                    ? `Max: ${task.retry_policy.max_retries || 0}, Interval: ${
                        task.retry_policy.interval || 0
                      }s`
                    : "None"}
                </p>
              </div>

              <div className="space-y-2">
                <div className="flex items-center gap-2 text-sm text-muted-foreground">
                  <Calendar className="h-4 w-4" />
                  <span>Created</span>
                </div>
                <p className="text-sm font-medium">
                  {format(new Date(task.created_at), "MMM dd, yyyy HH:mm:ss")}
                </p>
              </div>

              <div className="space-y-2">
                <div className="flex items-center gap-2 text-sm text-muted-foreground">
                  <Calendar className="h-4 w-4" />
                  <span>Updated</span>
                </div>
                <p className="text-sm font-medium">
                  {format(new Date(task.updated_at), "MMM dd, yyyy HH:mm:ss")}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Targets */}
        <Card>
          <CardHeader>
            <CardTitle>Targets</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-4">
              {task.devices && task.devices.length > 0 && (
                <div className="space-y-2">
                  <p className="text-sm font-medium text-muted-foreground">
                    Devices ({task.devices.length})
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {task.devices.map((device) => (
                      <Badge key={device.id} variant="secondary">
                        {device.hostname} ({device.ip_address})
                      </Badge>
                    ))}
                  </div>
                </div>
              )}

              {task.groups && task.groups.length > 0 && (
                <div className="space-y-2">
                  <p className="text-sm font-medium text-muted-foreground">
                    Groups ({task.groups.length})
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {task.groups.map((group) => (
                      <Badge key={group.id} variant="outline">
                        {group.name}
                      </Badge>
                    ))}
                  </div>
                </div>
              )}

              {(!task.devices?.length && !task.groups?.length) && (
                <p className="text-sm text-muted-foreground">No targets configured</p>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Script Content */}
        <Card className="md:col-span-2">
          <CardHeader>
            <CardTitle>Script Content</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="rounded-md bg-muted p-4">
              <pre className="text-sm font-mono whitespace-pre-wrap overflow-x-auto">
                {task.script_content}
              </pre>
            </div>
          </CardContent>
        </Card>

        {/* Parameters */}
        {task.parameters && Object.keys(task.parameters).length > 0 && (
          <Card className="md:col-span-2">
            <CardHeader>
              <CardTitle>Parameters</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="rounded-md bg-muted p-4">
                <pre className="text-sm font-mono whitespace-pre-wrap">
                  {JSON.stringify(task.parameters, null, 2)}
                </pre>
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
