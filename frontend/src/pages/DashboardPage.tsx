import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  ArrowUpRight,
  BarChart3,
  Cpu,
  Database,
  FileText,
  History,
  PenTool,
  Server,
  Star,
} from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { EmptyState, LoadingSpinner } from '../components/ui/Feedback';
import { Badge } from '../components/ui/FormControls';
import { useAuth } from '../hooks/useAuth';
import { dashboardService } from '../services/dashboardService';
import { healthService } from '../services/healthService';
import { ApiClientError } from '../types/api';
import type { HealthResponse, ModelsStatusResponse } from '../types/health';
import type { DashboardSummary, UserActivityItem } from '../types/user';
import { formatDateTime } from '../utils/validation';

const ACTIVITY_LABELS: Record<string, string> = {
  post_generated: 'Generated a LinkedIn post',
  post_edited: 'Edited a generated post',
  post_favorited: 'Favorited a post',
  post_unfavorited: 'Removed favorite from a post',
  post_deleted: 'Removed a post from history',
  dataset_uploaded: 'Uploaded and processed a dataset',
  evaluation_completed: 'Completed an evaluation benchmark',
  finetuning_job_completed: 'Completed a fine-tuning job',
  preferences_updated: 'Updated generation preferences',
  profile_updated: 'Updated profile display name',
};

function formatActivityDetail(item: UserActivityItem): string {
  const meta = item.metadata || {};
  if (typeof meta.topic === 'string' && meta.topic) {
    return typeof meta.provider === 'string' && meta.provider
      ? `${meta.topic} (${meta.provider})`
      : meta.topic;
  }
  if (typeof meta.dataset_name === 'string' && meta.dataset_name) {
    return meta.dataset_name;
  }
  if (typeof meta.run_name === 'string' && meta.run_name) {
    return meta.run_name;
  }
  return item.resource_type ? `Resource: ${item.resource_type}` : 'Account action';
}

