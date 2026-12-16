import type {
  Stage7DatasetDeleteResponse,
  Stage7DatasetListResponse,
  Stage7DatasetRecordsResponse,
  Stage7DatasetSummary,
} from '../types/dataset';
import { apiRequest } from './apiClient';

export const datasetsApiService = {
  uploadDataset(
    file: File,
    name?: string,
    signal?: AbortSignal,
  ): Promise<Stage7DatasetSummary> {
    const formData = new FormData();
    formData.append('file', file);
    if (name && name.trim()) {
      formData.append('name', name.trim());
    }
    return apiRequest<Stage7DatasetSummary>('/datasets/upload', {
      method: 'POST',
      body: formData,
      auth: true,
      signal,
      timeoutMs: 60_000,
    });
  },

  listDatasets(
    params?: {
      page?: number;
      page_size?: number;
      sort_by?: 'created_at' | 'name' | 'total_records';
      sort_order?: 'asc' | 'desc';
      status?: string;
      search?: string;
    },
    signal?: AbortSignal,
  ): Promise<Stage7DatasetListResponse> {
    const query = new URLSearchParams();
    if (params?.page) query.set('page', String(params.page));
    if (params?.page_size) query.set('page_size', String(params.page_size));
    if (params?.sort_by) query.set('sort_by', params.sort_by);
    if (params?.sort_order) query.set('sort_order', params.sort_order);
    if (params?.status && params.status !== 'all') query.set('status', params.status);
    if (params?.search && params.search.trim()) query.set('search', params.search.trim());
    const qs = query.toString();

    return apiRequest<Stage7DatasetListResponse>(`/datasets${qs ? `?${qs}` : ''}`, {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  getDatasetDetails(
    datasetId: string,
    signal?: AbortSignal,
  ): Promise<Stage7DatasetSummary> {
    return apiRequest<Stage7DatasetSummary>(`/datasets/${datasetId}`, {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  getDatasetRecords(
    datasetId: string,
    params?: { page?: number; page_size?: number },
    signal?: AbortSignal,
  ): Promise<Stage7DatasetRecordsResponse> {
    const query = new URLSearchParams();
    if (params?.page) query.set('page', String(params.page));
    if (params?.page_size) query.set('page_size', String(params.page_size));
    const qs = query.toString();
    return apiRequest<Stage7DatasetRecordsResponse>(
      `/datasets/${datasetId}/records${qs ? `?${qs}` : ''}`,
      {
        method: 'GET',
        auth: true,
        signal,
      },
    );
  },

  reprocessDataset(
    datasetId: string,
    signal?: AbortSignal,
  ): Promise<Stage7DatasetSummary> {
    return apiRequest<Stage7DatasetSummary>(`/datasets/${datasetId}/reprocess`, {
      method: 'POST',
      auth: true,
      signal,
      timeoutMs: 60_000,
    });
  },

  deleteDataset(
    datasetId: string,
    signal?: AbortSignal,
  ): Promise<Stage7DatasetDeleteResponse> {
    return apiRequest<Stage7DatasetDeleteResponse>(`/datasets/${datasetId}`, {
      method: 'DELETE',
      auth: true,
      signal,
    });
  },
};
