import apiClient from "../api";
import { AuditLogFilters, AuditLogListResponse, AuditLog } from "@/types/audit-log";

const BASE_URL = "/audit-logs";

export const auditLogApi = {
  getLogs: async (filters: AuditLogFilters = {}): Promise<AuditLogListResponse> => {
    const params = new URLSearchParams();
    
    if (filters.page) params.append("page", filters.page.toString());
    if (filters.page_size) params.append("page_size", filters.page_size.toString());
    if (filters.user_id) params.append("user_id", filters.user_id);
    if (filters.action) params.append("action", filters.action);
    if (filters.resource) params.append("resource", filters.resource);
    if (filters.resource_id) params.append("resource_id", filters.resource_id);
    if (filters.start_date) params.append("start_date", filters.start_date);
    if (filters.end_date) params.append("end_date", filters.end_date);
    if (filters.search) params.append("search", filters.search);

    const response = await apiClient.get<AuditLogListResponse>(BASE_URL, { params });
    return response.data;
  },

  getLog: async (id: string): Promise<AuditLog> => {
    const response = await apiClient.get<AuditLog>(`${BASE_URL}/${id}`);
    return response.data;
  },

  exportLogs: async (format: "csv" | "json", filters: AuditLogFilters = {}) => {
    const params = new URLSearchParams();
    params.append("format", format);
    
    if (filters.user_id) params.append("user_id", filters.user_id);
    if (filters.action) params.append("action", filters.action);
    if (filters.resource) params.append("resource", filters.resource);
    if (filters.resource_id) params.append("resource_id", filters.resource_id);
    if (filters.start_date) params.append("start_date", filters.start_date);
    if (filters.end_date) params.append("end_date", filters.end_date);
    if (filters.search) params.append("search", filters.search);

    const response = await apiClient.get(`${BASE_URL}/export`, {
      params,
      responseType: "blob",
    });
    
    return response.data;
  },
};
