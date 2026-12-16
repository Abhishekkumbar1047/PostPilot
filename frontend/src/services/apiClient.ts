import { ApiClientError, type ApiErrorEnvelope, type ValidationErrorDetail } from '../types/api';
import type { TokenResponse } from '../types/auth';

const DEFAULT_API_BASE_URL = 'http://localhost:8000/api/v1';
const DEFAULT_API_TIMEOUT_MS = 15_000;

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;
  const base = (typeof configured === 'string' && configured.trim()) || DEFAULT_API_BASE_URL;
  return base.replace(/\/+$/, '');
}

export function getApiTimeoutMs(): number {
  const raw = import.meta.env.VITE_API_TIMEOUT_MS;
  if (typeof raw === 'string' && raw.trim()) {
    const parsed = Number(raw);
    if (Number.isFinite(parsed) && parsed >= 100) {
      return Math.floor(parsed);
    }
  }
  return DEFAULT_API_TIMEOUT_MS;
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

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE';
  body?: unknown;
  auth?: boolean;
  retryOn401?: boolean;
  headers?: Record<string, string>;
  signal?: AbortSignal;
  timeoutMs?: number;
}

interface RefreshAttemptResult {
  tokens: TokenResponse | null;
  sessionExpired: boolean;
}

let inFlightRefresh: Promise<RefreshAttemptResult> | null = null;
let unauthorizedHandler: ((reason?: string) => void) | null = null;

export function registerUnauthorizedHandler(handler: ((reason?: string) => void) | null): void {
  unauthorizedHandler = handler;
}

export function extractFieldErrors(
  errors?: ValidationErrorDetail[],
): Record<string, string> | undefined {
  if (!errors || errors.length === 0) {
    return undefined;
  }

  const mapped: Record<string, string> = {};
  for (const issue of errors) {
    const leaf = [...issue.loc]
      .reverse()
      .find((segment) => typeof segment === 'string' && segment !== 'body');
    const key = typeof leaf === 'string' ? leaf : 'form';
    const cleanedMsg = issue.msg.replace(/^Value error,\s*/i, '').trim();
    if (!mapped[key] && cleanedMsg) {
      mapped[key] = cleanedMsg;
    }
  }
  return Object.keys(mapped).length > 0 ? mapped : undefined;
}

async function parseErrorResponse(response: Response): Promise<ApiClientError> {
  const fallbackDetail = response.statusText || 'Request failed';
  try {
    const data = (await response.json()) as Partial<ApiErrorEnvelope>;
    const errors = Array.isArray(data.errors) ? data.errors : undefined;
    const fieldErrors = extractFieldErrors(errors);

    let detail = typeof data.detail === 'string' && data.detail ? data.detail : fallbackDetail;
    if (data.error_code === 'VALIDATION_ERROR' && fieldErrors) {
      const summary = Object.values(fieldErrors).join(' ');
      if (summary) {
        detail = summary;
      }
    }

    return new ApiClientError(response.status, data.error_code ?? `HTTP_${response.status}`, detail, {
      errors,
      fieldErrors,
    });
  } catch {
    return new ApiClientError(response.status, `HTTP_${response.status}`, fallbackDetail);
  }
}

async function fetchWithTimeout(
  url: string,
  init: RequestInit,
  timeoutMs: number,
  callerSignal?: AbortSignal,
): Promise<Response> {
  if (callerSignal?.aborted) {
    throw new ApiClientError(0, 'REQUEST_ABORTED', 'Request was cancelled.', { isAborted: true });
  }

  const controller = new AbortController();
  let timedOut = false;

  const onCallerAbort = () => {
    controller.abort();
  };
  callerSignal?.addEventListener('abort', onCallerAbort, { once: true });

  const timerId = window.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  try {
    return await fetch(url, {
      ...init,
      signal: controller.signal,
    });
  } catch (err) {
    if (callerSignal?.aborted) {
      throw new ApiClientError(0, 'REQUEST_ABORTED', 'Request was cancelled.', { isAborted: true });
    }
    if (timedOut || (err instanceof DOMException && err.name === 'AbortError')) {
      throw new ApiClientError(
        0,
        'REQUEST_TIMEOUT',
        'Request timed out. Verify the PostPilot API server is responsive.',
      );
    }
    throw new ApiClientError(
      0,
      'NETWORK_ERROR',
      'Unable to reach the PostPilot API server. Verify the backend is running.',
    );
  } finally {
    window.clearTimeout(timerId);
    callerSignal?.removeEventListener('abort', onCallerAbort);
  }
}

async function refreshAccessTokenSingleFlight(): Promise<RefreshAttemptResult> {
  if (inFlightRefresh) {
    return inFlightRefresh;
  }

  const { refreshToken, rememberMe } = readStoredTokens();
  if (!refreshToken) {
    return { tokens: null, sessionExpired: true };
  }

  inFlightRefresh = (async (): Promise<RefreshAttemptResult> => {
    try {
      const response = await fetchWithTimeout(
        `${getApiBaseUrl()}/auth/refresh`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh_token: refreshToken }),
        },
        getApiTimeoutMs(),
      );

      if (!response.ok) {
        const isAuthRejection =
          response.status === 401 || response.status === 403 || response.status === 422;
        if (isAuthRejection) {
          clearStoredTokens();
        }
        return { tokens: null, sessionExpired: isAuthRejection };
      }

      const rotated = (await response.json()) as TokenResponse;
      saveStoredTokens(rotated, rememberMe);
      return { tokens: rotated, sessionExpired: false };
    } catch {
      return { tokens: null, sessionExpired: false };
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
    timeoutMs = getApiTimeoutMs(),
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

  const response = await fetchWithTimeout(
    url,
    {
      method,
      headers: requestHeaders,
      body:
        body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
    },
    timeoutMs,
    signal,
  );

  if (response.status === 401 && auth && retryOn401) {
    const refreshResult = await refreshAccessTokenSingleFlight();
    if (refreshResult.tokens) {
      return apiRequest<T>(path, {
        ...options,
        retryOn401: false,
      });
    }
    if (refreshResult.sessionExpired) {
      const reason = 'Your session has expired or been revoked. Please sign in again.';
      clearStoredTokens();
      unauthorizedHandler?.(reason);
      throw new ApiClientError(401, 'SESSION_EXPIRED', reason);
    }
  }

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}
