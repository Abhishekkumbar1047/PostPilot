import type { DatasetListResponse } from '../types/dataset';
import type { EvaluationSummaryResponse } from '../types/evaluation';
import type {
  GeneratedPostRecord,
  GeneratePostRequest,
  PaginatedPostsResponse,
} from '../types/post';
import { apiRequest } from './apiClient';

/**
 * Typed integration points for Stages 5–10 backend modules.
 * These routes are not yet implemented on the Stage 1–3 backend and will
 * throw `ApiClientError` (404/503/NETWORK_ERROR) until those stages land.
 */
export const generateService = {
  generatePost(payload: GeneratePostRequest): Promise<GeneratedPostRecord> {
    return apiRequest<GeneratedPostRecord>('/generate/single', {
      method: 'POST',
      body: payload,
      auth: true,
    });
  },
};

export const postsService = {
  listPosts(
    params?: {
      search?: string;
      post_type?: string;
      favorite_only?: boolean;
      page?: number;
      page_size?: number;
    },
    signal?: AbortSignal,
  ): Promise<PaginatedPostsResponse> {
    const query = new URLSearchParams();
    if (params?.search) query.set('search', params.search);
    if (params?.post_type && params.post_type !== 'all') query.set('post_type', params.post_type);
    if (params?.favorite_only) query.set('is_saved', 'true');
    if (params?.page) query.set('page', String(params.page));
    if (params?.page_size) query.set('page_size', String(params.page_size));
    const qs = query.toString();
    return apiRequest<PaginatedPostsResponse>(`/posts${qs ? `?${qs}` : ''}`, {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  updatePost(
    postId: string,
    payload: { edited_content?: string; is_saved?: boolean },
  ): Promise<GeneratedPostRecord> {
    return apiRequest<GeneratedPostRecord>(`/posts/${postId}`, {
      method: 'PATCH',
      body: payload,
      auth: true,
    });
  },

  deletePost(postId: string): Promise<void> {
    return apiRequest<void>(`/posts/${postId}`, {
      method: 'DELETE',
      auth: true,
    });
  },
};

export const datasetService = {
  listDatasets(search?: string, signal?: AbortSignal): Promise<DatasetListResponse> {
    const qs = search ? `?search=${encodeURIComponent(search)}` : '';
    return apiRequest<DatasetListResponse>(`/exemplars${qs}`, {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  uploadDataset(file: File): Promise<{ id: string; status: string }> {
    const formData = new FormData();
    formData.append('file', file);
    return apiRequest<{ id: string; status: string }>('/exemplars/upload', {
      method: 'POST',
      body: formData,
      auth: true,
    });
  },
};

export const evaluationService = {
  getSummary(signal?: AbortSignal): Promise<EvaluationSummaryResponse> {
    return apiRequest<EvaluationSummaryResponse>('/evaluations/summary', {
      method: 'GET',
      auth: true,
      signal,
    });
  },
};
