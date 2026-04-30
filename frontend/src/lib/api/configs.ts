import apiClient from '../api';
import { DeviceConfig, ConfigDiff } from '@/types/config';

export interface BackupAllResponse {
  success: boolean;
  message: string;
  task_ids: string[];
  device_count: number;
  batch_id: string | null;
  dispatch_errors?: number;
  site_id?: string | null;
}

export interface BatchStatusResponse {
  batch_id: string;
  total: number;
  success: number;
  failed: number;
  pending: number;
  status: 'running' | 'completed';
  ready: boolean;
  started_at: string;
  /** Server-side TTL base (seconds). Still reported for FE sessionStorage
   *  cold-tab expiry sync. No longer reflects a wall-clock terminal
   *  threshold — the BE never terminates a batch on elapsed time. */
  timeout_seconds: number;
}

export interface BackupSummary {
  total_devices: number;
  devices_with_backup: number;
  devices_without_backup: number;
  success_count: number;
  failed_count: number;
  pending_count: number;
  latest_backup_at: string | null;
}

export interface BackupSummaryResponse {
  success: boolean;
  data: BackupSummary;
}

export const configsApi = {
  list: async (deviceId: string) => {
    const response = await apiClient.get<DeviceConfig[]>(`/devices/${deviceId}/configs`);
    return response.data;
  },

  get: async (configId: string) => {
    const response = await apiClient.get<DeviceConfig>(`/configs/${configId}`);
    return response.data;
  },

  createBackup: async (deviceId: string) => {
    const response = await apiClient.post<DeviceConfig>(`/devices/${deviceId}/backup`);
    return response.data;
  },

  getDiff: async (leftId: string, rightId: string) => {
    const response = await apiClient.get<ConfigDiff>('/configs/diff', {
      params: { left_id: leftId, right_id: rightId },
    });
    return response.data;
  },

  /**
   * Trigger config backup for all active devices
   */
  backupAll: async (): Promise<BackupAllResponse> => {
    const response = await apiClient.post<BackupAllResponse>(
      '/backup-all',
      {},
      { timeout: 60000 } // 1 minute timeout for triggering
    );
    return response.data;
  },

  /**
   * Get backup summary (success/failed/pending counts)
   */
  getBackupSummary: async (): Promise<BackupSummaryResponse> => {
    const response = await apiClient.get<BackupSummaryResponse>('/backup/summary');
    return response.data;
  },

  /**
   * Get backup task status
   */
  getBackupTaskStatus: async (taskId: string) => {
    const response = await apiClient.get(`/backup/status/${taskId}`);
    return response.data;
  },

  /**
   * Get batch backup progress
   */
  getBatchStatus: async (batchId: string): Promise<BatchStatusResponse> => {
    const response = await apiClient.get<BatchStatusResponse>(
      `/backup/batch-status/${batchId}`
    );
    return response.data;
  },
};
