import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  Database,
  Download,
  Edit3,
  Hash,
  RefreshCw,
  Save,
  Search,
  Sparkles,
} from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { EmptyState, LoadingSpinner } from '../components/ui/Feedback';
import { Badge, Input, Select, Textarea } from '../components/ui/FormControls';
import { useClipboard } from '../hooks/useClipboard';
import { useToast } from '../hooks/useToast';
import { datasetsApiService } from '../services/datasetService';
import { finetuningService } from '../services/finetuningService';
import { generationService } from '../services/generationService';
import { healthService } from '../services/healthService';
import { ragService } from '../services/ragService';
import { userService } from '../services/userService';
import {
  buildSafeFilename,
  formatPostDownloadBody,
  triggerTextDownload,
} from '../utils/download';
import { ApiClientError } from '../types/api';
import type { Stage7DatasetSummary } from '../types/dataset';
import type { FineTunedAdapter } from '../types/finetuning';
import type { HealthResponse } from '../types/health';
import type {
  AIProviderSelection,
  ContentLength,
  GenerationMode,
  PostFormat,
  Stage6GeneratedPost,
  WritingTone,
} from '../types/post';
import type { DatasetIndexResponse, RAGRetrieveResponse } from '../types/rag';
import { extractHashtags } from '../utils/validation';

const POST_FORMAT_OPTIONS: Array<{ value: PostFormat; label: string }> = [
  { value: 'standard', label: 'Standard LinkedIn Post' },
  { value: 'storytelling', label: 'Storytelling Post' },
  { value: 'educational', label: 'Educational Post' },
  { value: 'list_based', label: 'List-Based Post' },
  { value: 'thought_leadership', label: 'Thought Leadership Post' },
  { value: 'problem_solution', label: 'Problem & Solution Post' },
  { value: 'personal_experience', label: 'Personal Experience Post' },
  { value: 'announcement', label: 'Announcement Post' },
];

const WRITING_TONE_OPTIONS: Array<{ value: WritingTone; label: string }> = [
  { value: 'professional', label: 'Professional' },
  { value: 'conversational', label: 'Conversational' },
  { value: 'inspirational', label: 'Inspirational' },
  { value: 'educational', label: 'Educational' },
  { value: 'thought_leadership', label: 'Thought Leadership' },
  { value: 'friendly', label: 'Friendly' },
  { value: 'storytelling', label: 'Storytelling' },
  { value: 'persuasive', label: 'Persuasive' },
];

const AUDIENCE_PRESETS = [
  'Business Professionals',
  'Software Developers',
  'Technology Professionals',
  'Entrepreneurs',
  'Founders',
  'Recruiters',
  'Students',
  'General LinkedIn Audience',
  'custom',
] as const;

const LENGTH_OPTIONS: Array<{ value: ContentLength; label: string }> = [
  { value: 'short', label: 'Short (60–110 words)' },
  { value: 'medium', label: 'Medium (120–210 words)' },
  { value: 'long', label: 'Long (220–340 words)' },
];

const PROVIDER_OPTIONS: Array<{ value: AIProviderSelection; label: string }> = [
  { value: 'auto', label: 'Default (Groq Primary)' },
  { value: 'groq', label: 'Groq Cloud API' },
  { value: 'gemini', label: 'Google Gemini API' },
];

function parseKeywordList(raw: string): string[] {
  return raw
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)
    .slice(0, 10);
}

function parseHashtagInput(raw: string): string[] {
  return raw
    .split(/[,\s]+/)
    .map((item) => item.trim())
    .filter(Boolean)
    .map((tag) => (tag.startsWith('#') ? tag : `#${tag}`))
    .slice(0, 15);
}

