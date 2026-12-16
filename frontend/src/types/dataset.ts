export type DatasetSourceType = 'public_dataset' | 'synthetic' | 'user_sample';

export interface DatasetItem {
  id: string;
  name: string;
  source_type: DatasetSourceType;
  post_format: string;
  topic_category: string;
  record_count: number;
  status: 'indexed' | 'pending' | 'failed';
  created_at: string;
  preview_content: string;
}

export interface DatasetListResponse {
  items: DatasetItem[];
  total: number;
}

export interface LocalFilePreview {
  fileName: string;
  fileSizeBytes: number;
  fileType: 'csv' | 'json';
  rowCount: number;
  headers: string[];
  sampleRows: Array<Record<string, string>>;
}

export type Stage7DatasetStatus = 'completed' | 'partial_success' | 'failed';

export interface DatasetRowIssue {
  row_number: number;
  level: 'warning' | 'error';
  field: string;
  code: string;
  message: string;
}

export interface DatasetDuplicateGroup {
  content_hash: string;
  retained_row_number: number;
  duplicate_row_numbers: number[];
  count: number;
}

export interface DatasetNumericStats {
  count: number;
  min: number;
  max: number;
  avg: number;
}

export interface DatasetProcessingSummaryStats {
  total_rows: number;
  valid_rows: number;
  accepted_rows: number;
  rejected_rows: number;
  duplicate_rows: number;
  warning_count: number;
  error_count: number;
}

export interface DatasetProcessingMetadata {
  processed_at?: string;
  processing_duration_ms?: number;
  available_columns?: string[];
  normalized_columns?: string[];
  cleaning_operations?: Record<string, number>;
  missing_optional_fields?: number;
  topic_distribution?: Record<string, number> | null;
  tone_distribution?: Record<string, number> | null;
  audience_distribution?: Record<string, number> | null;
  date_range?: { min: string; max: string } | null;
  engagement_statistics?: Record<string, DatasetNumericStats> | null;
  summary?: DatasetProcessingSummaryStats;
  duplicate_groups?: DatasetDuplicateGroup[];
  issues?: DatasetRowIssue[];
}

export interface Stage7DatasetSummary {
  id: string;
  user_id: string;
  name: string;
  original_filename: string;
  file_format: 'csv' | 'json' | string;
  file_size: number;
  status: Stage7DatasetStatus | string;
  total_records: number;
  valid_records: number;
  invalid_records: number;
  duplicate_records: number;
  processed_records: number;
  batch_size: number;
  processing_duration_ms: number;
  can_reprocess: boolean;
  metadata: DatasetProcessingMetadata;
  created_at: string;
  updated_at: string;
}

export interface Stage7DatasetListResponse {
  items: Stage7DatasetSummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface Stage7DatasetRecord {
  id: string;
  dataset_id: string;
  content: string;
  original_content: string;
  content_hash: string;
  title?: string | null;
  hashtags: string[];
  topic?: string | null;
  tone?: string | null;
  audience?: string | null;
  engagement?: number | null;
  likes?: number | null;
  comments?: number | null;
  shares?: number | null;
  record_created_at?: string | null;
  source_row_number: number;
  extra_fields: Record<string, unknown>;
  created_at: string;
}

export interface Stage7DatasetRecordsResponse {
  dataset_id: string;
  items: Stage7DatasetRecord[];
  total: number;
  page: number;
  page_size: number;
}

export interface Stage7DatasetDeleteResponse {
  detail: string;
}
