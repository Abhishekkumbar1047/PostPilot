# PostPilot AI

**Personalized LinkedIn Post Generator — Retrieval-Based Few-Shot Prompting vs. Local Model Fine-Tuning**

PostPilot AI is a full-stack AI engineering and research platform designed to generate high-performing, persona-aligned LinkedIn posts while systematically comparing two adaptation paradigms:
1. **Retrieval-Based Few-Shot Prompting (RAG + In-Context Learning):** Dynamic semantic retrieval of exemplar posts via Sentence Transformers and FAISS, injected into structured prompts served by Groq or Gemini APIs.
2. **Local Model Fine-Tuning (PEFT / LoRA / QLoRA):** Parameter-efficient fine-tuning of open-weight instruction models using Hugging Face Transformers, PyTorch, and PEFT/bitsandbytes, served locally for privacy-preserving, style-consistent generation.

> **Data Ethics & Sourcing:** PostPilot AI uses existing public English-language datasets and curated synthetic posts generated specifically for this project. It **does not** scrape LinkedIn.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React, Vite, Tailwind CSS, TypeScript |
| **Backend** | Python 3.11+, FastAPI, SQLAlchemy (Async), Alembic, Pydantic v2 |
| **Database** | PostgreSQL |
| **ML & Fine-Tuning** | PyTorch, Hugging Face Transformers, PEFT (LoRA / QLoRA), bitsandbytes, TRL |
| **Retrieval & Embeddings** | Sentence Transformers (`all-MiniLM-L6-v2` / `bge-small-en-v1.5`), FAISS |
| **External LLM APIs** | Groq API, Google Gemini API |

---

## Repository Structure

```text
PostPilot/
├── frontend/                   # React + Vite + Tailwind CSS client
│   ├── public/
│   └── src/
│       ├── components/
│       ├── pages/
│       ├── hooks/
│       ├── services/
│       ├── types/
│       └── utils/
├── backend/                    # FastAPI application & database layer
│   ├── app/
│   │   ├── api/v1/
│   │   ├── core/
│   │   ├── db/
│   │   ├── models/
│   │   ├── schemas/
│   │   └── services/
│   ├── alembic/
│   │   └── versions/
│   └── tests/
├── ml/                         # Datasets, training, retrieval, and evaluation
│   ├── datasets/
│   │   ├── raw/
│   │   ├── processed/
│   │   └── synthetic/
│   ├── scripts/
│   ├── training/
│   ├── inference/
│   ├── evaluation/
│   └── artifacts/
│       ├── adapters/
│       └── faiss_index/
├── docs/                       # Comprehensive architecture & engineering docs
├── project-management/         # Phase tracking, task backlog, and dev log
├── scripts/                    # Developer automation & setup helpers
├── .env.example
├── .gitignore
└── README.md
```

---

## Documentation Index

- [Product Requirements Document (PRD)](docs/PRD.md)
- [System Architecture](docs/architecture.md)
- [System Design & Database Schema](docs/system_design.md)
- [API Documentation](docs/API_DOCUMENTATION.md)
- [Dataset Guide](docs/DATASET_GUIDE.md)
- [Model Training Guide](docs/MODEL_TRAINING_GUIDE.md)
- [Evaluation Methodology](docs/EVALUATION_METHODOLOGY.md)
- [Setup Guide](docs/SETUP_GUIDE.md)
- [User Guide](docs/USER_GUIDE.md)
- [Security Audit & Hardening](docs/SECURITY_AUDIT.md)
- [Environment Variables Reference](docs/ENVIRONMENT_VARIABLES.md)
- [Production Deployment Guide](docs/PRODUCTION_DEPLOYMENT_GUIDE.md)
- [Operations & Troubleshooting Guide](docs/OPERATIONS_GUIDE.md)
- [Final Test & Verification Report](docs/FINAL_TEST_REPORT.md)

---

## Local Development Quickstart

1. **Configure environment templates** (never commit real `.env` files):
   - Copy `.env.example` to `.env` for backend settings (`APP_ENV=development`, PostgreSQL DSN, optional `GROQ_API_KEY` / `GEMINI_API_KEY`).
   - Copy `frontend/.env.example` to `frontend/.env.local` (`VITE_API_BASE_URL=http://localhost:8000/api/v1`).
