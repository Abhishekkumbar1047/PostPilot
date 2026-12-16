export type EvaluationApproach = 'standard_llm' | 'rag_few_shot' | 'local_lora';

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
