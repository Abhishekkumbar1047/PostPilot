import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Cpu,
  Database,
  Layers,
  MessageSquarePlus,
  Play,
  Plus,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Trash2,
  XCircle,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Button } from '../components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { EmptyState, LoadingSpinner } from '../components/ui/Feedback';
import { Badge, Input, Select, Textarea } from '../components/ui/FormControls';
import { useToast } from '../hooks/useToast';
import { datasetsApiService } from '../services/datasetService';
import { evaluationApiService } from '../services/evaluationService';
import { finetuningService } from '../services/finetuningService';
import { ragService } from '../services/ragService';
import { ApiClientError } from '../types/api';
import type { Stage7DatasetSummary } from '../types/dataset';
import type {
  CompareEvaluationResponse,
  CreateHumanReviewRequest,
  EvaluationApproach,
  EvaluationCapabilitiesResponse,
  EvaluationConfigValidationResponse,
  EvaluationDatasetDetailResponse,
  EvaluationDatasetResponse,
  EvaluationMetricName,
  EvaluationResultResponse,
  EvaluationRunResponse,
  MetricCapabilityStatus,
  ResultReviewsResponse,
} from '../types/evaluation';
import type { FineTunedAdapter } from '../types/finetuning';
import type { DatasetIndexResponse } from '../types/rag';
import { formatDateTime } from '../utils/validation';

const APPROACH_META: Record<
  EvaluationApproach,
  { letter: string; title: string; subtitle: string; icon: React.ReactNode }
> = {
  standard_llm: {
    letter: 'A',
    title: 'Standard LLM Prompting',
    subtitle: 'Zero-shot API baseline without FAISS exemplars or LoRA weights.',
    icon: <Layers className="h-5 w-5 text-slate-600" />,
  },
  rag_few_shot: {
    letter: 'B',
    title: 'RAG + Few-Shot Learning',
    subtitle: 'Retrieves grounded exemplars from indexed user datasets.',
    icon: <Sparkles className="h-5 w-5 text-brand-600" />,
  },
  local_lora: {
    letter: 'C',
    title: 'LoRA / QLoRA Fine-Tuning',
    subtitle: 'Domain-adapted adapter weights when verified and runnable.',
    icon: <Cpu className="h-5 w-5 text-emerald-600" />,
  },
};

const FALLBACK_METRICS: MetricCapabilityStatus[] = [
  {
    metric: 'bleu',
    label: 'BLEU',
    available: true,
    requires_reference: true,
    status: 'available',
    reason: null,
    method_label: 'Deterministic BLEU-4 (regex tokenization)',
    limitation: 'Requires reference text; measures surface n-gram overlap only.',
  },
  {
    metric: 'rouge',
    label: 'ROUGE',
    available: true,
    requires_reference: true,
    status: 'available',
    reason: null,
    method_label: 'Deterministic ROUGE-1/2/L F1',
    limitation: 'Requires reference text; lexical overlap does not measure style quality.',
  },
  {
    metric: 'bert_score',
    label: 'BERTScore',
    available: false,
    requires_reference: true,
    status: 'unavailable',
    reason: 'Optional bert-score package is not installed in this environment.',
    method_label: 'Optional neural similarity',
    limitation: 'Requires bert-score runtime and local model weights.',
  },
  {
    metric: 'semantic_similarity',
    label: 'Semantic Similarity',
    available: false,
    requires_reference: true,
    status: 'unavailable',
    reason: 'Requires cached sentence-transformer weights when auto-download is disabled.',
    method_label: 'Cosine similarity over sentence embeddings',
    limitation: 'Requires reference post and cached embedding model.',
  },
  {
    metric: 'relevance',
    label: 'Relevance',
    available: true,
    requires_reference: false,
    status: 'available',
    reason: null,
    method_label: 'Deterministic prompt-topic keyword overlap heuristic',
    limitation: 'Lexical coverage heuristic; does not infer semantic truthfulness.',
  },
  {
    metric: 'readability',
    label: 'Readability',
    available: true,
    requires_reference: false,
    status: 'available',
    reason: null,
    method_label: 'Flesch Reading Ease + LinkedIn formatting check (English-scoped)',
    limitation: 'Formulas apply reliably to English text only.',
  },
  {
    metric: 'diversity',
    label: 'Diversity',
    available: true,
    requires_reference: false,
    status: 'available',
    reason: null,
    method_label: 'Type-Token Ratio + Self-BLEU redundancy',
    limitation: 'Multi-sample corpus metric; self-similarity requires >= 2 outputs.',
  },
  {
    metric: 'performance',
    label: 'Performance',
    available: true,
    requires_reference: false,
    status: 'available',
    reason: null,
    method_label: 'Measured latency and provider-reported token usage',
    limitation: 'Cost is not estimated unless explicit pricing tables are enabled.',
  },
];

const INITIAL_REVIEW: CreateHumanReviewRequest = {
  relevance: 4,
  readability: 4,
  professional_tone: 4,
  engagement_potential: 4,
  originality: 4,
  overall_quality: 4,
  comment: '',
};

function formatError(err: unknown, fallback: string): string {
  if (err instanceof ApiClientError) {
    return err.detail || fallback;
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return fallback;
}

function runStatusVariant(status: string): 'default' | 'brand' | 'success' | 'warning' | 'danger' | 'info' {
  switch (status) {
    case 'completed':
      return 'success';
    case 'partially_completed':
      return 'warning';
    case 'failed':
      return 'danger';
    case 'cancelled':
      return 'default';
    case 'running':
      return 'info';
    default:
      return 'brand';
  }
}

function formatMetricScore(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return 'N/A';
  }
  return value.toFixed(3);
}