export const DashboardPage: React.FC = () => {
  const { user } = useAuth();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [modelsStatus, setModelsStatus] = useState<ModelsStatusResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [activity, setActivity] = useState<UserActivityItem[]>([]);
  const [analyticsError, setAnalyticsError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      setLoading(true);
      const [healthRes, modelsRes, summaryRes, activityRes] = await Promise.allSettled([
        healthService.getHealth(controller.signal),
        healthService.getModelsStatus(controller.signal),
        dashboardService.getSummary(controller.signal),
        dashboardService.getActivity(10, controller.signal),
      ]);

      if (controller.signal.aborted) return;

      if (healthRes.status === 'fulfilled') {
        setHealth(healthRes.value);
        setHealthError(null);
      } else {
        const err = healthRes.reason;
        setHealth(null);
        setHealthError(
          err instanceof ApiClientError
            ? err.detail
            : 'Unable to reach the PostPilot API server.',
        );
      }

      if (modelsRes.status === 'fulfilled') {
        setModelsStatus(modelsRes.value);
      }

      if (summaryRes.status === 'fulfilled') {
        setSummary(summaryRes.value);
        setAnalyticsError(null);
      } else {
        const err = summaryRes.reason;
        setSummary(null);
        setAnalyticsError(
          err instanceof ApiClientError
            ? err.detail
            : 'Dashboard analytics could not be loaded.',
        );
      }

      if (activityRes.status === 'fulfilled') {
        setActivity(activityRes.value.items);
      } else {
        setActivity([]);
      }

      setLoading(false);
    })();

    return () => controller.abort();
  }, []);

  if (loading) {
    return (
      <div className="py-20">
        <LoadingSpinner label="Loading workspace telemetry..." />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Welcome Banner */}
      <div className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-card sm:flex-row sm:items-center">
        <div>
          <Badge variant="brand" className="mb-2">
            Authenticated Workspace
          </Badge>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Welcome back, {user?.full_name ?? 'Creator'}
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Signed in as <span className="font-medium text-slate-800">{user?.email}</span> •
            Member since {formatDateTime(user?.created_at)}
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Link to="/generator">
            <Button leftIcon={<PenTool className="h-4 w-4" />}>Generate Post</Button>
          </Link>
          <Link to="/evaluation">
            <Button variant="outline" leftIcon={<BarChart3 className="h-4 w-4" />}>
              Evaluations
            </Button>
          </Link>
        </div>
      </div>

      {/* Real Database-Backed KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between text-slate-500">
              <span className="text-xs font-medium uppercase tracking-wider">
                Generated Posts
              </span>
              <FileText className="h-4 w-4 text-brand-600" />
            </div>
            <p className="mt-3 text-2xl font-bold text-slate-900">
              {summary ? summary.total_posts : '—'}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {summary
                ? `${summary.posts_this_week} this week • ${summary.posts_this_month} this month`
                : analyticsError ?? 'Connect backend to view totals'}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between text-slate-500">
              <span className="text-xs font-medium uppercase tracking-wider">
                Favorite Posts
              </span>
              <Star className="h-4 w-4 text-amber-500" />
            </div>
            <p className="mt-3 text-2xl font-bold text-slate-900">
              {summary ? summary.total_favorites : '—'}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {summary?.most_used_tone
                ? `Top tone: ${summary.most_used_tone}`
                : 'No favorite posts saved yet'}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between text-slate-500">
              <span className="text-xs font-medium uppercase tracking-wider">API &amp; Database</span>
              <Server className="h-4 w-4 text-brand-600" />
            </div>
            <p className="mt-3 text-2xl font-bold text-slate-900">
              {health ? (health.status === 'ok' ? 'Online' : 'Degraded') : 'Offline'}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {health ? `PostgreSQL: ${health.database}` : healthError}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between text-slate-500">
              <span className="text-xs font-medium uppercase tracking-wider">Local LoRA</span>
              <Cpu className="h-4 w-4 text-brand-600" />
            </div>
            <p className="mt-3 text-2xl font-bold text-slate-900">
              {health?.local_lora_loaded ? 'Ready' : 'Standby'}
            </p>
            <p className="mt-1 truncate text-xs text-slate-500">
              {summary
                ? `${summary.datasets_count} datasets • ${summary.evaluation_runs_count} evals`
                : health?.local_base_model ?? 'Adapter unavailable'}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Main Content Grid: Recent Posts + Activity & Breakdown */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle>Recent Generated Posts</CardTitle>
                <CardDescription>
                  Latest drafts persisted to your PostPilot account.
                </CardDescription>
              </div>
              <Link to="/history" className="text-xs font-semibold text-brand-600 hover:underline">
                View all
              </Link>
            </CardHeader>
            <CardContent>
              {summary && summary.recent_posts.length > 0 ? (
                <ul className="divide-y divide-slate-100">
                  {summary.recent_posts.map((post) => (
                    <li
                      key={post.post_id}
                      className="flex items-start justify-between gap-4 py-3"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <p className="truncate text-sm font-semibold text-slate-900">
                            {post.topic}
                          </p>
                          {post.is_saved && (
                            <Star className="h-3.5 w-3.5 shrink-0 fill-amber-400 text-amber-500" />
                          )}
                        </div>
                        <p className="mt-0.5 line-clamp-2 text-xs text-slate-600">
                          {post.edited_content ?? post.content}
                        </p>
                        <p className="mt-1 text-[11px] text-slate-400">
                          {formatDateTime(post.created_at)} • {post.provider} •{' '}
                          {post.generation_metadata.generation_mode ?? 'standard'}
                        </p>
                      </div>
                      <Badge>{post.post_format}</Badge>
                    </li>
                  ))}
                </ul>
              ) : (
                <EmptyState
                  icon={<History className="h-6 w-6" />}
                  title="No generated posts yet"
                  badgeText={analyticsError ? 'Unavailable' : 'Empty'}
                  description={
                    analyticsError ??
                    'Generate your first LinkedIn post from the Post Generator studio.'
                  }
                  action={
                    <Link to="/generator">
                      <Button size="sm" rightIcon={<ArrowUpRight className="h-3.5 w-3.5" />}>
                        Open Post Generator
                      </Button>
                    </Link>
                  }
                />
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Recent Workspace Activity</CardTitle>
              <CardDescription>
                Persisted account actions recorded from generation, datasets, fine-tuning, and
                evaluations.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {activity.length > 0 ? (
                <ul className="divide-y divide-slate-100">
                  {activity.map((event) => (
                    <li key={event.id} className="flex items-center justify-between gap-4 py-2.5">
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-slate-900">
                          {ACTIVITY_LABELS[event.event_type] ?? event.event_type}
                        </p>
                        <p className="truncate text-xs text-slate-500">
                          {formatActivityDetail(event)}
                        </p>
                      </div>
                      <span className="shrink-0 text-xs text-slate-400">
                        {formatDateTime(event.created_at)}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-slate-500">
                  No recent workspace activity recorded yet. Generated posts, favorites, edits, and
                  datasets will appear here automatically.
                </p>
              )}
            </CardContent>
          </Card>
        </div>

        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Usage Breakdown</CardTitle>
              <CardDescription>
                Real database counts across formats, tones, and generation modes.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              {summary && summary.total_posts > 0 ? (
                <>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Most Used Tone</span>
                    <span className="font-semibold text-slate-900">
                      {summary.most_used_tone ?? 'N/A'}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Most Used Format</span>
                    <span className="font-semibold text-slate-900">
                      {summary.most_used_format ?? 'N/A'}
                    </span>
                  </div>
                  <div className="border-t border-slate-100 pt-2 space-y-1.5">
                    <p className="font-semibold text-slate-700">By Generation Mode</p>
                    {Object.entries(summary.mode_breakdown).map(([mode, count]) => (
                      <div key={mode} className="flex justify-between">
                        <span className="text-slate-600">{mode}</span>
                        <Badge variant="brand">{count}</Badge>
                      </div>
                    ))}
                  </div>
                </>
              ) : (
                <p className="text-slate-500">
                  Generate at least one post to inspect tone, format, and generation-mode usage.
                </p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Model Backends Status</CardTitle>
              <CardDescription>Live capability report from `/api/v1/models/status`.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {modelsStatus ? (
                Object.entries(modelsStatus.backends).map(([key, backend]) => (
                  <div
                    key={key}
                    className="rounded-xl border border-slate-100 bg-surface-50 p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-semibold text-slate-900">{key}</span>
                      <Badge variant={backend.available ? 'success' : 'warning'}>
                        {backend.available ? 'Available' : 'Not ready'}
                      </Badge>
                    </div>
                    <p className="mt-1 truncate text-xs text-slate-600">{backend.model_name}</p>
                    {backend.reason && (
                      <p className="mt-1 text-xs text-slate-500">{backend.reason}</p>
                    )}
                  </div>
                ))
              ) : (
                <p className="text-sm text-slate-500">
                  {healthError ?? 'Connect the FastAPI backend to inspect live model readiness.'}
                </p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Datasets &amp; Artifacts</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-sm text-slate-600">
              <div className="flex items-center justify-between">
                <span>FAISS Corpus Vectors</span>
                <Badge variant={health?.faiss_index_loaded ? 'success' : 'default'}>
                  {health ? health.faiss_vector_count : '—'}
                </Badge>
              </div>
              <div className="flex items-center justify-between">
                <span>Uploaded Datasets</span>
                <Badge>{summary ? summary.datasets_count : '—'}</Badge>
              </div>
              <div className="pt-2">
                <Link to="/datasets">
                  <Button
                    variant="outline"
                    size="sm"
                    className="w-full"
                    leftIcon={<Database className="h-3.5 w-3.5" />}
                  >
                    Open Dataset Manager
                  </Button>
                </Link>
              </div>
              <div>
                <Link to="/evaluation">
                  <Button
                    variant="outline"
                    size="sm"
                    className="w-full"
                    leftIcon={<Activity className="h-3.5 w-3.5" />}
                  >
                    View Benchmarks
                  </Button>
                </Link>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
};
