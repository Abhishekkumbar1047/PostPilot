import type {
  AIProviderName,
  Stage6GeneratedPost,
  Stage6GenerateRequest,
  Stage6UpdatePostRequest,
} from '../types/post';
import { apiRequest } from './apiClient';

export const generationService = {
  generateSingle(
    payload: Stage6GenerateRequest,
    signal?: AbortSignal,
  ): Promise<Stage6GeneratedPost> {
    return apiRequest<Stage6GeneratedPost>('/generate/single', {
      method: 'POST',
      body: payload,
      auth: true,
      signal,
      timeoutMs: 35_000,
    });
  },

  regeneratePost(
    generationId: string,
    provider?: AIProviderName,
    signal?: AbortSignal,
  ): Promise<Stage6GeneratedPost> {
    return apiRequest<Stage6GeneratedPost>(`/generate/${generationId}/regenerate`, {
      method: 'POST',
      body: provider ? { provider } : {},
      auth: true,
      signal,
      timeoutMs: 35_000,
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
};
