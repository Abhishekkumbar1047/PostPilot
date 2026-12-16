import React, { useCallback, useEffect, useState } from 'react';
import {
  Check,
  Copy,
  Download,
  Edit3,
  Eye,
  FilterX,
  History as HistoryIcon,
  RefreshCw,
  Search,
  Star,
  Trash2,
} from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { EmptyState, LoadingSpinner, Modal } from '../components/ui/Feedback';
import { Badge, Input, Select, Textarea } from '../components/ui/FormControls';
import { useClipboard } from '../hooks/useClipboard';
import { useToast } from '../hooks/useToast';
import { postApiService } from '../services/postService';
import { ApiClientError } from '../types/api';
import type { PostSortBy, Stage6GeneratedPost } from '../types/post';
import {
  buildSafeFilename,
  formatPostDownloadBody,
  triggerTextDownload,
} from '../utils/download';
import { formatDateTime } from '../utils/validation';

interface NormalizedHistoryPost {
  id: string;
  generationId: string;
  topic: string;
  targetAudience: string;
  postFormat: string;
  tone: string;
  length: string;
  content: string;
  editedContent: string | null;
  hashtags: string[];
  characterCount: number;
  wordCount: number;
  provider: string;
  model: string;
  generationMode: string;
  isFavorite: boolean;
  createdAt: string;
  updatedAt: string;
  rawForDownload: Stage6GeneratedPost;
}

function normalizeHistoryItem(item: Record<string, unknown>): NormalizedHistoryPost {
  const meta =
    item.generation_metadata && typeof item.generation_metadata === 'object'
      ? (item.generation_metadata as Record<string, unknown>)
      : {};
  const id = String(item.post_id ?? item.id ?? '');
  const generationId = String(item.generation_id ?? id);
  const content = String(item.content ?? '');
  const editedContent =
    typeof item.edited_content === 'string' && item.edited_content.trim()
      ? item.edited_content
      : null;
  const activeText = editedContent ?? content;
  const hashtags = Array.isArray(item.hashtags) ? item.hashtags.map((t) => String(t)) : [];
  const topic = String(item.topic ?? 'Untitled Post');
  const postFormat = String(item.post_format ?? item.post_type ?? 'standard');
  const tone = String(item.tone ?? item.writing_tone ?? 'professional');
  const length = String(item.length ?? 'medium');
  const provider = String(item.provider ?? item.strategy ?? 'groq');
  const model = String(item.model ?? 'llama-3.1-8b-instant');
  const generationMode = String(meta.generation_mode ?? item.strategy ?? 'standard');
  const isFavorite = Boolean(item.is_saved ?? item.is_favorite ?? false);
  const createdAt = String(item.created_at ?? '');
  const updatedAt = String(item.updated_at ?? createdAt);

  return {
    id,
    generationId,
    topic,
    targetAudience: String(item.target_audience ?? 'Business Professionals'),
    postFormat,
    tone,
    length,
    content,
    editedContent,
    hashtags,
    characterCount: Number(item.character_count ?? activeText.length),
    wordCount: Number(item.word_count ?? activeText.split(/\s+/).filter(Boolean).length),
    provider,
    model,
    generationMode,
    isFavorite,
    createdAt,
    updatedAt,
    rawForDownload: {
      generation_id: generationId,
      post_id: id,
      topic,
      target_audience: String(item.target_audience ?? 'Business Professionals'),
      tone,
      post_format: postFormat,
      length,
      content,
      edited_content: editedContent,
      hashtags,
      provider,
      model,
      character_count: Number(item.character_count ?? activeText.length),
      word_count: Number(item.word_count ?? activeText.split(/\s+/).filter(Boolean).length),
      is_saved: isFavorite,
      created_at: createdAt,
      updated_at: updatedAt,
      generation_metadata: {
        latency_ms: Number(meta.latency_ms ?? 0),
        prompt_template_version: String(meta.prompt_template_version ?? 'stage6-v1'),
        fallback_used: Boolean(meta.fallback_used ?? false),
        generation_mode: generationMode,
      },
    },
  };
}

