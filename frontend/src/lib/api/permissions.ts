import apiClient, { ApiResponse, PaginatedResponse } from "../api";
import type { Permission } from "@/types/auth";
import type {
  PermissionFilters,
  CreatePermissionRequest,
  UpdatePermissionRequest,
} from "@/types/permission";

// Permission API functions
export const permissionsApi = {
  // 列出所有權限
  list: async (
    filters?: PermissionFilters
  ): Promise<PaginatedResponse<Permission>> => {
    const params = new URLSearchParams();

    if (filters?.resource) params.append("resource", filters.resource);
    if (filters?.action) params.append("action", filters.action);
    if (filters?.page) params.append("page", String(filters.page));
    if (filters?.page_size)
      params.append("page_size", String(filters.page_size));

    const response = await apiClient.get<unknown>(
      `/permissions?${params.toString()}`
    );

    // Transform backend response to match our PaginatedResponse format
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const backendData = response.data as any;
    return {
      success: true,
      data: backendData.permissions || [],
      pagination: {
        page: backendData.page || 1,
        page_size: backendData.page_size || 20,
        total: backendData.total || 0,
        total_pages: backendData.total_pages || 1,
      },
    };
  },

  // 取得單一權限
  get: async (id: string): Promise<Permission> => {
    const response = await apiClient.get<unknown>(`/permissions/${id}`);
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const data = response.data as any;
    return data.data || data;
  },

  // 建立權限
  create: async (data: CreatePermissionRequest): Promise<Permission> => {
    const response = await apiClient.post<ApiResponse<Permission>>(
      "/permissions",
      data
    );
    return response.data.data!;
  },

  // 更新權限
  update: async (
    id: string,
    data: UpdatePermissionRequest
  ): Promise<Permission> => {
    const response = await apiClient.put<ApiResponse<Permission>>(
      `/permissions/${id}`,
      data
    );
    return response.data.data!;
  },

  // 刪除權限
  delete: async (id: string): Promise<void> => {
    await apiClient.delete(`/permissions/${id}`);
  },
};