function mapGenerationError(err: unknown): string {
  if (!(err instanceof ApiClientError)) {
    return 'Unable to generate post right now. Please try again.';
  }
  switch (err.errorCode) {
    case 'AI_PROVIDER_NOT_CONFIGURED':
      return `${err.detail} Add the provider API key in the backend environment to enable generation.`;
    case 'AI_PROVIDER_AUTH_ERROR':
      return `${err.detail} Verify your backend provider API key.`;
    case 'AI_RATE_LIMIT_EXCEEDED':
      return 'Rate limit reached. Please pause briefly and try again.';
    case 'AI_PROVIDER_TIMEOUT':
    case 'REQUEST_TIMEOUT':
      return 'Generation timed out before the AI provider responded. Try again or pick another provider.';
    case 'RAG_NO_INDEXED_DATASETS':
    case 'RAG_DATASET_NOT_INDEXED':
    case 'RAG_NO_RELEVANT_EXAMPLES':
    case 'RAG_INDEX_DIMENSION_MISMATCH':
    case 'RAG_INDEX_MODEL_MISMATCH':
    case 'EMBEDDING_MODEL_UNAVAILABLE':
    case 'DATASET_ACCESS_DENIED':
    case 'FINE_TUNED_MODEL_UNAVAILABLE':
    case 'ADAPTER_NOT_READY':
    case 'ADAPTER_ACCESS_DENIED':
    case 'ADAPTER_NOT_FOUND':
      return err.detail;
    case 'SESSION_EXPIRED':
      return 'Your login session expired. Please sign in again.';
    case 'NETWORK_ERROR':
      return 'Unable to reach the PostPilot backend API. Verify the server is running.';
    default:
      return err.detail;
  }
}

