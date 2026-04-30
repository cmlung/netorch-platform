import apiClient, {
  PaginatedResponse,
  handleApiError,
} from "../api";
import type {
  Credential,
  CredentialFilters,
  CreateCredentialRequest,
  UpdateCredentialRequest,
  CredentialAssociations,
} from "@/types/credential";

export const credentialsApi = {
  /**
   * 列出所有 credentials
   */
  list: async (
    filters?: CredentialFilters
  ): Promise<PaginatedResponse<Credential>> => {
    try {
      const params = new URLSearchParams();

      if (filters?.search) params.append("search", filters.search);
      if (filters?.credential_type)
        params.append("credential_type", filters.credential_type);
      if (filters?.page) params.append("page", String(filters.page));
      if (filters?.page_size)
        params.append("page_size", String(filters.page_size));

      const response = await apiClient.get<unknown>(
        `/credentials?${params.toString()}`
      );

      // 轉換 backend 回應格式為 frontend 期望的格式
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const data = response.data as any;
      return {
        success: true,
        data: data.credentials || [],
        pagination: {
          page: data.page,
          page_size: data.page_size,
          total: data.total,
          total_pages: data.total_pages,
        },
      };
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 取得單一 credential
   */
  get: async (id: string): Promise<Credential> => {
    try {
      const response = await apiClient.get<Credential>(`/credentials/${id}`);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 建立 credential
   */
  create: async (data: CreateCredentialRequest): Promise<Credential> => {
    try {
      const response = await apiClient.post<Credential>("/credentials", data);
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 更新 credential
   */
  update: async (
    id: string,
    data: UpdateCredentialRequest
  ): Promise<Credential> => {
    try {
      const response = await apiClient.put<Credential>(
        `/credentials/${id}`,
        data
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 刪除 credential
   */
  delete: async (id: string): Promise<void> => {
    try {
      await apiClient.delete(`/credentials/${id}`);
    } catch (error) {
      throw handleApiError(error);
    }
  },

  /**
   * 取得 credential 的關聯資訊（groups 和 devices）
   */
  getAssociations: async (id: string): Promise<CredentialAssociations> => {
    try {
      const response = await apiClient.get<CredentialAssociations>(
        `/credentials/${id}/associations`
      );
      return response.data;
    } catch (error) {
      throw handleApiError(error);
    }
  },
};
