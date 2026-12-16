import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  apiRequest,
  clearStoredTokens,
  getApiBaseUrl,
  getApiTimeoutMs,
  readStoredTokens,
  registerUnauthorizedHandler,
  saveStoredTokens,
} from '../services/apiClient';
import { authService } from '../services/authService';
import { ApiClientError } from '../types/api';

describe('apiClient and authService compatibility', () => {
  afterEach(() => {
    registerUnauthorizedHandler(null);
    vi.useRealTimers();
  });

  it('resolves API base URL and default request timeout cleanly', () => {
    expect(getApiBaseUrl()).toBe('http://localhost:8000/api/v1');
    expect(getApiTimeoutMs()).toBe(15_000);
  });

  it('persists tokens in localStorage when rememberMe=true and sessionStorage when false', () => {
    saveStoredTokens(
      {
        access_token: 'acc-local',
        refresh_token: 'ref-local',
        token_type: 'bearer',
        expires_in: 1800,
      },
      true,
    );
    expect(window.localStorage.getItem('postpilot_access_token')).toBe('acc-local');
    expect(readStoredTokens().rememberMe).toBe(true);

    saveStoredTokens(
      {
        access_token: 'acc-session',
        refresh_token: 'ref-session',
        token_type: 'bearer',
        expires_in: 1800,
      },
      false,
    );
    expect(window.localStorage.getItem('postpilot_access_token')).toBeNull();
    expect(window.sessionStorage.getItem('postpilot_access_token')).toBe('acc-session');
    clearStoredTokens();
    expect(readStoredTokens().accessToken).toBeNull();
  });

  it('refreshes access token once on 401 and retries original request', async () => {
    saveStoredTokens(
      {
        access_token: 'expired-access',
        refresh_token: 'valid-refresh',
        token_type: 'bearer',
        expires_in: 1800,
      },
      false,
    );

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: 'Token expired', error_code: 'UNAUTHORIZED' }), {
          status: 401,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            access_token: 'fresh-access',
            refresh_token: 'fresh-refresh',
            token_type: 'bearer',
            expires_in: 1800,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: 'user-1',
            email: 'alice@example.com',
            full_name: 'Alice',
            is_active: true,
            is_verified: false,
            role: 'user',
            created_at: '2026-12-16T00:00:00Z',
            updated_at: '2026-12-16T00:00:00Z',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        ),
      );

    vi.stubGlobal('fetch', fetchMock);

    const user = await authService.getCurrentUser();
    expect(user.email).toBe('alice@example.com');
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(readStoredTokens().accessToken).toBe('fresh-access');
    expect(readStoredTokens().refreshToken).toBe('fresh-refresh');
  });

  it('deduplicates concurrent 401 responses into a single /auth/refresh request', async () => {
    saveStoredTokens(
      {
        access_token: 'stale-access',
        refresh_token: 'shared-refresh-token',
        token_type: 'bearer',
        expires_in: 1800,
      },
      false,
    );

    let refreshCount = 0;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const authHeader = (init?.headers as Record<string, string> | undefined)?.Authorization;

      if (url.endsWith('/auth/refresh')) {
        refreshCount += 1;
        await new Promise((resolve) => setTimeout(resolve, 10));
        return new Response(
          JSON.stringify({
            access_token: 'rotated-access',
            refresh_token: 'rotated-refresh',
            token_type: 'bearer',
            expires_in: 1800,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (authHeader === 'Bearer rotated-access') {
        return new Response(JSON.stringify({ ok: true, path: url }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }

      return new Response(JSON.stringify({ detail: 'Expired', error_code: 'UNAUTHORIZED' }), {
        status: 401,
        headers: { 'Content-Type': 'application/json' },
      });
    });

    vi.stubGlobal('fetch', fetchMock);

    const [r1, r2] = await Promise.all([
      apiRequest<{ ok: boolean }>('/auth/me', { auth: true }),
      apiRequest<{ ok: boolean }>('/posts', { auth: true }),
    ]);

    expect(r1.ok).toBe(true);
    expect(r2.ok).toBe(true);
    expect(refreshCount).toBe(1);
    expect(readStoredTokens().refreshToken).toBe('rotated-refresh');
  });

  it('clears tokens and triggers SESSION_EXPIRED when refresh token is rejected', async () => {
    saveStoredTokens(
      {
        access_token: 'expired-access',
        refresh_token: 'revoked-refresh',
        token_type: 'bearer',
        expires_in: 1800,
      },
      true,
    );

    const unauthorizedSpy = vi.fn();
    registerUnauthorizedHandler(unauthorizedSpy);

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: 'Expired', error_code: 'UNAUTHORIZED' }), {
          status: 401,
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: 'Token revoked', error_code: 'UNAUTHORIZED' }), {
          status: 401,
        }),
      );
    vi.stubGlobal('fetch', fetchMock);

    await expect(authService.getCurrentUser()).rejects.toMatchObject({
      status: 401,
      errorCode: 'SESSION_EXPIRED',
    });

    expect(readStoredTokens().accessToken).toBeNull();
    expect(readStoredTokens().refreshToken).toBeNull();
    expect(unauthorizedSpy).toHaveBeenCalledTimes(1);
  });

  it('parses FastAPI 422 VALIDATION_ERROR field errors and network/timeout failures', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            detail: 'Request validation failed.',
            error_code: 'VALIDATION_ERROR',
            errors: [
              {
                loc: ['body', 'password'],
                msg: 'Value error, Password must include at least one letter and one number.',
                type: 'value_error',
              },
            ],
          }),
          { status: 422, headers: { 'Content-Type': 'application/json' } },
        ),
      ),
    );

    try {
      await apiRequest('/auth/register', { method: 'POST', body: {} });
      expect.unreachable('Expected ApiClientError');
    } catch (err) {
      expect(err).toBeInstanceOf(ApiClientError);
      const apiErr = err as ApiClientError;
      expect(apiErr.status).toBe(422);
      expect(apiErr.errorCode).toBe('VALIDATION_ERROR');
      expect(apiErr.fieldErrors?.password).toBe(
        'Password must include at least one letter and one number.',
      );
    }

    vi.stubGlobal('fetch', vi.fn().mockRejectedValueOnce(new TypeError('Failed to fetch')));
    await expect(apiRequest('/health')).rejects.toMatchObject({
      status: 0,
      errorCode: 'NETWORK_ERROR',
    });

    vi.stubGlobal(
      'fetch',
      vi.fn((_url: string, init?: RequestInit) => {
        return new Promise((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => {
            reject(new DOMException('Aborted', 'AbortError'));
          });
        });
      }),
    );

    await expect(apiRequest('/health', { timeoutMs: 20 })).rejects.toMatchObject({
      status: 0,
      errorCode: 'REQUEST_TIMEOUT',
    });

    const controller = new AbortController();
    controller.abort();
    await expect(apiRequest('/health', { signal: controller.signal })).rejects.toMatchObject({
      status: 0,
      errorCode: 'REQUEST_ABORTED',
      isAborted: true,
    });
  });
});
