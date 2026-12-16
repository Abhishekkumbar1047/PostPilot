import React, { useEffect, useRef, useState } from 'react';
import {
  Check,
  Copy,
  Edit3,
  Hash,
  RefreshCw,
  Save,
  Sparkles,
} from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { EmptyState, LoadingSpinner } from '../components/ui/Feedback';
import { Badge, Input, Select, Textarea } from '../components/ui/FormControls';
import { useClipboard } from '../hooks/useClipboard';
import { useToast } from '../hooks/useToast';
import { generationService } from '../services/generationService';
import { healthService } from '../services/healthService';
import { ApiClientError } from '../types/api';
import type { HealthResponse } from '../types/health';
import type {
  AIProviderSelection,
  ContentLength,
  PostFormat,
  Stage6GeneratedPost,
  WritingTone,
} from '../types/post';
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
      try {
        const res = await healthService.getHealth(controller.signal);
        if (!controller.signal.aborted) {
          setHealth(res);
        }
      } catch {
        // Non-blocking telemetry check; errors surface honestly on generate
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
              },
              controller.signal,
            );

      if (seq !== requestSeqRef.current || controller.signal.aborted) {
        return;
      }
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
                  {generatedPost.generation_metadata.fallback_used && (
                    <Badge variant="warning">Fallback Used</Badge>
                  )}
                  {generatedPost.is_saved && <Badge variant="success">Saved to Account</Badge>}
                </div>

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
                badgeText="Stage 6 AI Ready"
                title="Ready to generate"
                description="Enter your topic, audience, tone, and format on the left, then click Generate Post to invoke the backend Groq or Gemini provider."
              />
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
};
