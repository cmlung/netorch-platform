import apiClient, {
  PaginatedResponse,
  handleApiError,
} from "../api";
import type {
  Task,
  TaskFilters,
  CreateTaskRequest,
  UpdateTaskRequest,
  ExecuteTaskRequest,
  TaskTargetsResponse,
  ExecuteTaskResponse,
} from "@/types/task";

// Resolve preview types
interface ResolvePreviewRequest {
  device_ids: string[];
  group_ids: string[];
  device_types?: string[];
  include_devices?: boolean;
  page?: number;
  page_size?: number;
}

interface PreviewDevice {
  id: string;
  hostname: string;
  ip_address: string;
  device_type: string;
  source: string;
}

interface ResolvePreviewResponse {
  devices: PreviewDevice[];
  total: number;
  vendor_breakdown: Record<string, number>;
  page: number;
  page_size: number;
}

export const tasksApi = {
  // List tasks
  list: async (filters?: TaskFilters): Promise<PaginatedResponse<Task>> => {
    try {
      const params = new URLSearchParams();

      if (filters?.search) params.append("search", filters.search);
      if (filters?.task_type) params.append("task_type", filters.task_type);
      if (filters?.page) params.append("page", filters.page.toString());
      if (filters?.page_size)
        params.append("page_size", filters.page_size.toString());

      const response = await apiClient.get<PaginatedResponse<Task>>(
        `/tasks?${params.toString()}`
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  // Get task by ID
  get: async (id: string): Promise<Task> => {
    try {
      const response = await apiClient.get<Task>(`/tasks/${id}`);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  // Create task
  create: async (data: CreateTaskRequest): Promise<Task> => {
    try {
      const response = await apiClient.post<Task>("/tasks", data);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  // Update task
  update: async (id: string, data: UpdateTaskRequest): Promise<Task> => {
    try {
      const response = await apiClient.put<Task>(`/tasks/${id}`, data);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  // Delete task
  delete: async (id: string): Promise<void> => {
    try {
      await apiClient.delete(`/tasks/${id}`);
    } catch (error) {
      throw handleApiError(error);
    }
  },

  // Get task targets (devices)
  getTargets: async (id: string): Promise<TaskTargetsResponse> => {
    try {
      const response = await apiClient.get<TaskTargetsResponse>(
        `/tasks/${id}/targets`
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  // Resolve preview — stateless endpoint (PRD design, no task_id needed)
  resolvePreview: async (request: ResolvePreviewRequest): Promise<ResolvePreviewResponse> => {
    try {
      const response = await apiClient.post<ResolvePreviewResponse>(
        "/tasks/resolve-preview",
        request,
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  // Execute task
  execute: async (
    id: string,
    data?: ExecuteTaskRequest
  ): Promise<ExecuteTaskResponse> => {
    try {
      const response = await apiClient.post<ExecuteTaskResponse>(
        `/tasks/${id}/execute`,
        data || {}
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },
};
