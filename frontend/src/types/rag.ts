export type DatasetIndexStatus = 'not_indexed' | 'indexing' | 'indexed' | 'failed';

export interface DatasetIndexResponse {
  dataset_id: string;
  status: DatasetIndexStatus | string;
  embedding_model: string;
  embedding_dimension: number;
  vector_count: number;
  indexed_records: number;
  skipped_records: number;
  similarity_metric: string;
  index_type: string;
  last_indexed_at?: string | null;
  last_error?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface DatasetIndexDeleteResponse {
  dataset_id: string;
  deleted: boolean;
  detail: string;
}

export interface RAGRetrieveRequest {
  topic: string;
  description?: string;
  target_audience: string;
  tone?: string;
  post_format?: string;
  keywords: string[];
  dataset_ids?: string[];
  top_k?: number;
  similarity_threshold?: number;
  max_examples?: number;
}

export interface RetrievedExampleProvenance {
  record_id: string;
  dataset_id: string;
  dataset_name: string;
  source_row_number: number;
  rank_position: number;
  similarity_score: number;
  combined_score: number;
  topic?: string | null;
  tone?: string | null;
  audience?: string | null;
  hashtags: string[];
  engagement?: number | null;
  excerpt: string;
  content?: string | null;
}

export interface RetrievalSummary {
  query_text: string;
  embedding_model: string;
  embedding_dimension: number;
  similarity_metric: string;
  similarity_threshold: number;
  top_k: number;
  searched_dataset_ids: string[];
  candidate_count: number;
  filtered_count: number;
  selected_count: number;
  context_char_count: number;
  retrieval_latency_ms: number;
  status: 'success' | 'no_relevant_examples';
}

export interface RAGRetrieveResponse {
  summary: RetrievalSummary;
  examples: RetrievedExampleProvenance[];
  context_preview?: string | null;
}
