import type {
  CompareEvaluationResponse,
  CreateEvaluationDatasetRequest,
  CreateEvaluationExampleItem,
  CreateEvaluationRunRequest,
  CreateHumanReviewRequest,
  EvaluationApproach,
  EvaluationCapabilitiesResponse,
  EvaluationConfigValidateRequest,
  EvaluationConfigValidationResponse,
  EvaluationDatasetDeleteResponse,
  EvaluationDatasetDetailResponse,
  EvaluationDatasetResponse,
  EvaluationExampleResponse,
  EvaluationRunResponse,
  EvaluationRunResultsResponse,
  HumanReviewResponse,
  ResultReviewsResponse,
} from '../types/evaluation';
import { apiRequest } from './apiClient';

export const evaluationApiService = {
  getCapabilities(signal?: AbortSignal): Promise<EvaluationCapabilitiesResponse> {
    return apiRequest<EvaluationCapabilitiesResponse>('/evaluations/capabilities', {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  createDataset(
    payload: CreateEvaluationDatasetRequest,
    signal?: AbortSignal,
  ): Promise<EvaluationDatasetDetailResponse> {
    return apiRequest<EvaluationDatasetDetailResponse>('/evaluations/datasets', {
      method: 'POST',
      body: payload,
      auth: true,
      signal,
    });
  },

  listDatasets(signal?: AbortSignal): Promise<EvaluationDatasetResponse[]> {
    return apiRequest<EvaluationDatasetResponse[]>('/evaluations/datasets', {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  getDataset(datasetId: string, signal?: AbortSignal): Promise<EvaluationDatasetDetailResponse> {
    return apiRequest<EvaluationDatasetDetailResponse>(`/evaluations/datasets/${datasetId}`, {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  addExamples(
    datasetId: string,
    examples: CreateEvaluationExampleItem[],
    signal?: AbortSignal,
  ): Promise<EvaluationDatasetDetailResponse> {
    return apiRequest<EvaluationDatasetDetailResponse>(
      `/evaluations/datasets/${datasetId}/examples`,
      {
        method: 'POST',
        body: { examples },
        auth: true,
        signal,
      },
    );
  },

  listExamples(datasetId: string, signal?: AbortSignal): Promise<EvaluationExampleResponse[]> {
    return apiRequest<EvaluationExampleResponse[]>(
      `/evaluations/datasets/${datasetId}/examples`,
      {
        method: 'GET',
        auth: true,
        signal,
      },
    );
  },

  deleteDataset(
    datasetId: string,
    signal?: AbortSignal,
  ): Promise<EvaluationDatasetDeleteResponse> {
    return apiRequest<EvaluationDatasetDeleteResponse>(`/evaluations/datasets/${datasetId}`, {
      method: 'DELETE',
      auth: true,
      signal,
    });
  },

  validateConfig(
    payload: EvaluationConfigValidateRequest,
    signal?: AbortSignal,
  ): Promise<EvaluationConfigValidationResponse> {
    return apiRequest<EvaluationConfigValidationResponse>('/evaluations/config/validate', {
      method: 'POST',
      body: payload,
      auth: true,
      signal,
    });
  },

  createRun(
    payload: CreateEvaluationRunRequest,
    signal?: AbortSignal,
  ): Promise<EvaluationRunResultsResponse> {
    return apiRequest<EvaluationRunResultsResponse>('/evaluations/runs', {
      method: 'POST',
      body: payload,
      auth: true,
      signal,
      timeoutMs: 120_000,
    });
  },

  listRuns(signal?: AbortSignal): Promise<EvaluationRunResponse[]> {
    return apiRequest<EvaluationRunResponse[]>('/evaluations/runs', {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  getRun(runId: string, signal?: AbortSignal): Promise<EvaluationRunResponse> {
    return apiRequest<EvaluationRunResponse>(`/evaluations/runs/${runId}`, {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  cancelRun(runId: string, signal?: AbortSignal): Promise<EvaluationRunResponse> {
    return apiRequest<EvaluationRunResponse>(`/evaluations/runs/${runId}/cancel`, {
      method: 'POST',
      auth: true,
      signal,
    });
  },

  getRunResults(runId: string, signal?: AbortSignal): Promise<EvaluationRunResultsResponse> {
    return apiRequest<EvaluationRunResultsResponse>(`/evaluations/runs/${runId}/results`, {
      method: 'GET',
      auth: true,
      signal,
    });
  },

  compareRun(
    runId: string,
    methods?: EvaluationApproach[],
    signal?: AbortSignal,
  ): Promise<CompareEvaluationResponse> {
    return apiRequest<CompareEvaluationResponse>('/evaluations/compare', {
      method: 'POST',
      body: { run_id: runId, methods: methods ?? null },
      auth: true,
      signal,
    });
  },

  submitReview(
    resultId: string,
    payload: CreateHumanReviewRequest,
    signal?: AbortSignal,
  ): Promise<HumanReviewResponse> {
    return apiRequest<HumanReviewResponse>(`/evaluations/results/${resultId}/reviews`, {
      method: 'POST',
      body: payload,
      auth: true,
      signal,
    });
  },

  listReviews(resultId: string, signal?: AbortSignal): Promise<ResultReviewsResponse> {
    return apiRequest<ResultReviewsResponse>(`/evaluations/results/${resultId}/reviews`, {
      method: 'GET',
      auth: true,
      signal,
    });
  },
};