function parseHashtagInput(raw: string): string[] {
  return raw
    .split(/[,\s]+/)
    .map((item) => item.trim())
    .filter(Boolean)
    .map((tag) => (tag.startsWith('#') ? tag : `#${tag}`))
    .slice(0, 15);
}

export const HistoryPage: React.FC = () => {
  const { showToast } = useToast();
  const { copied, copy } = useClipboard();

  const [posts, setPosts] = useState<NormalizedHistoryPost[]>([]);
  const [total, setTotal] = useState(0);
  const [hasNext, setHasNext] = useState(false);
  const [hasPrev, setHasPrev] = useState(false);
  const [loading, setLoading] = useState(true);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [formatFilter, setFormatFilter] = useState('all');
  const [toneFilter, setToneFilter] = useState('all');
  const [providerFilter, setProviderFilter] = useState('all');
  const [modeFilter, setModeFilter] = useState('all');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [favoriteOnly, setFavoriteOnly] = useState(false);
  const [sortBy, setSortBy] = useState<PostSortBy>('newest');
  const [page, setPage] = useState(1);
  const pageSize = 10;

  const [previewPost, setPreviewPost] = useState<NormalizedHistoryPost | null>(null);
  const [editingPost, setEditingPost] = useState<NormalizedHistoryPost | null>(null);
  const [editDraft, setEditDraft] = useState('');
  const [editHashtags, setEditHashtags] = useState('');
  const [deletingPost, setDeletingPost] = useState<NormalizedHistoryPost | null>(null);
  const [actionLoading, setActionLoading] = useState(false);

  const loadPosts = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      try {
        const res = await postApiService.listHistory(
          {
            search: search.trim() || undefined,
            post_format: formatFilter !== 'all' ? formatFilter : undefined,
            tone: toneFilter !== 'all' ? toneFilter : undefined,
            provider: providerFilter !== 'all' ? providerFilter : undefined,
            generation_mode: modeFilter !== 'all' ? modeFilter : undefined,
            is_saved: favoriteOnly ? true : undefined,
            date_from: dateFrom ? `${dateFrom}T00:00:00Z` : undefined,
            date_to: dateTo ? `${dateTo}T23:59:59Z` : undefined,
            sort_by: sortBy,
            page,
            page_size: pageSize,
          },
          signal,
        );
        if (!signal?.aborted) {
          const normalized = (res.items as unknown as Array<Record<string, unknown>>).map(
            normalizeHistoryItem,
          );
          setPosts(normalized);
          setTotal(res.total);
          setHasNext(Boolean(res.has_next ?? page * pageSize < res.total));
          setHasPrev(Boolean(res.has_prev ?? page > 1));
          setErrorBanner(null);
        }
      } catch (err) {
        if (err instanceof ApiClientError && err.isAborted) return;
        setPosts([]);
        setTotal(0);
        setHasNext(false);
        setHasPrev(false);
        setErrorBanner(
          err instanceof ApiClientError
            ? err.detail
            : 'Unable to load generated post history from the backend.',
        );
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [search, formatFilter, toneFilter, providerFilter, modeFilter, dateFrom, dateTo, favoriteOnly, sortBy, page],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadPosts(controller.signal);
    return () => controller.abort();
  }, [loadPosts]);

  const hasActiveFilters = Boolean(
    search.trim() ||
      formatFilter !== 'all' ||
      toneFilter !== 'all' ||
      providerFilter !== 'all' ||
      modeFilter !== 'all' ||
      dateFrom ||
      dateTo ||
      favoriteOnly ||
      sortBy !== 'newest',
  );

  const handleClearFilters = () => {
    setSearch('');
    setFormatFilter('all');
    setToneFilter('all');
    setProviderFilter('all');
    setModeFilter('all');
    setDateFrom('');
    setDateTo('');
    setFavoriteOnly(false);
    setSortBy('newest');
    setPage(1);
  };

  const handleCopyPost = async (post: NormalizedHistoryPost) => {
    const activeBody = post.editedContent ?? post.content;
    const text = post.hashtags.length > 0 ? `${activeBody}\n\n${post.hashtags.join(' ')}` : activeBody;
    const ok = await copy(text);
    if (ok) {
      showToast({ title: 'Copied post content', variant: 'success' });
    } else {
      showToast({
        title: 'Clipboard unavailable',
        description: 'Copy failed in this browser context. Select text manually inside Preview.',
        variant: 'warning',
      });
    }
  };

  const handleDownloadPost = (post: NormalizedHistoryPost, format: 'txt' | 'md') => {
    const body = formatPostDownloadBody(post.rawForDownload, format);
    const filename = buildSafeFilename(post.topic, format);
    triggerTextDownload(body, filename, format);
    showToast({ title: `Downloaded ${filename}`, variant: 'success' });
  };

  const handleToggleFavorite = async (post: NormalizedHistoryPost) => {
    try {
      const updatedRaw = post.isFavorite
        ? await postApiService.unfavoritePost(post.id)
        : await postApiService.favoritePost(post.id);
      const updated = normalizeHistoryItem(updatedRaw as unknown as Record<string, unknown>);
      setPosts((prev) =>
        favoriteOnly && !updated.isFavorite
          ? prev.filter((item) => item.id !== post.id)
          : prev.map((item) => (item.id === post.id ? updated : item)),
      );
      if (favoriteOnly && !updated.isFavorite) {
        setTotal((t) => Math.max(0, t - 1));
      }
      showToast({
        title: updated.isFavorite ? 'Added to favorites' : 'Removed from favorites',
        variant: 'success',
      });
    } catch (err) {
      showToast({
        title: 'Could not update favorite status',
        description: err instanceof ApiClientError ? err.detail : 'Request failed cleanly.',
        variant: 'error',
      });
    }
  };

  const handleSaveEdit = async () => {
    if (!editingPost) return;
    const trimmed = editDraft.trim();
    if (!trimmed) {
      showToast({ title: 'Post content cannot be empty.', variant: 'warning' });
      return;
    }
    setActionLoading(true);
    try {
      const updatedRaw = await postApiService.updatePost(editingPost.id, {
        edited_content: trimmed,
        hashtags: parseHashtagInput(editHashtags),
        expected_updated_at: editingPost.updatedAt || undefined,
      });
      const updated = normalizeHistoryItem(updatedRaw as unknown as Record<string, unknown>);
      setPosts((prev) => prev.map((item) => (item.id === editingPost.id ? updated : item)));
      setEditingPost(null);
      showToast({ title: 'Post changes saved to account', variant: 'success' });
    } catch (err) {
      showToast({
        title: 'Unable to save post edits',
        description: err instanceof ApiClientError ? err.detail : 'Save failed cleanly.',
        variant: 'error',
      });
    } finally {
      setActionLoading(false);
    }
  };

  const handleDelete = async () => {
    if (!deletingPost) return;
    setActionLoading(true);
    try {
      await postApiService.deletePost(deletingPost.id);
      setDeletingPost(null);
      showToast({ title: 'Post removed from history', variant: 'success' });
      await loadPosts();
    } catch (err) {
      showToast({
        title: 'Could not delete post',
        description: err instanceof ApiClientError ? err.detail : 'Delete failed cleanly.',
        variant: 'error',
      });
    } finally {
      setActionLoading(false);
    }
  };

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Content History</h1>
          <p className="mt-1 text-sm text-slate-600">
            Search, filter, sort, favorite, edit, copy, download, or delete your persisted LinkedIn
            posts.
          </p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          onClick={() => void loadPosts()}
          leftIcon={<RefreshCw className="h-4 w-4" />}
        >
          Refresh
        </Button>
      </div>

      {/* Filters Bar */}
      <Card>
        <CardContent className="space-y-3 p-4">
          <div className="grid gap-3 md:grid-cols-12 md:items-end">
            <div className="md:col-span-4">
              <Input
                label="Search posts"
                placeholder="Search topic, content, or audience..."
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                rightElement={<Search className="h-4 w-4 text-slate-400" />}
              />
            </div>
            <div className="md:col-span-2">
              <Select
                label="Format"
                value={formatFilter}
                onChange={(e) => {
                  setFormatFilter(e.target.value);
                  setPage(1);
                }}
                options={[
                  { value: 'all', label: 'All Formats' },
                  { value: 'standard', label: 'Standard' },
                  { value: 'educational', label: 'Educational' },
                  { value: 'storytelling', label: 'Storytelling' },
                  { value: 'list_based', label: 'List-Based' },
                  { value: 'thought_leadership', label: 'Thought Leadership' },
                  { value: 'problem_solution', label: 'Problem & Solution' },
                  { value: 'personal_experience', label: 'Personal Experience' },
                  { value: 'announcement', label: 'Announcement' },
                ]}
              />
            </div>
            <div className="md:col-span-2">
              <Select
                label="Tone"
                value={toneFilter}
                onChange={(e) => {
                  setToneFilter(e.target.value);
                  setPage(1);
                }}
                options={[
                  { value: 'all', label: 'All Tones' },
                  { value: 'professional', label: 'Professional' },
                  { value: 'conversational', label: 'Conversational' },
                  { value: 'educational', label: 'Educational' },
                  { value: 'inspirational', label: 'Inspirational' },
                  { value: 'thought_leadership', label: 'Thought Leadership' },
                  { value: 'friendly', label: 'Friendly' },
                  { value: 'storytelling', label: 'Storytelling' },
                  { value: 'persuasive', label: 'Persuasive' },
                ]}
              />
            </div>
            <div className="md:col-span-2">
              <Select
                label="Provider"
                value={providerFilter}
                onChange={(e) => {
                  setProviderFilter(e.target.value);
                  setPage(1);
                }}
                options={[
                  { value: 'all', label: 'All Providers' },
                  { value: 'groq', label: 'Groq' },
                  { value: 'gemini', label: 'Gemini' },
                ]}
              />
            </div>
            <div className="md:col-span-2">
              <Select
                label="Mode"
                value={modeFilter}
                onChange={(e) => {
                  setModeFilter(e.target.value);
                  setPage(1);
                }}
                options={[
                  { value: 'all', label: 'All Modes' },
                  { value: 'standard', label: 'Standard AI' },
                  { value: 'rag_few_shot', label: 'RAG + Few-Shot' },
                  { value: 'local_lora', label: 'Local LoRA' },
                ]}
              />
            </div>
          </div>

          <div className="grid gap-3 md:grid-cols-12 md:items-end">
            <div className="md:col-span-3">
              <Input
                label="Created From"
                type="date"
                value={dateFrom}
                onChange={(e) => {
                  setDateFrom(e.target.value);
                  setPage(1);
                }}
              />
            </div>
            <div className="md:col-span-3">
              <Input
                label="Created To"
                type="date"
                value={dateTo}
                onChange={(e) => {
                  setDateTo(e.target.value);
                  setPage(1);
                }}
              />
            </div>
            <div className="md:col-span-2">
              <Select
                label="Sort By"
                value={sortBy}
                onChange={(e) => {
                  setSortBy(e.target.value as PostSortBy);
                  setPage(1);
                }}
                options={[
                  { value: 'newest', label: 'Newest First' },
                  { value: 'oldest', label: 'Oldest First' },
                  { value: 'recently_updated', label: 'Recently Updated' },
                ]}
              />
            </div>
            <div className="md:col-span-2">
              <label className="inline-flex h-10 w-full cursor-pointer items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-3 text-sm font-medium text-slate-700 hover:bg-slate-50">
                <input
                  type="checkbox"
                  checked={favoriteOnly}
                  onChange={(e) => {
                    setFavoriteOnly(e.target.checked);
                    setPage(1);
                  }}
                  className="h-4 w-4 rounded border-slate-300 text-brand-600"
                />
                <span>Favorites Only</span>
              </label>
            </div>
            <div className="md:col-span-2">
              <Button
                variant="outline"
                className="w-full"
                disabled={!hasActiveFilters}
                onClick={handleClearFilters}
                leftIcon={<FilterX className="h-4 w-4" />}
              >
                Clear Filters
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {errorBanner && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          {errorBanner}
        </div>
      )}

      {/* Post List */}
      <Card>
        <CardHeader>
          <CardTitle>Saved &amp; Generated Drafts</CardTitle>
          <CardDescription>
            Showing {posts.length} of {total} posts
          </CardDescription>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="py-12">
              <LoadingSpinner label="Loading post history..." />
            </div>
          ) : posts.length > 0 ? (
            <div className="space-y-4">
              {posts.map((post) => {
                const bodyText = post.editedContent ?? post.content;
                return (
                  <div
                    key={post.id}
                    className="flex flex-col justify-between gap-4 rounded-xl border border-slate-200 p-4 sm:flex-row sm:items-start"
                  >
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-sm font-semibold text-slate-900">{post.topic}</h3>
                        <Badge variant="brand">{post.postFormat}</Badge>
                        <Badge>{post.tone}</Badge>
                        <Badge>{post.provider}</Badge>
                        {post.isFavorite && <Badge variant="warning">Favorite</Badge>}
                        {post.editedContent && <Badge variant="info">User Edited</Badge>}
                      </div>
                      <p className="line-clamp-2 text-sm text-slate-600">{bodyText}</p>
                      <p className="text-xs text-slate-400">
                        {formatDateTime(post.createdAt)} • {post.wordCount} words •{' '}
                        {post.characterCount} chars • Mode: {post.generationMode}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Preview ${post.topic}`}
                        onClick={() => setPreviewPost(post)}
                        leftIcon={<Eye className="h-3.5 w-3.5" />}
                      >
                        Preview
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Copy ${post.topic}`}
                        onClick={() => void handleCopyPost(post)}
                        leftIcon={
                          copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />
                        }
                      >
                        Copy
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Download TXT ${post.topic}`}
                        onClick={() => handleDownloadPost(post, 'txt')}
                        leftIcon={<Download className="h-3.5 w-3.5" />}
                      >
                        .txt
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Download MD ${post.topic}`}
                        onClick={() => handleDownloadPost(post, 'md')}
                        leftIcon={<Download className="h-3.5 w-3.5" />}
                      >
                        .md
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Favorite ${post.topic}`}
                        onClick={() => void handleToggleFavorite(post)}
                        leftIcon={
                          <Star
                            className={`h-3.5 w-3.5 ${
                              post.isFavorite ? 'fill-amber-400 text-amber-500' : ''
                            }`}
                          />
                        }
                      >
                        {post.isFavorite ? 'Favorited' : 'Favorite'}
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Edit ${post.topic}`}
                        onClick={() => {
                          setEditingPost(post);
                          setEditDraft(bodyText);
                          setEditHashtags(post.hashtags.join(' '));
                        }}
                        leftIcon={<Edit3 className="h-3.5 w-3.5" />}
                      >
                        Edit
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Delete ${post.topic}`}
                        onClick={() => setDeletingPost(post)}
                        leftIcon={<Trash2 className="h-3.5 w-3.5 text-rose-600" />}
                      >
                        Delete
                      </Button>
                    </div>
                  </div>
                );
              })}

              <div className="flex items-center justify-between border-t border-slate-100 pt-4">
                <span className="text-xs text-slate-500">
                  Page {page} of {totalPages}
                </span>
                <div className="flex gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={!hasPrev || page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    Previous
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={!hasNext || page >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </div>
          ) : (
            <EmptyState
              icon={<HistoryIcon className="h-6 w-6" />}
              badgeText={hasActiveFilters ? 'No Matches' : 'Empty'}
              title="No content history available"
              description={
                hasActiveFilters
                  ? 'No generated posts match your current search or filter criteria.'
                  : 'Generate your first LinkedIn post from the Post Generator studio to start building your history.'
              }
            />
          )}
        </CardContent>
      </Card>

      {/* Preview Modal */}
      <Modal
        isOpen={previewPost !== null}
        onClose={() => setPreviewPost(null)}
        title={previewPost?.topic ?? 'Post Preview'}
        footer={
          <>
            {previewPost && (
              <>
                <Button
                  variant="outline"
                  onClick={() => void handleCopyPost(previewPost)}
                >
                  Copy Text
                </Button>
                <Button
                  variant="outline"
                  onClick={() => handleDownloadPost(previewPost, 'md')}
                >
                  Download Markdown
                </Button>
              </>
            )}
            <Button onClick={() => setPreviewPost(null)}>Close</Button>
          </>
        }
      >
        {previewPost && (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <Badge variant="brand">{previewPost.provider} ({previewPost.model})</Badge>
              <Badge>{previewPost.generationMode}</Badge>
              <Badge>{previewPost.postFormat}</Badge>
              <Badge>{previewPost.tone}</Badge>
            </div>
            <div>
              <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                {previewPost.editedContent
                  ? 'Active User-Edited Version'
                  : 'AI-Generated Content'}
              </p>
              <div className="whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm leading-relaxed text-slate-800">
                {previewPost.editedContent ?? previewPost.content}
              </div>
            </div>
            {previewPost.editedContent && (
              <div>
                <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Original AI Output (Preserved)
                </p>
                <div className="whitespace-pre-wrap rounded-xl border border-slate-200 bg-white p-3 text-xs leading-relaxed text-slate-600">
                  {previewPost.content}
                </div>
              </div>
            )}
            {previewPost.hashtags.length > 0 && (
              <p className="text-xs font-medium text-brand-700">
                {previewPost.hashtags.join(' ')}
              </p>
            )}
          </div>
        )}
      </Modal>

      {/* Edit Modal */}
      <Modal
        isOpen={editingPost !== null}
        onClose={() => setEditingPost(null)}
        title="Edit Post Draft"
        footer={
          <>
            <Button variant="outline" onClick={() => setEditingPost(null)}>
              Cancel
            </Button>
            <Button isLoading={actionLoading} onClick={() => void handleSaveEdit()}>
              Save Changes
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <p className="text-xs text-slate-500">
            Edits update your user draft cleanly while preserving the original AI prompt, provider,
            and generation telemetry.
          </p>
          <Textarea
            label="Post Content"
            rows={9}
            value={editDraft}
            onChange={(e) => setEditDraft(e.target.value)}
          />
          <Input
            label="Hashtags"
            value={editHashtags}
            onChange={(e) => setEditHashtags(e.target.value)}
            placeholder="#FastAPI #PostgreSQL"
          />
        </div>
      </Modal>

      {/* Delete Confirmation Modal */}
      <Modal
        isOpen={deletingPost !== null}
        onClose={() => setDeletingPost(null)}
        title="Delete Post"
        footer={
          <>
            <Button variant="outline" onClick={() => setDeletingPost(null)}>
              Cancel
            </Button>
            <Button variant="danger" isLoading={actionLoading} onClick={() => void handleDelete()}>
              Delete
            </Button>
          </>
        }
      >
        <p className="text-sm text-slate-600">
          Are you sure you want to remove <strong>{deletingPost?.topic}</strong> from your history?
          Underlying evaluation provenance records remain safely preserved.
        </p>
      </Modal>
    </div>
  );
};
