# Task Backlog (18 Development Phases) — PostPilot AI

> **Task Management Rules:**
> - Read the project documentation before every phase.
> - Update `CURRENT_TASK.md` before implementation.
> - Verify implementation before marking completed.
> - Record files changed and tests performed.
> - Update `TASK_REMAINING.md` and `TASK_COMPLETED.md`.
> - Append to `DEVELOPMENT_LOG.md`.
> - Never fabricate results.
> - Never delete previous completed-task records.

---

## Phase Overview

- [x] **Phase 1: Project Initialization & Documentation** *(Completed — see `TASK_COMPLETED.md`)*
- [x] **Phase 2: Backend Core Scaffolding & Configuration** *(Completed — see `TASK_COMPLETED.md`)*
  - Initialize `backend/requirements.txt`, `app/main.py`, `app/core/config.py`, `app/core/logging.py`, CORS middleware, and `/api/v1/health` + `/api/v1/models/status` endpoints.
- [x] **Phase 3: PostgreSQL Database Models & Alembic Migrations** *(Completed — see `TASK_COMPLETED.md`)*
  - Configure async SQLAlchemy 2.0 engine/session (`app/db/`), initialize Alembic, implement all 7 ORM models (`persona_profiles`, `exemplar_posts`, `comparison_sessions`, `generation_runs`, `generated_posts`, `retrieval_logs`, `evaluation_feedback`), run initial migration, and create default persona seed script.
- [ ] **Phase 4: Persona & Exemplar CRUD APIs**
  - Implement Pydantic schemas and FastAPI routes for `/api/v1/personas` and `/api/v1/exemplars`, plus unit/API tests with pytest.
- [ ] **Phase 5: Public English Dataset Ingestion & Cleaning Pipeline**
  - Implement `ml/scripts/ingest_public_datasets.py` to load permissive public English datasets (zero LinkedIn scraping) and normalize them into raw JSONL.
- [ ] **Phase 6: Synthetic LinkedIn Post Generation Pipeline**
  - Implement `ml/scripts/generate_synthetic_posts.py` using Groq/Gemini APIs with persona/format/length diversity controls and cliché filtering.
- [ ] **Phase 7: Dataset Splitting, Deduplication & Canonical JSONL Export**
  - Implement `ml/scripts/prepare_dataset.py` (SHA-256 + semantic deduplication, PII scrubbing, stratified `train`/`val`/`test`/`exemplars` splits).
- [x] **Phase 8: Sentence Transformer Embeddings & FAISS Retrieval Service** *(Completed in Stage 8 on `feature/rag-few-shot` — see `TASK_COMPLETED.md`)*
  - Implemented CPU-only Sentence Transformer + FAISS `IndexFlatIP` indexing, metadata mapping, and retrieval APIs (`POST/GET/DELETE /api/v1/rag/datasets/{id}/index`, `POST /api/v1/rag/retrieve`, `GET /api/v1/rag/indexes`).
- [x] **Phase 9: Retrieval-Based Few-Shot Prompting Service (Groq & Gemini)** *(Completed in Stage 8 on `feature/rag-few-shot` — see `TASK_COMPLETED.md`)*
  - Extended `PromptBuilder`, `GenerationService`, and `/api/v1/generate/single` + `/generate/{id}/regenerate` with `rag_few_shot` mode, relevance filtering, prompt-injection sanitization, retrieval provenance persistence, and strict no-silent-fallback guarantees.
- [x] **Phase 10: Local PEFT / LoRA / QLoRA Fine-Tuning Pipeline** *(Completed in Stage 9 architecture on `feature/lora-qlora-finetuning` — hardware-gated & ready for external GPU execution; see `TASK_COMPLETED.md`)*
  - Implemented CPU-safe hardware/dependency probe, LoRA/QLoRA config validation, leakage-free SFT split preparation, job/adapter lifecycle management, Alembic `0006_stage9_finetuning`, `/api/v1/finetuning/*` endpoints, and external GPU dependency spec (`ml/training/requirements-gpu.txt`).
