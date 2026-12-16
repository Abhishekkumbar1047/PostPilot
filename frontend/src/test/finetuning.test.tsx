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
  email: 'ft_user@postpilot.ai',
  full_name: 'FineTune Tester',
  is_active: true,
  is_verified: false,
  role: 'user',
  created_at: '2026-12-16T08:00:00Z',
  updated_at: '2026-12-16T08:00:00Z',
};

const CPU_CAPABILITIES = {
  python_version: '3.13.15',
  platform: 'Windows 11',
  cpu_count: 12,
  cpu_available: true,
  system_memory_gb: 16.0,
  pytorch_available: true,
  pytorch_version: '2.15.0+cpu',
  cuda_available: false,
  gpu_count: 0,
  gpu_name: null,
  gpu_memory_gb: null,
  dependencies: {
    transformers: { name: 'transformers', installed: true, version: '5.27.1', required_for: ['lora'] },
    peft: { name: 'peft', installed: false, version: null, required_for: ['lora'] },
    bitsandbytes: { name: 'bitsandbytes', installed: false, version: null, required_for: ['qlora'] },
  },
  lora_supported: false,
  qlora_supported: false,
  training_ready: false,
  allow_cpu_override: false,
  readiness_status: 'dependencies_missing',
  reasons: ['CUDA GPU is unavailable (CPU-only environment).', 'Optional fine-tuning packages not installed: peft.'],
  recommended_environment: 'NVIDIA CUDA host >= 8 GB VRAM.',
};

