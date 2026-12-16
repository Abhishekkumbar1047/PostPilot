import type { HealthResponse, ModelsStatusResponse } from '../types/health';
import { apiRequest } from './apiClient';

export const healthService = {
  getHealth(signal?: AbortSignal): Promise<HealthResponse> {
    return apiRequest<HealthResponse>('/health', {
      method: 'GET',
      auth: false,
      signal,
    });
  },

  getModelsStatus(signal?: AbortSignal): Promise<ModelsStatusResponse> {
    return apiRequest<ModelsStatusResponse>('/models/status', {
      method: 'GET',
      auth: false,
      signal,
    });
  },
};
