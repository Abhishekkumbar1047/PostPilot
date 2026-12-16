import React, { useState } from 'react';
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
import { generateService, postsService } from '../services/stageServices';
import { ApiClientError } from '../types/api';
import type {
  ContentLength,
  GeneratedPostRecord,
  PostType,
  WritingTone,
} from '../types/post';
import { extractHashtags } from '../utils/validation';

const POST_TYPE_OPTIONS: Array<{ value: PostType; label: string }> = [
  { value: 'educational', label: 'Educational' },
  { value: 'professional', label: 'Professional' },
  { value: 'storytelling', label: 'Storytelling' },
  { value: 'promotional', label: 'Promotional' },
  { value: 'thought_leadership', label: 'Thought Leadership' },
  { value: 'personal_branding', label: 'Personal Branding' },
];

const WRITING_TONE_OPTIONS: Array<{ value: WritingTone; label: string }> = [
  { value: 'professional', label: 'Professional' },
  { value: 'friendly', label: 'Friendly' },
  { value: 'inspirational', label: 'Inspirational' },
  { value: 'conversational', label: 'Conversational' },
  { value: 'persuasive', label: 'Persuasive' },
];

const LENGTH_OPTIONS: Array<{ value: ContentLength; label: string }> = [
  { value: 'short', label: 'Short (50–110 words)' },
  { value: 'medium', label: 'Medium (110–220 words)' },
  { value: 'long', label: 'Long (220–350 words)' },
];

const STRATEGY_OPTIONS = [
  { value: 'rag_groq', label: 'RAG + Few-Shot (Groq)' },
  { value: 'rag_gemini', label: 'RAG + Few-Shot (Gemini)' },
  { value: 'local_lora', label: 'Local Fine-Tuned (LoRA)' },
];

