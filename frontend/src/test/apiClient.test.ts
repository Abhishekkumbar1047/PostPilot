import { describe, expect, it, vi } from 'vitest';
import {
  apiRequest,
  clearStoredTokens,
  getApiBaseUrl,
  readStoredTokens,
  saveStoredTokens,
} from '../services/apiClient';
import { authService } from '../services/authService';
import { ApiClientError } from '../types/api';

describe('apiClient and authService compatibility', () => {
  it('resolves API base URL without trailing slash', () => {
    expect(getApiBaseUrl()).toBe('http://localhost:8000/api/v1');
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

  it('parses backend error envelope into ApiClientError', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            detail: 'An account with this email already exists.',
            error_code: 'EMAIL_ALREADY_EXISTS',
          }),
          { status: 409, headers: { 'Content-Type': 'application/json' } },
        ),
      ),
    );

    await expect(apiRequest('/auth/register', { method: 'POST', body: {} })).rejects.toThrowError(
      ApiClientError,
    );
  });
});
