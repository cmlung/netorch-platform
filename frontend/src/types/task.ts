// Simple Device for Task response
export interface SimpleDevice {
  id: string;
  hostname: string;
  ip_address: string;
  device_type: string;
}

// Simple Group for Task response
export interface SimpleGroup {
  id: string;
  name: string;
  description?: string;
  device_count?: number;
}

// Simple Credential for Task response
export interface SimpleCredential {
  id: string;
  name: string;
  credential_type: string;
}

// Task 資料結構
export interface Task {
  id: string;
  name: string;
  task_type: "ansible" | "python" | "ios_command";
  script_content: string;
  parameters?: Record<string, unknown>;
  timeout: number;
  retry_policy?: {
    max_retries?: number;
    interval?: number;
    backoff_factor?: number;
    max_interval?: number;
    retry_on?: string[];
  };
  rollback_script?: string;
  created_by: string;
  created_at: string;
  updated_at: string;
  script_id?: string;
  script?: import("./script").Script;
  devices?: SimpleDevice[];
  groups?: SimpleGroup[];
  credential_id?: string;
  credential?: SimpleCredential;
  target_device_types?: string[] | null;
}

// Task List Filters
export interface TaskFilters {
  search?: string;
  task_type?: "ansible" | "python" | "ios_command";
  page?: number;
  page_size?: number;
}

// Create Task Request
export interface CreateTaskRequest {
  name: string;
  task_type: "ansible" | "python" | "ios_command";
  script_content: string;
  parameters?: Record<string, unknown>;
  timeout?: number;
  retry_policy?: {
    max_retries?: number;
    interval?: number;
    backoff_factor?: number;
    max_interval?: number;
    retry_on?: string[];
  };
  rollback_script?: string;
  device_ids?: string[];
  group_ids?: string[];
  script_id?: string;
  credential_id?: string;
  target_device_types?: string[];
}

// Update Task Request
export interface UpdateTaskRequest {
  name?: string;
  task_type?: "ansible" | "python" | "ios_command";
  script_content?: string;
  parameters?: Record<string, unknown>;
  timeout?: number;
  retry_policy?: {
    max_retries?: number;
    interval?: number;
    backoff_factor?: number;
    max_interval?: number;
    retry_on?: string[];
  };
  rollback_script?: string;
  device_ids?: string[];
  group_ids?: string[];
  script_id?: string;
  credential_id?: string;
  target_device_types?: string[] | null; // undefined/null = no change, [] = clear, [values] = set
}

// Execute Task Request
export interface ExecuteTaskRequest {
  device_ids?: string[];
  group_ids?: string[];
  auto_backup?: boolean;
  credential_id?: string;
}

// Device Target Response
export interface DeviceTarget {
  id: string;
  hostname: string;
  ip_address: string;
  device_type: string;
  source: string; // 'direct' or group name
}

// Task Targets Response
export interface TaskTargetsResponse {
  task_id: string;
  task_name: string;
  direct_devices: DeviceTarget[];
  group_devices: DeviceTarget[];
  total_devices: number;
}

// Resolved execution device (from backend resolve_execution_targets)
export interface ResolvedExecutionDevice {
  id: string;
  hostname: string;
  ip_address: string;
  device_type: string;
}

// Execute Task Response
export interface ExecuteTaskResponse {
  task_id: string;
  execution_count: number;
  execution_ids: string[];
  celery_task_ids: string[];
  run_id: string;
  message: string;
  resolved_devices?: ResolvedExecutionDevice[];
}

// Task Types
export const TASK_TYPES = [
  { value: "ansible", label: "Ansible" },
  { value: "python", label: "Python" },
  { value: "ios_command", label: "IOS Command" },
] as const;
