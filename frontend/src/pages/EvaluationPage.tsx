import React, { useEffect, useState } from 'react';
import { BarChart3, Cpu, Layers, Sparkles } from 'lucide-react';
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
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { EmptyState, LoadingSpinner } from '../components/ui/Feedback';
import { Badge } from '../components/ui/FormControls';
import { evaluationService } from '../services/stageServices';
import { ApiClientError } from '../types/api';
import type { EvaluationSummaryResponse, ModelEvaluationMetrics } from '../types/evaluation';

const METRIC_LABELS: Array<{ key: keyof ModelEvaluationMetrics; label: string }> = [
  { key: 'bleu', label: 'BLEU' },
  { key: 'rouge_1', label: 'ROUGE-1' },
  { key: 'rouge_2', label: 'ROUGE-2' },
  { key: 'rouge_l', label: 'ROUGE-L' },
  { key: 'bert_score', label: 'BERTScore' },
  { key: 'semantic_similarity', label: 'Semantic Similarity' },
  { key: 'relevance', label: 'Relevance' },
  { key: 'readability', label: 'Readability' },
  { key: 'diversity', label: 'Diversity' },
  { key: 'generation_time_ms', label: 'Generation Time (ms)' },
  { key: 'token_usage', label: 'Token Usage' },
  { key: 'estimated_cost_usd', label: 'Estimated Cost ($)' },
];

const APPROACH_CARDS = [
  {
    id: 'standard_llm',
    letter: 'A',
    title: 'Standard LLM Prompting',
    subtitle: 'Zero-shot API baseline without FAISS exemplars or LoRA weights.',
    icon: <Layers className="h-5 w-5 text-slate-600" />,
    badge: 'Baseline',
  },
  {
    id: 'rag_few_shot',
    letter: 'B',
    title: 'RAG + Few-Shot Prompting',
    subtitle: 'Sentence Transformer + FAISS top-k exemplar injection via Groq/Gemini.',
    icon: <Sparkles className="h-5 w-5 text-brand-600" />,
    badge: 'Retrieval In-Context',
  },
  {
    id: 'local_lora',
    letter: 'C',
    title: 'LoRA / QLoRA Fine-Tuned Model',
    subtitle: 'Local open-weight LLM adapted via PEFT low-rank matrices.',
    icon: <Cpu className="h-5 w-5 text-emerald-600" />,
    badge: 'Local Fine-Tuned',
  },
] as const;

export const EvaluationPage: React.FC = () => {
  const [summary, setSummary] = useState<EvaluationSummaryResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      try {
        const res = await evaluationService.getSummary(controller.signal);
        if (!controller.signal.aborted) setSummary(res);
      } catch (err) {
        if (err instanceof ApiClientError && err.isAborted) return;
        if (!controller.signal.aborted) setSummary(null);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    })();
    return () => {
      controller.abort();
    };
  }, []);

  const hasResults = Boolean(summary && summary.models.length > 0);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Model Performance &amp; Evaluation
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Head-to-head quantitative and operational metrics across Standard LLM, RAG Few-Shot,
          and Local LoRA.
        </p>
      </div>

      {/* Three Experimental Arms */}
      <div className="grid gap-4 lg:grid-cols-3">
        {APPROACH_CARDS.map((arm) => {
          const metrics = summary?.models.find((m) => m.approach === arm.id);
          return (
            <Card key={arm.id}>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-2 font-mono text-xs font-semibold text-brand-600">
                    {arm.icon}
                    SECTION {arm.letter}
                  </span>
                  <Badge>{arm.badge}</Badge>
                </div>
                <CardTitle className="mt-2">{arm.title}</CardTitle>
                <CardDescription>{arm.subtitle}</CardDescription>
              </CardHeader>
              <CardContent>
                {metrics ? (
                  <dl className="grid grid-cols-2 gap-2 text-xs">
                    {METRIC_LABELS.map((item) => (
                      <div key={item.key} className="rounded-lg bg-surface-50 p-2">
                        <dt className="text-slate-500">{item.label}</dt>
                        <dd className="mt-0.5 font-semibold text-slate-900">
                          {metrics[item.key] !== null && metrics[item.key] !== undefined
                            ? String(metrics[item.key])
                            : '—'}
                        </dd>
                      </div>
                    ))}
                  </dl>
                ) : (
                  <p className="rounded-xl border border-dashed border-slate-200 bg-surface-50 p-4 text-center text-xs text-slate-500">
                    No evaluation results available yet.
                  </p>
                )}
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Benchmark Metric Matrix & Chart */}
      <Card>
        <CardHeader>
          <CardTitle>Automated Benchmark Metrics Comparison</CardTitle>
          <CardDescription>
            Tracks BLEU, ROUGE-1/2/L, BERTScore, semantic similarity, relevance, readability,
            diversity, generation time, token usage, and estimated cost.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="py-12">
              <LoadingSpinner label="Checking evaluation benchmarks..." />
            </div>
          ) : hasResults && summary ? (
            <div className="h-80 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={summary.models}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="label" />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="rouge_l" name="ROUGE-L" fill="#4F46E5" />
                  <Bar dataKey="bert_score" name="BERTScore" fill="#10B981" />
                  <Bar dataKey="semantic_similarity" name="Semantic Sim" fill="#0EA5E9" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState
              icon={<BarChart3 className="h-6 w-6" />}
              badgeText="Stage 10 Integration Ready"
              title="No evaluation results available yet."
              description="Metrics and comparison charts will populate automatically once offline benchmark runs (/api/v1/evaluations/summary) are executed in Stage 10."
            />
          )}

          {/* Explicit 12-metric grid placeholder when no results exist yet */}
          {!hasResults && !loading && (
            <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
              {METRIC_LABELS.map((metric) => (
                <div
                  key={metric.key}
                  className="rounded-xl border border-slate-200 bg-surface-50 p-3"
                >
                  <p className="text-xs font-medium text-slate-500">{metric.label}</p>
                  <p className="mt-1 text-sm font-semibold text-slate-400">No data</p>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
};
