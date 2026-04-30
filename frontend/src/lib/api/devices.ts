import apiClient, {
  PaginatedResponse,
  handleApiError,
} from "../api";
import type {
  Device,
  DeviceFilters,
  CreateDeviceRequest,
  UpdateDeviceRequest,
  BatchCreateDevicesRequest,
  BatchCreateResult,
  BatchDeleteResult,
  ImportDevicesRequest,
  ImportDevicesResponse,
  TestConnectionRequest,
  TestConnectionResponse,
} from "@/types/device";

export const devicesApi = {
  /**
   * 列出所有 devices
   */
  list: async (filters?: DeviceFilters): Promise<PaginatedResponse<Device>> => {
    try {
      const params = new URLSearchParams();

      if (filters?.search) params.append("query", filters.search);
      if (filters?.device_type)
        params.append("device_type", filters.device_type);
      if (filters?.vendor) params.append("vendor", filters.vendor);
      if (filters?.location) params.append("location", filters.location);
      if (filters?.device_types && filters.device_types.length > 0) {
        filters.device_types.forEach(dt => params.append("device_types", dt));
      }
      if (filters?.regions && filters.regions.length > 0) {
        // FastAPI Query(List[str]) 需要重複的 key
        filters.regions.forEach(region => params.append("regions", region));
      }
      if (filters?.is_active !== undefined)
        params.append("is_active", String(filters.is_active));
      if (filters?.group_id) params.append("group_id", filters.group_id);
      if (filters?.page) params.append("page", String(filters.page));
      if (filters?.page_size)
        params.append("page_size", String(filters.page_size));
      if (filters?.sort_by) params.append("sort_by", filters.sort_by);
      if (filters?.sort_order) params.append("sort_order", filters.sort_order);

      const response = await apiClient.get<PaginatedResponse<Device>>(
        `/devices?${params.toString()}`
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 取得單一 device
   */
  get: async (id: string): Promise<Device> => {
    try {
      const response = await apiClient.get<Device>(`/devices/${id}`);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 建立 device
   */
  create: async (data: CreateDeviceRequest): Promise<Device> => {
    try {
      const response = await apiClient.post<Device>("/devices", data);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 更新 device
   */
  update: async (id: string, data: UpdateDeviceRequest): Promise<Device> => {
    try {
      const response = await apiClient.put<Device>(`/devices/${id}`, data);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 刪除 device
   */
  delete: async (id: string): Promise<void> => {
    try {
      await apiClient.delete(`/devices/${id}`);
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 批次建立 devices
   */
  batchCreate: async (
    data: BatchCreateDevicesRequest
  ): Promise<BatchCreateResult> => {
    try {
      const response = await apiClient.post<BatchCreateResult>(
        "/devices/batch",
        data
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 匯入 devices (CSV/JSON)
   */
  import: async (
    data: ImportDevicesRequest
  ): Promise<ImportDevicesResponse> => {
    try {
      const response = await apiClient.post<ImportDevicesResponse>(
        "/devices/import",
        data
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 批次刪除 devices
   */
  batchDelete: async (ids: string[]): Promise<BatchDeleteResult> => {
    try {
      const response = await apiClient.delete<BatchDeleteResult>(
        "/devices/batch",
        {
          data: { device_ids: ids },
        }
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 關聯 credential
   */
  associateCredential: async (
    deviceId: string,
    credentialId: string
  ): Promise<void> => {
    try {
      await apiClient.post(`/devices/${deviceId}/credentials`, {
        credential_id: credentialId,
      });
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 移除 credential
   */
  removeCredential: async (
    deviceId: string,
    credentialId: string
  ): Promise<void> => {
    try {
      await apiClient.delete(
        `/devices/${deviceId}/credentials/${credentialId}`
      );
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 測試連接
   */
  testConnection: async (
    data: TestConnectionRequest
  ): Promise<TestConnectionResponse> => {
    try {
      const params = new URLSearchParams();
      if (data.credential_id) {
        params.append("credential_id", data.credential_id);
      }

      const url = `/devices/${data.device_id}/test-connection${params.toString() ? `?${params.toString()}` : ""}`;
      // Longer timeout for connection test - may need to try multiple credentials
      const response = await apiClient.post<TestConnectionResponse>(url, null, {
        timeout: 120000, // 2 minutes
      });
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * Override inherited credential
   */
  overrideCredential: async (
    deviceId: string,
    credentialId: string,
    overrideCredentialId: string,
    reason?: string
  ): Promise<void> => {
    try {
      await apiClient.post(
        `/devices/${deviceId}/credentials/${credentialId}/override`,
        { override_credential_id: overrideCredentialId, reason }
      );
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * Exclude inherited credential
   */
  excludeCredential: async (
    deviceId: string,
    credentialId: string,
    reason?: string
  ): Promise<void> => {
    try {
      await apiClient.post(
        `/devices/${deviceId}/credentials/${credentialId}/exclude`,
        { reason }
      );
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * Remove exclusion (restore inherited credential)
   */
  removeExclusion: async (
    deviceId: string,
    credentialId: string
  ): Promise<void> => {
    try {
      await apiClient.delete(
        `/devices/${deviceId}/credentials/${credentialId}/exclude`
      );
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 取得所有可用的 vendors
   */
  getVendors: async (): Promise<string[]> => {
    try {
      const response = await apiClient.get<string[]>("/devices/vendors");
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 取得所有可用的 regions
   */
  getRegions: async (): Promise<string[]> => {
    try {
      const response = await apiClient.get<string[]>("/devices/regions");
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 取得所有 distinct device types
   */
  getDeviceTypes: async (): Promise<string[]> => {
    try {
      const response = await apiClient.get<string[]>("/devices/device-types");
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },
};
