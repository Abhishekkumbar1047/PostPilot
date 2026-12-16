export interface HealthResponse {
  status: 'ok' | 'degraded';
  app_name: string;
  version: string;
  environment: string;
  database: string;
  faiss_index_loaded: boolean;
  faiss_vector_count: number;
  local_lora_loaded: boolean;
  local_base_model: string;
  groq_configured: boolean;
  gemini_configured: boolean;
  timestamp: string;
}

export interface BackendCapabilityStatus {
  strategy: string;
  provider: string;
  model_name: string;
  available: boolean;
  mode: 'external_api' | 'local_inference';
  reason: string | null;
}

export interface ModelsStatusResponse {
  status: 'ok' | 'partial';
  embedding_model: string;
  faiss_index_path: string;
  faiss_index_exists: boolean;
  lora_adapter_path: string;
  lora_adapter_exists: boolean;
  backends: Record<string, BackendCapabilityStatus>;
}
