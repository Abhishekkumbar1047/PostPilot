import type { RetrievalSummary, RetrievedExampleProvenance } from './rag';

export type PostFormat =
  | 'standard'
  | 'storytelling'
  | 'educational'
  | 'list_based'
  | 'thought_leadership'
  | 'problem_solution'
  | 'personal_experience'
  | 'announcement';

export type PostType = PostFormat | 'professional' | 'promotional' | 'personal_branding';

export type WritingTone =
  | 'professional'
  | 'conversational'
  | 'inspirational'
  | 'educational'
  | 'thought_leadership'
  | 'friendly'
  | 'storytelling'
  | 'persuasive';

export type ContentLength = 'short' | 'medium' | 'long';
export type AIProviderName = 'groq' | 'gemini';
export type AIProviderSelection = 'auto' | AIProviderName;
export type GenerationMode = 'standard' | 'rag_few_shot' | 'local_lora';

export interface Stage6GenerateRequest {
  topic: string;
  description?: string;
  target_audience: string;
  tone: WritingTone;
  post_format: PostFormat;
  length: ContentLength;
  keywords: string[];
  call_to_action?: string;
  provider?: AIProviderName;
  include_hashtags: boolean;
  include_emojis: boolean;
  generation_mode?: GenerationMode;
  dataset_ids?: string[];
  retrieval_top_k?: number;
  similarity_threshold?: number;
  adapter_id?: string;
}

export interface Stage6UpdatePostRequest {
  edited_content?: string;
  hashtags?: string[];
  is_saved?: boolean;
  expected_updated_at?: string;
}

export type PostSortBy = 'newest' | 'oldest' | 'recently_updated';

export interface PostHistoryQueryParams {
  search?: string;
  tone?: string;
  post_format?: string;
  provider?: string;
  generation_mode?: string;
  is_saved?: boolean;
  date_from?: string;
  date_to?: string;
  sort_by?: PostSortBy;
  page?: number;
  page_size?: number;
}

export interface Stage11PaginatedPostsResponse {
  items: Stage6GeneratedPost[];
  total: number;
  page: number;
  page_size: number;
  has_next: boolean;
  has_prev: boolean;
}

export interface DeletePostResponse {
  post_id: string;
  deleted: boolean;
  detail: string;
}

export interface Stage6GenerationMetadata {
  latency_ms: number;
  prompt_tokens?: number | null;
  completion_tokens?: number | null;
  prompt_template_version: string;
  fallback_used: boolean;
  requested_provider?: string | null;
  generation_mode?: GenerationMode | string;
  rag_enabled?: boolean;
  retrieval_summary?: RetrievalSummary | null;
  retrieved_examples?: RetrievedExampleProvenance[];
  adapter_id?: string | null;
  adapter_name?: string | null;
}

export interface Stage6GeneratedPost {
  generation_id: string;
  post_id: string;
  topic: string;
  description?: string | null;
  target_audience: string;
  tone: WritingTone | string;
  post_format: PostFormat | string;
  length: ContentLength | string;
  hook?: string | null;
  content: string;
  edited_content?: string | null;
  hashtags: string[];
  call_to_action?: string | null;
  provider: string;
  model: string;
  character_count: number;
  word_count: number;
  is_saved: boolean;
  created_at: string;
  updated_at: string;
  generation_metadata: Stage6GenerationMetadata;
}

// Legacy/Stage 11 list types retained for HistoryPage & DashboardPage boundaries
export interface GeneratePostRequest {
  topic: string;
  post_type: PostType;
  writing_tone: WritingTone;
  target_audience: string;
  content_length: ContentLength;
  include_emojis: boolean;
  include_hashtags: boolean;
  additional_instructions?: string;
  strategy?: 'rag_groq' | 'rag_gemini' | 'local_lora';
}

export interface GeneratedPostRecord {
  id: string;
  topic: string;
  post_type: PostType;
  writing_tone: WritingTone;
  content: string;
  edited_content?: string | null;
  hashtags: string[];
  character_count: number;
  word_count: number;
  strategy: string;
  is_favorite: boolean;
  created_at: string;
}

export interface PaginatedPostsResponse {
  items: GeneratedPostRecord[];
  total: number;
  page: number;
  page_size: number;
}
