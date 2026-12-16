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
  email: 'rag_user@postpilot.ai',
  full_name: 'RAG Tester',
  is_active: true,
  is_verified: false,
  role: 'user',
  created_at: '2026-12-16T08:00:00Z',
  updated_at: '2026-12-16T08:00:00Z',
};

function makeDataset() {
  return {
    id: 'ds-rag-1',
    user_id: MOCK_USER.id,
    name: 'Engineering Corpus',
    original_filename: 'corpus.csv',
    file_format: 'csv',
    file_size: 512,
    status: 'completed',
    total_records: 3,
    valid_records: 3,
    invalid_records: 0,
    duplicate_records: 0,
    processed_records: 3,
    batch_size: 100,
    processing_duration_ms: 10,
    can_reprocess: true,
    metadata: {},
    created_at: '2026-12-16T10:00:00Z',
    updated_at: '2026-12-16T10:00:00Z',
  };
}

function makeIndexRecord(overrides: Record<string, unknown> = {}) {
  return {
    dataset_id: 'ds-rag-1',
    status: 'indexed',
    embedding_model: 'sentence-transformers/all-MiniLM-L6-v2',
    embedding_dimension: 384,
    vector_count: 3,
    indexed_records: 3,
    skipped_records: 0,
    similarity_metric: 'cosine',
    index_type: 'IndexFlatIP',
    last_indexed_at: '2026-12-16T11:00:00Z',
    last_error: null,
    ...overrides,
  };
}

function renderAt(path: string) {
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
          <MemoryRouter initialEntries={[path]}>
            <AppRoutes />
          </MemoryRouter>
        </AuthProvider>
      </ToastProvider>
    </ErrorBoundary>,
  );
}