- [x] **Phase 11: Local LoRA Inference Service & Model Registry Integration** *(Completed in Stage 9 on `feature/lora-qlora-finetuning` — adapter registry + optional `local_lora` generation abstraction; fails safely when no verified weights/GPU exist)*
  - Implemented `AdapterManager`, artifact integrity checks, `BaseLocalLoRAGenerator`, optional `local_lora` mode on `POST /api/v1/generate/single`, and `/fine-tuning` + `/generator` frontend UI controls.
- [x] **Phase 12: Post Generation, Side-by-Side Comparison & Heuristic Metrics APIs** *(Completed across Stages 6, 10 & 11 — see `TASK_COMPLETED.md`)*
  - Implemented generation APIs (`/api/v1/generate/*`, `/api/v1/posts/{post_id}`), history search/filter/sort/pagination (`GET /api/v1/posts/history`), favorites, safe soft-deletion, and evaluation comparisons.
- [x] **Phase 13: Human Evaluation Feedback & Analytics Aggregation APIs** *(Completed in Stage 10 on `feature/model-evaluation` — see `TASK_COMPLETED.md`)*
  - Implemented `evaluation_datasets`, `evaluation_examples`, `evaluation_runs`, `evaluation_results`, and `human_evaluations` (`BETWEEN 1 AND 5` Likert constraints) plus `/api/v1/evaluations/{capabilities,datasets,config/validate,runs,compare,results/{id}/reviews}` endpoints without disturbing Stage 2 `EvaluationFeedback` or Stage 5 `/evaluations/summary` `404` contract.
- [x] **Phase 14: Offline Benchmarking & Automated Evaluation Suite** *(Completed in Stage 10 on `feature/model-evaluation` — metric framework & comparative benchmarking verified offline with deterministic tests and mocked providers)*
  - Implemented modular `bleu`, `rouge`, capability-gated `bert_score`, `semantic_similarity`, `relevance`, English-scoped `readability`, corpus `diversity`, and `performance` evaluators plus fair comparability & partial-failure handling.
- [x] **Phase 15: Frontend Scaffolding (React + Vite + Tailwind CSS)** *(Completed in Stage 4 on `feature/frontend-development` — see `TASK_COMPLETED.md`)*
  - Initialized `frontend/` with Vite, React 18, TypeScript, Tailwind CSS, React Router v6, Recharts, layout shell, design system, auth context, centralized refresh-aware API client, and shared TypeScript interfaces.
- [ ] **Phase 16: Frontend Persona Manager & Post Generation Studio** *(Post Generation Studio wired to Stage 6 Groq/Gemini & Stage 8 RAG + Few-Shot controls in `GeneratorPage.tsx` and `DatasetsPage.tsx`; Persona CRUD UI pending later stages)*
  - Build Persona CRUD UI and wire remaining persona/RAG strategy controls cleanly to backend APIs.
- [x] **Phase 17: Frontend Side-by-Side Comparison Workspace, Evaluation Dashboard & Post History** *(Completed across Stages 10 & 11 on `feature/complete-application-functionality` — see `TASK_COMPLETED.md`)*
  - Upgraded `EvaluationPage.tsx`, `HistoryPage.tsx`, `DashboardPage.tsx`, `ProfilePage.tsx`, `SettingsPage.tsx`, and `GeneratorPage.tsx` with real PostgreSQL-backed history, search/filters, favorites, edit/delete, `.txt`/`.md` export, user preferences, profile display updates, dashboard stats, and workspace activity.
- [x] **Phase 18: End-to-End Integration Testing & Final Verification** *(Completed for offline/mocked verification & deployment readiness in Stage 12 on `feature/final-verification-deployment-readiness` — backend `68/68` pytest, frontend `32/32` vitest, bundle optimization, auth rate limiting, security headers, liveness/readiness probes, and deployment/security docs; live cloud deployment & live PostgreSQL execution remain pending external hosting)*
  - External operator cutover remaining: run CI `pip-audit`/`bandit`, provision cloud hosting + managed PostgreSQL, run `alembic upgrade head`, and verify live endpoints per `docs/PRODUCTION_DEPLOYMENT_GUIDE.md`.
