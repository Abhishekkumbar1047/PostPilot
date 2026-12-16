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
  email: 'dataset_owner@postpilot.ai',
  full_name: 'Dataset Owner',
  is_active: true,
  is_verified: false,
  role: 'user',
  created_at: '2026-12-16T08:00:00Z',
  updated_at: '2026-12-16T08:00:00Z',
};

function makeDatasetSummary(overrides: Record<string, unknown> = {}) {
  return {
    id: 'ds-101',
    user_id: MOCK_USER.id,
    name: 'Q4 Engineering Posts',
    original_filename: 'posts.csv',
    file_format: 'csv',
    file_size: 420,
    status: 'partial_success',
    total_records: 4,
    valid_records: 3,
    invalid_records: 1,
    duplicate_records: 1,
    processed_records: 2,
    batch_size: 100,
    processing_duration_ms: 14,
    can_reprocess: true,
    metadata: {
      available_columns: ['post_content', 'topic'],
      normalized_columns: ['content', 'topic'],
      cleaning_operations: { extra_whitespace_collapsed: 1 },
      missing_optional_fields: 10,
      topic_distribution: { Engineering: 2 },
      date_range: null,
      engagement_statistics: null,
      issues: [
        {
          row_number: 4,
          level: 'error',
          field: 'content',
          code: 'MISSING_CONTENT',
          message: 'Record is missing usable post content text.',
        },
      ],
    },
    created_at: '2026-12-16T10:00:00Z',
    updated_at: '2026-12-16T10:00:00Z',
    ...overrides,
  };
}

function renderDatasetsPage() {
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
          <MemoryRouter initialEntries={['/datasets']}>
            <AppRoutes />
          </MemoryRouter>
        </AuthProvider>
      </ToastProvider>
    </ErrorBoundary>,
  );
}

describe('Stage 7 Dataset Management Integration', () => {
  it('supports file validation, CSV upload, summary report, record preview, reprocess & delete', async () => {
    const user = userEvent.setup({ applyAccept: false });
    let datasetList = [] as Array<Record<string, unknown>>;

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith('/auth/me')) {
          return new Response(JSON.stringify(MOCK_USER), { status: 200 });
        }
        if (url.includes('/datasets/upload')) {
          const created = makeDatasetSummary();
          datasetList = [created];
          return new Response(JSON.stringify(created), { status: 201 });
        }
        if (url.endsWith('/datasets/ds-101/reprocess')) {
          const updated = makeDatasetSummary({
            status: 'completed',
            processing_duration_ms: 9,
          });
          datasetList = [updated];
          return new Response(JSON.stringify(updated), { status: 200 });
        }
        if (url.includes('/datasets/ds-101/records')) {
          return new Response(
            JSON.stringify({
              dataset_id: 'ds-101',
              items: [
                {
                  id: 'rec-1',
                  dataset_id: 'ds-101',
                  content: 'Cleaned engineering post.',
                  original_content: '  Cleaned   engineering post. ',
                  content_hash: 'abc123',
                  hashtags: ['#Engineering'],
                  topic: 'Engineering',
                  likes: 15,
                  source_row_number: 2,
                  extra_fields: {},
                  created_at: '2026-12-16T10:00:00Z',
                },
              ],
              total: 1,
              page: 1,
              page_size: 10,
            }),
            { status: 200 },
          );
        }
        if (url.endsWith('/datasets/ds-101') && init?.method === 'DELETE') {
          datasetList = [];
          return new Response(JSON.stringify({ detail: 'Dataset deleted successfully.' }), {
            status: 200,
          });
        }
        if (url.endsWith('/datasets/ds-101')) {
          return new Response(JSON.stringify(datasetList[0] ?? makeDatasetSummary()), {
            status: 200,
          });
        }
        if (url.includes('/datasets')) {
          return new Response(
            JSON.stringify({
              items: datasetList,
              total: datasetList.length,
              page: 1,
              page_size: 10,
            }),
            { status: 200 },
          );
        }
        return new Response(JSON.stringify({ detail: 'Not Found', error_code: 'HTTP_404' }), {
          status: 404,
        });
      }),
    );

    renderDatasetsPage();
    await waitFor(() => {
      expect(screen.getByText(/No dataset records available yet/i)).toBeInTheDocument();
    });

    const fileInput = screen.getByLabelText(/Select dataset file/i);

    // Unsupported format blocked cleanly
    const badFile = new File(['binary'], 'malware.exe', { type: 'application/octet-stream' });
    await user.upload(fileInput, badFile);
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(
        /Only \.csv and \.json dataset files are supported/i,
      );
    });

    // Oversized file (>10 MB) blocked cleanly without reading entire payload
    const largeFile = new File(['content'], 'huge.csv', { type: 'text/csv' });
    Object.defineProperty(largeFile, 'size', { value: 11 * 1024 * 1024 });
    await user.upload(fileInput, largeFile);
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/exceeds the 10 MB maximum upload size/i);
    });

    // Valid CSV preview + upload
    const csvFile = new File(
      ['post_content,topic\nCleaned engineering post.,Engineering'],
      'posts.csv',
      { type: 'text/csv' },
    );
    await user.upload(fileInput, csvFile);
    await waitFor(() => {
      expect(screen.getByText('posts.csv')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /Upload & Process/i }));
    await waitFor(() => {
      expect(screen.getByText(/Processing Report: Q4 Engineering Posts/i)).toBeInTheDocument();
    });
    expect(screen.getByText('Cleaned engineering post.')).toBeInTheDocument();
    expect(screen.getByText(/MISSING_CONTENT/i)).toBeInTheDocument();

    // Reprocess dataset
    await user.click(screen.getByRole('button', { name: /Reprocess/i }));
    await waitFor(() => {
      expect(screen.getAllByText('completed').length).toBeGreaterThanOrEqual(1);
    });

    // Delete confirmation flow
    await user.click(screen.getByRole('button', { name: /Delete Q4 Engineering Posts/i }));
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /^Delete Dataset$/i }));

    await waitFor(() => {
      expect(screen.getByText(/No dataset records available yet/i)).toBeInTheDocument();
    });
  });

  it('handles JSON upload and API timeout/network errors cleanly', async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/auth/me')) {
          return new Response(JSON.stringify(MOCK_USER), { status: 200 });
        }
        if (url.includes('/datasets/upload')) {
          throw new TypeError('Network unreachable');
        }
        if (url.includes('/datasets')) {
          return new Response(
            JSON.stringify({ items: [], total: 0, page: 1, page_size: 10 }),
            { status: 200 },
          );
        }
        return new Response(JSON.stringify({ detail: 'Not Found', error_code: 'HTTP_404' }), {
          status: 404,
        });
      }),
    );

    renderDatasetsPage();
    await waitFor(() => {
      expect(screen.getByText(/No dataset records available yet/i)).toBeInTheDocument();
    });

    const jsonFile = new File(
      [JSON.stringify({ records: [{ content: 'Valid JSON post', topic: 'Testing' }] })],
      'posts.json',
      { type: 'application/json' },
    );
    await user.upload(screen.getByLabelText(/Select dataset file/i), jsonFile);
    await waitFor(() => {
      expect(screen.getByText('posts.json')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /Upload & Process/i }));
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Unable to reach the PostPilot backend API/i);
    });
  });
});
