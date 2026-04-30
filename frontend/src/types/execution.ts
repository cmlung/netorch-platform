// Nested types for related objects
export interface TaskInfo {
  id: string;
  name: string;
  task_type: string;
}

export interface DeviceInfo {
  id: string;
  hostname: string;
  ip_address?: string;
  device_type?: string;
  region?: string | null;
  site_id?: string | null;
}

export interface ExecutionOutput {
  return_code?: number;
  duration?: number;
  pre_config_id?: string;
  post_config_id?: string;
  rollback_config_id?: string;
  pre_config_error?: string | null;
  post_config_error?: string | null;
  rollback_error?: string | null;
  [key: string]: unknown;
}

// Execution 資料結構
export interface Execution {
  id: string;
  task_id: string;
  run_id?: string | null;
  task?: TaskInfo;
  device_id?: string;
  device?: DeviceInfo;
  status:
    | "pending"
    | "running"
    | "completed"
    | "failed"
    | "skipped"
    | "cancelled";
  start_time?: string;
  end_time?: string;
  duration?: number;
  logs?: string;
  output?: ExecutionOutput;
  error_message?: string;
  status_reason_code?: string | null;
  error_fingerprint?: string | null;
  retry_count: number;
  triggered_by: string;
  user?: {
    id: string;
    username: string;
    email: string;
  };
  created_at: string;
}

// Helper function to determine if execution was cancelled
export function isCancelled(execution: Execution): boolean {
  if (execution.status === "cancelled") {
    return true;
  }
  return (
    execution.status === "failed" &&
    execution.error_message?.includes("cancelled by user") === true
  );
}

// Helper function to get display status
export function getDisplayStatus(execution: Execution): Execution["status"] {
  if (isCancelled(execution)) {
    return "cancelled";
  }
  return execution.status;
}

// Execution List Filters
export interface ExecutionFilters {
  search?: string;
  task_id?: string;
  device_id?: string;
  run_id?: string;
  status?:
    | "pending"
    | "running"
    | "completed"
    | "failed"
    | "skipped"
    | "cancelled";
  start_date?: string;
  end_date?: string;
  page?: number;
  page_size?: number;
}

// Execution Status Badge Colors
export const EXECUTION_STATUS_COLORS = {
  pending: "bg-gray-500 hover:bg-gray-600",
  running: "bg-blue-500 hover:bg-blue-600",
  completed: "bg-green-500 hover:bg-green-600",
  failed: "bg-red-500 hover:bg-red-600",
  skipped: "bg-yellow-500 hover:bg-yellow-600",
  cancelled:
    "bg-slate-200 text-slate-700 hover:bg-slate-300 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700", // Option 1: Subtle style
} as const;

// WebSocket Message Types
export interface ExecutionStatusUpdate {
  type: "status";
  execution_id: string;
  status: Execution["status"];
  timestamp: string;
}

export interface ExecutionLogUpdate {
  type: "log";
  execution_id: string;
  message: string;
  timestamp: string;
}

export interface ExecutionProgressUpdate {
  type: "progress";
  task_id: string;
  total: number;
  completed: number;
  failed: number;
  running: number;
  pending: number;
}

export type ExecutionUpdate =
  | ExecutionStatusUpdate
  | ExecutionLogUpdate
  | ExecutionProgressUpdate;
