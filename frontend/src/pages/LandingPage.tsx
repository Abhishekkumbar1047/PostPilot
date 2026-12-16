import React from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  BarChart3,
  Cpu,
  Database,
  Layers,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { PublicFooter, PublicNavbar } from '../components/layout/PublicChrome';
import { Button } from '../components/ui/Button';
import { Card, CardContent } from '../components/ui/Card';
import { Badge } from '../components/ui/FormControls';
import { useAuth } from '../hooks/useAuth';

export const LandingPage: React.FC = () => {
  const { isAuthenticated } = useAuth();

  return (
    <div className="flex min-h-screen flex-col bg-surface-50">
      <PublicNavbar />

      <main className="flex-1">
        {/* Hero Section */}
        <section className="relative overflow-hidden border-b border-slate-200/80 bg-white">
          <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-24 lg:px-8">
            <div className="mx-auto max-w-3xl text-center">
              <Badge variant="brand" className="mb-5">
                PostPilot AI Platform • Stages 1–4 Active
              </Badge>
              <h1 className="text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl lg:text-6xl">
                Personalized LinkedIn Posts,{' '}
                <span className="text-brand-600">Engineered &amp; Benchmarked</span>
              </h1>
              <p className="mt-6 text-base leading-relaxed text-slate-600 sm:text-lg">
                PostPilot AI is a full-stack AI content platform comparing{' '}
                <strong className="font-semibold text-slate-800">
                  Retrieval-Based Few-Shot Prompting (FAISS + Groq/Gemini)
                </strong>{' '}
                against{' '}
                <strong className="font-semibold text-slate-800">
                  Local PEFT/LoRA Fine-Tuning
                </strong>{' '}
                for persona-consistent LinkedIn writing.
              </p>
              <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
                <Link to={isAuthenticated ? '/dashboard' : '/register'}>
                  <Button size="lg" rightIcon={<ArrowRight className="h-4 w-4" />}>
                    {isAuthenticated ? 'Go to Dashboard' : 'Create Free Account'}
                  </Button>
                </Link>
                <Link to={isAuthenticated ? '/generator' : '/login'}>
                  <Button variant="outline" size="lg">
                    {isAuthenticated ? 'Open Post Generator' : 'Sign In to Workspace'}
                  </Button>
                </Link>
              </div>
              <p className="mt-4 text-xs text-slate-500">
                Authentication &amp; Backend Health APIs are live. AI generation, dataset
                ingestion, and offline evaluation pipelines are staged for upcoming releases.
              </p>
            </div>
          </div>
        </section>

        {/* Product Features */}
        <section id="features" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-2xl text-center">
            <h2 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
              Built for Authentic Voice &amp; Reproducible AI Research
            </h2>
            <p className="mt-3 text-sm text-slate-600 sm:text-base">
              Every module is architected cleanly across FastAPI, PostgreSQL, React, and PyTorch.
            </p>
          </div>

          <div className="mt-10 grid gap-6 md:grid-cols-2 lg:grid-cols-3">
            <Card>
              <CardContent>
                <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                  <Sparkles className="h-5 w-5" />
                </div>
                <h3 className="text-base font-semibold text-slate-900">
                  Persona-Driven Post Studio
                </h3>
                <p className="mt-2 text-sm text-slate-600">
                  Configure topic, post type, writing tone, audience, emoji rules, and hashtag
                  targets with live editing and clipboard export.
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardContent>
                <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                  <Database className="h-5 w-5" />
                </div>
                <h3 className="text-base font-semibold text-slate-900">
                  RAG Few-Shot Retrieval
                </h3>
                <p className="mt-2 text-sm text-slate-600">
                  Semantic retrieval via Sentence Transformers and FAISS surfaces top-k curated
                  exemplars without scraping LinkedIn.
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardContent>
                <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                  <ShieldCheck className="h-5 w-5" />
                </div>
                <h3 className="text-base font-semibold text-slate-900">
                  Hardened Auth &amp; Privacy
                </h3>
                <p className="mt-2 text-sm text-slate-600">
                  Argon2id password hashing, HS256 JWT tokens, and persistent rotating refresh
                  sessions protect user workspaces.
                </p>
              </CardContent>
            </Card>
          </div>
        </section>

        {/* How PostPilot Works */}
        <section id="how-it-works" className="border-y border-slate-200/80 bg-white py-16">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <h2 className="text-center text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
              How PostPilot Works
            </h2>
            <div className="mt-10 grid gap-6 md:grid-cols-3">
              {[
                {
                  step: '01',
                  title: 'Define Voice & Intent',
                  desc: 'Specify your topic, target audience, post type, tone, and structural rules inside the workspace.',
                },
                {
                  step: '02',
                  title: 'Retrieve or Adapt',
                  desc: 'Route prompts through FAISS few-shot exemplar injection or a locally fine-tuned LoRA adapter.',
                },
                {
                  step: '03',
                  title: 'Evaluate & Refine',
                  desc: 'Inspect readability, lexical diversity, latency, and ROUGE/BERTScore metrics side-by-side.',
                },
              ].map((item) => (
                <div
                  key={item.step}
                  className="rounded-2xl border border-slate-200 bg-surface-50 p-6"
                >
                  <span className="font-mono text-xs font-semibold text-brand-600">
                    STEP {item.step}
                  </span>
                  <h3 className="mt-2 text-base font-semibold text-slate-900">{item.title}</h3>
                  <p className="mt-2 text-sm text-slate-600">{item.desc}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Model Comparison Explanation */}
        <section id="comparison" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-2xl text-center">
            <h2 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
              Three Adaptation Paradigms Compared
            </h2>
            <p className="mt-3 text-sm text-slate-600">
              Designed to quantify trade-offs across quality, style adherence, latency, and cost.
            </p>
          </div>

          <div className="mt-10 grid gap-6 lg:grid-cols-3">
            <Card>
              <CardContent>
                <div className="flex items-center justify-between">
                  <Layers className="h-5 w-5 text-slate-600" />
                  <Badge>Baseline</Badge>
                </div>
                <h3 className="mt-4 text-base font-semibold text-slate-900">
                  Standard LLM Prompting
                </h3>
                <p className="mt-2 text-sm text-slate-600">
                  Zero-shot baseline using structured instructions without retrieved exemplars or
                  adapted weights.
                </p>
              </CardContent>
            </Card>

            <Card className="border-brand-200">
              <CardContent>
                <div className="flex items-center justify-between">
                  <Sparkles className="h-5 w-5 text-brand-600" />
                  <Badge variant="brand">In-Context RAG</Badge>
                </div>
                <h3 className="mt-4 text-base font-semibold text-slate-900">
                  RAG + Few-Shot Prompting
                </h3>
                <p className="mt-2 text-sm text-slate-600">
                  Retrieves semantically similar exemplar posts from FAISS and injects them into
                  Groq or Gemini prompts.
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardContent>
                <div className="flex items-center justify-between">
                  <Cpu className="h-5 w-5 text-emerald-600" />
                  <Badge variant="success">Local Weights</Badge>
                </div>
                <h3 className="mt-4 text-base font-semibold text-slate-900">
                  LoRA / QLoRA Fine-Tuned
                </h3>
                <p className="mt-2 text-sm text-slate-600">
                  Runs locally with 4-bit quantized base weights + PEFT adapters for privacy and
                  compact prompt overhead.
                </p>
              </CardContent>
            </Card>
          </div>

          <div className="mt-10 flex items-center justify-center gap-3 rounded-2xl border border-slate-200 bg-white p-6 text-center shadow-card">
            <BarChart3 className="h-5 w-5 text-brand-600 shrink-0" />
            <p className="text-sm text-slate-700">
              Evaluation charts and live generation metrics populate automatically as Stages 6–10
              backend pipelines are connected.
            </p>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
};
