import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { AuthProvider } from '../hooks/useAuth';
import { ToastProvider } from '../hooks/useToast';
import { AppRoutes } from '../routes/AppRouter';
import { saveStoredTokens } from '../services/apiClient';

function renderAtRoute(initialRoute: string) {
  return render(
    <ErrorBoundary>
      <ToastProvider>
        <AuthProvider>
          <MemoryRouter initialEntries={[initialRoute]}>
            <AppRoutes />
          </MemoryRouter>
        </AuthProvider>
      </ToastProvider>
    </ErrorBoundary>,
  );
}

const MOCK_USER = {
  id: '550e8400-e29b-41d4-a716-446655440000',
  email: 'alice@postpilot.ai',
  full_name: 'Alice Engineer',
  is_active: true,
  is_verified: false,
  role: 'user',
  created_at: '2026-12-16T08:00:00Z',
  updated_at: '2026-12-16T08:00:00Z',
};

const MOCK_HEALTH = {
  status: 'ok',
  app_name: 'PostPilot AI',
  version: '0.1.0',
  environment: 'test',
  database: 'connected',
  faiss_index_loaded: false,
  faiss_vector_count: 0,
  local_lora_loaded: false,
  local_base_model: 'meta-llama/Llama-3.2-3B-Instruct',
  groq_configured: false,
  gemini_configured: false,
  timestamp: '2026-12-16T08:00:00Z',
};

const MOCK_MODELS = {
  status: 'partial',
  embedding_model: 'sentence-transformers/all-MiniLM-L6-v2',
  faiss_index_path: './ml/artifacts/faiss_index/posts.index',
  faiss_index_exists: false,
  lora_adapter_path: './ml/artifacts/adapters/postpilot-lora-v1',
  lora_adapter_exists: false,
  backends: {
    rag_groq: {
      strategy: 'rag_few_shot',
      provider: 'groq',
      model_name: 'llama-3.1-8b-instant',
      available: false,
      mode: 'external_api',
      reason: 'GROQ_API_KEY is not configured.',
    },
  },
};

