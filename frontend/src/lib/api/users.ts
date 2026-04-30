import apiClient, { ApiResponse, PaginatedResponse } from "../api";
import type {
  User,
  UserFilters,
  CreateUserRequest,
  UpdateUserRequest,
  AssignRolesRequest,
  UserWithRoles,
} from "@/types/user";
import type { Role } from "@/types/auth";

// User API functions
export const usersApi = {
  // 列出使用者
  list: async (filters?: UserFilters): Promise<PaginatedResponse<User>> => {
    const params = new URLSearchParams();

    // Only add search param if it has a value
    if (filters?.search && filters.search.trim()) {
      params.append("search", filters.search.trim());
    }
    if (filters?.is_active !== undefined)
      params.append("is_active", String(filters.is_active));
    if (filters?.is_superuser !== undefined)
      params.append("is_superuser", String(filters.is_superuser));
    if (filters?.role_id) params.append("role_id", filters.role_id);
    if (filters?.page) params.append("page", String(filters.page));
    if (filters?.page_size)
      params.append("page_size", String(filters.page_size));

    const response = await apiClient.get<unknown>(`/users?${params.toString()}`);

    // Transform backend response to match our PaginatedResponse format
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const backendData = response.data as any;
    return {
      success: true,
      data: backendData.users || [],
      pagination: {
        page: backendData.page || 1,
        page_size: backendData.page_size || 20,
        total: backendData.total || 0,
        total_pages: backendData.total_pages || 1,
      },
    };
  },

  // 取得單一使用者
  get: async (id: string): Promise<UserWithRoles> => {
    const response = await apiClient.get<unknown>(`/users/${id}`);
    // Backend returns user object directly or wrapped in data
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const data = response.data as any;
    return data.data || data;
  },

  // 建立使用者
  create: async (data: CreateUserRequest): Promise<User> => {
    const response = await apiClient.post<ApiResponse<User>>("/users", data);
    return response.data.data!;
  },

  // 更新使用者
  update: async (id: string, data: UpdateUserRequest): Promise<User> => {
    const response = await apiClient.put<ApiResponse<User>>(
      `/users/${id}`,
      data
    );
    return response.data.data!;
  },

  // 刪除使用者
  delete: async (id: string): Promise<void> => {
    await apiClient.delete(`/users/${id}`);
  },

  // 啟用使用者
  activate: async (id: string): Promise<User> => {
    const response = await apiClient.put<ApiResponse<User>>(
      `/users/${id}/activate`
    );
    return response.data.data!;
  },

  // 停用使用者
  deactivate: async (id: string): Promise<User> => {
    const response = await apiClient.put<ApiResponse<User>>(
      `/users/${id}/deactivate`
    );
    return response.data.data!;
  },

  // 取得使用者角色
  getRoles: async (id: string): Promise<Role[]> => {
    const response = await apiClient.get<unknown>(`/users/${id}/roles`);
    // Backend returns array directly
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const data = response.data as any;
    return Array.isArray(data)
      ? data
      : data.data || [];
  },

  // 分配角色給使用者
  assignRoles: async (id: string, data: AssignRolesRequest): Promise<void> => {
    await apiClient.post(`/users/${id}/roles`, data);
  },

  // 移除使用者角色
  removeRole: async (id: string, roleId: string): Promise<void> => {
    await apiClient.delete(`/users/${id}/roles/${roleId}`);
  },
};
