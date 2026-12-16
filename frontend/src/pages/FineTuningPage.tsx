import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Database,
  Layers,
  Play,
  RefreshCw,
  ShieldAlert,
  Trash2,
  XCircle,
} from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { EmptyState, LoadingSpinner } from '../components/ui/Feedback';
import { Badge, Input, Select } from '../components/ui/FormControls';
import { useToast } from '../hooks/useToast';
import { datasetsApiService } from '../services/datasetService';
import { finetuningService } from '../services/finetuningService';
import { ApiClientError } from '../types/api';
import type { Stage7DatasetSummary } from '../types/dataset';
import type {
  ComputeDtype,
  ConfigValidationResponse,
  DatasetPreparationResponse,
  FineTunedAdapter,
  FineTuningJob,
  FineTuningMethod,
  HardwareCapabilitiesResponse,
  LoRAConfig,
  QLoRAConfig,
  QuantizationType,
} from '../types/finetuning';
import { formatDateTime } from '../utils/validation';

const BASE_MODEL_OPTIONS = [
  { value: 'meta-llama/Llama-3.2-3B-Instruct', label: 'Llama-3.2-3B-Instruct (3B)' },
  { value: 'Qwen/Qwen2.5-3B-Instruct', label: 'Qwen2.5-3B-Instruct (3B, Non-Gated)' },
  { value: 'meta-llama/Llama-3.1-8B-Instruct', label: 'Llama-3.1-8B-Instruct (8B)' },
  { value: 'mistralai/Mistral-7B-Instruct-v0.3', label: 'Mistral-7B-Instruct-v0.3 (7B)' },
];

const DEFAULT_MODULES_TEXT = 'q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj';

