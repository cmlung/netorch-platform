import apiClient, { ApiResponse } from "../api";
import type { LogEntry, LogsFilters } from "@/types/log";

export interface LogsApiResponse {
  items: LogEntry[];
  total: number;
}

export const logsApi = {
  /**
   * 取得應用程式 logs
   */
  getLogs: async (filters?: LogsFilters): Promise<ApiResponse<LogsApiResponse>> => {
    try {
      const params = new URLSearchParams();

      if (filters?.level) params.append("level", filters.level);
      if (filters?.request_id) params.append("request_id", filters.request_id);
      if (filters?.correlation_id) params.append("correlation_id", filters.correlation_id);
      if (filters?.task_id) params.append("task_id", filters.task_id);
      if (filters?.execution_id) params.append("execution_id", filters.execution_id);
      if (filters?.user_id) params.append("user_id", filters.user_id);
      if (filters?.device_id) params.append("device_id", filters.device_id);
      if (filters?.search) params.append("search", filters.search);
      if (filters?.limit) params.append("limit", String(filters.limit));

      const response = await apiClient.get<ApiResponse<LogsApiResponse>>(
        `/api/logs?${params.toString()}`
      );

      return response.data;
    } catch (error) {
      throw error;
    }
  },
};
