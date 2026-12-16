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
  email: 'eval_ui@postpilot.ai',
  full_name: 'Evaluation Tester',
  is_active: true,
  is_verified: false,
  role: 'user',
  created_at: '2026-12-16T08:00:00Z',
  updated_at: '2026-12-16T08:00:00Z',
};

const EVAL_CAPABILITIES = {
  methods: [
    {
      method: 'standard_llm',
      label: 'Standard LLM',
      available: true,
      status: 'available',
      reason: 'Provider ready for Standard LLM evaluation.',
      details: { default_provider: 'groq' },
    },
    {
      method: 'rag_few_shot',
      label: 'RAG + Few-Shot',
      available: true,
      status: 'available',
      reason: 'Provider and embedding/RAG dependencies available.',
      details: {},
    },
    {
      method: 'local_lora',
      label: 'Local LoRA/QLoRA',
      available: false,
      status: 'unavailable',
      reason: 'No verified, inference-ready adapter is registered for your account.',
      details: {},
    },
  ],
  metrics: [
    {
      metric: 'bleu',
      label: 'BLEU',
      available: true,
      requires_reference: true,
      status: 'available',
      reason: null,
      method_label: 'Deterministic BLEU-4',
      limitation: 'Requires reference text.',
    },
    {
      metric: 'rouge',
      label: 'ROUGE',
      available: true,
      requires_reference: true,
      status: 'available',
      reason: null,
      method_label: 'Deterministic ROUGE-1/2/L',
      limitation: 'Requires reference text.',
    },
    {
      metric: 'bert_score',
      label: 'BERTScore',
      available: false,
      requires_reference: true,
      status: 'unavailable',
      reason: 'Optional bert-score package is not installed.',
      method_label: 'Optional neural similarity',
      limitation: 'Requires bert-score runtime.',
    },
    {
      metric: 'relevance',
      label: 'Relevance',
      available: true,
      requires_reference: false,
      status: 'available',
      reason: null,
      method_label: 'Keyword overlap heuristic',
      limitation: 'Heuristic overlap only.',
    },
  ],
  max_examples_per_run: 50,
  auto_model_download_enabled: false,
  cost_estimation_enabled: false,
};

