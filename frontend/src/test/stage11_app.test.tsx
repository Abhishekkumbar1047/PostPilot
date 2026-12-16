import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { AuthProvider } from '../hooks/useAuth';
import { ToastProvider } from '../hooks/useToast';
import { AppRoutes } from '../routes/AppRouter';
import { saveStoredTokens } from '../services/apiClient';

const MOCK_USER = {
  id: '550e8400-e29b-41d4-a716-446655440000',
  email: 'stage11@postpilot.ai',
  full_name: 'Maya Backend',
  is_active: true,
  is_verified: false,
  role: 'user',
  created_at: '2026-12-16T08:00:00Z',
  updated_at: '2026-12-16T08:00:00Z',
};

const DEFAULT_PREFS = {
  default_tone: 'professional',
  default_post_format: 'educational',
  default_length: 'medium',
  default_audience: 'Software Developers',
  default_provider: 'auto',
  default_generation_mode: 'standard',
  default_call_to_action: null,
  default_keywords: [],
  include_hashtags: true,
  include_emojis: false,
  updated_at: '2026-12-16T08:00:00Z',
};

function makePost(overrides?: Record<string, unknown>) {
  return {
    generation_id: 'gen-1',
    post_id: 'post-1',
    topic: 'Async SQLAlchemy Pooling',
    description: 'Pooling in production',
    target_audience: 'Software Developers',
    tone: 'educational',
    post_format: 'educational',
    length: 'medium',
    hook: 'Keep connection pools explicit.',
    content: 'Keep connection pools explicit in FastAPI services.',
    edited_content: null as string | null,
    hashtags: ['#FastAPI', '#Postgres'],
    call_to_action: 'What pool size do you run?',
    provider: 'groq',
    model: 'llama-3.1-8b-instant',
    character_count: 52,
    word_count: 8,
    is_saved: false,
    created_at: '2026-12-16T09:00:00Z',
    updated_at: '2026-12-16T09:00:00Z',
    generation_metadata: {
      latency_ms: 48,
      prompt_tokens: 100,
      completion_tokens: 30,
      prompt_template_version: 'stage6-v1',
      fallback_used: false,
      generation_mode: 'standard',
      rag_enabled: false,
    },
    ...overrides,
  };
}

function renderAt(route: string) {
  saveStoredTokens(
    {
      access_token: 'access-token',
      refresh_token: 'refresh-token',
      token_type: 'bearer',
      expires_in: 900,
    },
    false,
  );
  return render(
    <MemoryRouter initialEntries={[route]}>
      <ErrorBoundary>
        <ToastProvider>
          <AuthProvider>
            <AppRoutes />
          </AuthProvider>
        </ToastProvider>
      </ErrorBoundary>
    </MemoryRouter>,
  );
}

const jsonResp = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });

