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
} from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { EmptyState, LoadingSpinner } from '../components/ui/Feedback';
import { Badge } from '../components/ui/FormControls';
import { useAuth } from '../hooks/useAuth';
import { healthService } from '../services/healthService';
import { postsService } from '../services/stageServices';
import { ApiClientError } from '../types/api';
import type { HealthResponse, ModelsStatusResponse } from '../types/health';
import type { GeneratedPostRecord } from '../types/post';
import { formatDateTime } from '../utils/validation';

export const DashboardPage: React.FC = () => {
  const { user } = useAuth();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [modelsStatus, setModelsStatus] = useState<ModelsStatusResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [recentPosts, setRecentPosts] = useState<GeneratedPostRecord[]>([]);
  const [totalPosts, setTotalPosts] = useState<number | null>(null);
  const [postsUnavailableReason, setPostsUnavailableReason] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      setLoading(true);
      try {
        const [healthRes, modelsRes] = await Promise.all([
          healthService.getHealth(controller.signal),
          healthService.getModelsStatus(controller.signal),
        ]);
        if (!controller.signal.aborted) {
          setHealth(healthRes);
          setModelsStatus(modelsRes);
          setHealthError(null);
        }
      } catch (err) {
        if (err instanceof ApiClientError && err.isAborted) return;
        setHealthError(
          err instanceof ApiClientError
            ? err.detail
            : 'Backend health telemetry is currently unreachable.',
        );
      }

      try {
        const postsRes = await postsService.listPosts(
          { page: 1, page_size: 5 },
          controller.signal,
        );
        if (!controller.signal.aborted) {
          setRecentPosts(postsRes.items);
          setTotalPosts(postsRes.total);
          setPostsUnavailableReason(null);
        }
      } catch (err) {
        if (err instanceof ApiClientError && err.isAborted) return;
        setRecentPosts([]);
        setTotalPosts(null);
        setPostsUnavailableReason(
          'Post history and generation telemetry APIs will appear here once Stages 5–6 are implemented.',
        );
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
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

      {/* Key Metric Cards (strictly honest telemetry) */}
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
              {totalPosts !== null ? totalPosts : '—'}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {totalPosts !== null ? 'Persisted in PostgreSQL' : 'Pending Stage 5–6 API'}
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
              <span className="text-xs font-medium uppercase tracking-wider">FAISS Corpus</span>
              <Database className="h-4 w-4 text-brand-600" />
            </div>
            <p className="mt-3 text-2xl font-bold text-slate-900">
              {health ? health.faiss_vector_count : '—'}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {health?.faiss_index_loaded ? 'Index loaded in memory' : 'Index not loaded yet'}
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
              {health?.local_base_model ?? 'Adapter unavailable'}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Quick Actions & Model Status */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Recent Activity &amp; Generated Posts</CardTitle>
              <CardDescription>Live drafts retrieved from the PostPilot backend.</CardDescription>
            </div>
            <Link to="/history" className="text-xs font-semibold text-brand-600 hover:underline">
              View all
            </Link>
          </CardHeader>
          <CardContent>
            {recentPosts.length > 0 ? (
              <ul className="divide-y divide-slate-100">
                {recentPosts.map((post) => (
                  <li key={post.id} className="flex items-start justify-between gap-4 py-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-slate-900">{post.topic}</p>
                      <p className="mt-0.5 line-clamp-2 text-xs text-slate-600">{post.content}</p>
                    </div>
                    <Badge>{post.post_type}</Badge>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState
                icon={<History className="h-6 w-6" />}
                title="No generated posts yet"
                badgeText={postsUnavailableReason ? 'Pending Stage 5–6' : 'Empty'}
                description={
                  postsUnavailableReason ??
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

        <div className="space-y-6">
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
              <CardTitle>Dataset &amp; Retrieval Status</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-sm text-slate-600">
              <div className="flex items-center justify-between">
                <span>FAISS Index Artifact</span>
                <Badge variant={modelsStatus?.faiss_index_exists ? 'success' : 'default'}>
                  {modelsStatus?.faiss_index_exists ? 'Present' : 'Not Built'}
                </Badge>
              </div>
              <div className="flex items-center justify-between">
                <span>LoRA Adapter Weights</span>
                <Badge variant={modelsStatus?.lora_adapter_exists ? 'success' : 'default'}>
                  {modelsStatus?.lora_adapter_exists ? 'Present' : 'Not Trained'}
                </Badge>
              </div>
              <div className="pt-2">
                <Link to="/datasets">
                  <Button
                    variant="outline"
                    size="sm"
                    className="w-full"
                    leftIcon={<Activity className="h-3.5 w-3.5" />}
                  >
                    Open Dataset Manager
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
