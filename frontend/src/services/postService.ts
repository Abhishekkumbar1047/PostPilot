import type {
  DeletePostResponse,
  PostHistoryQueryParams,
  Stage11PaginatedPostsResponse,
  Stage6GeneratedPost,
  Stage6UpdatePostRequest,
} from '../types/post';
import { apiRequest } from './apiClient';

export const postApiService = {
  listHistory(
    params?: PostHistoryQueryParams,
    signal?: AbortSignal,
  ): Promise<Stage11PaginatedPostsResponse> {
    const query = new URLSearchParams();
    if (params?.search?.trim()) query.set('search', params.search.trim());
    if (params?.tone && params.tone !== 'all') query.set('tone', params.tone);
    if (params?.post_format && params.post_format !== 'all') {
      query.set('post_format', params.post_format);
    }
    if (params?.provider && params.provider !== 'all') query.set('provider', params.provider);
    if (params?.generation_mode && params.generation_mode !== 'all') {
      query.set('generation_mode', params.generation_mode);
    }
    if (params?.is_saved !== undefined) query.set('is_saved', String(params.is_saved));
    if (params?.date_from) query.set('date_from', params.date_from);
    if (params?.date_to) query.set('date_to', params.date_to);
    if (params?.sort_by) query.set('sort_by', params.sort_by);
    if (params?.page) query.set('page', String(params.page));
    if (params?.page_size) query.set('page_size', String(params.page_size));
    const qs = query.toString();

    return apiRequest<Stage11PaginatedPostsResponse>(`/posts/history${qs ? `?${qs}` : ''}`, {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  getPost(postId: string, signal?: AbortSignal): Promise<Stage6GeneratedPost> {
    return apiRequest<Stage6GeneratedPost>(`/posts/${postId}`, {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  updatePost(
    postId: string,
    payload: Stage6UpdatePostRequest,
    signal?: AbortSignal,
  ): Promise<Stage6GeneratedPost> {
    return apiRequest<Stage6GeneratedPost>(`/posts/${postId}`, {
      method: 'PATCH',
      body: payload,
      auth: true,
      signal,
    });
  },

  favoritePost(postId: string, signal?: AbortSignal): Promise<Stage6GeneratedPost> {
    return apiRequest<Stage6GeneratedPost>(`/posts/${postId}/favorite`, {
      method: 'POST',
      auth: true,
      signal,
    });
  },

  unfavoritePost(postId: string, signal?: AbortSignal): Promise<Stage6GeneratedPost> {
    return apiRequest<Stage6GeneratedPost>(`/posts/${postId}/favorite`, {
      method: 'DELETE',
      auth: true,
      signal,
    });
  },

  deletePost(postId: string, signal?: AbortSignal): Promise<DeletePostResponse> {
    return apiRequest<DeletePostResponse>(`/posts/${postId}`, {
      method: 'DELETE',
      auth: true,
      signal,
    });
  },
};
