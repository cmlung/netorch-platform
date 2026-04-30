"use client";

import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Badge } from "@/components/ui/badge";

import { Separator } from "@/components/ui/separator";
import type { LogEntry } from "@/types/log";
import {
  Copy,
  Clock,
  User,
  Server,
  Activity,
  AlertTriangle,
  ExternalLink,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import Link from "next/link";

interface LogDetailsSheetProps {
  log: LogEntry | null;
  isOpen: boolean;
  onClose: () => void;
}

export function LogDetailsSheet({
  log,
  isOpen,
  onClose,
}: LogDetailsSheetProps) {
  if (!log) return null;

  const copyToClipboard = (text: string, label: string) => {
    navigator.clipboard.writeText(text);
    toast.success(`${label} copied to clipboard`);
  };

  const levelColors: Record<
    string,
    "destructive" | "outline" | "default" | "secondary"
  > = {
    ERROR: "destructive",
    WARN: "outline",
    INFO: "default",
    DEBUG: "secondary",
  };

  const colorKey = log.level?.toUpperCase() || "INFO";
  const quickLinks = (() => {
    const links: Array<{ key: string; label: string; href: string }> = [];
    const seen = new Set<string>();
    const labelMap: Record<string, string> = {
      execution: "Execution 詳情",
      system_logs: "System Logs",
      pre_config: "Pre-config",
      post_config: "Post-config",
      rollback_config: "Rollback Config",
      diff: "Diff",
    };

    const addLink = (key: string, href: string | undefined) => {
      if (!href || !href.startsWith("/") || seen.has(href)) return;
      seen.add(href);
      links.push({ key, label: labelMap[key] || key, href });
    };

    if (log.execution_id) {
      addLink("execution", `/executions/${log.execution_id}`);
    }

    const extraObj =
      log.extra && typeof log.extra === "object"
        ? (log.extra as Record<string, unknown>)
        : undefined;
    const rawLinks = extraObj?.links;
    if (rawLinks && typeof rawLinks === "object" && !Array.isArray(rawLinks)) {
      for (const [key, value] of Object.entries(rawLinks)) {
        if (typeof value === "string") {
          addLink(key, value);
        }
      }
    }

    return links;
  })();

  return (
    <Sheet open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="w-[800px] sm:w-[540px] overflow-x-hidden flex flex-col p-0">
        <div className="p-6 pb-2">
          <SheetHeader>
            <div className="flex items-center justify-between">
              <Badge
                variant={levelColors[colorKey] || "default"}
                className="text-sm px-3 py-1"
              >
                {log.level}
              </Badge>
              <span className="text-xs text-muted-foreground font-mono">
                {new Date(log.timestamp).toLocaleString()}
              </span>
            </div>
            <SheetTitle className="mt-4 text-xl font-bold break-words">
              {log.event}
            </SheetTitle>
            {log.message && (
              <SheetDescription className="text-base mt-2 text-foreground">
                {log.message}
              </SheetDescription>
            )}
          </SheetHeader>
        </div>

        <div className="flex-1 overflow-y-auto">
          <div className="space-y-6 pb-6 px-6 max-w-full">
            {/* Metadata Section */}
            <div className="grid grid-cols-2 gap-4 max-w-full">
              {log.user_name && (
                <div className="space-y-1">
                  <div className="flex items-center text-xs text-muted-foreground">
                    <User className="h-3 w-3 mr-1" /> User
                  </div>
                  <div className="font-medium text-sm">{log.user_name}</div>
                  <div
                    className="text-xs text-muted-foreground font-mono truncate"
                    title={log.user_id}
                  >
                    {log.user_id}
                  </div>
                </div>
              )}
              {log.device_name && (
                <div className="space-y-1">
                  <div className="flex items-center text-xs text-muted-foreground">
                    <Server className="h-3 w-3 mr-1" /> Device
                  </div>
                  <div className="font-medium text-sm">{log.device_name}</div>
                  <div
                    className="text-xs text-muted-foreground font-mono truncate"
                    title={log.device_id}
                  >
                    {log.device_id}
                  </div>
                </div>
              )}
              {log.task_name && (
                <div className="space-y-1">
                  <div className="flex items-center text-xs text-muted-foreground">
                    <Activity className="h-3 w-3 mr-1" /> Task
                  </div>
                  <div className="font-medium text-sm">{log.task_name}</div>
                  <div
                    className="text-xs text-muted-foreground font-mono truncate"
                    title={log.task_id}
                  >
                    {log.task_id}
                  </div>
                </div>
              )}
              {log.duration_ms !== undefined && log.duration_ms !== null && (
                <div className="space-y-1">
                  <div className="flex items-center text-xs text-muted-foreground">
                    <Clock className="h-3 w-3 mr-1" /> Duration
                  </div>
                  <div className="font-medium text-sm">
                    {log.duration_ms} ms
                  </div>
                </div>
              )}
            </div>

            <Separator />

            {/* IDs Section */}
            <div className="space-y-3 max-w-full">
              <h4 className="text-sm font-semibold text-muted-foreground">
                Tracing IDs
              </h4>
              <div className="grid gap-2 max-w-full">
                {log.request_id && (
                  <div className="flex items-center justify-between p-2 rounded-md bg-muted/50 gap-2 max-w-full">
                    <div className="space-y-0.5 min-w-0 flex-1 overflow-hidden">
                      <div className="text-xs text-muted-foreground">
                        Request ID
                      </div>
                      <div
                        className="text-xs font-mono truncate"
                        title={log.request_id}
                      >
                        {log.request_id}
                      </div>
                    </div>
                    <Button
                      variant="secondary"
                      size="icon"
                      className="h-7 w-7 min-w-[28px] flex-shrink-0"
                      onClick={() =>
                        copyToClipboard(log.request_id!, "Request ID")
                      }
                    >
                      <Copy className="h-3.5 w-3.5 text-foreground" />
                    </Button>
                  </div>
                )}
                {log.correlation_id && (
                  <div
                    className="flex items-center justify-between p-2 rounded-md bg-muted/50 gap-2"
                    style={{ maxWidth: "100%" }}
                  >
                    <div className="space-y-0.5 min-w-0 flex-1 overflow-hidden">
                      <div className="text-xs text-muted-foreground">
                        Correlation ID
                      </div>
                      <div
                        className="text-xs font-mono truncate"
                        title={log.correlation_id}
                      >
                        {log.correlation_id}
                      </div>
                    </div>
                    <Button
                      variant="secondary"
                      size="icon"
                      className="h-7 w-7 min-w-[28px] flex-shrink-0"
                      onClick={() =>
                        copyToClipboard(log.correlation_id!, "Correlation ID")
                      }
                    >
                      <Copy className="h-3.5 w-3.5 text-foreground" />
                    </Button>
                  </div>
                )}
                {log.execution_id && (
                  <div
                    className="flex items-center justify-between p-2 rounded-md bg-muted/50 gap-2"
                    style={{ maxWidth: "100%" }}
                  >
                    <div className="space-y-0.5 min-w-0 flex-1 overflow-hidden">
                      <div className="text-xs text-muted-foreground">
                        Execution ID
                      </div>
                      <div
                        className="text-xs font-mono truncate"
                        title={log.execution_id}
                      >
                        {log.execution_id}
                      </div>
                    </div>
                    <Button
                      variant="secondary"
                      size="icon"
                      className="h-7 w-7 min-w-[28px] flex-shrink-0"
                      onClick={() =>
                        copyToClipboard(log.execution_id!, "Execution ID")
                      }
                    >
                      <Copy className="h-3.5 w-3.5 text-foreground" />
                    </Button>
                  </div>
                )}
              </div>
            </div>

            {/* Error Section */}
            {(log.error_message || log.stack_trace) && (
              <>
                <Separator />
                <div className="space-y-3 max-w-full">
                  <h4 className="text-sm font-semibold text-destructive flex items-center">
                    <AlertTriangle className="h-4 w-4 mr-2" />
                    Error Details
                  </h4>
                  {log.error_type && (
                    <div className="text-sm font-medium text-destructive">
                      {log.error_type}
                    </div>
                  )}
                  {log.error_message && (
                    <div className="p-3 rounded-md bg-destructive/10 text-destructive text-sm whitespace-pre-wrap">
                      {log.error_message}
                    </div>
                  )}
                  {log.stack_trace && (
                    <div className="mt-2">
                      <div className="text-xs text-muted-foreground mb-1">
                        Stack Trace
                      </div>
                      <div className="w-full overflow-hidden">
                        <pre className="p-3 rounded-md bg-muted text-xs font-mono overflow-x-auto whitespace-pre w-full">
                          {log.stack_trace}
                        </pre>
                      </div>
                    </div>
                  )}
                </div>
              </>
            )}

            {quickLinks.length > 0 && (
              <>
                <Separator />
                <div className="space-y-3 max-w-full">
                  <h4 className="text-sm font-semibold text-muted-foreground">
                    Quick Links
                  </h4>
                  <div className="flex flex-wrap gap-2">
                    {quickLinks.map((linkItem) => (
                      <Button key={`${linkItem.key}:${linkItem.href}`} asChild variant="outline" size="sm">
                        <Link href={linkItem.href} onClick={onClose}>
                          {linkItem.label}
                          <ExternalLink className="h-3.5 w-3.5" />
                        </Link>
                      </Button>
                    ))}
                  </div>
                </div>
              </>
            )}

            {/* Payload Section */}
            {log.extra && Object.keys(log.extra).length > 0 && (
              <>
                <Separator />
                <div className="space-y-3 max-w-full">
                  <h4 className="text-sm font-semibold text-muted-foreground">
                    Payload Data
                  </h4>
                  <div className="w-full overflow-hidden">
                    <pre className="p-4 rounded-md bg-slate-950 text-slate-50 text-xs font-mono overflow-x-auto w-full">
                      {JSON.stringify(log.extra, null, 2)}
                    </pre>
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      </SheetContent>
    </Sheet>
  );
}
