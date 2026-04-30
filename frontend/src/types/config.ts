export interface DeviceConfig {
  id: string;
  device_id: string;
  created_at: string;
  config_hash: string;
  content?: string; // Optional, loaded on detail view
  status: 'pending' | 'success' | 'failed' | 'unchanged';
  error_message?: string;
}

export interface ConfigDiff {
  diff_content: string;
  left_id: string;
  right_id: string;
  left_date: string;
  right_date: string;
}
