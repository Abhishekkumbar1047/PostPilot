import type { DashboardActivityResponse, DashboardSummary } from '../types/user';
import { apiRequest } from './apiClient';

export const dashboardService = {
  getSummary(signal?: AbortSignal): Promise<DashboardSummary> {
    return apiRequest<DashboardSummary>('/dashboard/summary', {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  getActivity(limit = 15, signal?: AbortSignal): Promise<DashboardActivityResponse> {
    return apiRequest<DashboardActivityResponse>(`/dashboard/activity?limit=${limit}`, {
      method: 'GET',
      auth: true,
      signal,
    });
  },
};
