export type EvaluationApproach = 'standard_llm' | 'rag_few_shot' | 'local_lora';

export type EvaluationMetricName =
  | 'bleu'
  | 'rouge'
  | 'bert_score'
  | 'semantic_similarity'
  | 'relevance'
  | 'readability'
  | 'diversity'
  | 'performance';

export type EvaluationRunStatus =
  | 'queued'
  | 'running'
  | 'completed'
  | 'partially_completed'
  | 'failed'
  | 'cancelled';

export interface ModelEvaluationMetrics {
  approach: EvaluationApproach;
  label: string;
  bleu: number | null;
  rouge_1: number | null;
  rouge_2: number | null;
  rouge_l: number | null;
  bert_score: number | null;
  semantic_similarity: number | null;
  relevance: number | null;
  readability: number | null;
  diversity: number | null;
  generation_time_ms: number | null;
  token_usage: number | null;
  estimated_cost_usd: number | null;
}

export interface EvaluationSummaryResponse {
  total_sessions: number;
  total_feedback: number;
  models: ModelEvaluationMetrics[];
  updated_at: string | null;
}

export interface MethodCapabilityStatus {
  method: EvaluationApproach;
  label: string;
  available: boolean;
  status: 'available' | 'unavailable' | 'not_configured';
  reason: string | null;
  details: Record<string, unknown>;
}

export interface MetricCapabilityStatus {
  metric: EvaluationMetricName;
  label: string;
  available: boolean;
  requires_reference: boolean;
  status: 'available' | 'unavailable';
  reason: string | null;
  method_label: string;
  limitation: string;
}

export interface EvaluationCapabilitiesResponse {
  methods: MethodCapabilityStatus[];
  metrics: MetricCapabilityStatus[];
  max_examples_per_run: number;
  auto_model_download_enabled: boolean;
  cost_estimation_enabled: boolean;
}

export interface CreateEvaluationExampleItem {
  prompt_text: string;
  topic?: string | null;
  target_audience?: string;
  writing_tone?: string;
  post_format?: string;
  content_length?: 'short' | 'medium' | 'long';
  language?: string;
  keywords?: string[];
  reference_post?: string | null;
  reference_metadata?: Record<string, unknown>;
}

export interface CreateEvaluationDatasetRequest {
  name: string;
  description?: string | null;
  source_dataset_id?: string | null;
  examples?: CreateEvaluationExampleItem[];
  treat_stage7_content_as_reference?: boolean;
  split_seed?: number | null;
  split_ratio?: number | null;
}

export interface EvaluationExampleResponse {
  id: string;
  evaluation_dataset_id: string;
  source_dataset_id: string | null;
  source_record_id: string | null;
  source_row_number: number | null;
  prompt_text: string;
  topic: string;
  target_audience: string;
  writing_tone: string;
  post_format: string;
  content_length: string;
  language: string;
  keywords: string[];
  reference_post: string | null;
  has_reference: boolean;
  reference_metadata: Record<string, unknown>;
  eligible: boolean;
  exclusion_reason: string | null;
  created_at: string;
}

export interface EvaluationDatasetResponse {
  id: string;
  user_id: string;
  source_dataset_id: string | null;
  name: string;
  description: string | null;
  source_type: string;
  split_seed: number | null;
  split_ratio: number | null;
  total_examples: number;
  eligible_examples: number;
  excluded_examples: number;
  duplicates_removed: number;
  reference_count: number;
  has_references: boolean;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface EvaluationDatasetDetailResponse {
  dataset: EvaluationDatasetResponse;
  examples: EvaluationExampleResponse[];
}

export interface EvaluationDatasetDeleteResponse {
  dataset_id: string;
  deleted: boolean;
  detail: string;
}

export interface EvaluationConfigValidateRequest {
  evaluation_dataset_id: string;
  methods: EvaluationApproach[];
  metrics: EvaluationMetricName[];
  provider?: 'groq' | 'gemini' | null;
  rag_dataset_ids?: string[] | null;
  rag_top_k?: number | null;
  rag_similarity_threshold?: number | null;
  adapter_id?: string | null;
  sample_limit?: number;
}

export interface EvaluationConfigValidationResponse {
  valid: boolean;
  runnable_methods: EvaluationApproach[];
  blocked_methods: Record<string, string>;
  available_metrics: EvaluationMetricName[];
  unavailable_metrics: Record<string, string>;
  warnings: string[];
  errors: string[];
}

export interface CreateEvaluationRunRequest extends EvaluationConfigValidateRequest {
  run_name: string;
}

export interface EvaluationRunResponse {
  id: string;
  user_id: string;
  evaluation_dataset_id: string | null;
  run_name: string;
  status: EvaluationRunStatus | string;
  selected_methods: string[];
  selected_metrics: string[];
  config: Record<string, unknown>;
  examples_total: number;
  examples_processed: number;
  examples_succeeded: number;
  examples_failed: number;
  metrics_summary: Record<string, unknown>;
  provenance: Record<string, unknown>;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface EvaluationResultResponse {
  id: string;
  evaluation_run_id: string;
  evaluation_example_id: string | null;
  generation_run_id: string | null;
  method: string;
  provider: string | null;
  model_name: string | null;
  adapter_id: string | null;
  status: string;
  generated_content: string | null;
  hashtags: string[];
  metrics: Record<string, unknown>;
  latency_ms: number | null;
  retrieval_latency_ms: number | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
  estimated_cost_usd: number | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
}

export interface EvaluationRunResultsResponse {
  run: EvaluationRunResponse;
  results: EvaluationResultResponse[];
}

export interface MethodComparisonSummary {
  method: string;
  completed_count: number;
  failed_count: number;
  unavailable_count: number;
  providers: string[];
  models: string[];
  avg_latency_ms: number | null;
  total_tokens: number | null;
  estimated_cost_usd: number | null;
  metric_averages: Record<string, number | null>;
  metric_sample_counts: Record<string, number>;
  unavailable_metrics: Record<string, string>;
  human_review_count: number;
  human_review_averages: Record<string, number>;
}

export interface AlignedExampleComparison {
  evaluation_example_id: string | null;
  prompt_text: string | null;
  topic: string | null;
  reference_post: string | null;
  outputs_by_method: Record<string, EvaluationResultResponse>;
}

export interface CompareEvaluationResponse {
  run_id: string;
  run_name: string;
  run_status: string;
  comparable: boolean;
  comparability_notes: string[];
  winner_declaration: string | null;
  method_summaries: MethodComparisonSummary[];
  aligned_examples: AlignedExampleComparison[];
}

export interface CreateHumanReviewRequest {
  relevance: number;
  readability: number;
  professional_tone: number;
  engagement_potential: number;
  originality: number;
  overall_quality: number;
  comment?: string | null;
}

export interface HumanReviewResponse {
  id: string;
  evaluation_result_id: string;
  evaluation_run_id: string;
  reviewer_user_id: string;
  relevance: number;
  readability: number;
  professional_tone: number;
  engagement_potential: number;
  originality: number;
  overall_quality: number;
  comment: string | null;
  created_at: string;
}

export interface ResultReviewsResponse {
  evaluation_result_id: string;
  count: number;
  dimension_averages: Record<string, number>;
  reviews: HumanReviewResponse[];
}