function formatApiError(err: unknown, fallback: string): string {
  if (err instanceof ApiClientError) {
    return err.detail || fallback;
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return fallback;
}

export const FineTuningPage: React.FC = () => {
  const { showToast } = useToast();

  const [loading, setLoading] = useState(true);
  const [capabilities, setCapabilities] = useState<HardwareCapabilitiesResponse | null>(null);
  const [datasets, setDatasets] = useState<Stage7DatasetSummary[]>([]);
  const [jobs, setJobs] = useState<FineTuningJob[]>([]);
  const [adapters, setAdapters] = useState<FineTunedAdapter[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Dataset Preparation
  const [selectedDatasetId, setSelectedDatasetId] = useState('');
  const [valRatio, setValRatio] = useState(0.15);
  const [seed, setSeed] = useState(42);
  const [minContentChars, setMinContentChars] = useState(15);
  const [isPreparing, setIsPreparing] = useState(false);
  const [prepResult, setPrepResult] = useState<DatasetPreparationResponse | null>(null);

  // Configuration
  const [method, setMethod] = useState<FineTuningMethod>('lora');
  const [jobName, setJobName] = useState('LinkedIn Style LoRA v1');
  const [baseModel, setBaseModel] = useState('meta-llama/Llama-3.2-3B-Instruct');
  const [rank, setRank] = useState(16);
  const [loraAlpha, setLoraAlpha] = useState(32);
  const [loraDropout, setLoraDropout] = useState(0.05);
  const [targetModulesText, setTargetModulesText] = useState(DEFAULT_MODULES_TEXT);
  const [learningRate, setLearningRate] = useState('0.0002');
  const [batchSize, setBatchSize] = useState(2);
  const [gradAccum, setGradAccum] = useState(8);
  const [epochs, setEpochs] = useState(3);
  const [maxSeqLength, setMaxSeqLength] = useState(1024);

  // QLoRA Options
  const [quantType, setQuantType] = useState<QuantizationType>('nf4');
  const [doubleQuant, setDoubleQuant] = useState(true);
  const [computeDtype, setComputeDtype] = useState<ComputeDtype>('bfloat16');

  const [isValidating, setIsValidating] = useState(false);
  const [validationResult, setValidationResult] = useState<ConfigValidationResponse | null>(null);
  const [isSubmittingJob, setIsSubmittingJob] = useState(false);
  const [jobErrorBanner, setJobErrorBanner] = useState<string | null>(null);
  const [cancellingJobId, setCancellingJobId] = useState<string | null>(null);
  const [deletingAdapterId, setDeletingAdapterId] = useState<string | null>(null);

  const loadWorkspace = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const [capRes, dsRes, jobsRes, adaptersRes] = await Promise.all([
        finetuningService.getCapabilities(signal),
        datasetsApiService.listDatasets({ page: 1, page_size: 50 }, signal),
        finetuningService.listJobs(signal),
        finetuningService.listAdapters(signal),
      ]);
      if (!signal?.aborted) {
        setCapabilities(capRes);
        setDatasets(dsRes.items);
        if (dsRes.items.length > 0 && !selectedDatasetId) {
          setSelectedDatasetId(dsRes.items[0]?.id ?? '');
        }
        setJobs(jobsRes);
        setAdapters(adaptersRes);
        setLoadError(null);
      }
    } catch (err) {
      if (err instanceof ApiClientError && err.isAborted) return;
      if (!signal?.aborted) {
        setLoadError(formatApiError(err, 'Unable to load fine-tuning workspace telemetry.'));
      }
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, [selectedDatasetId]);

  useEffect(() => {
    const controller = new AbortController();
    void loadWorkspace(controller.signal);
    return () => controller.abort();
  }, [loadWorkspace]);

  const buildLoraConfig = (): LoRAConfig => {
    const parsedModules = targetModulesText
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    return {
      base_model: baseModel.trim(),
      r: rank,
      lora_alpha: loraAlpha,
      lora_dropout: loraDropout,
      target_modules: parsedModules.length > 0 ? parsedModules : ['q_proj', 'v_proj'],
      learning_rate: Number(learningRate) || 0.0002,
      batch_size: batchSize,
      gradient_accumulation_steps: gradAccum,
      epochs,
      max_seq_length: maxSeqLength,
      warmup_ratio: 0.05,
      weight_decay: 0.01,
      seed,
    };
  };

  const buildQloraConfig = (): QLoRAConfig | undefined =>
    method === 'qlora'
      ? {
          load_in_4bit: true,
          bnb_4bit_quant_type: quantType,
          bnb_4bit_use_double_quant: doubleQuant,
          bnb_4bit_compute_dtype: computeDtype,
        }
      : undefined;

  const handlePrepareDataset = async () => {
    if (!selectedDatasetId || isPreparing) return;
    setIsPreparing(true);
    try {
      const res = await finetuningService.prepareDataset({
        dataset_id: selectedDatasetId,
        val_ratio: valRatio,
        seed,
        min_content_chars: minContentChars,
        save_splits: true,
      });
      setPrepResult(res);
      showToast({
        title: res.preparation_status === 'ready' ? 'SFT splits prepared' : 'Insufficient records',
        description: res.detail,
        variant: res.preparation_status === 'ready' ? 'success' : 'info',
      });
    } catch (err) {
      const msg = formatApiError(err, 'Dataset preparation failed.');
      showToast({ title: 'Preparation failed', description: msg, variant: 'error' });
    } finally {
      setIsPreparing(false);
    }
  };

  const handleValidateConfig = async () => {
    if (isValidating) return;
    setIsValidating(true);
    setJobErrorBanner(null);
    try {
      const res = await finetuningService.validateConfig({
        method,
        lora_config: buildLoraConfig(),
        qlora_config: buildQloraConfig(),
      });
      setValidationResult(res);
      showToast({
        title: res.compatible_with_current_hardware
          ? 'Configuration valid & GPU ready'
          : 'Schema valid (hardware blocked)',
        description:
          res.blocking_reason ?? 'LoRA/QLoRA configuration meets schema and hardware rules.',
        variant: res.compatible_with_current_hardware ? 'success' : 'info',
      });
    } catch (err) {
      const msg = formatApiError(err, 'Configuration validation failed.');
      showToast({ title: 'Validation error', description: msg, variant: 'error' });
    } finally {
      setIsValidating(false);
    }
  };

  const handleStartTraining = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isSubmittingJob || !selectedDatasetId) return;
    setIsSubmittingJob(true);
    setJobErrorBanner(null);
    try {
      await finetuningService.createJob({
        job_name: jobName.trim() || 'Fine-Tuning Run',
        dataset_id: selectedDatasetId,
        method,
        lora_config: buildLoraConfig(),
        qlora_config: buildQloraConfig(),
        val_ratio: valRatio,
      });
      showToast({
        title: 'Fine-tuning job finished',
        description: 'Registered job and adapter status updated from server.',
        variant: 'success',
      });
      await loadWorkspace();
    } catch (err) {
      const msg = formatApiError(
        err,
        'Training could not start in the current environment.',
      );
      setJobErrorBanner(msg);
      showToast({ title: 'Training unavailable', description: msg, variant: 'error' });
    } finally {
      setIsSubmittingJob(false);
    }
  };

  const handleCancelJob = async (jobId: string) => {
    if (cancellingJobId) return;
    setCancellingJobId(jobId);
    try {
      await finetuningService.cancelJob(jobId);
      showToast({ title: 'Job cancelled', variant: 'info' });
      await loadWorkspace();
    } catch (err) {
      showToast({
        title: 'Cancel failed',
        description: formatApiError(err, 'Could not cancel fine-tuning job.'),
        variant: 'error',
      });
    } finally {
      setCancellingJobId(null);
    }
  };

  const handleDeleteAdapter = async (adapter: FineTunedAdapter) => {
    if (deletingAdapterId) return;
    setDeletingAdapterId(adapter.id);
    try {
      await finetuningService.deleteAdapter(adapter.id);
      showToast({
        title: 'Adapter removed',
        description: `${adapter.name} removed from registry.`,
        variant: 'success',
      });
      await loadWorkspace();
    } catch (err) {
      showToast({
        title: 'Delete failed',
        description: formatApiError(err, 'Unable to remove adapter.'),
        variant: 'error',
      });
    } finally {
      setDeletingAdapterId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            LoRA / QLoRA Fine-Tuning Studio
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Optional hardware-aware parameter-efficient fine-tuning preparation, configuration
            validation, job tracking, and adapter management.
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void loadWorkspace()}
          isLoading={loading}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
        >
          Refresh Telemetry
        </Button>
      </div>

      {loadError && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          {loadError}
        </div>
      )}

      {/* 1. Hardware Capability Report */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Cpu className="h-5 w-5 text-brand-600" />
              <CardTitle>Hardware &amp; Dependency Readiness</CardTitle>
            </div>
            {capabilities && (
              <Badge variant={capabilities.training_ready ? 'success' : 'warning'}>
                {capabilities.readiness_status}
              </Badge>
            )}
          </div>
          <CardDescription>
            Standard API generation and Stage 8 RAG remain active even when GPU training is
            unavailable on this laptop.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {loading && !capabilities ? (
            <LoadingSpinner label="Inspecting hardware and optional ML dependencies..." />
          ) : capabilities ? (
            <>
              <div className="grid gap-3 sm:grid-cols-4 text-xs">
                <div className="rounded-xl border border-slate-200 bg-surface-50 p-3">
                  <p className="text-slate-500">Runtime / CPU</p>
                  <p className="mt-1 font-semibold text-slate-900">
                    Python {capabilities.python_version} • {capabilities.cpu_count} cores
                  </p>
                  {capabilities.system_memory_gb != null && (
                    <p className="text-slate-500">RAM: {capabilities.system_memory_gb} GB</p>
                  )}
                </div>
                <div className="rounded-xl border border-slate-200 bg-surface-50 p-3">
                  <p className="text-slate-500">CUDA / GPU</p>
                  <p className="mt-1 font-semibold text-slate-900">
                    {capabilities.cuda_available
                      ? `${capabilities.gpu_name ?? 'CUDA GPU'} (${capabilities.gpu_memory_gb ?? '?'} GB)`
                      : 'CUDA Unavailable (CPU-Only)'}
                  </p>
                </div>
                <div className="rounded-xl border border-slate-200 bg-surface-50 p-3">
                  <p className="text-slate-500">LoRA Support</p>
                  <div className="mt-1">
                    <Badge variant={capabilities.lora_supported ? 'success' : 'warning'}>
                      {capabilities.lora_supported ? 'Supported' : 'Blocked on CPU'}
                    </Badge>
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 bg-surface-50 p-3">
                  <p className="text-slate-500">QLoRA 4-bit Support</p>
                  <div className="mt-1">
                    <Badge variant={capabilities.qlora_supported ? 'success' : 'warning'}>
                      {capabilities.qlora_supported ? 'Supported' : 'GPU + bitsandbytes Required'}
                    </Badge>
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap gap-2 text-xs">
                {Object.values(capabilities.dependencies).map((dep) => (
                  <Badge key={dep.name} variant={dep.installed ? 'success' : 'default'}>
                    {dep.name}: {dep.installed ? dep.version ?? 'installed' : 'not installed'}
                  </Badge>
                ))}
              </div>

              {!capabilities.training_ready && (
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-950 space-y-1">
                  <div className="flex items-center gap-2 font-semibold">
                    <ShieldAlert className="h-4 w-4 text-amber-700" />
                    <span>External GPU Environment Required for Training Execution</span>
                  </div>
                  <ul className="list-disc pl-5 space-y-0.5 text-amber-900">
                    {capabilities.reasons.map((reason) => (
                      <li key={reason}>{reason}</li>
                    ))}
                  </ul>
                  <p className="pt-1 text-amber-800">
                    Recommended runtime: {capabilities.recommended_environment}
                  </p>
                </div>
              )}
            </>
          ) : null}
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* 2. Dataset Preparation */}
        <Card className="lg:col-span-5">
          <CardHeader>
            <div className="flex items-center gap-2">
              <Database className="h-5 w-5 text-brand-600" />
              <CardTitle>SFT Dataset Preparation</CardTitle>
            </div>
            <CardDescription>
              Build leakage-free train/validation JSONL splits strictly from your Stage 7 datasets.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {datasets.length > 0 ? (
              <>
                <Select
                  label="Source Dataset"
                  name="sourceDataset"
                  value={selectedDatasetId}
                  onChange={(e) => setSelectedDatasetId(e.target.value)}
                  options={datasets.map((ds) => ({
                    value: ds.id,
                    label: `${ds.name} (${ds.processed_records} records)`,
                  }))}
                />
                <div className="grid gap-3 sm:grid-cols-3">
                  <Input
                    label="Validation Ratio"
                    name="valRatio"
                    type="number"
                    step="0.05"
                    min={0.05}
                    max={0.45}
                    value={valRatio}
                    onChange={(e) => setValRatio(Number(e.target.value) || 0.15)}
                  />
                  <Input
                    label="Random Seed"
                    name="seed"
                    type="number"
                    min={0}
                    value={seed}
                    onChange={(e) => setSeed(Number(e.target.value) || 42)}
                  />
                  <Input
                    label="Min Chars"
                    name="minChars"
                    type="number"
                    min={5}
                    max={200}
                    value={minContentChars}
                    onChange={(e) => setMinContentChars(Number(e.target.value) || 15)}
                  />
                </div>
                <Button
                  type="button"
                  variant="outline"
                  className="w-full"
                  isLoading={isPreparing}
                  disabled={!selectedDatasetId || isPreparing}
                  onClick={() => void handlePrepareDataset()}
                  leftIcon={<Layers className="h-4 w-4" />}
                >
                  Prepare &amp; Preview SFT Split
                </Button>
              </>
            ) : (
              <EmptyState
                icon={<Database className="h-5 w-5" />}
                badgeText="No Datasets"
                title="Upload a dataset first"
                description="Go to Datasets to upload and process a CSV or JSON file before preparing SFT training splits."
              />
            )}

            {prepResult && (
              <div className="rounded-xl border border-slate-200 bg-surface-50 p-3.5 text-xs space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-900">Preparation Summary</span>
                  <Badge
                    variant={prepResult.preparation_status === 'ready' ? 'success' : 'warning'}
                  >
                    {prepResult.preparation_status}
                  </Badge>
                </div>
                <p className="text-slate-600">
                  Source: <strong>{prepResult.total_source_records}</strong> • Eligible:{' '}
                  <strong>{prepResult.eligible_records}</strong> • Excluded:{' '}
                  <strong>{prepResult.excluded_records}</strong> • Duplicates removed:{' '}
                  <strong>{prepResult.duplicates_removed}</strong>
                </p>
                <p className="text-slate-600">
                  Train split: <strong>{prepResult.train_count}</strong> • Validation split:{' '}
                  <strong>{prepResult.val_count}</strong>
                </p>
                {prepResult.sample_examples.length > 0 && (
                  <div className="space-y-1.5 border-t border-slate-200 pt-2">
                    <p className="font-semibold text-slate-700">Sample Formatted Examples:</p>
                    {prepResult.sample_examples.slice(0, 2).map((ex) => (
                      <div
                        key={ex.source_record_id}
                        className="rounded-lg border border-slate-200 bg-white p-2"
                      >
                        <div className="flex justify-between text-[11px] text-slate-500">
                          <span>Split: {ex.split.toUpperCase()}</span>
                          <span>Row #{ex.source_row_number}</span>
                        </div>
                        <p className="mt-1 font-medium text-slate-800">{ex.input}</p>
                        <p className="mt-1 text-slate-600">{ex.original_excerpt}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>

        {/* 3. LoRA / QLoRA Configuration & Training Gate */}
        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle>LoRA / QLoRA Configuration &amp; Job Launch</CardTitle>
            <CardDescription>
              Validate hyperparameters cleanly on any machine; actual job execution is blocked on
              CPU-only hosts unless an external GPU trainer is active.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleStartTraining} className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <Input
                  label="Job / Adapter Name"
                  name="jobName"
                  value={jobName}
                  onChange={(e) => setJobName(e.target.value)}
                />
                <div className="space-y-1.5">
                  <span className="block text-xs font-semibold text-slate-700">
                    Fine-Tuning Method
                  </span>
                  <div className="grid grid-cols-2 rounded-xl border border-slate-200 bg-surface-50 p-1">
                    <button
                      type="button"
                      onClick={() => setMethod('lora')}
                      className={`rounded-lg py-1.5 text-xs font-semibold ${
                        method === 'lora' ? 'bg-brand-600 text-white' : 'text-slate-600'
                      }`}
                    >
                      LoRA (16-bit)
                    </button>
                    <button
                      type="button"
                      onClick={() => setMethod('qlora')}
                      className={`rounded-lg py-1.5 text-xs font-semibold ${
                        method === 'qlora' ? 'bg-brand-600 text-white' : 'text-slate-600'
                      }`}
                    >
                      QLoRA (4-bit)
                    </button>
                  </div>
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <Select
                  label="Base Model"
                  name="baseModel"
                  value={baseModel}
                  onChange={(e) => setBaseModel(e.target.value)}
                  options={BASE_MODEL_OPTIONS}
                />
                <Input
                  label="Target Modules (comma-separated)"
                  name="targetModules"
                  value={targetModulesText}
                  onChange={(e) => setTargetModulesText(e.target.value)}
                />
              </div>

              <div className="grid gap-3 sm:grid-cols-4">
                <Input
                  label="Rank (r)"
                  name="rank"
                  type="number"
                  min={4}
                  max={128}
                  value={rank}
                  onChange={(e) => setRank(Number(e.target.value) || 16)}
                />
                <Input
                  label="LoRA Alpha"
                  name="loraAlpha"
                  type="number"
                  min={8}
                  max={256}
                  value={loraAlpha}
                  onChange={(e) => setLoraAlpha(Number(e.target.value) || 32)}
                />
                <Input
                  label="Dropout"
                  name="loraDropout"
                  type="number"
                  step="0.01"
                  min={0}
                  max={0.5}
                  value={loraDropout}
                  onChange={(e) => setLoraDropout(Number(e.target.value) || 0)}
                />
                <Input
                  label="Learning Rate"
                  name="learningRate"
                  value={learningRate}
                  onChange={(e) => setLearningRate(e.target.value)}
                />
              </div>

              <div className="grid gap-3 sm:grid-cols-4">
                <Input
                  label="Batch Size"
                  name="batchSize"
                  type="number"
                  min={1}
                  max={64}
                  value={batchSize}
                  onChange={(e) => setBatchSize(Number(e.target.value) || 2)}
                />
                <Input
                  label="Grad Accum"
                  name="gradAccum"
                  type="number"
                  min={1}
                  max={64}
                  value={gradAccum}
                  onChange={(e) => setGradAccum(Number(e.target.value) || 8)}
                />
                <Input
                  label="Epochs"
                  name="epochs"
                  type="number"
                  min={1}
                  max={20}
                  value={epochs}
                  onChange={(e) => setEpochs(Number(e.target.value) || 3)}
                />
                <Input
                  label="Max Seq Len"
                  name="maxSeqLength"
                  type="number"
                  min={128}
                  max={4096}
                  step={128}
                  value={maxSeqLength}
                  onChange={(e) => setMaxSeqLength(Number(e.target.value) || 1024)}
                />
              </div>

              {method === 'qlora' && (
                <div className="grid gap-3 rounded-xl border border-slate-200 bg-surface-50 p-3 sm:grid-cols-3">
                  <Select
                    label="4-bit Quant Type"
                    name="quantType"
                    value={quantType}
                    onChange={(e) => setQuantType(e.target.value as QuantizationType)}
                    options={[
                      { value: 'nf4', label: 'NF4 (NormalFloat4)' },
                      { value: 'fp4', label: 'FP4 (4-bit Float)' },
                    ]}
                  />
                  <Select
                    label="Compute Dtype"
                    name="computeDtype"
                    value={computeDtype}
                    onChange={(e) => setComputeDtype(e.target.value as ComputeDtype)}
                    options={[
                      { value: 'bfloat16', label: 'bfloat16 (Ampere+)' },
                      { value: 'float16', label: 'float16' },
                    ]}
                  />
                  <label className="flex items-center gap-2 pt-5 text-xs text-slate-700">
                    <input
                      type="checkbox"
                      checked={doubleQuant}
                      onChange={(e) => setDoubleQuant(e.target.checked)}
                      className="h-4 w-4 rounded border-slate-300 text-brand-600"
                    />
                    <span>Use Double Quantization</span>
                  </label>
                </div>
              )}

              {validationResult && (
                <div className="rounded-xl border border-slate-200 bg-surface-50 p-3 text-xs space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-800">Validation Result</span>
                    <Badge
                      variant={
                        validationResult.compatible_with_current_hardware ? 'success' : 'warning'
                      }
                    >
                      {validationResult.compatible_with_current_hardware
                        ? 'Hardware Compatible'
                        : 'Schema Valid / Hardware Blocked'}
                    </Badge>
                  </div>
                  {validationResult.errors.map((err) => (
                    <p key={err} className="text-rose-700 flex items-center gap-1.5">
                      <XCircle className="h-3.5 w-3.5 shrink-0" />
                      <span>{err}</span>
                    </p>
                  ))}
                  {validationResult.warnings.map((w) => (
                    <p key={w} className="text-amber-800 flex items-center gap-1.5">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                      <span>{w}</span>
                    </p>
                  ))}
                </div>
              )}

              {jobErrorBanner && (
                <div
                  role="alert"
                  className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800"
                >
                  {jobErrorBanner}
                </div>
              )}

              <div className="flex flex-wrap gap-3">
                <Button
                  type="button"
                  variant="outline"
                  isLoading={isValidating}
                  disabled={isValidating || isSubmittingJob}
                  onClick={() => void handleValidateConfig()}
                  leftIcon={<CheckCircle2 className="h-4 w-4" />}
                >
                  Validate Config
                </Button>
                <Button
                  type="submit"
                  isLoading={isSubmittingJob}
                  disabled={!selectedDatasetId || isSubmittingJob}
                  leftIcon={<Play className="h-4 w-4" />}
                >
                  Start Fine-Tuning Job
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      </div>

      {/* 4. Training Jobs & Registered Adapters */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Fine-Tuning Jobs ({jobs.length})</CardTitle>
            <CardDescription>
              Truthful server-side training runs and hardware/error history.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {jobs.length > 0 ? (
              <div className="divide-y divide-slate-100 text-xs">
                {jobs.map((job) => (
                  <div key={job.id} className="flex items-start justify-between gap-3 py-3">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-slate-900">{job.job_name}</span>
                        <Badge
                          variant={
                            job.status === 'completed'
                              ? 'success'
                              : job.status === 'failed'
                                ? 'danger'
                                : 'warning'
                          }
                        >
                          {job.status}
                        </Badge>
                        <Badge variant="default">{job.method.toUpperCase()}</Badge>
                      </div>
                      <p className="text-slate-500">
                        Base: {job.base_model} • Created {formatDateTime(job.created_at)}
                      </p>
                      {job.error_message && (
                        <p className="text-rose-700">{job.error_message}</p>
                      )}
                    </div>
                    {(job.status === 'queued' || job.status === 'running') && (
                      <Button
                        variant="outline"
                        size="sm"
                        isLoading={cancellingJobId === job.id}
                        onClick={() => void handleCancelJob(job.id)}
                      >
                        Cancel
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <EmptyState
                icon={<Cpu className="h-5 w-5" />}
                badgeText="No Jobs"
                title="No fine-tuning jobs recorded"
                description="Training runs appear here when launched in a GPU-enabled environment."
              />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Registered LoRA Adapters ({adapters.length})</CardTitle>
            <CardDescription>
              Only verified, trained adapters owned by your account appear selectable in Post
              Generator.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {adapters.length > 0 ? (
              <div className="divide-y divide-slate-100 text-xs">
                {adapters.map((adapter) => (
                  <div key={adapter.id} className="flex items-start justify-between gap-3 py-3">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-slate-900">{adapter.name}</span>
                        <Badge variant={adapter.artifact_verified ? 'success' : 'warning'}>
                          {adapter.artifact_verified ? 'Verified Ready' : adapter.status}
                        </Badge>
                      </div>
                      <p className="text-slate-500">
                        {adapter.method.toUpperCase()} • {adapter.base_model}
                      </p>
                    </div>
                    <Button
                      variant="ghost"
                      size="sm"
                      isLoading={deletingAdapterId === adapter.id}
                      onClick={() => void handleDeleteAdapter(adapter)}
                      leftIcon={<Trash2 className="h-3.5 w-3.5 text-rose-600" />}
                    >
                      Delete
                    </Button>
                  </div>
                ))}
              </div>
            ) : (
              <EmptyState
                icon={<Layers className="h-5 w-5" />}
                badgeText="Empty"
                title="No trained adapters yet"
                description="Once an external GPU run completes with verified weights, adapters appear here cleanly."
              />
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
};
