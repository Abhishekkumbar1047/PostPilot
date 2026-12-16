import { render, screen, waitFor } from '@testing-library/react';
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
  email: 'creator@postpilot.ai',
  full_name: 'Creator User',
  is_active: true,
  is_verified: false,
  role: 'user',
  created_at: '2026-12-16T08:00:00Z',
  updated_at: '2026-12-16T08:00:00Z',
};

const MOCK_HEALTH_READY = {
  status: 'ok',
  app_name: 'PostPilot AI',
  version: '0.1.0',
  environment: 'test',
  database: 'connected',
  faiss_index_loaded: false,
  faiss_vector_count: 0,
  local_lora_loaded: false,
  local_base_model: 'meta-llama/Llama-3.2-3B-Instruct',
  groq_configured: true,
  gemini_configured: true,
  timestamp: '2026-12-16T08:00:00Z',
};

function makeGeneratedPayload(overrides: Record<string, unknown> = {}) {
  return {
    generation_id: 'gen-101',
    post_id: 'post-101',
    topic: 'PostgreSQL Indexing Strategy',
    description: 'Explain composite index column order.',
    target_audience: 'Software Developers',
    tone: 'thought_leadership',
    post_format: 'problem_solution',
    length: 'medium',
    hook: 'Most slow queries start with column order mistakes.',
    content: 'Most slow queries start with column order mistakes.\n\nPut equality filters first.',
    edited_content: null,
    hashtags: ['#PostgreSQL', '#BackendEngineering'],
    call_to_action: 'Which query surprised you recently?',
    provider: 'groq',
    model: 'llama-3.1-8b-instant',
    character_count: 85,
    word_count: 13,
    is_saved: false,
    created_at: '2026-12-16T09:00:00Z',
    updated_at: '2026-12-16T09:00:00Z',
    generation_metadata: {
      latency_ms: 312,
      prompt_tokens: 160,
      completion_tokens: 95,
      prompt_template_version: 'stage6-v1',
      fallback_used: false,
      requested_provider: null,
    },
    ...overrides,
  };
}

function renderGenerator() {
  saveStoredTokens(
    {
      access_token: 'valid-access-token',
      refresh_token: 'valid-refresh-token',
      token_type: 'bearer',
      expires_in: 1800,
    },
    false,
  );
  return render(
    <ErrorBoundary>
      <ToastProvider>
        <AuthProvider>
          <MemoryRouter initialEntries={['/generator']}>
            <AppRoutes />
          </MemoryRouter>
        </AuthProvider>
      </ToastProvider>
    </ErrorBoundary>,
  );
}

