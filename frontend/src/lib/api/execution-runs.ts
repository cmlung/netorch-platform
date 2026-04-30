import apiClient, {
  ApiResponse,
  PaginatedResponse,
  handleApiError,
} from "../api";
import type {
  ExecutionRun,
  ExecutionRunDetail,
  ExecutionRunFilters,
} from "@/types/execution-run";
import type { AIReviewResponse } from "@/types/ai-review";

export const executionRunsApi = {
  list: async (
    filters?: ExecutionRunFilters
  ): Promise<PaginatedResponse<ExecutionRun>> => {
    try {
      const params = new URLSearchParams();

      if (filters?.status) params.append("status", filters.status);
      if (filters?.task_id) params.append("task_id", filters.task_id);
      if (filters?.trigger_type)
        params.append("trigger_type", filters.trigger_type);
      if (filters?.page) params.append("page", filters.page.toString());
      if (filters?.page_size)
        params.append("page_size", filters.page_size.toString());

      const response = await apiClient.get<PaginatedResponse<ExecutionRun>>(
        `/execution-runs?${params.toString()}`
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  get: async (id: string): Promise<ExecutionRunDetail> => {
    try {
      const response = await apiClient.get<ExecutionRunDetail>(
        `/execution-runs/${id}`
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  getTargets: async (id: string, groupBy?: string): Promise<ApiResponse> => {
    try {
      const params = new URLSearchParams();
      if (groupBy) params.append("group_by", groupBy);
      const query = params.toString();
      const response = await apiClient.get<ApiResponse>(
        `/execution-runs/${id}/targets${query ? `?${query}` : ""}`
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  retryFailed: async (id: string): Promise<ExecutionRun> => {
    try {
      const response = await apiClient.post<ExecutionRun>(
        `/execution-runs/${id}/retry-failed`
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  retrySelected: async (id: string, targetIds: string[]): Promise<ApiResponse> => {
    try {
      const response = await apiClient.post<ApiResponse>(
        `/execution-runs/${id}/retry-selected`,
        {
          target_ids: targetIds,
        }
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  cancel: async (id: string): Promise<ApiResponse> => {
    try {
      const response = await apiClient.post<ApiResponse>(
        `/execution-runs/${id}/cancel-running`
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  generateAIReview: async (
    id: string,
    forceRegenerate: boolean = false
  ): Promise<AIReviewResponse> => {
    try {
      const params = new URLSearchParams();
      if (forceRegenerate) params.append("force_regenerate", "true");
      const query = params.toString();
      const response = await apiClient.post<AIReviewResponse>(
        `/execution-runs/${id}/ai-review${query ? `?${query}` : ""}`,
        {},
        { timeout: 180000 } // 3 minutes timeout for AI processing
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  getAIReview: async (id: string): Promise<AIReviewResponse | null> => {
    try {
      const response = await apiClient.get<AIReviewResponse>(
        `/execution-runs/${id}/ai-review`
      );
      return response.data;
    } catch (error: unknown) {
      // 404 表示沒有報告，回傳 null
      const apiError = error as { response?: { status: number } };
      if (apiError.response?.status === 404) {
        return null;
      }
      throw handleApiError(error);
    }
  },
};