describe('Stage 8 RAG Indexing & Few-Shot Generation Flows', () => {
  it('builds and deletes FAISS dataset indexes cleanly from DatasetsPage', async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/auth/me')) {
        return new Response(JSON.stringify(MOCK_USER), { status: 200 });
      }
      if (url.includes('/datasets?')) {
        return new Response(
          JSON.stringify({ items: [makeDataset()], total: 1, page: 1, page_size: 8 }),
          { status: 200 },
        );
      }
      if (url.endsWith('/rag/indexes')) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.endsWith('/rag/datasets/ds-rag-1/index') && init?.method === 'POST') {
        return new Response(JSON.stringify(makeIndexRecord()), { status: 200 });
      }
      if (url.endsWith('/rag/datasets/ds-rag-1/index') && init?.method === 'DELETE') {
        return new Response(
          JSON.stringify({ dataset_id: 'ds-rag-1', deleted: true, detail: 'Semantic index removed.' }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({ detail: 'Unexpected' }), { status: 500 });
    });
    vi.stubGlobal('fetch', fetchMock);

    renderAt('/datasets');

    await waitFor(() => expect(screen.getByText('Engineering Corpus')).toBeInTheDocument());
    expect(screen.getByText('Not Indexed')).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /build index/i }));

    await waitFor(() =>
      expect(screen.getByText('FAISS Indexed (3 vectors)')).toBeInTheDocument(),
    );
    expect(screen.getByRole('button', { name: /rebuild index/i })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /remove index/i }));
    await waitFor(() => expect(screen.getByText('Not Indexed')).toBeInTheDocument());
  });

  it('previews FAISS examples and runs RAG + Few-Shot generation on GeneratorPage', async () => {
    let capturedGenerateBody: Record<string, unknown> = {};

    const fetchMock = vi.fn().mockImplementation(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/auth/me')) {
        return new Response(JSON.stringify(MOCK_USER), { status: 200 });
      }
      if (url.endsWith('/health')) {
        return new Response(
          JSON.stringify({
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
          }),
          { status: 200 },
        );
      }
      if (url.includes('/datasets?')) {
        return new Response(
          JSON.stringify({ items: [makeDataset()], total: 1, page: 1, page_size: 50 }),
          { status: 200 },
        );
      }
      if (url.endsWith('/rag/indexes')) {
        return new Response(JSON.stringify([makeIndexRecord()]), { status: 200 });
      }
      if (url.endsWith('/rag/retrieve') && init?.method === 'POST') {
        return new Response(
          JSON.stringify({
            summary: {
              query_text: 'Topic: Async FastAPI Pools',
              embedding_model: 'sentence-transformers/all-MiniLM-L6-v2',
              embedding_dimension: 384,
              similarity_metric: 'cosine',
              similarity_threshold: 0.25,
              top_k: 3,
              searched_dataset_ids: ['ds-rag-1'],
              candidate_count: 3,
              filtered_count: 2,
              selected_count: 1,
              context_char_count: 320,
              retrieval_latency_ms: 14,
              status: 'success',
            },
            examples: [
              {
                record_id: 'rec-1',
                dataset_id: 'ds-rag-1',
                dataset_name: 'Engineering Corpus',
                source_row_number: 2,
                rank_position: 1,
                similarity_score: 0.872,
                combined_score: 0.912,
                topic: 'FastAPI',
                tone: 'professional',
                audience: 'Software Developers',
                hashtags: ['#FastAPI'],
                engagement: 95,
                excerpt: 'Size your asyncpg pool carefully against backend worker concurrency.',
              },
            ],
            context_preview: '<REFERENCE_EXAMPLES_DATA_ONLY>...</REFERENCE_EXAMPLES_DATA_ONLY>',
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/generate/single') && init?.method === 'POST') {
        capturedGenerateBody = JSON.parse(String(init.body ?? '{}')) as Record<string, unknown>;
        return new Response(
          JSON.stringify({
            generation_id: 'gen-rag-1',
            post_id: 'post-rag-1',
            topic: 'Async FastAPI Pools',
            target_audience: 'Software Developers',
            tone: 'professional',
            post_format: 'educational',
            length: 'medium',
            hook: 'Sizing async SQL pools begins with real concurrency telemetry.',
            content:
              'Sizing async SQL pools begins with real concurrency telemetry.\n\nMeasure queue wait time.',
            edited_content: null,
            hashtags: ['#FastAPI', '#PostgreSQL'],
            call_to_action: 'How do you tune pool limits?',
            provider: 'groq',
            model: 'llama-3.1-8b-instant',
            character_count: 89,
            word_count: 13,
            is_saved: false,
            created_at: '2026-12-16T11:30:00Z',
            updated_at: '2026-12-16T11:30:00Z',
            generation_metadata: {
              latency_ms: 210,
              prompt_tokens: 240,
              completion_tokens: 68,
              prompt_template_version: 'v1.1-rag',
              fallback_used: false,
              requested_provider: null,
              generation_mode: 'rag_few_shot',
              rag_enabled: true,
              retrieval_summary: {
                query_text: 'Topic: Async FastAPI Pools',
                embedding_model: 'sentence-transformers/all-MiniLM-L6-v2',
                embedding_dimension: 384,
                similarity_metric: 'cosine',
                similarity_threshold: 0.25,
                top_k: 3,
                searched_dataset_ids: ['ds-rag-1'],
                candidate_count: 3,
                filtered_count: 2,
                selected_count: 1,
                context_char_count: 320,
                retrieval_latency_ms: 14,
                status: 'success',
              },
              retrieved_examples: [
                {
                  record_id: 'rec-1',
                  dataset_id: 'ds-rag-1',
                  dataset_name: 'Engineering Corpus',
                  source_row_number: 2,
                  rank_position: 1,
                  similarity_score: 0.872,
                  combined_score: 0.912,
                  hashtags: ['#FastAPI'],
                  excerpt: 'Size your asyncpg pool carefully against backend worker concurrency.',
                },
              ],
            },
          }),
          { status: 201 },
        );
      }
      return new Response(JSON.stringify({ detail: 'Unexpected' }), { status: 500 });
    });
    vi.stubGlobal('fetch', fetchMock);

    renderAt('/generator');

    const user = userEvent.setup();
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'RAG + Few-Shot' })).toBeInTheDocument(),
    );
    await user.click(screen.getByRole('button', { name: 'RAG + Few-Shot' }));

    await waitFor(() => expect(screen.getByText('Engineering Corpus')).toBeInTheDocument());
    await user.type(screen.getByLabelText('Topic'), 'Async FastAPI Pools');
    await user.click(screen.getByRole('button', { name: /preview retrieved examples/i }));

    await waitFor(() =>
      expect(screen.getByText('Retrieved Reference Examples Preview')).toBeInTheDocument(),
    );
    expect(screen.getByText('Cosine: 0.872')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /generate post/i }));

    await waitFor(() => expect(screen.getByText('RAG + Few-Shot (1 examples)')).toBeInTheDocument());
    expect(capturedGenerateBody.generation_mode).toBe('rag_few_shot');
    expect(
      screen.getByText(/Reference Examples Used \(style & structure inspiration only/i),
    ).toBeInTheDocument();
  });
});