export const GeneratorPage: React.FC = () => {
  const { showToast } = useToast();
  const { copied, copy } = useClipboard();

  const [topic, setTopic] = useState('');
  const [description, setDescription] = useState('');
  const [audiencePreset, setAudiencePreset] = useState<string>('Software Developers');
  const [customAudience, setCustomAudience] = useState('');
  const [tone, setTone] = useState<WritingTone>('professional');
  const [postFormat, setPostFormat] = useState<PostFormat>('educational');
  const [length, setLength] = useState<ContentLength>('medium');
  const [keywordsText, setKeywordsText] = useState('');
  const [callToAction, setCallToAction] = useState('');
  const [provider, setProvider] = useState<AIProviderSelection>('auto');
  const [includeEmojis, setIncludeEmojis] = useState(false);
  const [includeHashtags, setIncludeHashtags] = useState(true);

  const [generationMode, setGenerationMode] = useState<GenerationMode>('standard');
  const [indexedDatasetOptions, setIndexedDatasetOptions] = useState<
    Array<{ dataset: Stage7DatasetSummary; index: DatasetIndexResponse }>
  >([]);
  const [selectedDatasetIds, setSelectedDatasetIds] = useState<string[]>([]);
  const [retrievalTopK, setRetrievalTopK] = useState(3);
  const [similarityThreshold, setSimilarityThreshold] = useState(0.25);
  const [isRetrievingPreview, setIsRetrievingPreview] = useState(false);
  const [retrievalPreview, setRetrievalPreview] = useState<RAGRetrieveResponse | null>(null);
  const [showExamplesDrawer, setShowExamplesDrawer] = useState(false);
  const [readyAdapters, setReadyAdapters] = useState<FineTunedAdapter[]>([]);
  const [selectedAdapterId, setSelectedAdapterId] = useState('');

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [formErrors, setFormErrors] = useState<{ topic?: string; audience?: string }>({});
  const [isGenerating, setIsGenerating] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const [generatedPost, setGeneratedPost] = useState<Stage6GeneratedPost | null>(null);
  const [isEditing, setIsEditing] = useState(false);
  const [draftText, setDraftText] = useState('');
  const [draftHashtags, setDraftHashtags] = useState('');

  const requestSeqRef = useRef(0);
  const abortControllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      const [healthResult, prefsResult] = await Promise.allSettled([
        healthService.getHealth(controller.signal),
        userService.getPreferences(controller.signal),
      ]);
      if (!controller.signal.aborted && healthResult.status === 'fulfilled') {
        setHealth(healthResult.value);
      }
      if (!controller.signal.aborted && prefsResult.status === 'fulfilled') {
        const prefs = prefsResult.value;
        setTone(prefs.default_tone);
        setPostFormat(prefs.default_post_format);
        setLength(prefs.default_length);
        setProvider(prefs.default_provider);
        setGenerationMode(prefs.default_generation_mode);
        setIncludeHashtags(prefs.include_hashtags);
        setIncludeEmojis(prefs.include_emojis);
        if (prefs.default_call_to_action) {
          setCallToAction(prefs.default_call_to_action);
        }
        if (prefs.default_keywords.length > 0) {
          setKeywordsText(prefs.default_keywords.join(', '));
        }
        if ((AUDIENCE_PRESETS as readonly string[]).includes(prefs.default_audience) && prefs.default_audience !== 'custom') {
          setAudiencePreset(prefs.default_audience);
        } else if (prefs.default_audience) {
          setAudiencePreset('custom');
          setCustomAudience(prefs.default_audience);
        }
      }
      try {
        const [datasetsRes, indexesRes] = await Promise.all([
          datasetsApiService.listDatasets({ page: 1, page_size: 50 }, controller.signal),
          ragService.listIndexes(controller.signal),
        ]);
        if (!controller.signal.aborted) {
          const idxByDataset = new Map(
            indexesRes
              .filter((idx) => idx.status === 'indexed' && idx.vector_count > 0)
              .map((idx) => [idx.dataset_id, idx]),
          );
          const paired = datasetsRes.items
            .map((dataset) => {
              const index = idxByDataset.get(dataset.id);
              return index ? { dataset, index } : null;
            })
            .filter(
              (entry): entry is { dataset: Stage7DatasetSummary; index: DatasetIndexResponse } =>
                entry !== null,
            );
          setIndexedDatasetOptions(paired);
        }
      } catch {
        // Non-blocking Stage 8 index discovery
      }
      try {
        const adaptersRes = await finetuningService.listAdapters(controller.signal);
        if (!controller.signal.aborted) {
          const verified = adaptersRes.filter(
            (item) => item.status === 'ready' && item.artifact_verified,
          );
          setReadyAdapters(verified);
          if (verified.length > 0 && verified[0]) {
            setSelectedAdapterId(verified[0].id);
          }
        }
      } catch {
        // Non-blocking Stage 9 optional adapter discovery
      }
    })();

    return () => {
      controller.abort();
      abortControllerRef.current?.abort();
    };
  }, []);

  const resolvedAudience =
    audiencePreset === 'custom' ? customAudience.trim() : audiencePreset.trim();

  const validateInputs = (): boolean => {
    const next: { topic?: string; audience?: string } = {};
    if (topic.trim().length < 3) {
      next.topic = 'Please enter a topic (at least 3 characters).';
    }
    if (audiencePreset === 'custom' && customAudience.trim().length < 2) {
      next.audience = 'Enter a custom audience (at least 2 characters).';
    }
    setFormErrors(next);
    return Object.keys(next).length === 0;
  };

  const applyGeneratedResult = (result: Stage6GeneratedPost, toastTitle: string) => {
    setGeneratedPost(result);
    setDraftText(result.edited_content ?? result.content);
    setDraftHashtags((result.hashtags ?? []).join(' '));
    setIsEditing(false);
    showToast({
      title: toastTitle,
      description: `Generated with ${result.provider} (${result.model}).`,
      variant: 'success',
    });
  };

  const executeGeneration = async (mode: 'generate' | 'regenerate') => {
    if (isGenerating) return;
    if (!validateInputs()) return;

    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;
    const seq = ++requestSeqRef.current;

    setErrorBanner(null);
    setIsGenerating(true);

    try {
      const explicitProvider = provider === 'auto' ? undefined : provider;
      const result =
        mode === 'regenerate' && generatedPost
          ? await generationService.regeneratePost(
              generatedPost.generation_id,
              explicitProvider,
              controller.signal,
            )
          : await generationService.generateSingle(
              {
                topic: topic.trim(),
                description: description.trim() || undefined,
                target_audience: resolvedAudience || 'Business Professionals',
                tone,
                post_format: postFormat,
                length,
                keywords: parseKeywordList(keywordsText),
                call_to_action: callToAction.trim() || undefined,
                provider: explicitProvider,
                include_hashtags: includeHashtags,
                include_emojis: includeEmojis,
                generation_mode: generationMode,
                dataset_ids:
                  generationMode === 'rag_few_shot' && selectedDatasetIds.length > 0
                    ? selectedDatasetIds
                    : undefined,
                retrieval_top_k: generationMode === 'rag_few_shot' ? retrievalTopK : undefined,
                similarity_threshold:
                  generationMode === 'rag_few_shot' ? similarityThreshold : undefined,
                adapter_id:
                  generationMode === 'local_lora' && selectedAdapterId
                    ? selectedAdapterId
                    : undefined,
              },
              controller.signal,
            );

      if (seq !== requestSeqRef.current || controller.signal.aborted) {
        return;
      }
      setShowExamplesDrawer(Boolean(result.generation_metadata.rag_enabled));
      applyGeneratedResult(result, mode === 'regenerate' ? 'Post regenerated' : 'Post generated');
    } catch (err) {
      if (err instanceof ApiClientError && err.isAborted) {
        return;
      }
      if (seq !== requestSeqRef.current) {
        return;
      }
      const message = mapGenerationError(err);
      setErrorBanner(message);
      showToast({ title: 'Generation failed', description: message, variant: 'error' });
    } finally {
      if (seq === requestSeqRef.current) {
        setIsGenerating(false);
      }
    }
  };

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    void executeGeneration('generate');
  };

  const handleToggleDatasetId = (datasetId: string) => {
    setSelectedDatasetIds((prev) =>
      prev.includes(datasetId) ? prev.filter((id) => id !== datasetId) : [...prev, datasetId],
    );
  };

  const handlePreviewRetrieval = async () => {
    if (isRetrievingPreview) return;
    if (!validateInputs()) return;
    setErrorBanner(null);
    setIsRetrievingPreview(true);
    try {
      const preview = await ragService.retrievePreview({
        topic: topic.trim(),
        description: description.trim() || undefined,
        target_audience: resolvedAudience || 'Business Professionals',
        tone,
        post_format: postFormat,
        keywords: parseKeywordList(keywordsText),
        dataset_ids: selectedDatasetIds.length > 0 ? selectedDatasetIds : undefined,
        top_k: retrievalTopK,
        similarity_threshold: similarityThreshold,
      });
      setRetrievalPreview(preview);
      if (preview.examples.length === 0) {
        showToast({
          title: 'No relevant examples found',
          description: 'Try lowering the minimum similarity threshold or selecting another dataset.',
          variant: 'info',
        });
      }
    } catch (err) {
      const message = mapGenerationError(err);
      setErrorBanner(message);
      showToast({ title: 'Retrieval failed', description: message, variant: 'error' });
    } finally {
      setIsRetrievingPreview(false);
    }
  };

  const handleSave = async () => {
    if (!generatedPost || isSaving) return;
    const cleanedDraft = draftText.trim();
    if (!cleanedDraft) {
      showToast({
        title: 'Cannot save empty post',
        description: 'Post content cannot be blank.',
        variant: 'error',
      });
      return;
    }

    setIsSaving(true);
    setErrorBanner(null);
    try {
      const updated = await generationService.updatePost(generatedPost.post_id, {
        edited_content: cleanedDraft,
        hashtags: parseHashtagInput(draftHashtags),
        is_saved: true,
      });
      setGeneratedPost(updated);
      setDraftText(updated.edited_content ?? updated.content);
      setDraftHashtags((updated.hashtags ?? []).join(' '));
      setIsEditing(false);
      showToast({
        title: 'Post saved',
        description: 'Your generated post and edits were saved to your account.',
        variant: 'success',
      });
    } catch (err) {
      const message = mapGenerationError(err);
      setErrorBanner(message);
      showToast({ title: 'Save failed', description: message, variant: 'error' });
    } finally {
      setIsSaving(false);
    }
  };

  const activeText = isEditing
    ? draftText
    : (generatedPost?.edited_content ?? generatedPost?.content ?? '');

  const parsedTags = isEditing
    ? parseHashtagInput(draftHashtags)
    : generatedPost?.hashtags?.length
      ? generatedPost.hashtags
      : extractHashtags(activeText);

  const copyPayload =
    parsedTags.length > 0 && !activeText.includes(parsedTags[0] ?? '')
      ? `${activeText.trim()}\n\n${parsedTags.join(' ')}`
      : activeText;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            LinkedIn Post Generator
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Generate grounded, editable LinkedIn posts powered by Groq or Google Gemini.
          </p>
        </div>
        {health && (
          <div className="flex flex-wrap gap-2">
            <Badge variant={health.groq_configured ? 'success' : 'warning'}>
              Groq: {health.groq_configured ? 'Ready' : 'Key Not Set'}
            </Badge>
            <Badge variant={health.gemini_configured ? 'success' : 'warning'}>
              Gemini: {health.gemini_configured ? 'Ready' : 'Key Not Set'}
            </Badge>
          </div>
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Form Controls */}
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Generation Parameters</CardTitle>
            <CardDescription>
              Configure topic, audience, tone, format, and AI provider.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-4">
              <Input
                label="Topic"
                name="topic"
                placeholder="e.g. Async database connection pooling in FastAPI"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                error={formErrors.topic}
              />

              <Textarea
                label="Description / Context"
                name="description"
                rows={2}
                placeholder="Optional angle, lessons learned, or project context..."
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />

              <div className="grid gap-4 sm:grid-cols-2">
                <Select
                  label="Post Format"
                  name="postFormat"
                  value={postFormat}
                  onChange={(e) => setPostFormat(e.target.value as PostFormat)}
                  options={POST_FORMAT_OPTIONS}
                />
                <Select
                  label="Writing Tone"
                  name="writingTone"
                  value={tone}
                  onChange={(e) => setTone(e.target.value as WritingTone)}
                  options={WRITING_TONE_OPTIONS}
                />
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <Select
                  label="Target Audience"
                  name="audiencePreset"
                  value={audiencePreset}
                  onChange={(e) => setAudiencePreset(e.target.value)}
                  options={AUDIENCE_PRESETS.map((preset) => ({
                    value: preset,
                    label: preset === 'custom' ? 'Custom Audience...' : preset,
                  }))}
                />
                <Select
                  label="Content Length"
                  name="contentLength"
                  value={length}
                  onChange={(e) => setLength(e.target.value as ContentLength)}
                  options={LENGTH_OPTIONS}
                />
              </div>

              {audiencePreset === 'custom' && (
                <Input
                  label="Custom Target Audience"
                  name="customAudience"
                  placeholder="e.g. Staff Infrastructure Engineers"
                  value={customAudience}
                  onChange={(e) => setCustomAudience(e.target.value)}
                  error={formErrors.audience}
                />
              )}

              <div className="grid gap-4 sm:grid-cols-2">
                <Select
                  label="AI Provider"
                  name="provider"
                  value={provider}
                  onChange={(e) => setProvider(e.target.value as AIProviderSelection)}
                  options={PROVIDER_OPTIONS}
                />
                <Input
                  label="Optional Keywords"
                  name="keywords"
                  placeholder="FastAPI, PostgreSQL, asyncpg"
                  value={keywordsText}
                  onChange={(e) => setKeywordsText(e.target.value)}
                />
              </div>

              <Input
                label="Optional Call to Action"
                name="callToAction"
                placeholder="e.g. How do you size pools in production?"
                value={callToAction}
                onChange={(e) => setCallToAction(e.target.value)}
              />

              <div className="rounded-xl border border-slate-200 bg-surface-50 p-3 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                    Generation Mode
                  </span>
                  <div className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5">
                    <button
                      type="button"
                      onClick={() => setGenerationMode('standard')}
                      className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                        generationMode === 'standard'
                          ? 'bg-brand-600 text-white'
                          : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      Standard AI
                    </button>
                    <button
                      type="button"
                      onClick={() => setGenerationMode('rag_few_shot')}
                      className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                        generationMode === 'rag_few_shot'
                          ? 'bg-brand-600 text-white'
                          : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      RAG + Few-Shot
                    </button>
                    <button
                      type="button"
                      onClick={() => setGenerationMode('local_lora')}
                      className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                        generationMode === 'local_lora'
                          ? 'bg-brand-600 text-white'
                          : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      Local LoRA
                    </button>
                  </div>
                </div>

                {generationMode === 'local_lora' && (
                  <div className="space-y-2 border-t border-slate-200 pt-3">
                    {readyAdapters.length > 0 ? (
                      <Select
                        label="Fine-Tuned Adapter"
                        name="selectedAdapter"
                        value={selectedAdapterId}
                        onChange={(e) => setSelectedAdapterId(e.target.value)}
                        options={readyAdapters.map((a) => ({
                          value: a.id,
                          label: `${a.name} (${a.base_model})`,
                        }))}
                      />
                    ) : (
                      <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900">
                        <p className="font-medium">No verified fine-tuned adapters available yet.</p>
                        <p className="mt-0.5 text-amber-800">
                          Fine-tuning is optional and requires an external GPU environment. View
                          hardware readiness on{' '}
                          <Link to="/fine-tuning" className="underline font-semibold">
                            Fine-Tuning
                          </Link>
                          .
                        </p>
                      </div>
                    )}
                  </div>
                )}

                {generationMode === 'rag_few_shot' && (
                  <div className="space-y-3 border-t border-slate-200 pt-3">
                    {indexedDatasetOptions.length > 0 ? (
                      <div className="space-y-1.5">
                        <p className="text-xs font-medium text-slate-700">
                          Indexed Datasets ({selectedDatasetIds.length === 0 ? 'All indexed' : `${selectedDatasetIds.length} selected`})
                        </p>
                        <div className="max-h-28 space-y-1 overflow-y-auto rounded-lg border border-slate-200 bg-white p-2">
                          {indexedDatasetOptions.map(({ dataset, index }) => (
                            <label
                              key={dataset.id}
                              className="flex items-center justify-between gap-2 text-xs text-slate-700"
                            >
                              <span className="inline-flex items-center gap-2 truncate">
                                <input
                                  type="checkbox"
                                  checked={selectedDatasetIds.includes(dataset.id)}
                                  onChange={() => handleToggleDatasetId(dataset.id)}
                                  className="h-3.5 w-3.5 rounded border-slate-300 text-brand-600"
                                />
                                <span className="truncate">{dataset.name}</span>
                              </span>
                              <span className="shrink-0 text-slate-400">
                                {index.vector_count} vecs
                              </span>
                            </label>
                          ))}
                        </div>
                      </div>
                    ) : (
                      <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900">
                        <p className="font-medium">No indexed datasets ready yet.</p>
                        <p className="mt-0.5 text-amber-800">
                          Upload and build a FAISS index on{' '}
                          <Link to="/datasets" className="underline font-semibold">
                            Datasets
                          </Link>{' '}
                          to enable semantic few-shot retrieval.
                        </p>
                      </div>
                    )}

                    <div className="grid gap-3 sm:grid-cols-2">
                      <Input
                        label="Top-K Candidates"
                        name="retrievalTopK"
                        type="number"
                        min={1}
                        max={20}
                        value={retrievalTopK}
                        onChange={(e) =>
                          setRetrievalTopK(Math.max(1, Math.min(20, Number(e.target.value) || 3)))
                        }
                      />
                      <Input
                        label="Min Similarity"
                        name="similarityThreshold"
                        type="number"
                        step="0.05"
                        min={0}
                        max={0.95}
                        value={similarityThreshold}
                        onChange={(e) =>
                          setSimilarityThreshold(
                            Math.max(-1, Math.min(1, Number(e.target.value) || 0)),
                          )
                        }
                      />
                    </div>

                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      className="w-full"
                      isLoading={isRetrievingPreview}
                      disabled={isGenerating || isRetrievingPreview}
                      onClick={() => void handlePreviewRetrieval()}
                      leftIcon={<Search className="h-3.5 w-3.5" />}
                    >
                      Preview Retrieved Examples
                    </Button>
                  </div>
                )}
              </div>

              <div className="flex flex-wrap gap-4 rounded-xl border border-slate-200 bg-surface-50 p-3">
                <label className="inline-flex items-center gap-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={includeHashtags}
                    onChange={(e) => setIncludeHashtags(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-brand-600"
                  />
                  <span>Include hashtags</span>
                </label>
                <label className="inline-flex items-center gap-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={includeEmojis}
                    onChange={(e) => setIncludeEmojis(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-brand-600"
                  />
                  <span>Include emojis</span>
                </label>
              </div>

              <Button
                type="submit"
                className="w-full"
                size="lg"
                isLoading={isGenerating}
                disabled={isGenerating}
                leftIcon={<Sparkles className="h-4 w-4" />}
              >
                Generate Post
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Generated Output Panel */}
        <Card className="lg:col-span-7">
          <CardHeader className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Generated LinkedIn Post</CardTitle>
              <CardDescription>
                Review, edit content or hashtags, copy to clipboard, regenerate, or save.
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={!activeText}
                onClick={() => void copy(copyPayload)}
                leftIcon={
                  copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />
                }
              >
                {copied ? 'Copied' : 'Copy'}
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={!generatedPost || isGenerating}
                onClick={() => {
                  if (!generatedPost) return;
                  triggerTextDownload(
                    formatPostDownloadBody(generatedPost, 'txt'),
                    buildSafeFilename(generatedPost.topic, 'txt'),
                    'txt',
                  );
                }}
                leftIcon={<Download className="h-3.5 w-3.5" />}
              >
                .txt
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={!generatedPost || isGenerating}
                onClick={() => {
                  if (!generatedPost) return;
                  triggerTextDownload(
                    formatPostDownloadBody(generatedPost, 'md'),
                    buildSafeFilename(generatedPost.topic, 'md'),
                    'md',
                  );
                }}
                leftIcon={<Download className="h-3.5 w-3.5" />}
              >
                .md
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={!generatedPost || isGenerating}
                onClick={() => setIsEditing((prev) => !prev)}
                leftIcon={<Edit3 className="h-3.5 w-3.5" />}
              >
                {isEditing ? 'Preview' : 'Edit'}
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={(!generatedPost && !topic.trim()) || isGenerating}
                onClick={() =>
                  void executeGeneration(generatedPost ? 'regenerate' : 'generate')
                }
                leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              >
                Regenerate
              </Button>
              <Button
                size="sm"
                disabled={!generatedPost || isGenerating}
                isLoading={isSaving}
                onClick={() => void handleSave()}
                leftIcon={<Save className="h-3.5 w-3.5" />}
              >
                {generatedPost?.is_saved ? 'Saved' : 'Save'}
              </Button>
            </div>
          </CardHeader>

          <CardContent className="space-y-4">
            {errorBanner && (
              <div
                role="alert"
                className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
              >
                {errorBanner}
              </div>
            )}

            {isGenerating ? (
              <div className="py-20">
                <LoadingSpinner label="Generating LinkedIn post via AI provider..." />
              </div>
            ) : generatedPost ? (
              <>
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <Badge variant="brand">
                    Provider: {generatedPost.provider} ({generatedPost.model})
                  </Badge>
                  {generatedPost.generation_metadata.rag_enabled ? (
                    <Badge variant="success">
                      RAG + Few-Shot ({generatedPost.generation_metadata.retrieved_examples?.length ?? 0}{' '}
                      examples)
                    </Badge>
                  ) : generatedPost.generation_metadata.adapter_name ? (
                    <Badge variant="success">
                      Local Fine-Tuned ({generatedPost.generation_metadata.adapter_name})
                    </Badge>
                  ) : (
                    <Badge variant="default">Standard AI</Badge>
                  )}
                  {generatedPost.generation_metadata.fallback_used && (
                    <Badge variant="warning">Fallback Used</Badge>
                  )}
                  {generatedPost.is_saved && <Badge variant="success">Saved to Account</Badge>}
                </div>

                {generatedPost.generation_metadata.rag_enabled &&
                  generatedPost.generation_metadata.retrieval_summary && (
                    <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 px-4 py-3 text-xs text-emerald-950">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold">
                          Retrieved {generatedPost.generation_metadata.retrieval_summary.selected_count}{' '}
                          of {generatedPost.generation_metadata.retrieval_summary.candidate_count}{' '}
                          FAISS candidates (cosine threshold ≥{' '}
                          {generatedPost.generation_metadata.retrieval_summary.similarity_threshold},{' '}
                          {generatedPost.generation_metadata.retrieval_summary.retrieval_latency_ms}{' '}
                          ms)
                        </span>
                        <button
                          type="button"
                          onClick={() => setShowExamplesDrawer((prev) => !prev)}
                          className="inline-flex items-center gap-1 font-semibold text-emerald-900 underline"
                        >
                          {showExamplesDrawer ? (
                            <>
                              Hide Reference Examples <ChevronUp className="h-3.5 w-3.5" />
                            </>
                          ) : (
                            <>
                              Show Reference Examples <ChevronDown className="h-3.5 w-3.5" />
                            </>
                          )}
                        </button>
                      </div>
                      {showExamplesDrawer &&
                        (generatedPost.generation_metadata.retrieved_examples ?? []).length > 0 && (
                          <div className="mt-3 space-y-2 border-t border-emerald-200 pt-2.5">
                            <p className="text-[11px] text-emerald-800">
                              Reference Examples Used (style &amp; structure inspiration only — not
                              verbatim output):
                            </p>
                            {(generatedPost.generation_metadata.retrieved_examples ?? []).map(
                              (ex) => (
                                <div
                                  key={`${ex.record_id}-${ex.rank_position}`}
                                  className="rounded-lg border border-emerald-200 bg-white p-2.5 text-slate-700"
                                >
                                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                                    <span className="font-semibold text-slate-900">
                                      #{ex.rank_position} • {ex.dataset_name} (row{' '}
                                      {ex.source_row_number})
                                    </span>
                                    <Badge variant="brand">
                                      Cosine: {ex.similarity_score.toFixed(3)}
                                    </Badge>
                                  </div>
                                  <p className="mt-1 text-xs leading-relaxed text-slate-600">
                                    {ex.excerpt}
                                  </p>
                                </div>
                              ),
                            )}
                          </div>
                        )}
                    </div>
                  )}

                {generatedPost.hook && !isEditing && (
                  <div className="rounded-xl border border-brand-100 bg-brand-50/60 px-4 py-2.5 text-xs text-brand-900">
                    <span className="font-semibold">Opening Hook:</span> {generatedPost.hook}
                  </div>
                )}

                {isEditing ? (
                  <div className="space-y-3">
                    <Textarea
                      label="Edit Post Content"
                      name="editPostContent"
                      rows={11}
                      value={draftText}
                      onChange={(e) => setDraftText(e.target.value)}
                    />
                    <Input
                      label="Edit Hashtags"
                      name="editHashtags"
                      placeholder="#FastAPI #Python"
                      value={draftHashtags}
                      onChange={(e) => setDraftHashtags(e.target.value)}
                    />
                  </div>
                ) : (
                  <div className="min-h-[240px] whitespace-pre-wrap rounded-xl border border-slate-200 bg-surface-50 p-5 text-sm leading-relaxed text-slate-800">
                    {activeText}
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4 text-xs text-slate-600">
                  <div className="flex items-center gap-4">
                    <span>
                      Characters:{' '}
                      <strong className="text-slate-900">{activeText.length}</strong>
                    </span>
                    <span>
                      Words:{' '}
                      <strong className="text-slate-900">
                        {activeText.trim() ? activeText.trim().split(/\s+/).length : 0}
                      </strong>
                    </span>
                    <span>
                      Latency:{' '}
                      <strong className="text-slate-900">
                        {generatedPost.generation_metadata.latency_ms} ms
                      </strong>
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Hash className="h-3.5 w-3.5 text-slate-400" />
                    {parsedTags.length > 0 ? (
                      parsedTags.map((tag) => (
                        <Badge key={tag} variant="brand">
                          {tag}
                        </Badge>
                      ))
                    ) : (
                      <span className="text-slate-400">No hashtags</span>
                    )}
                  </div>
                </div>
              </>
            ) : (
              <EmptyState
                icon={<Sparkles className="h-6 w-6" />}
                badgeText={
                  generationMode === 'rag_few_shot' ? 'Stage 8 RAG Ready' : 'Stage 6 AI Ready'
                }
                title="Ready to generate"
                description={
                  generationMode === 'rag_few_shot'
                    ? 'Preview retrieved examples from your indexed datasets or click Generate Post for RAG + Few-Shot generation.'
                    : 'Enter your topic, audience, tone, and format on the left, then click Generate Post to invoke the backend Groq or Gemini provider.'
                }
              />
            )}

            {retrievalPreview && (
              <div className="rounded-xl border border-slate-200 bg-surface-50 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Database className="h-4 w-4 text-brand-600" />
                    <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-800">
                      Retrieved Reference Examples Preview
                    </h3>
                  </div>
                  <Badge
                    variant={
                      retrievalPreview.summary.selected_count > 0 ? 'success' : 'warning'
                    }
                  >
                    {retrievalPreview.summary.selected_count} selected /{' '}
                    {retrievalPreview.summary.candidate_count} candidates •{' '}
                    {retrievalPreview.summary.retrieval_latency_ms} ms
                  </Badge>
                </div>
                {retrievalPreview.examples.length > 0 ? (
                  <div className="space-y-2">
                    {retrievalPreview.examples.map((ex) => (
                      <div
                        key={ex.record_id}
                        className="rounded-lg border border-slate-200 bg-white p-3 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-slate-900">
                            Rank #{ex.rank_position} • {ex.dataset_name} (row{' '}
                            {ex.source_row_number})
                          </span>
                          <div className="flex items-center gap-1.5">
                            {ex.tone && <Badge variant="default">{ex.tone}</Badge>}
                            <Badge variant="brand">
                              Cosine: {ex.similarity_score.toFixed(3)}
                            </Badge>
                          </div>
                        </div>
                        <p className="mt-1.5 text-slate-600 leading-relaxed">{ex.excerpt}</p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-slate-600">
                    No examples met similarity threshold{' '}
                    <strong>{retrievalPreview.summary.similarity_threshold}</strong>. Lower the
                    threshold or index additional examples.
                  </p>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
};