2. **Backend (`backend/`):**
   ```powershell
   cd backend
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   .venv\Scripts\python.exe -m alembic upgrade head
   .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
   ```
3. **Frontend (`frontend/`):**
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
4. **Verification Commands:**
   - Backend suite (isolated `aiosqlite`, offline PostgreSQL DDL checks, mocked AI providers): `backend\.venv\Scripts\python.exe -m pytest -v`
   - Frontend suite: `npm run typecheck`, `npm run lint`, `npm test`, `npm run build` in `frontend/`

---

## Project Management

All 18 development phases are tracked in `project-management/`:
- [CURRENT_TASK.md](project-management/CURRENT_TASK.md)
- [TASK_REMAINING.md](project-management/TASK_REMAINING.md)
- [TASK_COMPLETED.md](project-management/TASK_COMPLETED.md)
- [DEVELOPMENT_LOG.md](project-management/DEVELOPMENT_LOG.md)

---

## Current Status (Stages 1–12 Complete)

- **Stages 1–8:** FastAPI backend, PostgreSQL schema/migrations, hardened JWT auth, React dashboard, frontend-backend integration, Groq/Gemini post generation, CSV/JSON dataset processing, and CPU FAISS RAG + Few-Shot prompting completed and merged on `main`.
- **Stage 9 (Optional LoRA / QLoRA Fine-Tuning):** Implemented hardware-aware capability probes, LoRA/QLoRA config validation, SFT dataset split preparation, fine-tuning job/adapter lifecycle management, optional `local_lora` generation mode, and `/fine-tuning` studio UI while keeping training strictly gated against CPU-only hosts and GPU dependencies isolated in [`ml/training/requirements-gpu.txt`](ml/training/requirements-gpu.txt).
- **Stage 10 (Model Evaluation, Benchmarking & Comparison):** Implemented evaluation dataset curation (manual + deterministic Stage 7 imports without auto-fabricating references), modular metrics (`bleu`, `rouge`, capability-gated `bert_score`, `semantic_similarity`, `relevance`, English-scoped `readability`, corpus `diversity`, runtime `performance`), bounded evaluation execution with partial-failure tracking & cancellation, comparability-gated side-by-side comparison, persisted 1–5 Likert human reviews, and an interactive `/evaluation` benchmarking studio.
- **Stage 11 (Complete Application Functionality):** Connected post history (`GET /api/v1/posts/history` with search, filters, sorting, and pagination), idempotent favorites (`POST`/`DELETE /api/v1/posts/{post_id}/favorite`), post editing with optimistic conflict checks & AI-origin preservation, provenance-preserving soft-deletion (`deleted_at` via `DELETE /api/v1/posts/{post_id}`), `.txt`/`.md` downloads, persistent user generation preferences (`users.preferences_json`), safe profile display-name updates (`PATCH /api/v1/users/me`), SQL-aggregated dashboard analytics (`/api/v1/dashboard/summary`), and deduplicated workspace activity logs (`user_activities` via `/api/v1/dashboard/activity`).
- **Stage 12 (Security Hardening & Deployment Readiness):** Added process-local sliding-window rate limiting on `/api/v1/auth/{register,login,refresh}`, security response headers (including `HSTS` in `production`/`staging`), tightened explicit CORS methods/headers, `DB_SSL_MODE` PostgreSQL TLS support, Kubernetes/container `/api/v1/health/live` & `/api/v1/health/ready` probes, frontend Vite `manualChunks` bundle splitting + Vercel security headers, and full security/operations/deployment documentation.

> [!NOTE]
> **Known Environmental & Deployment Boundaries:** LoRA/QLoRA GPU training requires an external CUDA host (`ml/training/requirements-gpu.txt`), process-local rate limits should be layered with reverse-proxy/Redis limits when running multiple workers, and live cloud hosting + managed PostgreSQL migrations remain ready for operator execution via [docs/PRODUCTION_DEPLOYMENT_GUIDE.md](docs/PRODUCTION_DEPLOYMENT_GUIDE.md).
