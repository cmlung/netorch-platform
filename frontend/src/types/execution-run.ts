export type TriggerType = "manual" | "schedule";

export type ExecutionRunStatus =
  | "pending"
  | "running"
  | "completed"
  | "failed"
  | "cancelled";

export interface ExecutionRun {
  id: string;
  task_id: string;
  task?: {
    id: string;
    name: string;
    task_type: string;
  };
  triggered_by: string;
  user?: {
    id: string;
    username: string;
    email: string;
  };
  trigger_type: TriggerType;
  schedule_id?: string | null;
  status: ExecutionRunStatus;
  target_total: number;
  target_snapshot?: Record<string, unknown> | null;
  success_count: number;
  failed_count: number;
  running_count: number;
  pending_count: number;
  cancelled_count: number;
  started_at?: string;
  ended_at?: string;
  created_at: string;
  updated_at?: string | null;
}

export interface ExecutionRunFilters {
  page?: number;
  page_size?: number;
  status?: ExecutionRunStatus;
  task_id?: string;
  trigger_type?: TriggerType;
}

export interface ExecutionRunReasonBucket {
  reason_code: string;
  error_fingerprint: string;
  count: number;
}

export interface ExecutionRunDetail extends ExecutionRun {
  reason_buckets: ExecutionRunReasonBucket[];
}