describe('Stage 6 Generator Page Integration', () => {
  it('supports custom audience validation, Groq/Gemini selection, edit, regenerate, and save', async () => {
    const user = userEvent.setup();
    const generateCalls: Array<{ url: string; body: Record<string, unknown> }> = [];

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith('/auth/me')) {
          return new Response(JSON.stringify(MOCK_USER), { status: 200 });
        }
        if (url.endsWith('/health')) {
          return new Response(JSON.stringify(MOCK_HEALTH_READY), { status: 200 });
        }
        if (url.endsWith('/generate/single')) {
          const parsedBody = JSON.parse(String(init?.body ?? '{}')) as Record<string, unknown>;
          generateCalls.push({ url, body: parsedBody });
          return new Response(
            JSON.stringify(makeGeneratedPayload({ provider: 'gemini', model: 'gemini-2.0-flash' })),
            { status: 201 },
          );
        }
        if (url.endsWith('/generate/gen-101/regenerate')) {
          return new Response(
            JSON.stringify(
              makeGeneratedPayload({
                generation_id: 'gen-102',
                post_id: 'post-102',
                provider: 'gemini',
                model: 'gemini-2.0-flash',
                content: 'Freshly regenerated LinkedIn perspective.',
              }),
            ),
            { status: 201 },
          );
        }
        if (url.endsWith('/posts/post-102') && init?.method === 'PATCH') {
          const patchBody = JSON.parse(String(init.body ?? '{}')) as {
            edited_content?: string;
            hashtags?: string[];
            is_saved?: boolean;
          };
          return new Response(
            JSON.stringify(
              makeGeneratedPayload({
                generation_id: 'gen-102',
                post_id: 'post-102',
                edited_content: patchBody.edited_content ?? null,
                hashtags: patchBody.hashtags ?? ['#PostgreSQL'],
                is_saved: Boolean(patchBody.is_saved),
              }),
            ),
            { status: 200 },
          );
        }
        return new Response(JSON.stringify({ detail: 'Not Found', error_code: 'HTTP_404' }), {
          status: 404,
        });
      }),
    );

    renderGenerator();
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /LinkedIn Post Generator/i })).toBeInTheDocument();
    });

    await waitFor(() => {
      expect(screen.getByText('Groq: Ready')).toBeInTheDocument();
      expect(screen.getByText('Gemini: Ready')).toBeInTheDocument();
    });

    // Custom audience requires non-empty value
    await user.selectOptions(screen.getByLabelText(/Target Audience/i), 'custom');
    await user.click(screen.getByRole('button', { name: /Generate Post/i }));
    expect(screen.getByText(/Please enter a topic/i)).toBeInTheDocument();
    expect(screen.getByText(/Enter a custom audience/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/^Topic$/i), 'PostgreSQL Indexing Strategy');
    await user.type(screen.getByLabelText(/Custom Target Audience/i), 'Database Engineers');
    await user.selectOptions(screen.getByLabelText(/Writing Tone/i), 'thought_leadership');
    await user.selectOptions(screen.getByLabelText(/Post Format/i), 'problem_solution');
    await user.selectOptions(screen.getByLabelText(/AI Provider/i), 'gemini');
    await user.type(screen.getByLabelText(/Optional Keywords/i), 'PostgreSQL, Indexing');

    await user.click(screen.getByRole('button', { name: /Generate Post/i }));
    await waitFor(() => {
      expect(screen.getByText(/Provider: gemini \(gemini-2\.0-flash\)/i)).toBeInTheDocument();
    });
    expect(generateCalls[0]?.body.provider).toBe('gemini');
    expect(generateCalls[0]?.body.target_audience).toBe('Database Engineers');

    // Regenerate calls owned /generate/{id}/regenerate
    await user.click(screen.getByRole('button', { name: /Regenerate/i }));
    await waitFor(() => {
      expect(screen.getByText(/Freshly regenerated LinkedIn perspective\./i)).toBeInTheDocument();
    });

    // Edit inline and save via PATCH /posts/{post_id}
    await user.click(screen.getByRole('button', { name: /^Edit$/i }));
    const editor = screen.getByLabelText(/Edit Post Content/i);
    await user.clear(editor);
    await user.type(editor, 'Polished LinkedIn draft ready to publish.');
    await user.click(screen.getByRole('button', { name: /^Save$/i }));

    await waitFor(() => {
      expect(screen.getByText('Saved to Account')).toBeInTheDocument();
    });
    expect(screen.getByText('Polished LinkedIn draft ready to publish.')).toBeInTheDocument();
  });

  it('prevents duplicate submissions while loading and renders provider/rate-limit/network errors honestly', async () => {
    const user = userEvent.setup();
    const deferred: { resolve?: (value: Response) => void } = {};
    let mode: 'pending' | 'rate_limit' | 'network' = 'pending';

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/auth/me')) {
        return new Response(JSON.stringify(MOCK_USER), { status: 200 });
      }
      if (url.endsWith('/health')) {
        return new Response(
          JSON.stringify({ ...MOCK_HEALTH_READY, groq_configured: false, gemini_configured: false }),
          { status: 200 },
        );
      }
      if (url.endsWith('/generate/single')) {
        if (mode === 'pending') {
          return new Promise<Response>((resolve) => {
            deferred.resolve = resolve;
          });
        }
        if (mode === 'rate_limit') {
          return new Response(
            JSON.stringify({
              detail: 'Rate limit exceeded',
              error_code: 'AI_RATE_LIMIT_EXCEEDED',
            }),
            { status: 429, headers: { 'Content-Type': 'application/json' } },
          );
        }
        throw new TypeError('Network unreachable');
      }
      return new Response(JSON.stringify({ detail: 'Not Found', error_code: 'HTTP_404' }), {
        status: 404,
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    renderGenerator();
    await waitFor(() => {
      expect(screen.getByText('Groq: Key Not Set')).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText(/^Topic$/i), 'Concurrency Control');
    const submitBtn = screen.getByRole('button', { name: /Generate Post/i });
    await user.click(submitBtn);

    expect(screen.getByText(/Generating LinkedIn post via AI provider/i)).toBeInTheDocument();
    expect(submitBtn).toBeDisabled();

    // Clicking again while in-flight must not trigger duplicate request
    await user.click(submitBtn);
    const singleCalls = fetchMock.mock.calls.filter(([u]) => String(u).endsWith('/generate/single'));
    expect(singleCalls).toHaveLength(1);

    deferred.resolve?.(
      new Response(JSON.stringify(makeGeneratedPayload()), {
        status: 201,
        headers: { 'Content-Type': 'application/json' },
      }),
    );
    await waitFor(() => {
      expect(screen.getByText(/Provider: groq/i)).toBeInTheDocument();
    });

    mode = 'rate_limit';
    await user.clear(screen.getByLabelText(/^Topic$/i));
    await user.type(screen.getByLabelText(/^Topic$/i), 'Rate Limit Handling');
    await user.click(screen.getByRole('button', { name: /Generate Post/i }));
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Rate limit reached/i);
    });

    mode = 'network';
    await user.click(screen.getByRole('button', { name: /Generate Post/i }));
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Unable to reach the PostPilot backend API/i);
    });
  });
});
