"use client";

import {
  Clock,
  CheckCircle,
  AlertCircle,
  Loader2,
  MinusCircle,
  XCircle,
} from "lucide-react";

import type { Execution } from "@/types/execution";
import { EXECUTION_STATUS_COLORS, getDisplayStatus } from "@/types/execution";
import { Badge } from "@/components/ui/badge";

interface ExecutionStatusBadgeProps {
  execution: Execution;
  showLive?: boolean;
}

const getStatusIcon = (status: Execution["status"]) => {
  switch (status) {
    case "pending":
      return <Clock className="h-4 w-4" />;
    case "running":
      return <Loader2 className="h-4 w-4 animate-spin" />;
    case "completed":
      return <CheckCircle className="h-4 w-4" />;
    case "failed":
      return <AlertCircle className="h-4 w-4" />;
    case "skipped":
      return <MinusCircle className="h-4 w-4" />;
    case "cancelled":
      return <XCircle className="h-4 w-4" />;
    default:
      return <Clock className="h-4 w-4" />;
  }
};

const getStatusLabel = (status: Execution["status"]) => {
  return status.charAt(0).toUpperCase() + status.slice(1);
};

export function ExecutionStatusBadge({
  execution,
  showLive = false,
}: ExecutionStatusBadgeProps) {
  const displayStatus = getDisplayStatus(execution);
  const isStreaming =
    showLive && (execution.status === "running" || execution.status === "pending");

  return (
    <div className="flex items-center gap-2">
      <Badge
        variant="default"
        className={`${EXECUTION_STATUS_COLORS[displayStatus]} px-2.5 py-0.5`}
      >
        <span className="flex items-center gap-1">
          {getStatusIcon(displayStatus)}
          {getStatusLabel(displayStatus)}
        </span>
      </Badge>
      {isStreaming && (
        <Badge variant="outline" className="text-xs">
          <Loader2 className="mr-1 h-3 w-3 animate-spin" />
          Live
        </Badge>
      )}
    </div>
  );
}