export const EvaluationPage: React.FC = () => {
  const { showToast } = useToast();
  const notify = useCallback(
    (title: string, variant: 'success' | 'error' | 'info' | 'warning' = 'info') => {
      showToast({ title, variant });
    },
    [showToast],
  );

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const [capabilities, setCapabilities] = useState<EvaluationCapabilitiesResponse | null>(null);
  const [evalDatasets, setEvalDatasets] = useState<EvaluationDatasetResponse[]>([]);
  const [selectedDatasetDetail, setSelectedDatasetDetail] =
    useState<EvaluationDatasetDetailResponse | null>(null);
  const [runs, setRuns] = useState<EvaluationRunResponse[]>([]);
  const [comparison, setComparison] = useState<CompareEvaluationResponse | null>(null);

  const [stage7Datasets, setStage7Datasets] = useState<Stage7DatasetSummary[]>([]);
  const [ragIndexes, setRagIndexes] = useState<DatasetIndexResponse[]>([]);
  const [adapters, setAdapters] = useState<FineTunedAdapter[]>([]);

  // Dataset creation form state
  const [datasetMode, setDatasetMode] = useState<'manual' | 'stage7'>('manual');
  const [datasetName, setDatasetName] = useState('');
  const [datasetDesc, setDatasetDesc] = useState('');
  const [manualPrompt, setManualPrompt] = useState('');
  const [manualTopic, setManualTopic] = useState('');
  const [manualReference, setManualReference] = useState('');
  const [sourceStage7Id, setSourceStage7Id] = useState('');
  const [splitSeed, setSplitSeed] = useState('42');
  const [splitRatio, setSplitRatio] = useState('0.2');
  const [treatAsReference, setTreatAsReference] = useState(false);
  const [creatingDataset, setCreatingDataset] = useState(false);

  // Add example state
  const [extraPrompt, setExtraPrompt] = useState('');
  const [extraTopic, setExtraTopic] = useState('');
  const [extraReference, setExtraReference] = useState('');
  const [addingExample, setAddingExample] = useState(false);

  // Run configuration state
  const [selectedEvalDatasetId, setSelectedEvalDatasetId] = useState('');
  const [runName, setRunName] = useState('LinkedIn Generation Benchmark');
  const [selectedMethods, setSelectedMethods] = useState<EvaluationApproach[]>([
    'standard_llm',
    'rag_few_shot',
  ]);
  const [selectedMetrics, setSelectedMetrics] = useState<EvaluationMetricName[]>([
    'bleu',
    'rouge',
    'relevance',
    'readability',
    'diversity',
    'performance',
  ]);
  const [provider, setProvider] = useState<'' | 'groq' | 'gemini'>('');
  const [selectedRagDatasetId, setSelectedRagDatasetId] = useState('');
  const [selectedAdapterId, setSelectedAdapterId] = useState('');
  const [sampleLimit, setSampleLimit] = useState('10');

  const [validationResult, setValidationResult] = useState<EvaluationConfigValidationResponse | null>(
    null,
  );
  const [validating, setValidating] = useState(false);
  const [runningEval, setRunningEval] = useState(false);
  const [loadingComparison, setLoadingComparison] = useState(false);

  // Human review state keyed by evaluation_result_id
  const [openReviewResultId, setOpenReviewResultId] = useState<string | null>(null);
  const [reviewDraft, setReviewDraft] = useState<CreateHumanReviewRequest>(INITIAL_REVIEW);
  const [submittingReview, setSubmittingReview] = useState(false);
  const [reviewsByResult, setReviewsByResult] = useState<Record<string, ResultReviewsResponse>>({});

  const loadComparisonForRun = useCallback(async (runId: string) => {
    setLoadingComparison(true);
    try {
      const comp = await evaluationApiService.compareRun(runId);
      setComparison(comp);
    } catch {
      setComparison(null);
    } finally {
      setLoadingComparison(false);
    }
  }, []);

  const loadAll = useCallback(
    async (isRefresh = false) => {
      if (isRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }
      try {
        const [capRes, evalDsRes, runsRes, dsRes, ragRes, adapterRes] = await Promise.allSettled([
          evaluationApiService.getCapabilities(),
          evaluationApiService.listDatasets(),
          evaluationApiService.listRuns(),
          datasetsApiService.listDatasets({ page: 1, page_size: 50 }),
          ragService.listIndexes(),
          finetuningService.listAdapters(),
        ]);

        if (capRes.status === 'fulfilled') {
          setCapabilities(capRes.value);
        }
        if (evalDsRes.status === 'fulfilled') {
          setEvalDatasets(evalDsRes.value);
          const firstEvalDs = evalDsRes.value[0];
          if (firstEvalDs && !selectedEvalDatasetId) {
            setSelectedEvalDatasetId(firstEvalDs.id);
          }
        }
        if (runsRes.status === 'fulfilled') {
          setRuns(runsRes.value);
          const firstRun = runsRes.value[0];
          if (firstRun && !comparison) {
            await loadComparisonForRun(firstRun.id);
          }
        }
        if (dsRes.status === 'fulfilled') {
          setStage7Datasets(dsRes.value.items);
          const firstStage7 = dsRes.value.items[0];
          if (firstStage7 && !sourceStage7Id) {
            setSourceStage7Id(firstStage7.id);
          }
        }
        if (ragRes.status === 'fulfilled') {
          setRagIndexes(ragRes.value);
          const readyIdx = ragRes.value.find((idx) => idx.status === 'indexed');
          if (readyIdx && !selectedRagDatasetId) {
            setSelectedRagDatasetId(readyIdx.dataset_id);
          }
        }
        if (adapterRes.status === 'fulfilled') {
          setAdapters(adapterRes.value);
          const verified = adapterRes.value.find(
            (a) => a.artifact_verified && a.status === 'ready',
          );
          if (verified && !selectedAdapterId) {
            setSelectedAdapterId(verified.id);
          }
        }
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [
      comparison,
      loadComparisonForRun,
      selectedAdapterId,
      selectedEvalDatasetId,
      selectedRagDatasetId,
      sourceStage7Id,
    ],
  );

  useEffect(() => {
    void loadAll(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const metricCapabilities = useMemo(
    () => capabilities?.metrics ?? FALLBACK_METRICS,
    [capabilities],
  );

  const methodCapabilities = useMemo(() => {
    if (capabilities?.methods) {
      return capabilities.methods;
    }
    return (['standard_llm', 'rag_few_shot', 'local_lora'] as EvaluationApproach[]).map((m) => ({
      method: m,
      label: APPROACH_META[m].title,
      available: false,
      status: 'not_configured' as const,
      reason: 'Evaluation capabilities not yet loaded from backend.',
      details: {},
    }));
  }, [capabilities]);

  const toggleMethod = (method: EvaluationApproach) => {
    setSelectedMethods((prev) =>
      prev.includes(method) ? prev.filter((item) => item !== method) : [...prev, method],
    );
  };

  const toggleMetric = (metric: EvaluationMetricName) => {
    setSelectedMetrics((prev) =>
      prev.includes(metric) ? prev.filter((item) => item !== metric) : [...prev, metric],
    );
  };

  const handleCreateDataset = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!datasetName.trim() || datasetName.trim().length < 2) {
      notify('Enter an evaluation dataset name (at least 2 characters).', 'warning');
      return;
    }

    setCreatingDataset(true);
    try {
      let created: EvaluationDatasetDetailResponse;
      if (datasetMode === 'manual') {
        if (!manualPrompt.trim() || manualPrompt.trim().length < 3) {
          notify('Enter an initial evaluation prompt (at least 3 characters).', 'warning');
          setCreatingDataset(false);
          return;
        }
        created = await evaluationApiService.createDataset({
          name: datasetName.trim(),
          description: datasetDesc.trim() || null,
          examples: [
            {
              prompt_text: manualPrompt.trim(),
              topic: manualTopic.trim() || manualPrompt.trim(),
              reference_post: manualReference.trim() || null,
            },
          ],
        });
      } else {
        if (!sourceStage7Id) {
          notify('Select a Stage 7 dataset to import.', 'warning');
          setCreatingDataset(false);
          return;
        }
        created = await evaluationApiService.createDataset({
          name: datasetName.trim(),
          description: datasetDesc.trim() || null,
          source_dataset_id: sourceStage7Id,
          split_seed: Number(splitSeed) || 42,
          split_ratio: Math.min(0.5, Math.max(0.05, Number(splitRatio) || 0.2)),
          treat_stage7_content_as_reference: treatAsReference,
        });
      }

      setEvalDatasets((prev) => [created.dataset, ...prev]);
      setSelectedDatasetDetail(created);
      setSelectedEvalDatasetId(created.dataset.id);
      setDatasetName('');
      setDatasetDesc('');
      setManualPrompt('');
      setManualTopic('');
      setManualReference('');
      notify('Evaluation dataset created.', 'success');
    } catch (err) {
      notify(formatError(err, 'Failed to create evaluation dataset.'), 'error');
    } finally {
      setCreatingDataset(false);
    }
  };

  const handleInspectDataset = async (datasetId: string) => {
    try {
      const detail = await evaluationApiService.getDataset(datasetId);
      setSelectedDatasetDetail(detail);
      setSelectedEvalDatasetId(datasetId);
    } catch (err) {
      notify(formatError(err, 'Unable to load evaluation dataset details.'), 'error');
    }
  };

  const handleAddExample = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedDatasetDetail) return;
    if (extraPrompt.trim().length < 3) {
      notify('Prompt text must be at least 3 characters.', 'warning');
      return;
    }
    setAddingExample(true);
    try {
      const updated = await evaluationApiService.addExamples(selectedDatasetDetail.dataset.id, [
        {
          prompt_text: extraPrompt.trim(),
          topic: extraTopic.trim() || extraPrompt.trim(),
          reference_post: extraReference.trim() || null,
        },
      ]);
      setSelectedDatasetDetail(updated);
      setEvalDatasets((prev) =>
        prev.map((ds) => (ds.id === updated.dataset.id ? updated.dataset : ds)),
      );
      setExtraPrompt('');
      setExtraTopic('');
      setExtraReference('');
      notify('Evaluation example added.', 'success');
    } catch (err) {
      notify(formatError(err, 'Failed to add evaluation example.'), 'error');
    } finally {
      setAddingExample(false);
    }
  };

  const handleDeleteDataset = async (datasetId: string) => {
    try {
      await evaluationApiService.deleteDataset(datasetId);
      setEvalDatasets((prev) => prev.filter((item) => item.id !== datasetId));
      if (selectedDatasetDetail?.dataset.id === datasetId) {
        setSelectedDatasetDetail(null);
      }
      if (selectedEvalDatasetId === datasetId) {
        setSelectedEvalDatasetId('');
      }
      notify('Evaluation dataset deleted.', 'success');
    } catch (err) {
      notify(formatError(err, 'Failed to delete evaluation dataset.'), 'error');
    }
  };

  const buildRunPayload = () => ({
    evaluation_dataset_id: selectedEvalDatasetId,
    methods: selectedMethods,
    metrics: selectedMetrics,
    provider: provider || null,
    rag_dataset_ids: selectedRagDatasetId ? [selectedRagDatasetId] : null,
    adapter_id: selectedAdapterId || null,
    sample_limit: Math.max(1, Number(sampleLimit) || 10),
  });

  const handleValidateConfig = async () => {
    if (!selectedEvalDatasetId) {
      notify('Select an evaluation dataset first.', 'warning');
      return;
    }
    if (selectedMethods.length === 0 || selectedMetrics.length === 0) {
      notify('Select at least one generation method and one metric.', 'warning');
      return;
    }
    setValidating(true);
    try {
      const result = await evaluationApiService.validateConfig(buildRunPayload());
      setValidationResult(result);
      notify(
        result.valid
          ? 'Evaluation configuration validated.'
          : 'Configuration has blocked methods or validation warnings.',
        result.valid ? 'success' : 'warning',
      );
    } catch (err) {
      notify(formatError(err, 'Configuration validation failed.'), 'error');
    } finally {
      setValidating(false);
    }
  };

  const handleCreateRun = async () => {
    if (!selectedEvalDatasetId) {
      notify('Select an evaluation dataset before launching a run.', 'warning');
      return;
    }
    if (selectedMethods.length === 0 || selectedMetrics.length === 0) {
      notify('Select at least one generation method and one metric.', 'warning');
      return;
    }
    setRunningEval(true);
    try {
      const res = await evaluationApiService.createRun({
        ...buildRunPayload(),
        run_name: runName.trim() || 'LinkedIn Generation Benchmark',
      });
      setRuns((prev) => [res.run, ...prev.filter((item) => item.id !== res.run.id)]);
      await loadComparisonForRun(res.run.id);
      notify(`Evaluation run finished with status: ${res.run.status}`, 'success');
    } catch (err) {
      notify(formatError(err, 'Evaluation run could not be started.'), 'error');
    } finally {
      setRunningEval(false);
    }
  };

  const handleCancelRun = async (runId: string) => {
    try {
      const updated = await evaluationApiService.cancelRun(runId);
      setRuns((prev) => prev.map((item) => (item.id === runId ? updated : item)));
      notify('Evaluation run cancelled.', 'info');
    } catch (err) {
      notify(formatError(err, 'Unable to cancel evaluation run.'), 'error');
    }
  };

  const handleOpenReview = async (result: EvaluationResultResponse) => {
    if (openReviewResultId === result.id) {
      setOpenReviewResultId(null);
      return;
    }
    setOpenReviewResultId(result.id);
    setReviewDraft(INITIAL_REVIEW);
    try {
      const data = await evaluationApiService.listReviews(result.id);
      setReviewsByResult((prev) => ({ ...prev, [result.id]: data }));
    } catch {
      // Non-blocking: user can still submit a new review
    }
  };

  const handleSubmitReview = async (resultId: string) => {
    setSubmittingReview(true);
    try {
      await evaluationApiService.submitReview(resultId, reviewDraft);
      const updated = await evaluationApiService.listReviews(resultId);
      setReviewsByResult((prev) => ({ ...prev, [resultId]: updated }));
      if (comparison) {
        await loadComparisonForRun(comparison.run_id);
      }
      setReviewDraft(INITIAL_REVIEW);
      notify('Human evaluation review saved.', 'success');
    } catch (err) {
      notify(formatError(err, 'Failed to submit human evaluation review.'), 'error');
    } finally {
      setSubmittingReview(false);
    }
  };

  const chartData = useMemo(() => {
    if (!comparison || comparison.method_summaries.length === 0) {
      return [];
    }
    const keys: Array<{ key: string; label: string }> = [
      { key: 'bleu', label: 'BLEU' },
      { key: 'rouge_l', label: 'ROUGE-L' },
      { key: 'semantic_similarity', label: 'Semantic Similarity' },
      { key: 'relevance', label: 'Relevance' },
      { key: 'readability', label: 'Readability' },
      { key: 'diversity', label: 'Diversity' },
    ];
    return keys
      .map(({ key, label }) => {
        const row: Record<string, string | number | null> = { metric: label };
        let hasAny = false;
        comparison.method_summaries.forEach((summary) => {
          const val = summary.metric_averages[key];
          if (typeof val === 'number') {
            hasAny = true;
          }
          row[summary.method] = typeof val === 'number' ? Number(val.toFixed(4)) : null;
        });
        return hasAny ? row : null;
      })
      .filter((row): row is Record<string, string | number | null> => row !== null);
  }, [comparison]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Model Performance &amp; Evaluation
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Honest benchmarking across Standard LLM, RAG + Few-Shot, and verified LoRA adapters
            using controlled evaluation datasets and 1–5 human review.
          </p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          onClick={() => void loadAll(true)}
          isLoading={refreshing}
          leftIcon={<RefreshCw className="h-4 w-4" />}
        >
          Refresh Capabilities
        </Button>
      </div>

      {/* Approach Readiness Cards */}
      <div className="grid gap-4 md:grid-cols-3">
        {methodCapabilities.map((item) => {
          const meta = APPROACH_META[item.method] ?? APPROACH_META.standard_llm;
          const badgeVariant = item.available
            ? 'success'
            : item.status === 'not_configured'
              ? 'warning'
              : 'default';
          return (
            <Card key={item.method}>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-100">
                    {meta.icon}
                  </div>
                  <Badge variant={badgeVariant}>
                    {item.available
                      ? 'Available'
                      : item.status === 'not_configured'
                        ? 'Not Configured'
                        : 'Unavailable'}
                  </Badge>
                </div>
                <CardTitle className="mt-3 text-base">
                  Approach {meta.letter}: {meta.title}
                </CardTitle>
                <CardDescription>{meta.subtitle}</CardDescription>
              </CardHeader>
              <CardContent>
                <p className="text-xs text-slate-600">
                  {item.reason || 'Ready to execute against selected evaluation prompts.'}
                </p>
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Metric Capability Matrix */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Metric Readiness &amp; Scope</CardTitle>
          <CardDescription>
            Reference-based metrics require explicit reference posts; optional neural scorers never
            auto-download weights silently.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {metricCapabilities.map((metric) => (
              <div
                key={metric.metric}
                className="rounded-xl border border-slate-200 bg-slate-50/60 p-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-slate-900">{metric.label}</span>
                  <Badge variant={metric.available ? 'success' : 'warning'}>
                    {metric.available ? 'Available' : 'Unavailable'}
                  </Badge>
                </div>
                <p className="mt-1 text-xs text-slate-600">{metric.method_label}</p>
                <p className="mt-1 text-[11px] text-slate-500">
                  {metric.requires_reference ? 'Requires reference post.' : 'Reference-free.'}{' '}
                  {metric.reason ? metric.reason : metric.limitation}
                </p>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Evaluation Dataset Management & Run Configuration */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Dataset Management */}
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <div>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Database className="h-4 w-4 text-brand-600" />
                  Evaluation Datasets
                </CardTitle>
                <CardDescription>
                  Create manual prompt sets or deterministic held-out splits from Stage 7 datasets.
                </CardDescription>
              </div>
              <div className="flex gap-1">
                <Button
                  size="sm"
                  variant={datasetMode === 'manual' ? 'primary' : 'ghost'}
                  onClick={() => setDatasetMode('manual')}
                >
                  Manual
                </Button>
                <Button
                  size="sm"
                  variant={datasetMode === 'stage7' ? 'primary' : 'ghost'}
                  onClick={() => setDatasetMode('stage7')}
                >
                  From Stage 7
                </Button>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <form onSubmit={(e) => void handleCreateDataset(e)} className="space-y-3">
              <Input
                label="Dataset Name"
                value={datasetName}
                onChange={(e) => setDatasetName(e.target.value)}
                placeholder="e.g., Q4 Engineering Leadership Eval"
              />
              <Input
                label="Description (optional)"
                value={datasetDesc}
                onChange={(e) => setDatasetDesc(e.target.value)}
                placeholder="Notes on prompt cohort or split"
              />

              {datasetMode === 'manual' ? (
                <>
                  <Textarea
                    label="Initial Prompt"
                    rows={2}
                    value={manualPrompt}
                    onChange={(e) => setManualPrompt(e.target.value)}
                    placeholder="Write a LinkedIn post about shipping fast without breaking reliability"
                  />
                  <div className="grid gap-3 sm:grid-cols-2">
                    <Input
                      label="Topic (optional)"
                      value={manualTopic}
                      onChange={(e) => setManualTopic(e.target.value)}
                      placeholder="Engineering reliability"
                    />
                    <Input
                      label="Reference Post (optional)"
                      value={manualReference}
                      onChange={(e) => setManualReference(e.target.value)}
                      placeholder="Explicit ground-truth post if available"
                    />
                  </div>
                </>
              ) : (
                <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-3">
                  <Select
                    label="Source Stage 7 Dataset"
                    value={sourceStage7Id}
                    onChange={(e) => setSourceStage7Id(e.target.value)}
                    options={
                      stage7Datasets.length > 0
                        ? stage7Datasets.map((d) => ({
                            value: d.id,
                            label: `${d.name} (${d.valid_records} valid records)`,
                          }))
                        : [{ value: '', label: 'No Stage 7 datasets uploaded yet' }]
                    }
                  />
                  <div className="grid gap-3 sm:grid-cols-2">
                    <Input
                      label="Deterministic Split Seed"
                      type="number"
                      min={0}
                      value={splitSeed}
                      onChange={(e) => setSplitSeed(e.target.value)}
                    />
                    <Input
                      label="Held-out Ratio (0.05–0.50)"
                      type="number"
                      step="0.05"
                      min={0.05}
                      max={0.5}
                      value={splitRatio}
                      onChange={(e) => setSplitRatio(e.target.value)}
                    />
                  </div>
                  <label className="flex items-start gap-2 text-xs text-slate-700">
                    <input
                      type="checkbox"
                      checked={treatAsReference}
                      onChange={(e) => setTreatAsReference(e.target.checked)}
                      className="mt-0.5 rounded border-slate-300"
                    />
                    <span>
                      Explicitly treat Stage 7 record text as reference outputs (off by default so
                      ordinary posts are not auto-labeled as ground truth).
                    </span>
                  </label>
                </div>
              )}

              <Button type="submit" size="sm" isLoading={creatingDataset}>
                <Plus className="mr-1 h-4 w-4" />
                Create Evaluation Dataset
              </Button>
            </form>

            {/* Saved Evaluation Datasets */}
            <div className="space-y-2 border-t border-slate-200 pt-4">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Your Evaluation Datasets ({evalDatasets.length})
              </p>
              {evalDatasets.length === 0 ? (
                <p className="text-xs text-slate-500">
                  No evaluation datasets created yet. Create a manual set or import a Stage 7 split.
                </p>
              ) : (
                <div className="space-y-2">
                  {evalDatasets.map((ds) => (
                    <div
                      key={ds.id}
                      className={`flex items-center justify-between gap-2 rounded-xl border p-3 ${
                        selectedEvalDatasetId === ds.id
                          ? 'border-brand-300 bg-brand-50/40'
                          : 'border-slate-200 bg-white'
                      }`}
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-slate-900">{ds.name}</p>
                        <p className="text-xs text-slate-500">
                          {ds.eligible_examples} usable • {ds.excluded_examples} excluded •{' '}
                          {ds.duplicates_removed} deduped • {ds.reference_count} refs
                        </p>
                      </div>
                      <div className="flex shrink-0 items-center gap-1">
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => void handleInspectDataset(ds.id)}
                        >
                          Inspect
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          aria-label={`Delete ${ds.name}`}
                          onClick={() => void handleDeleteDataset(ds.id)}
                        >
                          <Trash2 className="h-4 w-4 text-rose-600" />
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {selectedDatasetDetail && (
              <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-3">
                <div className="flex items-center justify-between">
                  <p className="text-xs font-semibold text-slate-900">
                    Dataset Examples: {selectedDatasetDetail.dataset.name}
                  </p>
                  <Badge variant={selectedDatasetDetail.dataset.has_references ? 'success' : 'info'}>
                    {selectedDatasetDetail.dataset.has_references
                      ? `${selectedDatasetDetail.dataset.reference_count} Reference(s)`
                      : 'Reference-free'}
                  </Badge>
                </div>
                <div className="max-h-40 space-y-1.5 overflow-y-auto">
                  {selectedDatasetDetail.examples.map((ex) => (
                    <div
                      key={ex.id}
                      className="rounded-lg border border-slate-200 bg-white p-2 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-slate-800">{ex.prompt_text}</span>
                        <Badge variant={ex.eligible ? 'success' : 'danger'}>
                          {ex.eligible ? 'Eligible' : 'Excluded'}
                        </Badge>
                      </div>
                      {ex.exclusion_reason && (
                        <p className="mt-1 text-rose-600">Reason: {ex.exclusion_reason}</p>
                      )}
                    </div>
                  ))}
                </div>
                <form onSubmit={(e) => void handleAddExample(e)} className="grid gap-2 sm:grid-cols-3">
                  <Input
                    label="Add Prompt"
                    value={extraPrompt}
                    onChange={(e) => setExtraPrompt(e.target.value)}
                    placeholder="Additional prompt"
                  />
                  <Input
                    label="Topic"
                    value={extraTopic}
                    onChange={(e) => setExtraTopic(e.target.value)}
                    placeholder="Optional topic"
                  />
                  <Input
                    label="Reference Post"
                    value={extraReference}
                    onChange={(e) => setExtraReference(e.target.value)}
                    placeholder="Optional reference"
                  />
                  <div className="sm:col-span-3">
                    <Button type="submit" size="sm" variant="secondary" isLoading={addingExample}>
                      Add Example
                    </Button>
                  </div>
                </form>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Evaluation Run Configuration */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Play className="h-4 w-4 text-brand-600" />
              Configure &amp; Launch Evaluation Run
            </CardTitle>
            <CardDescription>
              Validate method/metric prerequisites before executing bounded comparisons.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <Select
              label="Evaluation Dataset"
              value={selectedEvalDatasetId}
              onChange={(e) => setSelectedEvalDatasetId(e.target.value)}
              options={
                evalDatasets.length > 0
                  ? evalDatasets.map((d) => ({
                      value: d.id,
                      label: `${d.name} (${d.eligible_examples} eligible)`,
                    }))
                  : [{ value: '', label: 'Create or import an evaluation dataset first' }]
              }
            />
            <div className="grid gap-3 sm:grid-cols-2">
              <Input
                label="Run Name"
                value={runName}
                onChange={(e) => setRunName(e.target.value)}
              />
              <Input
                label={`Sample Limit (max ${capabilities?.max_examples_per_run ?? 50})`}
                type="number"
                min={1}
                max={capabilities?.max_examples_per_run ?? 50}
                value={sampleLimit}
                onChange={(e) => setSampleLimit(e.target.value)}
              />
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <Select
                label="LLM Provider (Standard / RAG)"
                value={provider}
                onChange={(e) => setProvider(e.target.value as '' | 'groq' | 'gemini')}
                options={[
                  { value: '', label: 'Configured Default Provider' },
                  { value: 'groq', label: 'Groq' },
                  { value: 'gemini', label: 'Gemini' },
                ]}
              />
              <Select
                label="RAG Indexed Dataset (for RAG + Few-Shot)"
                value={selectedRagDatasetId}
                onChange={(e) => setSelectedRagDatasetId(e.target.value)}
                options={
                  ragIndexes.length > 0
                    ? [
                        { value: '', label: 'All Ready User Indexes' },
                        ...ragIndexes.map((idx) => ({
                          value: idx.dataset_id,
                          label: `${
                            stage7Datasets.find((d) => d.id === idx.dataset_id)?.name || idx.dataset_id
                          } (${idx.status})`,
                        })),
                      ]
                    : [{ value: '', label: 'No RAG indexes available' }]
                }
              />
            </div>

            {selectedMethods.includes('local_lora') && (
              <Select
                label="Verified LoRA Adapter"
                value={selectedAdapterId}
                onChange={(e) => setSelectedAdapterId(e.target.value)}
                options={
                  adapters.length > 0
                    ? [
                        { value: '', label: 'Select verified adapter...' },
                        ...adapters.map((a) => ({
                          value: a.id,
                          label: `${a.name} (${a.artifact_verified && a.status === 'ready' ? 'Ready' : 'Not Verified'})`,
                        })),
                      ]
                    : [{ value: '', label: 'No registered adapters' }]
                }
              />
            )}

            <div>
              <p className="mb-1.5 text-sm font-medium text-slate-700">Generation Approaches</p>
              <div className="flex flex-wrap gap-3">
                {(['standard_llm', 'rag_few_shot', 'local_lora'] as EvaluationApproach[]).map(
                  (method) => (
                    <label key={method} className="flex items-center gap-1.5 text-xs text-slate-700">
                      <input
                        type="checkbox"
                        checked={selectedMethods.includes(method)}
                        onChange={() => toggleMethod(method)}
                        className="rounded border-slate-300"
                      />
                      <span>{APPROACH_META[method].title}</span>
                    </label>
                  ),
                )}
              </div>
            </div>

            <div>
              <p className="mb-1.5 text-sm font-medium text-slate-700">Metrics</p>
              <div className="flex flex-wrap gap-2">
                {metricCapabilities.map((m) => (
                  <label
                    key={m.metric}
                    className="flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1 text-xs text-slate-700"
                  >
                    <input
                      type="checkbox"
                      checked={selectedMetrics.includes(m.metric)}
                      onChange={() => toggleMetric(m.metric)}
                      className="rounded border-slate-300"
                    />
                    <span>
                      {m.label} ({m.requires_reference ? 'ref' : 'ref-free'})
                    </span>
                  </label>
                ))}
              </div>
            </div>

            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => void handleValidateConfig()}
                isLoading={validating}
              >
                Validate Configuration
              </Button>
              <Button
                variant="primary"
                size="sm"
                onClick={() => void handleCreateRun()}
                isLoading={runningEval}
                leftIcon={<Play className="h-4 w-4" />}
              >
                Run Evaluation
              </Button>
            </div>

            {validationResult && (
              <div className="space-y-1.5 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="flex items-center gap-1.5 font-semibold text-slate-900">
                  {validationResult.valid ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  ) : (
                    <ShieldAlert className="h-4 w-4 text-amber-600" />
                  )}
                  <span>
                    Runnable Methods:{' '}
                    {validationResult.runnable_methods.join(', ') || 'None'}
                  </span>
                </div>
                {Object.entries(validationResult.blocked_methods).map(([m, reason]) => (
                  <p key={m} className="text-amber-700">
                    Blocked {m}: {reason}
                  </p>
                ))}
                {Object.entries(validationResult.unavailable_metrics).map(([m, reason]) => (
                  <p key={m} className="text-slate-600">
                    Unavailable metric {m}: {reason}
                  </p>
                ))}
                {validationResult.warnings.map((w, idx) => (
                  <p key={idx} className="text-amber-700">
                    Warning: {w}
                  </p>
                ))}
                {validationResult.errors.map((errMsg, idx) => (
                  <p key={idx} className="text-rose-600">
                    Error: {errMsg}
                  </p>
                ))}
              </div>
            )}

            {/* Run History */}
            <div className="space-y-2 border-t border-slate-200 pt-4">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Evaluation Runs ({runs.length})
              </p>
              {runs.length === 0 ? (
                <p className="text-xs text-slate-500">No evaluation runs recorded yet.</p>
              ) : (
                <div className="space-y-2">
                  {runs.map((r) => (
                    <div
                      key={r.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 p-3"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="truncate text-sm font-medium text-slate-900">
                            {r.run_name}
                          </span>
                          <Badge variant={runStatusVariant(r.status)}>{r.status}</Badge>
                        </div>
                        <p className="text-xs text-slate-500">
                          {r.examples_succeeded}/{r.examples_total} succeeded • {r.examples_failed}{' '}
                          failed • {formatDateTime(r.created_at)}
                        </p>
                      </div>
                      <div className="flex items-center gap-1">
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => void loadComparisonForRun(r.id)}
                        >
                          View &amp; Compare
                        </Button>
                        {(r.status === 'queued' || r.status === 'running') && (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => void handleCancelRun(r.id)}
                          >
                            Cancel
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Results Chart & Fair Comparison */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <BarChart3 className="h-4 w-4 text-brand-600" />
                Comparative Benchmark Results
              </CardTitle>
              <CardDescription>
                Side-by-side comparison over identical prompts; incomplete or non-comparable runs
                never declare an artificial winner.
              </CardDescription>
            </div>
            {comparison && (
              <Badge variant={comparison.comparable ? 'success' : 'warning'}>
                {comparison.comparable ? 'Comparable' : 'Not Comparable'}
              </Badge>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-6">
          {loading || loadingComparison ? (
            <LoadingSpinner label="Checking evaluation runs..." />
          ) : !comparison || comparison.method_summaries.length === 0 ? (
            <EmptyState
              icon={<BarChart3 className="h-6 w-6" />}
              title="No evaluation results available yet."
              description="Create or import an evaluation dataset, validate your configuration, and execute an evaluation run to compare real outputs across available pipelines."
            />
          ) : (
            <>
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs space-y-1">
                <p className="font-semibold text-slate-900">
                  Run: {comparison.run_name} ({comparison.run_status})
                </p>
                {comparison.winner_declaration ? (
                  <p className="text-emerald-700 font-medium">{comparison.winner_declaration}</p>
                ) : (
                  <p className="text-amber-700">
                    No automatic winner declared — inspect comparability notes and human reviews
                    below.
                  </p>
                )}
                {comparison.comparability_notes.map((note, idx) => (
                  <p key={idx} className="text-slate-600 flex items-center gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-600 shrink-0" />
                    <span>{note}</span>
                  </p>
                ))}
              </div>

              {chartData.length > 0 && (
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="metric" tick={{ fontSize: 12 }} />
                      <YAxis domain={[0, 1]} tick={{ fontSize: 12 }} />
                      <Tooltip />
                      <Legend />
                      {comparison.method_summaries.map((summary, idx) => {
                        const colors = ['#475569', '#2563eb', '#059669'];
                        return (
                          <Bar
                            key={summary.method}
                            dataKey={summary.method}
                            fill={colors[idx % colors.length]}
                            radius={[4, 4, 0, 0]}
                          />
                        );
                      })}
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}

              {/* Method Summary Table */}
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-2 pr-3 font-medium">Method</th>
                      <th className="py-2 px-3 font-medium">Succeeded / Failed</th>
                      <th className="py-2 px-3 font-medium">Avg Latency (ms)</th>
                      <th className="py-2 px-3 font-medium">Tokens</th>
                      <th className="py-2 px-3 font-medium">BLEU</th>
                      <th className="py-2 px-3 font-medium">ROUGE-L</th>
                      <th className="py-2 px-3 font-medium">Relevance</th>
                      <th className="py-2 px-3 font-medium">Human Overall (1–5)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {comparison.method_summaries.map((m) => (
                      <tr key={m.method}>
                        <td className="py-2.5 pr-3 font-medium text-slate-900">
                          {APPROACH_META[m.method as EvaluationApproach]?.title ?? m.method}
                        </td>
                        <td className="py-2.5 px-3 text-slate-700">
                          {m.completed_count} / {m.failed_count}
                        </td>
                        <td className="py-2.5 px-3 text-slate-700">
                          {m.avg_latency_ms !== null ? `${Math.round(m.avg_latency_ms)} ms` : 'N/A'}
                        </td>
                        <td className="py-2.5 px-3 text-slate-700">
                          {m.total_tokens !== null ? m.total_tokens : 'N/A'}
                        </td>
                        <td className="py-2.5 px-3 text-slate-700">
                          {formatMetricScore(m.metric_averages.bleu)}
                        </td>
                        <td className="py-2.5 px-3 text-slate-700">
                          {formatMetricScore(m.metric_averages.rouge_l)}
                        </td>
                        <td className="py-2.5 px-3 text-slate-700">
                          {formatMetricScore(m.metric_averages.relevance)}
                        </td>
                        <td className="py-2.5 px-3 text-slate-700">
                          {m.human_review_count > 0 && m.human_review_averages.overall_quality
                            ? `${m.human_review_averages.overall_quality.toFixed(2)} (${m.human_review_count})`
                            : 'No reviews yet'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Aligned Prompt-by-Prompt Comparison & 1-5 Human Review */}
              <div className="space-y-4">
                <h3 className="text-sm font-semibold text-slate-900">
                  Prompt-by-Prompt Outputs &amp; Human Review
                </h3>
                {comparison.aligned_examples.map((item, idx) => (
                  <div
                    key={item.evaluation_example_id || idx}
                    className="rounded-xl border border-slate-200 p-4 space-y-3"
                  >
                    <div>
                      <p className="text-xs font-semibold uppercase text-slate-500">
                        Prompt {idx + 1} {item.topic ? `• ${item.topic}` : ''}
                      </p>
                      <p className="mt-0.5 text-sm font-medium text-slate-900">
                        {item.prompt_text || 'Prompt unavailable'}
                      </p>
                      {item.reference_post && (
                        <p className="mt-1 rounded-lg bg-slate-50 p-2 text-xs text-slate-600">
                          <span className="font-semibold">Reference Post:</span>{' '}
                          {item.reference_post}
                        </p>
                      )}
                    </div>

                    <div className="grid gap-3 md:grid-cols-3">
                      {Object.entries(item.outputs_by_method).map(([methodKey, res]) => {
                        const reviewBundle = reviewsByResult[res.id];
                        return (
                          <div
                            key={res.id}
                            className="flex flex-col justify-between rounded-xl border border-slate-200 bg-slate-50/50 p-3 space-y-2"
                          >
                            <div className="space-y-2">
                              <div className="flex items-center justify-between gap-2">
                                <span className="text-xs font-semibold text-slate-900">
                                  {APPROACH_META[methodKey as EvaluationApproach]?.title ?? methodKey}
                                </span>
                                <Badge variant={res.status === 'completed' ? 'success' : 'danger'}>
                                  {res.status}
                                </Badge>
                              </div>
                              {res.status === 'completed' && res.generated_content ? (
                                <p className="whitespace-pre-wrap text-xs text-slate-700">
                                  {res.generated_content}
                                </p>
                              ) : (
                                <div className="flex items-start gap-1.5 text-xs text-rose-700">
                                  <XCircle className="h-4 w-4 shrink-0 mt-0.5" />
                                  <span>{res.error_message || 'Generation failed.'}</span>
                                </div>
                              )}
                            </div>

                            {res.status === 'completed' && (
                              <div className="space-y-2 border-t border-slate-200 pt-2">
                                <div className="flex items-center justify-between text-[11px] text-slate-500">
                                  <span>
                                    {res.latency_ms !== null ? `${res.latency_ms} ms` : 'N/A'} •{' '}
                                    {res.total_tokens !== null ? `${res.total_tokens} tok` : 'N/A'}
                                  </span>
                                  <Button
                                    size="sm"
                                    variant="ghost"
                                    onClick={() => void handleOpenReview(res)}
                                    leftIcon={<MessageSquarePlus className="h-3.5 w-3.5" />}
                                  >
                                    Review (1–5)
                                  </Button>
                                </div>

                                {openReviewResultId === res.id && (
                                  <div className="space-y-2 rounded-lg border border-slate-200 bg-white p-2.5 text-xs">
                                    {(
                                      [
                                        ['relevance', 'Relevance'],
                                        ['readability', 'Readability'],
                                        ['professional_tone', 'Professional Tone'],
                                        ['engagement_potential', 'Engagement'],
                                        ['originality', 'Originality'],
                                        ['overall_quality', 'Overall Quality'],
                                      ] as Array<[keyof CreateHumanReviewRequest, string]>
                                    ).map(([field, label]) => (
                                      <label
                                        key={field}
                                        className="flex items-center justify-between gap-2"
                                      >
                                        <span className="text-slate-700">{label}</span>
                                        <input
                                          type="number"
                                          min={1}
                                          max={5}
                                          aria-label={label}
                                          value={Number(reviewDraft[field] ?? 4)}
                                          onChange={(e) =>
                                            setReviewDraft((prev) => ({
                                              ...prev,
                                              [field]: Math.min(
                                                5,
                                                Math.max(1, Number(e.target.value) || 1),
                                              ),
                                            }))
                                          }
                                          className="w-16 rounded border border-slate-300 px-2 py-0.5 text-right"
                                        />
                                      </label>
                                    ))}
                                    <Textarea
                                      label="Reviewer Comment (optional)"
                                      rows={2}
                                      value={reviewDraft.comment ?? ''}
                                      onChange={(e) =>
                                        setReviewDraft((prev) => ({
                                          ...prev,
                                          comment: e.target.value,
                                        }))
                                      }
                                    />
                                    <Button
                                      size="sm"
                                      isLoading={submittingReview}
                                      onClick={() => void handleSubmitReview(res.id)}
                                    >
                                      Submit 1–5 Review
                                    </Button>

                                    {reviewBundle && reviewBundle.count > 0 && (
                                      <div className="border-t border-slate-200 pt-2 space-y-1">
                                        <p className="font-semibold text-slate-800">
                                          Saved Reviews ({reviewBundle.count}) • Avg Overall:{' '}
                                          {reviewBundle.dimension_averages.overall_quality?.toFixed(2)}
                                        </p>
                                        {reviewBundle.reviews.map((rev) => (
                                          <p key={rev.id} className="text-slate-600">
                                            Overall {rev.overall_quality}/5
                                            {rev.comment ? ` — "${rev.comment}"` : ''}
                                          </p>
                                        ))}
                                      </div>
                                    )}
                                  </div>
                                )}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
};
