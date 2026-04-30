export interface Schedule {
  id: string;
  task_id: string;
  name: string;
  cron_expression: string;
  is_active: boolean;
  last_run_at: string | null;
  next_run_at: string | null;
  created_at: string;
  updated_at: string;
  created_by: string;
}

export interface CreateScheduleRequest {
  task_id: string;
  name: string;
  cron_expression: string;
  is_active?: boolean;
}

export interface UpdateScheduleRequest {
  name?: string;
  cron_expression?: string;
  is_active?: boolean;
}
