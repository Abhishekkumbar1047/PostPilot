import type {
  AdapterDeleteResponse,
  ConfigValidationResponse,
  DatasetPreparationResponse,
  FineTunedAdapter,
  FineTuningJob,
  FineTuningMethod,
  HardwareCapabilitiesResponse,
  LoRAConfig,
  QLoRAConfig,
} from '../types/finetuning';
import { apiRequest } from './apiClient';

export const finetuningService = {
  getCapabilities(signal?: AbortSignal): Promise<HardwareCapabilitiesResponse> {
    return apiRequest<HardwareCapabilitiesResponse>('/finetuning/capabilities', {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  prepareDataset(
    payload: {
      dataset_id: string;
      val_ratio?: number;
      seed?: number;
      min_content_chars?: number;
      save_splits?: boolean;
    },
    signal?: AbortSignal,
  ): Promise<DatasetPreparationResponse> {
    return apiRequest<DatasetPreparationResponse>('/finetuning/datasets/prepare', {
      method: 'POST',
      body: payload,
      auth: true,
      signal,
      timeoutMs: 30_000,
    });
  },

  validateConfig(
    payload: {
      method: FineTuningMethod;
      lora_config: LoRAConfig;
      qlora_config?: QLoRAConfig;
    },
    signal?: AbortSignal,
  ): Promise<ConfigValidationResponse> {
    return apiRequest<ConfigValidationResponse>('/finetuning/config/validate', {
      method: 'POST',
      body: payload,
      auth: true,
      signal,
    });
  },

  createJob(
    payload: {
      job_name: string;
      dataset_id: string;
      method: FineTuningMethod;
      lora_config: LoRAConfig;
      qlora_config?: QLoRAConfig;
      val_ratio?: number;
    },
    signal?: AbortSignal,
  ): Promise<FineTuningJob> {
    return apiRequest<FineTuningJob>('/finetuning/jobs', {
      method: 'POST',
      body: payload,
      auth: true,
      signal,
      timeoutMs: 60_000,
    });
  },

  listJobs(signal?: AbortSignal): Promise<FineTuningJob[]> {
    return apiRequest<FineTuningJob[]>('/finetuning/jobs', {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  cancelJob(jobId: string, signal?: AbortSignal): Promise<FineTuningJob> {
    return apiRequest<FineTuningJob>(`/finetuning/jobs/${jobId}/cancel`, {
      method: 'POST',
      auth: true,
      signal,
    });
  },

  listAdapters(signal?: AbortSignal): Promise<FineTunedAdapter[]> {
    return apiRequest<FineTunedAdapter[]>('/finetuning/adapters', {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  deleteAdapter(adapterId: string, signal?: AbortSignal): Promise<AdapterDeleteResponse> {
    return apiRequest<AdapterDeleteResponse>(`/finetuning/adapters/${adapterId}`, {
      method: 'DELETE',
      auth: true,
      signal,
    });
  },
};
