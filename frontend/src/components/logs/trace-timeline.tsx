"use client";

import { useMemo } from "react";
import type { LogEntry } from "@/types/log";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { Clock, CheckCircle2, XCircle, AlertCircle } from "lucide-react";

interface TraceTimelineProps {
  logs: LogEntry[];
}

export function TraceTimeline({ logs }: TraceTimelineProps) {
  // Sort logs by timestamp ascending
  const sortedLogs = useMemo(() => {
    return [...logs].sort((a, b) => 
      new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime()
    );
  }, [logs]);

  if (logs.length === 0) return null;

  // Calculate total duration
  const startTime = new Date(sortedLogs[0].timestamp).getTime();
  const endTime = new Date(sortedLogs[sortedLogs.length - 1].timestamp).getTime();
  const totalDuration = endTime - startTime;

  const getIcon = (level: string, event: string) => {
    if (level === "ERROR") return <XCircle className="h-5 w-5 text-destructive" />;
    if (level === "WARN") return <AlertCircle className="h-5 w-5 text-yellow-500" />;
    if (event.includes("completed") || event.includes("success")) return <CheckCircle2 className="h-5 w-5 text-green-500" />;
    return <div className="h-3 w-3 rounded-full bg-primary" />;
  };

  return (
    <Card className="mb-6">
      <CardHeader className="pb-4">
        <div className="flex items-center justify-between">
          <CardTitle className="text-lg font-medium">Trace Timeline</CardTitle>
          <div className="flex items-center text-sm text-muted-foreground">
            <Clock className="h-4 w-4 mr-2" />
            Total Duration: {totalDuration}ms
          </div>
        </div>
      </CardHeader>
      <CardContent>
        <div className="relative pl-6 border-l-2 border-muted space-y-8">
          {sortedLogs.map((log, index) => {
            return (
              <div key={log.id} className="relative">
                {/* Timeline Node */}
                <div className={cn(
                  "absolute -left-[31px] top-1 flex items-center justify-center w-8 h-8 rounded-full bg-background border-2 z-10",
                  log.level === "ERROR" ? "border-destructive" : "border-primary"
                )}>
                  {getIcon(log.level, log.event)}
                </div>

                {/* Content */}
                <div className="flex flex-col gap-2 mb-8 ml-2">
                  <div className="flex items-center gap-3">
                    <span className="font-semibold text-sm">{log.event}</span>
                    <Badge variant="outline" className="text-xs font-mono">
                      {new Date(log.timestamp).toLocaleTimeString()}
                    </Badge>
                    {log.duration_ms && (
                      <Badge variant="secondary" className="text-xs">
                        {log.duration_ms}ms
                      </Badge>
                    )}
                  </div>

                  {/* Context Info */}
                  <div className="flex flex-wrap gap-2 text-xs text-muted-foreground mt-1">
                    {log.user_name && <span>User: {log.user_name}</span>}
                    {log.device_name && <span>Device: {log.device_name}</span>}
                    {log.task_name && <span>Task: {log.task_name}</span>}
                  </div>

                  {/* Error Message */}
                  {log.error_message && (
                    <div className="mt-2 p-2 rounded bg-destructive/10 text-destructive text-xs">
                      {log.error_message}
                    </div>
                  )}

                  {/* Latency Indicator */}
                  {index < sortedLogs.length - 1 && (
                    <div className="absolute left-[-18px] -bottom-6 text-[10px] text-muted-foreground bg-background px-1">
                      {new Date(sortedLogs[index + 1].timestamp).getTime() - new Date(log.timestamp).getTime()}ms
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}
