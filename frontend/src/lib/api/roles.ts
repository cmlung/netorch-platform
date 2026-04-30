import apiClient, { ApiResponse, PaginatedResponse } from "../api";
import type { Role, Permission, RoleWithPermissions } from "@/types/auth";
import type {
  RoleFilters,
  CreateRoleRequest,
  UpdateRoleRequest,
  AssignPermissionsRequest,
} from "@/types/role";

// Role API functions
export const rolesApi = {
  // 列出所有角色（server-side search & pagination）
  list: async (filters?: RoleFilters): Promise<PaginatedResponse<Role>> => {
    const params = new URLSearchParams();

    if (filters?.page) params.append("page", String(filters.page));
    if (filters?.page_size)
      params.append("page_size", String(filters.page_size));
    if (filters?.search?.trim())
      params.append("search", filters.search.trim());

    const response = await apiClient.get<unknown>(`/roles?${params.toString()}`);

    // Transform backend response to match our PaginatedResponse format
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const backendData = response.data as any;
    const roles = backendData.roles || [];

    return {
      success: true,
      data: roles,
      pagination: {
        page: backendData.page || 1,
        page_size: backendData.page_size || 20,
        total: backendData.total || 0,
        total_pages: backendData.total_pages ?? 0,
      },
    };
  },

  // 取得單一角色
  get: async (id: string): Promise<RoleWithPermissions> => {
    const response = await apiClient.get<unknown>(`/roles/${id}`);
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const data = response.data as any;
    return data.data || data;
  },

  // 建立角色
  create: async (data: CreateRoleRequest): Promise<Role> => {
    const response = await apiClient.post<ApiResponse<Role>>("/roles", data);
    return response.data.data!;
  },

  // 更新角色
  update: async (id: string, data: UpdateRoleRequest): Promise<Role> => {
    const response = await apiClient.put<ApiResponse<Role>>(
      `/roles/${id}`,
      data
    );
    return response.data.data!;
  },

  // 刪除角色
  delete: async (id: string): Promise<void> => {
    await apiClient.delete(`/roles/${id}`);
  },

  // 取得角色的權限
  getPermissions: async (id: string): Promise<Permission[]> => {
    const response = await apiClient.get<unknown>(`/roles/${id}/permissions`);
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const data = response.data as any;
    return Array.isArray(data)
      ? data
      : data.data || [];
  },

  // 分配權限給角色
  assignPermissions: async (
    id: string,
    data: AssignPermissionsRequest
  ): Promise<void> => {
    await apiClient.post(`/roles/${id}/permissions`, data);
  },

  // 移除角色權限
  removePermission: async (id: string, permissionId: string): Promise<void> => {
    await apiClient.delete(`/roles/${id}/permissions/${permissionId}`);
  },
};
