import { ApiClientError, type ApiErrorEnvelope } from '../types/api';
import type { TokenResponse } from '../types/auth';

const DEFAULT_API_BASE_URL = 'http://localhost:8000/api/v1';

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;
  const base = (typeof configured === 'string' && configured.trim()) || DEFAULT_API_BASE_URL;
  return base.replace(/\/+$/, '');
}

const ACCESS_TOKEN_KEY = 'postpilot_access_token';
const REFRESH_TOKEN_KEY = 'postpilot_refresh_token';
const REMEMBER_ME_KEY = 'postpilot_remember_me';

export interface StoredTokens {
  accessToken: string | null;
  refreshToken: string | null;
  rememberMe: boolean;
}

function getTargetStorage(rememberMe: boolean): Storage {
  return rememberMe ? window.localStorage : window.sessionStorage;
}

export function readStoredTokens(): StoredTokens {
  const localAccess = window.localStorage.getItem(ACCESS_TOKEN_KEY);
  const localRefresh = window.localStorage.getItem(REFRESH_TOKEN_KEY);
  if (localAccess || localRefresh) {
    return {
      accessToken: localAccess,
      refreshToken: localRefresh,
      rememberMe: true,
    };
  }

  return {
    accessToken: window.sessionStorage.getItem(ACCESS_TOKEN_KEY),
    refreshToken: window.sessionStorage.getItem(REFRESH_TOKEN_KEY),
    rememberMe: window.localStorage.getItem(REMEMBER_ME_KEY) === 'true',
  };
}

export function saveStoredTokens(tokens: TokenResponse, rememberMe: boolean): void {
  clearStoredTokens();
  const storage = getTargetStorage(rememberMe);
  storage.setItem(ACCESS_TOKEN_KEY, tokens.access_token);
  storage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
  if (rememberMe) {
    window.localStorage.setItem(REMEMBER_ME_KEY, 'true');
  }
}

export function clearStoredTokens(): void {
  window.localStorage.removeItem(ACCESS_TOKEN_KEY);
  window.localStorage.removeItem(REFRESH_TOKEN_KEY);
  window.localStorage.removeItem(REMEMBER_ME_KEY);
  window.sessionStorage.removeItem(ACCESS_TOKEN_KEY);
  window.sessionStorage.removeItem(REFRESH_TOKEN_KEY);
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE';
  body?: unknown;
  auth?: boolean;
  retryOn401?: boolean;
  headers?: Record<string, string>;
  signal?: AbortSignal;
}

let inFlightRefresh: Promise<TokenResponse | null> | null = null;
let unauthorizedHandler: (() => void) | null = null;

export function registerUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

async function parseErrorResponse(response: Response): Promise<ApiClientError> {
  const fallbackDetail = response.statusText || 'Request failed';
  try {
    const data = (await response.json()) as Partial<ApiErrorEnvelope>;
    return new ApiClientError(
      response.status,
      data.error_code ?? `HTTP_${response.status}`,
      typeof data.detail === 'string' ? data.detail : fallbackDetail,
      Array.isArray(data.errors) ? data.errors : undefined,
    );
  } catch {
    return new ApiClientError(response.status, `HTTP_${response.status}`, fallbackDetail);
  }
}

async function refreshAccessTokenSingleFlight(): Promise<TokenResponse | null> {
  if (inFlightRefresh) {
    return inFlightRefresh;
  }

  const { refreshToken, rememberMe } = readStoredTokens();
  if (!refreshToken) {
    return null;
  }

  inFlightRefresh = (async () => {
    try {
      const response = await fetch(`${getApiBaseUrl()}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });

      if (!response.ok) {
        clearStoredTokens();
        return null;
      }

      const rotated = (await response.json()) as TokenResponse;
      saveStoredTokens(rotated, rememberMe);
      return rotated;
    } catch {
      return null;
    } finally {
      inFlightRefresh = null;
    }
  })();

  return inFlightRefresh;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const {
    method = 'GET',
    body,
    auth = false,
    retryOn401 = true,
    headers = {},
    signal,
  } = options;

  const url = `${getApiBaseUrl()}${path.startsWith('/') ? path : `/${path}`}`;
  const requestHeaders: Record<string, string> = { ...headers };

  if (body !== undefined && !(body instanceof FormData)) {
    requestHeaders['Content-Type'] = 'application/json';
  }

  if (auth) {
    const { accessToken } = readStoredTokens();
    if (accessToken) {
      requestHeaders.Authorization = `Bearer ${accessToken}`;
    }
  }

  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers: requestHeaders,
      body:
        body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
      signal,
    });
  } catch {
    throw new ApiClientError(
      0,
      'NETWORK_ERROR',
      'Unable to reach the PostPilot API server. Verify the backend is running.',
    );
  }

  if (response.status === 401 && auth && retryOn401) {
    const refreshed = await refreshAccessTokenSingleFlight();
    if (refreshed) {
      return apiRequest<T>(path, {
        ...options,
        retryOn401: false,
      });
    }
    clearStoredTokens();
    unauthorizedHandler?.();
  }

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}
