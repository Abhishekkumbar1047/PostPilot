import type {
  AuthResponse,
  LogoutResponse,
  TokenResponse,
  UserLoginRequest,
  UserRegisterRequest,
  UserResponse,
} from '../types/auth';
import { apiRequest } from './apiClient';

export const authService = {
  register(payload: UserRegisterRequest): Promise<AuthResponse> {
    return apiRequest<AuthResponse>('/auth/register', {
      method: 'POST',
      body: payload,
      auth: false,
    });
  },

  login(payload: UserLoginRequest): Promise<TokenResponse> {
    return apiRequest<TokenResponse>('/auth/login', {
      method: 'POST',
      body: payload,
      auth: false,
    });
  },

  refresh(refreshToken: string): Promise<TokenResponse> {
    return apiRequest<TokenResponse>('/auth/refresh', {
      method: 'POST',
      body: { refresh_token: refreshToken },
      auth: false,
    });
  },

  logout(refreshToken: string): Promise<LogoutResponse> {
    return apiRequest<LogoutResponse>('/auth/logout', {
      method: 'POST',
      body: { refresh_token: refreshToken },
      auth: false,
    });
  },

  getCurrentUser(signal?: AbortSignal): Promise<UserResponse> {
    return apiRequest<UserResponse>('/auth/me', {
      method: 'GET',
      auth: true,
      signal,
    });
  },
};
