import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Check,
  Copy,
  Edit3,
  Eye,
  History as HistoryIcon,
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
import { postsService } from '../services/stageServices';
import { ApiClientError } from '../types/api';
import type { GeneratedPostRecord } from '../types/post';
import { formatDateTime } from '../utils/validation';

type SortOption = 'newest' | 'oldest' | 'longest' | 'shortest';

export const HistoryPage: React.FC = () => {
  const { showToast } = useToast();
  const { copied, copy } = useClipboard();

  const [posts, setPosts] = useState<GeneratedPostRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [unavailableReason, setUnavailableReason] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [postTypeFilter, setPostTypeFilter] = useState('all');
  const [favoriteOnly, setFavoriteOnly] = useState(false);
  const [sortBy, setSortBy] = useState<SortOption>('newest');
  const [page, setPage] = useState(1);
  const pageSize = 10;

  const [previewPost, setPreviewPost] = useState<GeneratedPostRecord | null>(null);
  const [editingPost, setEditingPost] = useState<GeneratedPostRecord | null>(null);
  const [editDraft, setEditDraft] = useState('');
  const [deletingPost, setDeletingPost] = useState<GeneratedPostRecord | null>(null);
  const [actionLoading, setActionLoading] = useState(false);

  const loadPosts = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      try {
        const response = await postsService.listPosts(
          {
            search: search.trim() || undefined,
            post_type: postTypeFilter,
            favorite_only: favoriteOnly,
            page,
            page_size: pageSize,
          },
          signal,
        );
        if (!signal?.aborted) {
          setPosts(response.items);
          setTotal(response.total);
          setUnavailableReason(null);
        }
      } catch (err) {
        if (err instanceof ApiClientError && err.isAborted) return;
        setPosts([]);
        setTotal(0);
        setUnavailableReason(
          err instanceof ApiClientError && err.status !== 404 && err.status !== 0
            ? err.detail
            : 'Content history API (/api/v1/posts) is not yet available (scheduled for Stage 5–6).',
        );
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [search, postTypeFilter, favoriteOnly, page],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadPosts(controller.signal);
    return () => controller.abort();
  }, [loadPosts]);

  const sortedPosts = useMemo(() => {
    const items = [...posts];
    switch (sortBy) {
      case 'oldest':
        return items.sort(
          (a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime(),
        );
      case 'longest':
        return items.sort((a, b) => b.character_count - a.character_count);
      case 'shortest':
        return items.sort((a, b) => a.character_count - b.character_count);
      case 'newest':
      default:
        return items.sort(
          (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
        );
    }
  }, [posts, sortBy]);

  const handleToggleFavorite = async (post: GeneratedPostRecord) => {
    try {
      const updated = await postsService.updatePost(post.id, { is_saved: !post.is_favorite });
      setPosts((prev) => prev.map((item) => (item.id === post.id ? updated : item)));
      showToast({
        title: updated.is_favorite ? 'Added to favorites' : 'Removed from favorites',
        variant: 'success',
      });
    } catch {
      showToast({ title: 'Update unavailable', variant: 'warning' });
    }
  };

  const handleSaveEdit = async () => {
    if (!editingPost) return;
    setActionLoading(true);
    try {
      const updated = await postsService.updatePost(editingPost.id, { edited_content: editDraft });
      setPosts((prev) => prev.map((item) => (item.id === editingPost.id ? updated : item)));
      setEditingPost(null);
      showToast({ title: 'Post updated', variant: 'success' });
    } catch {
      showToast({ title: 'Edit unavailable', variant: 'warning' });
    } finally {
      setActionLoading(false);
    }
  };

  const handleDelete = async () => {
    if (!deletingPost) return;
    setActionLoading(true);
    try {
      await postsService.deletePost(deletingPost.id);
      setPosts((prev) => prev.filter((item) => item.id !== deletingPost.id));
      setDeletingPost(null);
      showToast({ title: 'Post deleted', variant: 'success' });
    } catch {
      showToast({ title: 'Delete unavailable', variant: 'warning' });
    } finally {
      setActionLoading(false);
    }
  };

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Content History</h1>
        <p className="mt-1 text-sm text-slate-600">
          Search, filter, preview, edit, favorite, copy, and manage generated LinkedIn drafts.
        </p>
      </div>

      {/* Filters Bar */}
      <Card>
        <CardContent className="p-4">
          <div className="grid gap-3 md:grid-cols-12 md:items-end">
            <div className="md:col-span-4">
              <Input
                label="Search posts"
                placeholder="Search by topic or keywords..."
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                rightElement={<Search className="h-4 w-4 text-slate-400" />}
              />
            </div>
            <div className="md:col-span-3">
              <Select
                label="Post Type"
                value={postTypeFilter}
                onChange={(e) => {
                  setPostTypeFilter(e.target.value);
                  setPage(1);
                }}
                options={[
                  { value: 'all', label: 'All Types' },
                  { value: 'educational', label: 'Educational' },
                  { value: 'professional', label: 'Professional' },
                  { value: 'storytelling', label: 'Storytelling' },
                  { value: 'promotional', label: 'Promotional' },
                  { value: 'thought_leadership', label: 'Thought Leadership' },
                  { value: 'personal_branding', label: 'Personal Branding' },
                ]}
              />
            </div>
            <div className="md:col-span-3">
              <Select
                label="Sort By"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as SortOption)}
                options={[
                  { value: 'newest', label: 'Newest First' },
                  { value: 'oldest', label: 'Oldest First' },
                  { value: 'longest', label: 'Longest Content' },
                  { value: 'shortest', label: 'Shortest Content' },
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
                <span>Favorites</span>
              </label>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Post List */}
      <Card>
        <CardHeader>
          <CardTitle>Saved &amp; Generated Drafts</CardTitle>
          <CardDescription>
            Showing {sortedPosts.length} of {total} posts
          </CardDescription>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="py-12">
              <LoadingSpinner label="Loading post history..." />
            </div>
          ) : sortedPosts.length > 0 ? (
            <div className="space-y-4">
              {sortedPosts.map((post) => {
                const bodyText = post.edited_content ?? post.content;
                return (
                  <div
                    key={post.id}
                    className="flex flex-col justify-between gap-4 rounded-xl border border-slate-200 p-4 sm:flex-row sm:items-start"
                  >
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-sm font-semibold text-slate-900">{post.topic}</h3>
                        <Badge variant="brand">{post.post_type}</Badge>
                        <Badge>{post.writing_tone}</Badge>
                      </div>
                      <p className="line-clamp-2 text-sm text-slate-600">{bodyText}</p>
                      <p className="text-xs text-slate-400">
                        {formatDateTime(post.created_at)} • {post.character_count} chars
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
                        onClick={() => void copy(bodyText)}
                        leftIcon={
                          copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />
                        }
                      >
                        Copy
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Favorite ${post.topic}`}
                        onClick={() => void handleToggleFavorite(post)}
                        leftIcon={
                          <Star
                            className={`h-3.5 w-3.5 ${
                              post.is_favorite ? 'fill-amber-400 text-amber-500' : ''
                            }`}
                          />
                        }
                      >
                        Save
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Edit ${post.topic}`}
                        onClick={() => {
                          setEditingPost(post);
                          setEditDraft(bodyText);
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
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    Previous
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={page >= totalPages}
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
              badgeText={unavailableReason ? 'Pending Backend Stage 5–6' : 'Empty'}
              title="No content history available"
              description={
                unavailableReason ??
                'No generated posts match your current search or filter criteria.'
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
            <Button
              variant="outline"
              onClick={() =>
                void copy(previewPost?.edited_content ?? previewPost?.content ?? '')
              }
            >
              Copy Text
            </Button>
            <Button onClick={() => setPreviewPost(null)}>Close</Button>
          </>
        }
      >
        <div className="whitespace-pre-wrap text-sm leading-relaxed text-slate-700">
          {previewPost?.edited_content ?? previewPost?.content}
        </div>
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
        <Textarea
          label="Post Content"
          rows={10}
          value={editDraft}
          onChange={(e) => setEditDraft(e.target.value)}
        />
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
          Are you sure you want to delete <strong>{deletingPost?.topic}</strong>? This action
          cannot be undone.
        </p>
      </Modal>
    </div>
  );
};
