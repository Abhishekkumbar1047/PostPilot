import type { ContentLength, GenerationMode, PostFormat, Stage6GeneratedPost, WritingTone } from './post';

export type PreferenceProviderChoice = 'auto' | 'groq' | 'gemini';

export interface UpdateUserProfileRequest {
  full_name: string;
}

export interface UserPreferences {
  default_tone: WritingTone;
  default_post_format: PostFormat;
  default_length: ContentLength;
  default_audience: string;
  default_provider: PreferenceProviderChoice;
  default_generation_mode: GenerationMode;
  default_call_to_action: string | null;
  default_keywords: string[];
  include_hashtags: boolean;
  include_emojis: boolean;
  updated_at?: string;
}

export type UpdateUserPreferencesRequest = Partial<Omit<UserPreferences, 'updated_at'>>;

export interface UserActivityItem {
  id: string;
  event_type: string;
  resource_type: string | null;
  resource_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface DashboardSummary {
  total_posts: number;
  posts_this_week: number;
  posts_this_month: number;
  total_favorites: number;
  most_used_tone: string | null;
  most_used_format: string | null;
  mode_breakdown: Record<string, number>;
  provider_breakdown: Record<string, number>;
  datasets_count: number;
  evaluation_runs_count: number;
  recent_posts: Stage6GeneratedPost[];
}

export interface DashboardActivityResponse {
  items: UserActivityItem[];
  total: number;
}
