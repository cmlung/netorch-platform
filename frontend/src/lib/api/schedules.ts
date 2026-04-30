import apiClient from '../api';
import { Schedule, CreateScheduleRequest, UpdateScheduleRequest } from '@/types/schedule';

export const schedulesApi = {
  list: async (taskId?: string) => {
    const params = taskId ? { task_id: taskId } : {};
    const response = await apiClient.get<Schedule[]>('/schedules', { params });
    return response.data;
  },

  get: async (id: string) => {
    const response = await apiClient.get<Schedule>(`/schedules/${id}`);
    return response.data;
  },

  create: async (data: CreateScheduleRequest) => {
    const response = await apiClient.post<Schedule>('/schedules', data);
    return response.data;
  },

  update: async (id: string, data: UpdateScheduleRequest) => {
    const response = await apiClient.put<Schedule>(`/schedules/${id}`, data);
    return response.data;
  },

  delete: async (id: string) => {
    await apiClient.delete(`/schedules/${id}`);
  },
};