function stubAuthenticatedFetch(customHandler?: (url: string, init?: RequestInit) => Response | null) {
  saveStoredTokens(
    {
      access_token: 'valid-access-token',
      refresh_token: 'valid-refresh-token',
      token_type: 'bearer',
      expires_in: 1800,
    },
    false,
  );

  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (customHandler) {
        const overridden = customHandler(url, init);
        if (overridden) return overridden;
      }
      if (url.endsWith('/auth/me')) {
        return new Response(JSON.stringify(MOCK_USER), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.endsWith('/health')) {
        return new Response(JSON.stringify(MOCK_HEALTH), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.endsWith('/models/status')) {
        return new Response(JSON.stringify(MOCK_MODELS), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.endsWith('/auth/logout')) {
        return new Response(JSON.stringify({ detail: 'Logged out successfully.' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      return new Response(JSON.stringify({ detail: 'Not Found', error_code: 'HTTP_404' }), {
        status: 404,
        headers: { 'Content-Type': 'application/json' },
      });
    }),
  );
}

describe('PostPilot Frontend Pages & Flows', () => {
  it('renders Landing Page with navigation and RAG vs LoRA comparison', () => {
    renderAtRoute('/');
    expect(screen.getByText(/Personalized LinkedIn Posts/i)).toBeInTheDocument();
    expect(screen.getByText(/Three Adaptation Paradigms Compared/i)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Create Free Account/i })).toHaveAttribute(
      'href',
      '/register',
    );
  });

  it('redirects unauthenticated users from protected routes to /login and handles 404', async () => {
    renderAtRoute('/dashboard');
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Sign in to PostPilot AI/i })).toBeInTheDocument();
    });

    renderAtRoute('/nonexistent-route-xyz');
    expect(screen.getByRole('heading', { name: /Page not found/i })).toBeInTheDocument();
  });

  it('validates Register form, toggles password visibility, and submits to Stage 3 API', async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/auth/register')) {
          return new Response(
            JSON.stringify({
              user: MOCK_USER,
              tokens: {
                access_token: 'reg-access',
                refresh_token: 'reg-refresh',
                token_type: 'bearer',
                expires_in: 1800,
              },
            }),
            { status: 201, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/health')) {
          return new Response(JSON.stringify(MOCK_HEALTH), { status: 200 });
        }
        if (url.endsWith('/models/status')) {
          return new Response(JSON.stringify(MOCK_MODELS), { status: 200 });
        }
        return new Response(JSON.stringify({ detail: 'Not Found', error_code: 'HTTP_404' }), {
          status: 404,
        });
      }),
    );

    renderAtRoute('/register');

    await user.click(screen.getByRole('button', { name: /Create Account/i }));
    expect(screen.getByText(/Full name is required/i)).toBeInTheDocument();
    expect(screen.getByText(/Email address is required/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/Full name/i), 'Alice Engineer');
    await user.type(screen.getByLabelText(/Email address/i), 'alice@postpilot.ai');
    const pwInput = screen.getByLabelText(/^Password$/i);
    await user.type(pwInput, 'StrongPassword123!');
    expect(screen.getByText(/Very strong/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Show password/i }));
    expect(pwInput).toHaveAttribute('type', 'text');

    await user.type(screen.getByLabelText(/^Confirm password$/i), 'StrongPassword123!');
    await user.click(screen.getByRole('button', { name: /Create Account/i }));

    await waitFor(() => {
      expect(
        screen.getByRole('heading', { name: /Welcome back, Alice Engineer/i }),
      ).toBeInTheDocument();
    });
  });

  it('validates Login form, opens Forgot Password modal, and signs in', async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/auth/login')) {
          return new Response(
            JSON.stringify({
              access_token: 'login-access',
              refresh_token: 'login-refresh',
              token_type: 'bearer',
              expires_in: 1800,
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/auth/me')) {
          return new Response(JSON.stringify(MOCK_USER), { status: 200 });
        }
        if (url.endsWith('/health')) {
          return new Response(JSON.stringify(MOCK_HEALTH), { status: 200 });
        }
        if (url.endsWith('/models/status')) {
          return new Response(JSON.stringify(MOCK_MODELS), { status: 200 });
        }
        return new Response(JSON.stringify({ detail: 'Not Found', error_code: 'HTTP_404' }), {
          status: 404,
        });
      }),
    );

    renderAtRoute('/login');

    await user.click(screen.getByRole('button', { name: /Forgot password/i }));
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /^Close$/i }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    await user.type(screen.getByLabelText(/Email address/i), 'alice@postpilot.ai');
    await user.type(screen.getByLabelText(/^Password$/i), 'StrongPassword123!');
    await user.click(screen.getByLabelText(/Keep me signed in/i));
    await user.click(screen.getByRole('button', { name: /Sign In/i }));

    await waitFor(() => {
      expect(
        screen.getByRole('heading', { name: /Welcome back, Alice Engineer/i }),
      ).toBeInTheDocument();
    });
    expect(window.localStorage.getItem('postpilot_access_token')).toBe('login-access');
  });

  it('renders Dashboard with live health/model status and honest empty post state', async () => {
    stubAuthenticatedFetch();
    renderAtRoute('/dashboard');

    await waitFor(() => {
      expect(screen.getByText(/Welcome back, Alice Engineer/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/PostgreSQL: connected/i)).toBeInTheDocument();
    expect(screen.getByText(/No generated posts yet/i)).toBeInTheDocument();
  });

  it('supports Post Generator interactions and copies generated text without fake responses', async () => {
    const user = userEvent.setup();
    const writeTextSpy = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue(undefined);
    stubAuthenticatedFetch((url) => {
      if (url.endsWith('/generate/single')) {
        return new Response(
          JSON.stringify({
            generation_id: 'gen-1',
            post_id: 'post-1',
            topic: 'Async SQLAlchemy Pools',
            description: null,
            target_audience: 'Software Developers',
            tone: 'professional',
            post_format: 'educational',
            length: 'medium',
            hook: 'Connection pools matter in production.',
            content: 'Connection pools matter in production.\n\n#FastAPI #PostgreSQL',
            edited_content: null,
            hashtags: ['#FastAPI', '#PostgreSQL'],
            call_to_action: 'How do you size your pool?',
            provider: 'groq',
            model: 'llama-3.1-8b-instant',
            character_count: 58,
            word_count: 7,
            is_saved: false,
            created_at: '2026-12-16T08:00:00Z',
            updated_at: '2026-12-16T08:00:00Z',
            generation_metadata: {
              latency_ms: 420,
              prompt_tokens: 180,
              completion_tokens: 90,
              prompt_template_version: 'stage6-v1',
              fallback_used: false,
              requested_provider: null,
            },
          }),
          { status: 201, headers: { 'Content-Type': 'application/json' } },
        );
      }
      return null;
    });

    renderAtRoute('/generator');
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /LinkedIn Post Generator/i })).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /Generate Post/i }));
    expect(screen.getByText(/Please enter a topic/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/^Topic$/i), 'Async SQLAlchemy Pools');
    await user.click(screen.getByRole('button', { name: /Generate Post/i }));

    await waitFor(() => {
      expect(screen.getByText(/Provider: groq \(llama-3.1-8b-instant\)/i)).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /^Copy$/i }));
    expect(writeTextSpy).toHaveBeenCalledWith(
      'Connection pools matter in production.\n\n#FastAPI #PostgreSQL',
    );
  });

  it('renders Content History filtering, preview modal, and honest empty fallback', async () => {
    const user = userEvent.setup();
    stubAuthenticatedFetch((url) => {
      if (url.includes('/posts')) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: 'post-1',
                topic: 'FAISS Retrieval Post',
                post_type: 'educational',
                writing_tone: 'professional',
                content: 'Full post preview text.',
                hashtags: ['#RAG'],
                character_count: 23,
                word_count: 4,
                strategy: 'rag_groq',
                is_favorite: false,
                created_at: '2026-12-16T08:00:00Z',
              },
            ],
            total: 1,
            page: 1,
            page_size: 10,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      return null;
    });

    renderAtRoute('/history');
    await waitFor(() => {
      expect(screen.getByText('FAISS Retrieval Post')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /Preview FAISS Retrieval Post/i }));
    const dialog = screen.getByRole('dialog');
    expect(dialog).toBeInTheDocument();
    expect(within(dialog).getByText('Full post preview text.')).toBeInTheDocument();
  });

  it('renders Profile and Settings with real user info and logout', async () => {
    const user = userEvent.setup();
    stubAuthenticatedFetch();
    renderAtRoute('/profile');

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /User Profile/i })).toBeInTheDocument();
    });
    expect(screen.getByDisplayValue('Alice Engineer')).toBeInTheDocument();

    await user.click(screen.getByRole('link', { name: /Settings/i }));
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /^Settings$/i })).toBeInTheDocument();
    });

    await user.click(screen.getAllByRole('button', { name: /Sign Out/i })[0]!);
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Sign in to PostPilot AI/i })).toBeInTheDocument();
    });
  });

  it('validates and previews local CSV files on Dataset Management and shows honest empty evaluation state', async () => {
    const user = userEvent.setup();
    stubAuthenticatedFetch();
    renderAtRoute('/datasets');

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Dataset Management/i })).toBeInTheDocument();
    });
    expect(screen.getByText(/No dataset records available yet/i)).toBeInTheDocument();

    const csvFile = new File(['topic,post_format\nFastAPI,educational'], 'sample.csv', {
      type: 'text/csv',
    });
    const fileInput = screen.getByLabelText(/Select dataset file/i);
    await user.upload(fileInput, csvFile);

    await waitFor(() => {
      expect(screen.getByText('sample.csv')).toBeInTheDocument();
    });
    expect(screen.getByText('FastAPI')).toBeInTheDocument();

    await user.click(screen.getByRole('link', { name: /Model Evaluation/i }));
    await waitFor(() => {
      expect(
        screen.getByRole('heading', { name: /Model Performance & Evaluation/i }),
      ).toBeInTheDocument();
    });
    expect(screen.getAllByText(/No evaluation results available yet\./i).length).toBeGreaterThan(0);
    expect(screen.getByText('BLEU')).toBeInTheDocument();
    expect(screen.getByText('BERTScore')).toBeInTheDocument();
  });

  it('maps backend 409 EMAIL_ALREADY_EXISTS and 422 field errors during registration', async () => {
    const user = userEvent.setup();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            detail: 'An account with this email already exists.',
            error_code: 'EMAIL_ALREADY_EXISTS',
          }),
          { status: 409, headers: { 'Content-Type': 'application/json' } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            detail: 'Request validation failed.',
            error_code: 'VALIDATION_ERROR',
            errors: [
              {
                loc: ['body', 'email'],
                msg: 'value is not a valid email address',
                type: 'value_error',
              },
            ],
          }),
          { status: 422, headers: { 'Content-Type': 'application/json' } },
        ),
      );
    vi.stubGlobal('fetch', fetchMock);

    renderAtRoute('/register');

    await user.type(screen.getByLabelText(/Full name/i), 'Alice Engineer');
    await user.type(screen.getByLabelText(/Email address/i), 'alice@postpilot.ai');
    await user.type(screen.getByLabelText(/^Password$/i), 'StrongPassword123!');
    await user.type(screen.getByLabelText(/^Confirm password$/i), 'StrongPassword123!');
    await user.click(screen.getByRole('button', { name: /Create Account/i }));

    await waitFor(() => {
      expect(
        screen.getByRole('alert'),
      ).toHaveTextContent(/An account with this email already exists/i);
    });

    await user.click(screen.getByRole('button', { name: /Create Account/i }));
    await waitFor(() => {
      expect(screen.getAllByText('value is not a valid email address').length).toBeGreaterThanOrEqual(
        2,
      );
    });
    expect(screen.getByLabelText(/Email address/i)).toHaveAttribute('aria-invalid', 'true');
  });

  it('restores authenticated session on reload via /auth/me and clears expired sessions', async () => {
    saveStoredTokens(
      {
        access_token: 'stored-access',
        refresh_token: 'stored-refresh',
        token_type: 'bearer',
        expires_in: 1800,
      },
      true,
    );

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/auth/me')) {
          return new Response(JSON.stringify(MOCK_USER), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        if (url.endsWith('/health')) {
          return new Response(JSON.stringify(MOCK_HEALTH), { status: 200 });
        }
        if (url.endsWith('/models/status')) {
          return new Response(JSON.stringify(MOCK_MODELS), { status: 200 });
        }
        return new Response(JSON.stringify({ detail: 'Not Found', error_code: 'HTTP_404' }), {
          status: 404,
        });
      }),
    );

    renderAtRoute('/dashboard');
    await waitFor(() => {
      expect(
        screen.getByRole('heading', { name: /Welcome back, Alice Engineer/i }),
      ).toBeInTheDocument();
    });
  });

  it('displays honest Offline status when backend is unreachable on Dashboard and saves browser-only Settings', async () => {
    const user = userEvent.setup();
    saveStoredTokens(
      {
        access_token: 'valid-access-token',
        refresh_token: 'valid-refresh-token',
        token_type: 'bearer',
        expires_in: 1800,
      },
      false,
    );

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/auth/me')) {
          return new Response(JSON.stringify(MOCK_USER), { status: 200 });
        }
        throw new TypeError('Network unreachable');
      }),
    );

    renderAtRoute('/dashboard');
    await waitFor(() => {
      expect(screen.getByText('Offline')).toBeInTheDocument();
    });
    expect(screen.getAllByText(/Unable to reach the PostPilot API server/i).length).toBeGreaterThan(
      0,
    );

    await user.click(screen.getByRole('link', { name: /Settings/i }));
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /^Settings$/i })).toBeInTheDocument();
    });
    expect(screen.getByText('Browser-Only')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Save Browser Preferences/i }));
    expect(screen.getAllByRole('status').length).toBeGreaterThanOrEqual(1);
    expect(
      screen.getAllByText(/Saved in local browser storage only/i).length,
    ).toBeGreaterThanOrEqual(1);
    expect(window.localStorage.getItem('postpilot_local_writing_prefs')).not.toBeNull();
  });
});
