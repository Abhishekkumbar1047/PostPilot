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
