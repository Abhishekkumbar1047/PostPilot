import type { UserResponse } from '../types/auth';
import type {
  UpdateUserPreferencesRequest,
  UpdateUserProfileRequest,
  UserPreferences,
} from '../types/user';
import { apiRequest } from './apiClient';

export const userService = {
  updateProfile(payload: UpdateUserProfileRequest, signal?: AbortSignal): Promise<UserResponse> {
    return apiRequest<UserResponse>('/users/me', {
      method: 'PATCH',
      body: payload,
      auth: true,
      signal,
    });
  },

  getPreferences(signal?: AbortSignal): Promise<UserPreferences> {
    return apiRequest<UserPreferences>('/users/me/preferences', {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  updatePreferences(
    payload: UpdateUserPreferencesRequest,
    signal?: AbortSignal,
  ): Promise<UserPreferences> {
    return apiRequest<UserPreferences>('/users/me/preferences', {
      method: 'PATCH',
      body: payload,
      auth: true,
      signal,
    });
  },
};
