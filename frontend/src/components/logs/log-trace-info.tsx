import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Copy, ExternalLink } from "lucide-react";
import Link from "next/link";
import { showSuccessToast } from "@/lib/toast-utils";

interface LogTraceInfoProps {
  log: any;
}

export function LogTraceInfo({ log }: LogTraceInfoProps) {
  const copyToClipboard = (text: string, label: string) => {
    navigator.clipboard.writeText(text);
    showSuccessToast(`${label} 已複製到剪貼簿`);
  };

  return (
    <div className="flex flex-wrap gap-2 items-center">
      {/* Correlation ID - 最重要的追蹤 ID */}
      {log.correlation_id && (
        <div className="flex items-center gap-1">
          <Badge variant="default" className="font-mono text-xs bg-purple-600">
            Correlation: {log.correlation_id.slice(0, 8)}
          </Badge>
          <Button
            variant="ghost"
            size="sm"
            className="h-6 w-6 p-0"
            onClick={(e) => {
              e.stopPropagation();
              copyToClipboard(log.correlation_id, "Correlation ID");
            }}
          >
            <Copy className="h-3 w-3" />
          </Button>
          <Link href={`/logs?correlation_id=${log.correlation_id}`} onClick={(e) => e.stopPropagation()}>
            <Button variant="ghost" size="sm" className="h-6 w-6 p-0">
              <ExternalLink className="h-3 w-3" />
            </Button>
          </Link>
        </div>
      )}

      {/* Request ID */}
      {log.request_id && (
        <div className="flex items-center gap-1">
          <Badge variant="outline" className="font-mono text-xs">
            Request: {log.request_id.slice(0, 8)}
          </Badge>
          <Button
            variant="ghost"
            size="sm"
            className="h-6 w-6 p-0"
            onClick={(e) => {
              e.stopPropagation();
              copyToClipboard(log.request_id, "Request ID");
            }}
          >
            <Copy className="h-3 w-3" />
          </Button>
          <Link href={`/logs?request_id=${log.request_id}`} onClick={(e) => e.stopPropagation()}>
            <Button variant="ghost" size="sm" className="h-6 w-6 p-0">
              <ExternalLink className="h-3 w-3" />
            </Button>
          </Link>
        </div>
      )}

      {/* User ID */}
      {log.user_id && (
        <div className="flex items-center gap-1">
          <Badge variant="secondary" className="font-mono text-xs">
            User: {log.user_id.slice(0, 8)}
          </Badge>
          <Button
            variant="ghost"
            size="sm"
            className="h-6 w-6 p-0"
            onClick={(e) => {
              e.stopPropagation();
              copyToClipboard(log.user_id, "User ID");
            }}
          >
            <Copy className="h-3 w-3" />
          </Button>
        </div>
      )}

      {/* Task ID */}
      {log.task_id && (
        <div className="flex items-center gap-1">
          <Badge variant="default" className="font-mono text-xs bg-blue-600">
            Task: {log.task_id.slice(0, 8)}
          </Badge>
          <Button
            variant="ghost"
            size="sm"
            className="h-6 w-6 p-0"
            onClick={(e) => {
              e.stopPropagation();
              copyToClipboard(log.task_id, "Task ID");
            }}
          >
            <Copy className="h-3 w-3" />
          </Button>
          <Link href={`/tasks/${log.task_id}`} onClick={(e) => e.stopPropagation()}>
            <Button variant="ghost" size="sm" className="h-6 w-6 p-0">
              <ExternalLink className="h-3 w-3" />
            </Button>
          </Link>
        </div>
      )}

      {/* Execution ID */}
      {log.execution_id && (
        <div className="flex items-center gap-1">
          <Badge variant="destructive" className="font-mono text-xs">
            Execution: {log.execution_id.slice(0, 8)}
          </Badge>
          <Button
            variant="ghost"
            size="sm"
            className="h-6 w-6 p-0"
            onClick={(e) => {
              e.stopPropagation();
              copyToClipboard(log.execution_id, "Execution ID");
            }}
          >
            <Copy className="h-3 w-3" />
          </Button>
          <Link href={`/executions/${log.execution_id}`} onClick={(e) => e.stopPropagation()}>
            <Button variant="ghost" size="sm" className="h-6 w-6 p-0">
              <ExternalLink className="h-3 w-3" />
            </Button>
          </Link>
        </div>
      )}

      {/* Device ID */}
      {log.device_id && (
        <div className="flex items-center gap-1">
          <Badge variant="outline" className="font-mono text-xs">
            Device: {log.device_id.slice(0, 8)}
          </Badge>
          <Button
            variant="ghost"
            size="sm"
            className="h-6 w-6 p-0"
            onClick={(e) => {
              e.stopPropagation();
              copyToClipboard(log.device_id, "Device ID");
            }}
          >
            <Copy className="h-3 w-3" />
          </Button>
        </div>
      )}
      
      {/* Task Name */}
      {log.task_name && (
        <Badge variant="secondary" className="text-xs">
          {log.task_name}
        </Badge>
      )}
      
      {/* Device Name */}
      {(log.device_name || log.device_hostname) && (
        <Badge variant="outline" className="text-xs">
          {log.device_name || log.device_hostname}
        </Badge>
      )}
    </div>
  );
}
