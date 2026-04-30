import apiClient, {
  ApiResponse,
  PaginatedResponse,
  handleApiError,
} from "../api";
import type { Execution, ExecutionFilters } from "@/types/execution";

export const executionsApi = {
  // List executions
  list: async (
    filters?: ExecutionFilters
  ): Promise<PaginatedResponse<Execution>> => {
    try {
      const params = new URLSearchParams();

      if (filters?.search) {
        params.append("search", filters.search);
      }
      if (filters?.task_id) params.append("task_id", filters.task_id);
      if (filters?.device_id) params.append("device_id", filters.device_id);
      if (filters?.run_id) params.append("run_id", filters.run_id);
      if (filters?.status) params.append("status", filters.status);
      if (filters?.start_date) params.append("start_date", filters.start_date);
      if (filters?.end_date) params.append("end_date", filters.end_date);
      if (filters?.page) params.append("page", filters.page.toString());
      if (filters?.page_size)
        params.append("page_size", filters.page_size.toString());

      const response = await apiClient.get<PaginatedResponse<Execution>>(
        `/executions?${params.toString()}`
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  // Get execution by ID
  get: async (id: string): Promise<Execution> => {
    try {
      const response = await apiClient.get<Execution>(`/executions/${id}`);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  // Get execution logs
  getLogs: async (id: string): Promise<string> => {
    try {
      const response = await apiClient.get<{ logs: string }>(
        `/executions/${id}/logs`
      );
      return response.data.logs || "";
    } catch (error) {
      throw handleApiError(error);
    }
  },

  // Retry execution
  retry: async (id: string): Promise<Execution> => {
    try {
      const response = await apiClient.post<ApiResponse<Execution>>(
        `/executions/${id}/retry`
      );
      return response.data.data!;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  // Cancel execution
  cancel: async (id: string): Promise<string> => {
    try {
      await apiClient.post(`/executions/${id}/cancel`);
      return id; // Return the execution ID for optimistic updates
    } catch (error) {
      throw handleApiError(error);
    }
  },

  // Delete execution
  delete: async (id: string): Promise<void> => {
    try {
      await apiClient.delete(`/executions/${id}`);
    } catch (error) {
      throw handleApiError(error);
    }
  },

  // Batch delete executions
  batchDelete: async (ids: string[]): Promise<void> => {
    try {
      await apiClient.post("/executions/batch-delete", { execution_ids: ids });
    } catch (error) {
      throw handleApiError(error);
    }
  },
};
