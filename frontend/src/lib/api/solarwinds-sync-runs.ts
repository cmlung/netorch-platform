import apiClient, { ApiResponse, handleApiError } from "../api";

export type SolarWindsSyncRunStatus =
  | "queued"
  | "running"
  | "success"
  | "failed";

export interface SolarWindsSyncRun {
  id: string;
  source_id?: string | null;
  status: SolarWindsSyncRunStatus;
  started_at?: string | null;
  finished_at?: string | null;
  summary?: Record<string, unknown> | null;
  error_message?: string | null;
  task_id?: string | null;
}

export const solarwindsSyncRunsApi = {
  getLatest: async (sourceId?: string): Promise<ApiResponse<SolarWindsSyncRun | null>> => {
    try {
      const response = await apiClient.get<ApiResponse<SolarWindsSyncRun | null>>(
        "/integrations/solarwinds/sync/latest",
        {
          params: sourceId ? { source_id: sourceId } : undefined,
        }
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },
};