describe('Stage 11 Complete Application Integration', () => {
  it('supports History search, filters, favorite rollback on error, edit, download & delete confirmation', async () => {
    const user = userEvent.setup();
    let posts = [makePost()];
    let failFavorite = true;
    const historyUrls: string[] = [];

    const createObjectUrlSpy = vi.fn(() => 'blob:mock-post');
    const revokeObjectUrlSpy = vi.fn();
    vi.stubGlobal('URL', {
      ...URL,
      createObjectURL: createObjectUrlSpy,
      revokeObjectURL: revokeObjectUrlSpy,
    });

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = (init?.method || 'GET').toUpperCase();

        if (url.endsWith('/auth/me')) return jsonResp(MOCK_USER);
        if (url.includes('/posts/history') && method === 'GET') {
          historyUrls.push(url);
          return jsonResp({
            items: posts,
            total: posts.length,
            page: 1,
            page_size: 10,
            has_next: false,
            has_prev: false,
          });
        }
        if (url.endsWith('/posts/post-1/favorite') && method === 'POST') {
          if (failFavorite) {
            failFavorite = false;
            return jsonResp({ detail: 'Database temporarily unavailable', error_code: 'DB_ERROR' }, 503);
          }
          posts = posts.map((p) => ({ ...p, is_saved: true }));
          return jsonResp(posts[0]);
        }
        if (url.endsWith('/posts/post-1') && method === 'PATCH') {
          posts = posts.map((p) => ({
            ...p,
            edited_content: 'Edited SQLAlchemy pool guide.',
            updated_at: '2026-12-16T09:10:00Z',
          }));
          return jsonResp(posts[0]);
        }
        if (url.endsWith('/posts/post-1') && method === 'DELETE') {
          posts = [];
          return jsonResp({ post_id: 'post-1', deleted: true, detail: 'Removed' });
        }
        return jsonResp({}, 404);
      }),
    );

    renderAt('/history');

    await waitFor(() => {
      expect(screen.getByText('Async SQLAlchemy Pooling')).toBeInTheDocument();
    });

    // Search forwards backend query param
    await user.type(screen.getByLabelText(/Search posts/i), 'Pooling');
    await waitFor(() => {
      expect(historyUrls.some((u) => u.includes('search=Pooling'))).toBe(true);
    });

    // Failed favorite keeps UI un-favorited honestly
    await user.click(screen.getByRole('button', { name: /Favorite Async SQLAlchemy Pooling/i }));
    await waitFor(() => {
      expect(screen.getByText(/Could not update favorite status/i)).toBeInTheDocument();
    });
    expect(screen.queryByText('Favorited')).not.toBeInTheDocument();

    // Retry favorite succeeds
    await user.click(screen.getByRole('button', { name: /Favorite Async SQLAlchemy Pooling/i }));
    await waitFor(() => {
      expect(screen.getByText('Favorited')).toBeInTheDocument();
    });

    // Download .md triggers Blob download safely
    await user.click(screen.getByRole('button', { name: /Download MD Async SQLAlchemy Pooling/i }));
    expect(createObjectUrlSpy).toHaveBeenCalledTimes(1);
    expect(revokeObjectUrlSpy).toHaveBeenCalledWith('blob:mock-post');

    // Edit modal preserves original vs user edited text
    await user.click(screen.getByRole('button', { name: /Edit Async SQLAlchemy Pooling/i }));
    const editBox = within(screen.getByRole('dialog')).getByLabelText(/Post Content/i);
    await user.clear(editBox);
    await user.type(editBox, 'Edited SQLAlchemy pool guide.');
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: /Save Changes/i }));

    await waitFor(() => {
      expect(screen.getByText('User Edited')).toBeInTheDocument();
    });

    // Delete confirmation removes post
    await user.click(screen.getByRole('button', { name: /Delete Async SQLAlchemy Pooling/i }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: /^Delete$/i }));

    await waitFor(() => {
      expect(screen.getByText(/No content history available/i)).toBeInTheDocument();
    });
  });

  it('loads & saves PostgreSQL account preferences in Settings, pre-fills Generator, updates Profile & shows Dashboard telemetry', async () => {
    const user = userEvent.setup();
    let userName = MOCK_USER.full_name;
    let savedPrefs = { ...DEFAULT_PREFS };

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = (init?.method || 'GET').toUpperCase();

        if (url.endsWith('/auth/me')) {
          return jsonResp({ ...MOCK_USER, full_name: userName });
        }
        if (url.endsWith('/users/me') && method === 'PATCH') {
          const body = JSON.parse(String(init?.body || '{}'));
          userName = body.full_name;
          return jsonResp({ ...MOCK_USER, full_name: userName });
        }
        if (url.endsWith('/users/me/preferences') && method === 'GET') {
          return jsonResp(savedPrefs);
        }
        if (url.endsWith('/users/me/preferences') && method === 'PATCH') {
          const body = JSON.parse(String(init?.body || '{}'));
          savedPrefs = { ...savedPrefs, ...body };
          return jsonResp(savedPrefs);
        }
        if (url.endsWith('/dashboard/summary')) {
          return jsonResp({
            total_posts: 4,
            posts_this_week: 2,
            posts_this_month: 4,
            total_favorites: 1,
            most_used_tone: 'storytelling',
            most_used_format: 'educational',
            mode_breakdown: { standard: 3, rag_few_shot: 1 },
            provider_breakdown: { groq: 4 },
            datasets_count: 2,
            evaluation_runs_count: 1,
            recent_posts: [makePost({ is_saved: true })],
          });
        }
        if (url.includes('/dashboard/activity')) {
          return jsonResp({
            items: [
              {
                id: 'act-1',
                event_type: 'post_generated',
                resource_type: 'generated_post',
                resource_id: 'post-1',
                metadata: { topic: 'Async SQLAlchemy Pooling', provider: 'groq' },
                created_at: '2026-12-16T09:00:00Z',
              },
            ],
            total: 1,
          });
        }
        if (url.endsWith('/health')) {
          return jsonResp({
            status: 'ok',
            app_name: 'PostPilot AI',
            app_version: '0.1.0',
            environment: 'test',
            api_prefix: '/api/v1',
            database: 'connected',
            faiss_index_loaded: true,
            faiss_vector_count: 10,
            local_lora_loaded: false,
            local_base_model: 'Qwen/Qwen2.5-3B-Instruct',
            timestamp: '2026-12-16T09:00:00Z',
          });
        }
        if (url.endsWith('/models/status')) {
          return jsonResp({
            backends: {},
            faiss_index_exists: true,
            lora_adapter_exists: false,
          });
        }
        if (url.includes('/datasets')) return jsonResp({ items: [], total: 0, page: 1, page_size: 50 });
        if (url.includes('/rag/indexes')) return jsonResp([]);
        if (url.includes('/finetuning/adapters')) return jsonResp([]);
        return jsonResp({}, 404);
      }),
    );

    renderAt('/dashboard');

    await waitFor(() => {
      expect(screen.getByText(/2 this week • 4 this month/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Generated a LinkedIn post/i)).toBeInTheDocument();
    expect(screen.getByText(/Top tone: storytelling/i)).toBeInTheDocument();

    // Update Profile display name
    await user.click(screen.getByRole('link', { name: /^Profile$/i }));
    await waitFor(() => {
      expect(screen.getByDisplayValue('Maya Backend')).toBeInTheDocument();
    });
    const nameInput = screen.getByLabelText(/Full Name/i);
    await user.clear(nameInput);
    await user.type(nameInput, 'Maya Principal');
    await user.click(screen.getByRole('button', { name: /Save Display Name/i }));
    await waitFor(() => {
      expect(screen.getByText(/Display name saved cleanly to your account/i)).toBeInTheDocument();
    });

    // Update Settings preferences synced to backend
    await user.click(screen.getByRole('link', { name: /^Settings$/i }));
    await waitFor(() => {
      expect(screen.getByText('Synced to Account')).toBeInTheDocument();
    });
    await user.selectOptions(screen.getByLabelText(/Default Writing Tone/i), 'storytelling');
    await user.selectOptions(screen.getByLabelText(/Default AI Provider/i), 'gemini');
    await user.click(screen.getByRole('button', { name: /Save Account Preferences/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/Generation preferences persisted to your PostgreSQL account/i),
      ).toBeInTheDocument();
    });

    // Generator initializes defaults from saved preferences
    await user.click(screen.getByRole('link', { name: /Post Generator/i }));
    await waitFor(() => {
      expect(screen.getByLabelText(/Writing Tone/i)).toHaveValue('storytelling');
    });
    expect(screen.getByLabelText(/AI Provider/i)).toHaveValue('gemini');
  });
});
