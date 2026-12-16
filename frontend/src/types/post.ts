export type PostType =
  | 'educational'
  | 'professional'
  | 'storytelling'
  | 'promotional'
  | 'thought_leadership'
  | 'personal_branding';

export type WritingTone =
  | 'professional'
  | 'friendly'
  | 'inspirational'
  | 'conversational'
  | 'persuasive';

export type ContentLength = 'short' | 'medium' | 'long';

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
