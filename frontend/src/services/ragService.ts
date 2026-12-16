import type {
  DatasetIndexDeleteResponse,
  DatasetIndexResponse,
  RAGRetrieveRequest,
  RAGRetrieveResponse,
} from '../types/rag';
import { apiRequest } from './apiClient';

export const ragService = {
  listIndexes(signal?: AbortSignal): Promise<DatasetIndexResponse[]> {
    return apiRequest<DatasetIndexResponse[]>('/rag/indexes', {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  getDatasetIndexStatus(datasetId: string, signal?: AbortSignal): Promise<DatasetIndexResponse> {
    return apiRequest<DatasetIndexResponse>(`/rag/datasets/${datasetId}/index`, {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  buildDatasetIndex(datasetId: string, signal?: AbortSignal): Promise<DatasetIndexResponse> {
    return apiRequest<DatasetIndexResponse>(`/rag/datasets/${datasetId}/index`, {
      method: 'POST',
      auth: true,
      signal,
      timeoutMs: 120_000,
    });
  },

  deleteDatasetIndex(
    datasetId: string,
    signal?: AbortSignal,
  ): Promise<DatasetIndexDeleteResponse> {
    return apiRequest<DatasetIndexDeleteResponse>(`/rag/datasets/${datasetId}/index`, {
      method: 'DELETE',
      auth: true,
      signal,
    });
  },

  retrievePreview(
    payload: RAGRetrieveRequest,
    signal?: AbortSignal,
  ): Promise<RAGRetrieveResponse> {
    return apiRequest<RAGRetrieveResponse>('/rag/retrieve', {
      method: 'POST',
      body: payload,
      auth: true,
      signal,
      timeoutMs: 30_000,
    });
  },
};
