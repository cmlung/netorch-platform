export type LogLevel = 'error' | 'warning' | 'info' | 'debug';

export interface LogEntry {
  id?: string;
  timestamp: string;
  level: string;
  event: string;
  message?: string;
  
  // Distributed Tracing
  request_id?: string;
  correlation_id?: string;
  
  // Business Context
  user_id?: string;
  user_name?: string;
  task_id?: string;
  task_name?: string;
  execution_id?: string;
  device_id?: string;
  device_name?: string;
  
  // HTTP Context
  path?: string;
  method?: string;
  status_code?: number;
  duration_ms?: number;
  
  // Error Context
  error_type?: string;
  error_message?: string;
  stack_trace?: string;
  
  // Additional Context
  logger_name?: string;
  extra?: Record<string, unknown>;
  
  [key: string]: unknown;
}

export interface LogsFilters {
  level?: string;
  request_id?: string;
  correlation_id?: string;
  task_id?: string;
  execution_id?: string;
  user_id?: string;
  device_id?: string;
  search?: string;
  limit?: number;
}

export interface LogsResponse {
  logs: LogEntry[];
  total: number;
}
