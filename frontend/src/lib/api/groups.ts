import apiClient, { PaginatedResponse, handleApiError } from "../api";
import type { Credential } from "@/types/credential";
import type { Device } from "@/types/device";
import type {
  DeviceGroup,
  GroupFilters,
  GroupTypeCounts,
  CreateGroupRequest,
  UpdateGroupRequest,
  AddDevicesToGroupRequest,
  AddDevicesResult,
} from "@/types/group";

// Group List Response (matches backend format)
interface GroupListResponse {
  groups: DeviceGroup[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export const groupsApi = {
  /**
   * 取得各類型 group 的數量統計
   */
  getTypeCounts: async (): Promise<GroupTypeCounts> => {
    try {
      const response = await apiClient.get<GroupTypeCounts>("/groups/counts");
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 列出所有 groups
   */
  list: async (filters?: GroupFilters): Promise<GroupListResponse> => {
    try {
      const params = new URLSearchParams();

      if (filters?.page) params.append("page", String(filters.page));
      if (filters?.page_size)
        params.append("page_size", String(filters.page_size));
      // Allow searching for space
      if (filters?.search) {
        params.append("search", filters.search);
      }
      if (filters?.group_type) {
        params.append("group_type", filters.group_type);
      }
      if (filters?.device_types && filters.device_types.length > 0) {
        filters.device_types.forEach(dt => params.append("device_types", dt));
      }

      const response = await apiClient.get<GroupListResponse>(
        `/groups?${params.toString()}`
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 取得單一 group
   */
  get: async (id: string): Promise<DeviceGroup> => {
    try {
      const response = await apiClient.get<DeviceGroup>(`/groups/${id}`);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 建立 group
   */
  create: async (data: CreateGroupRequest): Promise<DeviceGroup> => {
    try {
      const response = await apiClient.post<DeviceGroup>("/groups", data);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 更新 group
   */
  update: async (
    id: string,
    data: UpdateGroupRequest
  ): Promise<DeviceGroup> => {
    try {
      const response = await apiClient.put<DeviceGroup>(`/groups/${id}`, data);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 刪除 group
   */
  delete: async (id: string): Promise<void> => {
    try {
      await apiClient.delete(`/groups/${id}`);
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 取得 group 中的 devices
   */
  getDevices: async (
    groupId: string,
    page: number = 1,
    pageSize: number = 20,
    isActive?: boolean
  ): Promise<PaginatedResponse<Device>> => {
    try {
      const params = new URLSearchParams();
      params.append("page", String(page));
      params.append("page_size", String(pageSize));
      if (isActive !== undefined) {
        params.append("is_active", String(isActive));
      }

      const response = await apiClient.get<PaginatedResponse<Device>>(
        `/groups/${groupId}/devices?${params.toString()}`
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 新增 devices 到 group
   */
  addDevices: async (
    groupId: string,
    data: AddDevicesToGroupRequest
  ): Promise<AddDevicesResult> => {
    try {
      const response = await apiClient.post<AddDevicesResult>(
        `/groups/${groupId}/devices`,
        data
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 從 group 移除 device
   */
  removeDevice: async (groupId: string, deviceId: string): Promise<void> => {
    try {
      await apiClient.delete(`/groups/${groupId}/devices/${deviceId}`);
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 取得 group 的 credentials
   */
  getCredentials: async (groupId: string): Promise<Credential[]> => {
    try {
      const response = await apiClient.get(`/groups/${groupId}/credentials`);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 關聯 credential 到 group
   */
  associateCredential: async (
    groupId: string,
    credentialId: string
  ): Promise<void> => {
    try {
      await apiClient.post(
        `/groups/${groupId}/credentials?credential_id=${credentialId}`
      );
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 從 group 移除 credential
   */
  removeCredential: async (
    groupId: string,
    credentialId: string
  ): Promise<void> => {
    try {
      await apiClient.delete(`/groups/${groupId}/credentials/${credentialId}`);
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 取得 region 下的所有 sites
   */
  getRegionSites: async (regionGroupId: string): Promise<RegionSitesResponse> => {
    try {
      const response = await apiClient.get<RegionSitesResponse>(
        `/groups/${regionGroupId}/sites`
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },
};

// Response types
export interface SiteWithDeviceCount {
  id: string;
  name: string;
  description: string | null;
  device_count: number;
}

export interface RegionSitesResponse {
  region_name: string;
  sites: SiteWithDeviceCount[];
  total_sites: number;
  total_devices: number;
}
