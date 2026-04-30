import apiClient, { ApiResponse, handleApiError } from "../api";

export interface SolarWindsSource {
  source_id: string;
  host?: string;
  port?: number;
  swis_path?: string;
  verify_ssl?: boolean;
}

export interface SolarWindsSyncResponse {
  success: boolean;
  task_id: string;
  source_id?: string | null;
}

export interface SolarWindsSyncSummary {
  source_id: string;
  total_nodes: number;
  devices_created: number;
  devices_updated: number;
  devices_removed: number;
  devices_unchanged: number;
  groups_created: number;
  groups_updated: number;
  sync_started_at: string;
  sync_completed_at?: string;
}

export interface SolarWindsSyncStatusResponse {
  task_id: string;
  state: "PENDING" | "STARTED" | "SUCCESS" | "FAILURE" | "RETRY" | "REVOKED";
  ready: boolean;
  successful: boolean | null;
  result?: {
    summary?: SolarWindsSyncSummary;
    summaries?: SolarWindsSyncSummary[];
  };
  error?: string;
  traceback?: string;
  info?: Record<string, unknown>;
}

export const solarwindsApi = {
  sources: async (): Promise<ApiResponse<SolarWindsSource[]>> => {
    try {
      const response = await apiClient.get<ApiResponse<SolarWindsSource[]>>(
        "/integrations/solarwinds/sources"
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  sync: async (sourceId?: string): Promise<SolarWindsSyncResponse> => {
    try {
      const response = await apiClient.post<SolarWindsSyncResponse>(
        "/integrations/solarwinds/sync",
        null,
        {
          params: sourceId ? { source_id: sourceId } : undefined,
        }
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  getSyncStatus: async (taskId: string): Promise<SolarWindsSyncStatusResponse> => {
    try {
      const response = await apiClient.get<SolarWindsSyncStatusResponse>(
        `/integrations/solarwinds/sync/status/${taskId}`
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },
};
