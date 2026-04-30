import { AxiosError } from 'axios';

import {
  CreateScriptRequest,
  Script,
  ScriptConflictError,
  ScriptListResponse,
  ScriptVersion,
  ScriptVersionConflictError,
  UpdateScriptRequest,
} from '@/types/script';
import apiClient from '../api';

export const scriptsApi = {
  list: async (params?: {
    page?: number;
    page_size?: number;
    script_type?: string;
    search?: string;
    is_public?: boolean;
    created_by?: string;
  }) => {
    // Backend uses skip/limit, convert from page/page_size
    const { page = 1, page_size = 20, ...rest } = params ?? {};
    const queryParams = {
      ...rest,
      skip: (page - 1) * page_size,
      limit: page_size,
    };
    const response = await apiClient.get<ScriptListResponse>('/scripts', { params: queryParams });
    return response.data;
  },

  get: async (id: string) => {
    const response = await apiClient.get<Script>(`/scripts/${id}`);
    return response.data;
  },

  create: async (data: CreateScriptRequest) => {
    const response = await apiClient.post<Script>('/scripts', data);
    return response.data;
  },

  update: async (id: string, data: UpdateScriptRequest) => {
    try {
      const response = await apiClient.put<Script>(`/scripts/${id}`, data);
      return response.data;
    } catch (error) {
      if (error instanceof AxiosError && error.response?.status === 409) {
        const payload = error.response.data as ScriptVersionConflictError;
        if (payload.error?.code === 'VERSION_CONFLICT') {
          throw new ScriptConflictError(payload.error.details, payload.error.message);
        }
      }
      throw error;
    }
  },

  delete: async (id: string) => {
    const response = await apiClient.delete<{ message: string }>(`/scripts/${id}`);
    return response.data;
  },

  upload: async (file: File, script_type: string): Promise<CreateScriptRequest> => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('script_type', script_type);
    const response = await apiClient.post<CreateScriptRequest>('/scripts/upload', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response.data;
  },

  getHistory: async (id: string) => {
    const response = await apiClient.get<ScriptVersion[]>(`/scripts/${id}/history`);
    return response.data;
  },

  rollback: async (id: string, versionNumber: number) => {
    const response = await apiClient.post<Script>(`/scripts/${id}/rollback`, null, {
      params: { version_number: versionNumber },
    });
    return response.data;
  },
};