function makeDataset() {
  return {
    id: 'ds-ft-1',
    user_id: MOCK_USER.id,
    name: 'Creator Style Posts',
    original_filename: 'posts.csv',
    file_format: 'csv',
    file_size: 450,
    status: 'completed',
    total_records: 5,
    valid_records: 5,
    invalid_records: 0,
    duplicate_records: 0,
    processed_records: 5,
    batch_size: 100,
    processing_duration_ms: 12,
    can_reprocess: true,
    metadata: {},
    created_at: '2026-12-16T10:00:00Z',
    updated_at: '2026-12-16T10:00:00Z',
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

describe('Stage 9 LoRA / QLoRA Fine-Tuning UI Flows', () => {
  it('renders CPU-only readiness, prepares SFT splits, validates config & handles unsupported job launch honestly', async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/auth/me')) {
        return new Response(JSON.stringify(MOCK_USER), { status: 200 });
      }
      if (url.endsWith('/finetuning/capabilities')) {
        return new Response(JSON.stringify(CPU_CAPABILITIES), { status: 200 });
      }
      if (url.includes('/datasets?')) {
        return new Response(
          JSON.stringify({ items: [makeDataset()], total: 1, page: 1, page_size: 50 }),
          { status: 200 },
        );
      }
      if (url.endsWith('/finetuning/jobs') && (!init?.method || init.method === 'GET')) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.endsWith('/finetuning/adapters')) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.endsWith('/finetuning/datasets/prepare') && init?.method === 'POST') {
        return new Response(
          JSON.stringify({
            dataset_id: 'ds-ft-1',
            dataset_name: 'Creator Style Posts',
            total_source_records: 5,
            eligible_records: 5,
            excluded_records: 0,
            duplicates_removed: 0,
            train_count: 4,
            val_count: 1,
            val_ratio: 0.15,
            seed: 42,
            splits_persisted: true,
            preparation_status: 'ready',
            detail: 'Prepared 4 train and 1 validation SFT examples cleanly.',
            sample_examples: [
              {
                source_record_id: 'rec-1',
                source_dataset_id: 'ds-ft-1',
                source_row_number: 2,
                split: 'train',
                instruction: 'Write an original LinkedIn post.',
                input: 'Topic: FastAPI Concurrency',
                output: 'Keep async worker pools bounded cleanly.',
                original_excerpt: 'Keep async worker pools bounded cleanly.',
              },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/finetuning/config/validate') && init?.method === 'POST') {
        return new Response(
          JSON.stringify({
            valid_schema: true,
            compatible_with_current_hardware: false,
            method: 'qlora',
            normalized_config: { method: 'qlora' },
            warnings: [],
            errors: ['Current runtime does not support QLoRA execution (CUDA GPU unavailable).'],
            blocking_reason: 'Current runtime does not support QLoRA execution (CUDA GPU unavailable).',
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/finetuning/jobs') && init?.method === 'POST') {
        return new Response(
          JSON.stringify({
            detail: 'Current runtime environment is CPU-only; training requires an external GPU.',
            error_code: 'TRAINING_HARDWARE_UNAVAILABLE',
          }),
          { status: 503 },
        );
      }
      return new Response(JSON.stringify({ detail: 'Unexpected' }), { status: 500 });
    });
    vi.stubGlobal('fetch', fetchMock);

    renderAt('/fine-tuning');

    await waitFor(() =>
      expect(screen.getByText('CUDA Unavailable (CPU-Only)')).toBeInTheDocument(),
    );
    expect(screen.getByText('LoRA / QLoRA Fine-Tuning Studio')).toBeInTheDocument();
    expect(
      screen.getByText(/External GPU Environment Required for Training Execution/i),
    ).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /prepare & preview sft split/i }));
    await waitFor(() => expect(screen.getByText('Preparation Summary')).toBeInTheDocument());
    expect(screen.getByText('Topic: FastAPI Concurrency')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'QLoRA (4-bit)' }));
    await user.click(screen.getByRole('button', { name: /validate config/i }));
    await waitFor(() => expect(screen.getByText('Schema Valid / Hardware Blocked')).toBeInTheDocument());

    await user.click(screen.getByRole('button', { name: /start fine-tuning job/i }));
    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent(
        /Current runtime environment is CPU-only; training requires an external GPU/i,
      ),
    );
  });

  it('displays active jobs & verified adapters and integrates Local LoRA mode on GeneratorPage', async () => {
    let capturedBody: Record<string, unknown> = {};
    const readyAdapter = {
      id: 'adp-1',
      user_id: MOCK_USER.id,
      job_id: 'job-1',
      source_dataset_id: 'ds-ft-1',
      name: 'Engineering LoRA v1',
      method: 'lora',
      base_model: 'Qwen/Qwen2.5-3B-Instruct',
      status: 'ready',
      artifact_verified: true,
      config: {},
      compatibility: {},
      created_at: '2026-12-16T11:00:00Z',
      updated_at: '2026-12-16T11:00:00Z',
    };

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
        return new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 50 }), {
          status: 200,
        });
      }
      if (url.endsWith('/rag/indexes')) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.endsWith('/finetuning/adapters')) {
        return new Response(JSON.stringify([readyAdapter]), { status: 200 });
      }
      if (url.endsWith('/generate/single') && init?.method === 'POST') {
        capturedBody = JSON.parse(String(init.body ?? '{}')) as Record<string, unknown>;
        return new Response(
          JSON.stringify({
            generation_id: 'gen-lora-1',
            post_id: 'post-lora-1',
            topic: 'LoRA Adapter Deployment',
            target_audience: 'Software Developers',
            tone: 'professional',
            post_format: 'educational',
            length: 'medium',
            hook: 'Local LoRA keeps style weights self-contained.',
            content: 'Local LoRA keeps style weights self-contained.\n\nNo prompt few-shots needed.',
            edited_content: null,
            hashtags: ['#LoRA'],
            call_to_action: 'How do you manage adapters?',
            provider: 'local_peft',
            model: 'Qwen/Qwen2.5-3B-Instruct',
            character_count: 80,
            word_count: 11,
            is_saved: false,
            created_at: '2026-12-16T12:00:00Z',
            updated_at: '2026-12-16T12:00:00Z',
            generation_metadata: {
              latency_ms: 85,
              prompt_template_version: 'v1.0',
              fallback_used: false,
              generation_mode: 'local_lora',
              rag_enabled: false,
              adapter_id: 'adp-1',
              adapter_name: 'Engineering LoRA v1',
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
      expect(screen.getByRole('button', { name: 'Local LoRA' })).toBeInTheDocument(),
    );
    await user.click(screen.getByRole('button', { name: 'Local LoRA' }));

    await waitFor(() =>
      expect(screen.getByLabelText('Fine-Tuned Adapter')).toBeInTheDocument(),
    );
    await user.type(screen.getByLabelText('Topic'), 'LoRA Adapter Deployment');
    await user.click(screen.getByRole('button', { name: /generate post/i }));

    await waitFor(() =>
      expect(screen.getByText('Local Fine-Tuned (Engineering LoRA v1)')).toBeInTheDocument(),
    );
    expect(capturedBody.generation_mode).toBe('local_lora');
    expect(capturedBody.adapter_id).toBe('adp-1');
  });
});