export const GeneratorPage: React.FC = () => {
  const { showToast } = useToast();
  const { copied, copy } = useClipboard();

  const [topic, setTopic] = useState('');
  const [postType, setPostType] = useState<PostType>('educational');
  const [writingTone, setWritingTone] = useState<WritingTone>('professional');
  const [targetAudience, setTargetAudience] = useState('');
  const [contentLength, setContentLength] = useState<ContentLength>('medium');
  const [includeEmojis, setIncludeEmojis] = useState(false);
  const [includeHashtags, setIncludeHashtags] = useState(true);
  const [strategy, setStrategy] = useState<'rag_groq' | 'rag_gemini' | 'local_lora'>('rag_groq');
  const [additionalInstructions, setAdditionalInstructions] = useState('');

  const [topicError, setTopicError] = useState<string | undefined>();
  const [isGenerating, setIsGenerating] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [backendNotice, setBackendNotice] = useState<string | null>(null);
  const [generatedPost, setGeneratedPost] = useState<GeneratedPostRecord | null>(null);
  const [isEditing, setIsEditing] = useState(false);
  const [draftText, setDraftText] = useState('');

  const runGeneration = async () => {
    if (!topic.trim()) {
      setTopicError('Please enter a topic for your LinkedIn post.');
      return;
    }
    setTopicError(undefined);
    setBackendNotice(null);
    setIsGenerating(true);

    try {
      const result = await generateService.generatePost({
        topic: topic.trim(),
        post_type: postType,
        writing_tone: writingTone,
        target_audience: targetAudience.trim() || 'Software Engineers & Tech Leaders',
        content_length: contentLength,
        include_emojis: includeEmojis,
        include_hashtags: includeHashtags,
        additional_instructions: additionalInstructions.trim() || undefined,
        strategy,
      });
      setGeneratedPost(result);
      setDraftText(result.edited_content ?? result.content);
      setIsEditing(false);
      showToast({
        title: 'Post generated',
        description: `Generated via ${result.strategy}.`,
        variant: 'success',
      });
    } catch (err) {
      const detail =
        err instanceof ApiClientError
          ? err.status === 404 || err.status === 503 || err.status === 0
            ? 'AI post generation endpoint (/api/v1/generate/single) is not yet enabled on the backend (scheduled for Stage 6).'
            : err.detail
          : 'Generation endpoint is unavailable.';
      setBackendNotice(detail);
      showToast({ title: 'Generation unavailable', description: detail, variant: 'warning' });
    } finally {
      setIsGenerating(false);
    }
  };

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    void runGeneration();
  };

  const handleSave = async () => {
    if (!generatedPost) return;
    setIsSaving(true);
    try {
      const updated = await postsService.updatePost(generatedPost.id, {
        edited_content: draftText,
        is_saved: true,
      });
      setGeneratedPost(updated);
      setIsEditing(false);
      showToast({ title: 'Draft saved', variant: 'success' });
    } catch (err) {
      const detail =
        err instanceof ApiClientError
          ? err.detail
          : 'Save endpoint is unavailable until Stage 5–6.';
      showToast({ title: 'Save unavailable', description: detail, variant: 'warning' });
    } finally {
      setIsSaving(false);
    }
  };

  const activeText = isEditing ? draftText : (generatedPost?.edited_content ?? generatedPost?.content ?? '');
  const detectedHashtags = generatedPost?.hashtags?.length
    ? generatedPost.hashtags
    : extractHashtags(activeText);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          LinkedIn Post Generator
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Configure persona tone, audience, and constraints to generate a tailored LinkedIn post.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Form Controls */}
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Generation Parameters</CardTitle>
            <CardDescription>Prepared for Stage 6 RAG &amp; LoRA inference endpoints.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-4">
              <Input
                label="Topic"
                name="topic"
                placeholder="e.g. Reducing FastAPI P99 latency with asyncpg pooling"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                error={topicError}
              />

              <div className="grid gap-4 sm:grid-cols-2">
                <Select
                  label="Post Type"
                  name="postType"
                  value={postType}
                  onChange={(e) => setPostType(e.target.value as PostType)}
                  options={POST_TYPE_OPTIONS}
                />
                <Select
                  label="Writing Tone"
                  name="writingTone"
                  value={writingTone}
                  onChange={(e) => setWritingTone(e.target.value as WritingTone)}
                  options={WRITING_TONE_OPTIONS}
                />
              </div>

              <Input
                label="Target Audience"
                name="targetAudience"
                placeholder="e.g. Staff Engineers, Startup Founders"
                value={targetAudience}
                onChange={(e) => setTargetAudience(e.target.value)}
              />

              <div className="grid gap-4 sm:grid-cols-2">
                <Select
                  label="Content Length"
                  name="contentLength"
                  value={contentLength}
                  onChange={(e) => setContentLength(e.target.value as ContentLength)}
                  options={LENGTH_OPTIONS}
                />
                <Select
                  label="Model Strategy"
                  name="strategy"
                  value={strategy}
                  onChange={(e) =>
                    setStrategy(e.target.value as 'rag_groq' | 'rag_gemini' | 'local_lora')
                  }
                  options={STRATEGY_OPTIONS}
                />
              </div>

              <div className="flex flex-wrap gap-4 rounded-xl border border-slate-200 bg-surface-50 p-3">
                <label className="inline-flex items-center gap-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={includeEmojis}
                    onChange={(e) => setIncludeEmojis(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-brand-600"
                  />
                  <span>Include emojis</span>
                </label>
                <label className="inline-flex items-center gap-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={includeHashtags}
                    onChange={(e) => setIncludeHashtags(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-brand-600"
                  />
                  <span>Include hashtags</span>
                </label>
              </div>

              <Textarea
                label="Additional Instructions"
                name="additionalInstructions"
                rows={3}
                placeholder="Optional key points, concrete metrics, or call-to-action guidance..."
                value={additionalInstructions}
                onChange={(e) => setAdditionalInstructions(e.target.value)}
              />

              <Button
                type="submit"
                className="w-full"
                size="lg"
                isLoading={isGenerating}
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
                Inspect, edit inline, copy to clipboard, or save to history.
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={!activeText}
                onClick={() => void copy(activeText)}
                leftIcon={copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
              >
                {copied ? 'Copied' : 'Copy'}
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={!generatedPost}
                onClick={() => setIsEditing((prev) => !prev)}
                leftIcon={<Edit3 className="h-3.5 w-3.5" />}
              >
                {isEditing ? 'Preview' : 'Edit'}
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={!topic.trim() || isGenerating}
                onClick={() => void runGeneration()}
                leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              >
                Regenerate
              </Button>
              <Button
                size="sm"
                disabled={!generatedPost}
                isLoading={isSaving}
                onClick={() => void handleSave()}
                leftIcon={<Save className="h-3.5 w-3.5" />}
              >
                Save
              </Button>
            </div>
          </CardHeader>

          <CardContent className="space-y-4">
            {backendNotice && (
              <div
                role="status"
                className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"
              >
                {backendNotice}
              </div>
            )}

            {isGenerating ? (
              <div className="py-20">
                <LoadingSpinner label="Generating LinkedIn draft..." />
              </div>
            ) : generatedPost ? (
              <>
                {isEditing ? (
                  <Textarea
                    label="Edit Post Content"
                    rows={12}
                    value={draftText}
                    onChange={(e) => setDraftText(e.target.value)}
                  />
                ) : (
                  <div className="min-h-[260px] whitespace-pre-wrap rounded-xl border border-slate-200 bg-surface-50 p-5 text-sm leading-relaxed text-slate-800">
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
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Hash className="h-3.5 w-3.5 text-slate-400" />
                    {detectedHashtags.length > 0 ? (
                      detectedHashtags.map((tag) => (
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
                badgeText="Stage 6 Integration Ready"
                title="Ready to generate"
                description="Fill in your topic and preferences on the left and click Generate Post. Output from the backend AI engine will appear here."
              />
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
};
