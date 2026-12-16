export type FineTuningMethod = 'lora' | 'qlora';
export type QuantizationType = 'nf4' | 'fp4';
export type ComputeDtype = 'bfloat16' | 'float16';

export interface DependencyStatus {
  name: string;
  installed: boolean;
  version?: string | null;
  required_for: string[];
}

export interface HardwareCapabilitiesResponse {
  python_version: string;
  platform: string;
  cpu_count: number;
  cpu_available: boolean;
  system_memory_gb?: number | null;
  pytorch_available: boolean;
  pytorch_version?: string | null;
  cuda_available: boolean;
  gpu_count: number;
  gpu_name?: string | null;
  gpu_memory_gb?: number | null;
  dependencies: Record<string, DependencyStatus>;
  lora_supported: boolean;
  qlora_supported: boolean;
  training_ready: boolean;
  allow_cpu_override: boolean;
  readiness_status:
    | 'training_ready'
    | 'cpu_only_environment'
    | 'cuda_unavailable'
    | 'dependencies_missing'
    | 'insufficient_gpu_memory'
    | 'unsupported_quantization';
  reasons: string[];
  recommended_environment: string;
}

export interface LoRAConfig {
  base_model: string;
  r: number;
  lora_alpha: number;
  lora_dropout: number;
  target_modules: string[];
  learning_rate: number;
  batch_size: number;
  gradient_accumulation_steps: number;
  epochs: number;
  max_seq_length: number;
  warmup_ratio: number;
  weight_decay: number;
  seed: number;
}

export interface QLoRAConfig {
  load_in_4bit: boolean;
  bnb_4bit_quant_type: QuantizationType;
  bnb_4bit_use_double_quant: boolean;
  bnb_4bit_compute_dtype: ComputeDtype;
}

export interface ConfigValidationResponse {
  valid_schema: boolean;
  compatible_with_current_hardware: boolean;
  method: FineTuningMethod;
  normalized_config: Record<string, unknown>;
  warnings: string[];
  errors: string[];
  blocking_reason?: string | null;
}

export interface PreparedSFTExamplePreview {
  source_record_id: string;
  source_dataset_id: string;
  source_row_number: number;
  split: 'train' | 'val';
  instruction: string;
  input: string;
  output: string;
  original_excerpt: string;
}

export interface DatasetPreparationResponse {
  dataset_id: string;
  dataset_name: string;
  total_source_records: number;
  eligible_records: number;
  excluded_records: number;
  duplicates_removed: number;
  train_count: number;
  val_count: number;
  val_ratio: number;
  seed: number;
  splits_persisted: boolean;
  preparation_status: 'ready' | 'insufficient_examples';
  detail: string;
  sample_examples: PreparedSFTExamplePreview[];
}

export interface FineTuningJob {
  id: string;
  user_id: string;
  source_dataset_id?: string | null;
  job_name: string;
  method: FineTuningMethod | string;
  base_model: string;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled' | string;
  dataset_stats: Record<string, unknown>;
  config: Record<string, unknown>;
  hardware_snapshot: Record<string, unknown>;
  metrics?: Record<string, unknown> | null;
  error_code?: string | null;
  error_message?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  cancelled_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface FineTunedAdapter {
  id: string;
  user_id: string;
  job_id?: string | null;
  source_dataset_id?: string | null;
  name: string;
  method: FineTuningMethod | string;
  base_model: string;
  status: 'training' | 'ready' | 'failed' | 'deleted' | string;
  artifact_verified: boolean;
  config: Record<string, unknown>;
  compatibility: Record<string, unknown>;
  training_metrics?: Record<string, unknown> | null;
  error_message?: string | null;
  completed_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AdapterDeleteResponse {
  adapter_id: string;
  deleted: boolean;
  detail: string;
}