function renderEvaluationPage() {
  saveStoredTokens(
    {
      access_token: 'test-access-token',
      refresh_token: 'test-refresh-token',
      token_type: 'bearer',
      expires_in: 900,
    },
    false,
  );
  return render(
    <MemoryRouter initialEntries={['/evaluation']}>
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

describe('Stage 10 Model Evaluation Page', () => {
  it('displays honest capabilities, creates a manual dataset, runs evaluation, compares methods, and submits human review', async () => {
    const user = userEvent.setup();

    let evalDatasets: Array<Record<string, unknown>> = [];
    let evalRuns: Array<Record<string, unknown>> = [];
    const reviews: Array<Record<string, unknown>> = [];

    const createdDatasetDetail = {
      dataset: {
        id: 'eval-ds-1',
        user_id: MOCK_USER.id,
        source_dataset_id: null,
        name: 'Reliability Benchmark Set',
        description: 'Manual test set',
        source_type: 'manual',
        split_seed: 42,
        split_ratio: null,
        total_examples: 1,
        eligible_examples: 1,
        excluded_examples: 0,
        duplicates_removed: 0,
        reference_count: 1,
        has_references: true,
        metadata: {},
        created_at: '2026-12-16T09:00:00Z',
        updated_at: '2026-12-16T09:00:00Z',
      },
      examples: [
        {
          id: 'ex-1',
          evaluation_dataset_id: 'eval-ds-1',
          source_dataset_id: null,
          source_record_id: null,
          source_row_number: 1,
          prompt_text: 'Write about FastAPI pooling discipline',
          topic: 'FastAPI PostgreSQL',
          target_audience: 'Business Professionals',
          writing_tone: 'professional',
          post_format: 'standard',
          content_length: 'medium',
          language: 'en',
          keywords: [],
          reference_post: 'Keep connection pools explicit.',
          has_reference: true,
          reference_metadata: {},
          eligible: true,
          exclusion_reason: null,
          created_at: '2026-12-16T09:00:00Z',
        },
      ],
    };

    const runResultPayload = {
      run: {
        id: 'run-1',
        user_id: MOCK_USER.id,
        evaluation_dataset_id: 'eval-ds-1',
        run_name: 'LinkedIn Generation Benchmark',
        status: 'completed',
        selected_methods: ['standard_llm', 'rag_few_shot'],
        selected_metrics: ['bleu', 'rouge', 'relevance'],
        config: { sample_limit: 10 },
        examples_total: 2,
        examples_processed: 2,
        examples_succeeded: 2,
        examples_failed: 0,
        metrics_summary: {},
        provenance: {},
        error_message: null,
        started_at: '2026-12-16T09:01:00Z',
        completed_at: '2026-12-16T09:01:02Z',
        cancelled_at: null,
        created_at: '2026-12-16T09:01:00Z',
        updated_at: '2026-12-16T09:01:02Z',
      },
      results: [
        {
          id: 'res-std-1',
          evaluation_run_id: 'run-1',
          evaluation_example_id: 'ex-1',
          generation_run_id: null,
          method: 'standard_llm',
          provider: 'groq',
          model_name: 'llama-3.1-8b-instant',
          adapter_id: null,
          status: 'completed',
          generated_content: 'Keep FastAPI async connection pools explicitly bounded.',
          hashtags: ['#FastAPI'],
          metrics: { bleu: 0.25, rouge_l: 0.45, relevance: 0.8 },
          latency_ms: 48,
          retrieval_latency_ms: null,
          prompt_tokens: 100,
          completion_tokens: 30,
          total_tokens: 130,
          estimated_cost_usd: null,
          error_code: null,
          error_message: null,
          created_at: '2026-12-16T09:01:01Z',
        },
        {
          id: 'res-rag-1',
          evaluation_run_id: 'run-1',
          evaluation_example_id: 'ex-1',
          generation_run_id: null,
          method: 'rag_few_shot',
          provider: 'groq',
          model_name: 'llama-3.1-8b-instant',
          adapter_id: null,
          status: 'completed',
          generated_content: 'Measure PostgreSQL p95 query latency alongside bounded async pools.',
          hashtags: ['#PostgreSQL'],
          metrics: { bleu: 0.35, rouge_l: 0.52, relevance: 0.9 },
          latency_ms: 64,
          retrieval_latency_ms: 12,
          prompt_tokens: 180,
          completion_tokens: 35,
          total_tokens: 215,
          estimated_cost_usd: null,
          error_code: null,
          error_message: null,
          created_at: '2026-12-16T09:01:02Z',
        },
      ],
    };

    const jsonResp = (data: unknown, status = 200) =>
      new Response(JSON.stringify(data), {
        status,
        headers: { 'Content-Type': 'application/json' },
      });

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = (init?.method || 'GET').toUpperCase();

        if (url.includes('/auth/me')) return jsonResp(MOCK_USER);
        if (url.includes('/evaluations/capabilities')) return jsonResp(EVAL_CAPABILITIES);
        if (url.includes('/evaluations/datasets') && method === 'GET') return jsonResp(evalDatasets);
        if (url.includes('/evaluations/datasets') && method === 'POST') {
          evalDatasets = [createdDatasetDetail.dataset];
          return jsonResp(createdDatasetDetail, 201);
        }
        if (url.includes('/evaluations/runs') && method === 'GET') return jsonResp(evalRuns);
        if (url.includes('/evaluations/runs') && method === 'POST') {
          evalRuns = [runResultPayload.run];
          return jsonResp(runResultPayload, 201);
        }
        if (url.includes('/evaluations/compare') && method === 'POST') {
          return jsonResp({
            run_id: 'run-1',
            run_name: 'LinkedIn Generation Benchmark',
            run_status: 'completed',
            comparable: true,
            comparability_notes: ['All selected methods ran across identical prompts.'],
            winner_declaration: null,
            method_summaries: [
              {
                method: 'standard_llm',
                completed_count: 1,
                failed_count: 0,
                unavailable_count: 0,
                providers: ['groq'],
                models: ['llama-3.1-8b-instant'],
                avg_latency_ms: 48,
                total_tokens: 130,
                estimated_cost_usd: null,
                metric_averages: { bleu: 0.25, rouge_l: 0.45, relevance: 0.8 },
                metric_sample_counts: { bleu: 1, rouge_l: 1, relevance: 1 },
                unavailable_metrics: {},
                human_review_count: reviews.length,
                human_review_averages: reviews.length > 0 ? { overall_quality: 5 } : {},
              },
              {
                method: 'rag_few_shot',
                completed_count: 1,
                failed_count: 0,
                unavailable_count: 0,
                providers: ['groq'],
                models: ['llama-3.1-8b-instant'],
                avg_latency_ms: 64,
                total_tokens: 215,
                estimated_cost_usd: null,
                metric_averages: { bleu: 0.35, rouge_l: 0.52, relevance: 0.9 },
                metric_sample_counts: { bleu: 1, rouge_l: 1, relevance: 1 },
                unavailable_metrics: {},
                human_review_count: 0,
                human_review_averages: {},
              },
            ],
            aligned_examples: [
              {
                evaluation_example_id: 'ex-1',
                prompt_text: 'Write about FastAPI pooling discipline',
                topic: 'FastAPI PostgreSQL',
                reference_post: 'Keep connection pools explicit.',
                outputs_by_method: {
                  standard_llm: runResultPayload.results[0],
                  rag_few_shot: runResultPayload.results[1],
                },
              },
            ],
          });
        }
        if (url.includes('/reviews') && method === 'GET') {
          return jsonResp({
            evaluation_result_id: 'res-std-1',
            count: reviews.length,
            dimension_averages: reviews.length > 0 ? { overall_quality: 5 } : {},
            reviews,
          });
        }
        if (url.includes('/reviews') && method === 'POST') {
          const rev = {
            id: 'rev-1',
            evaluation_result_id: 'res-std-1',
            evaluation_run_id: 'run-1',
            reviewer_user_id: MOCK_USER.id,
            relevance: 5,
            readability: 5,
            professional_tone: 5,
            engagement_potential: 5,
            originality: 5,
            overall_quality: 5,
            comment: 'Strong clarity',
            created_at: '2026-12-16T09:02:00Z',
          };
          reviews.push(rev);
          return jsonResp(rev, 201);
        }
        if (url.includes('/datasets')) return jsonResp({ items: [], total: 0, page: 1, page_size: 50 });
        if (url.includes('/rag/indexes')) return jsonResp([]);
        if (url.includes('/finetuning/adapters')) return jsonResp([]);

        return jsonResp({}, 404);
      }),
    );

    renderEvaluationPage();

    await waitFor(() => {
      expect(screen.getByText(/No verified, inference-ready adapter is registered/i)).toBeInTheDocument();
    });

    // Empty state appears cleanly before any run exists
    expect(screen.getByText(/No evaluation results available yet\./i)).toBeInTheDocument();
    expect(screen.getByText('BERTScore')).toBeInTheDocument();

    // Create manual evaluation dataset
    await user.type(screen.getByLabelText('Dataset Name'), 'Reliability Benchmark Set');
    await user.type(screen.getByLabelText('Initial Prompt'), 'Write about FastAPI pooling discipline');
    await user.click(screen.getByRole('button', { name: /Create Evaluation Dataset/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/Reliability Benchmark Set/i).length).toBeGreaterThan(0);
    });

    // Run evaluation & inspect comparison
    await user.click(screen.getByRole('button', { name: /Run Evaluation/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/Keep FastAPI async connection pools explicitly bounded\./i),
      ).toBeInTheDocument();
    });
    expect(
      screen.getByText(/Measure PostgreSQL p95 query latency alongside bounded async pools\./i),
    ).toBeInTheDocument();

    // Expand and submit a 1-5 human review
    const reviewButtons = screen.getAllByRole('button', { name: /Review \(1–5\)/i });
    const firstReviewButton = reviewButtons[0];
    expect(firstReviewButton).toBeDefined();
    if (firstReviewButton) {
      await user.click(firstReviewButton);
    }

    await user.type(screen.getByLabelText(/Reviewer Comment/i), 'Strong clarity');
    await user.click(screen.getByRole('button', { name: /Submit 1–5 Review/i }));

    await waitFor(() => {
      expect(screen.getByText(/Saved Reviews \(1\)/i)).toBeInTheDocument();
    });
  });
});
