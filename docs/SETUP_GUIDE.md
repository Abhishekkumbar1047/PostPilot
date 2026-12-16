# Setup Guide — PostPilot AI

> **Note:** As of Phase 1, only the project structure and documentation are initialized. Follow this guide as each subsequent phase (Backend, ML Pipeline, Frontend) is implemented.

---

## 1. Prerequisites

- **Python:** 3.11+
- **Node.js:** 20+ (with `npm` or `pnpm`)
- **PostgreSQL:** 15+ running locally or via Docker
- **Git**
- **Optional (for Local LoRA Training/Inference):** NVIDIA GPU with CUDA 12.1+ and 8 GB+ VRAM (CPU fallback is supported for RAG/API modes)

---

## 2. Environment Configuration

1. Copy `.env.example` to `.env` at the repository root:
   ```bash
   cp .env.example .env
   ```
2. Update PostgreSQL credentials (`POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL`, `DATABASE_URL_SYNC`).
3. Add your external API keys:
   - `GROQ_API_KEY` (from Groq Console)
   - `GEMINI_API_KEY` (from Google AI Studio)
   - `HF_TOKEN` (if using gated Hugging Face models like Llama-3.2)

---

## 3. PostgreSQL Database Setup & Migrations

1. **Install PostgreSQL 15+** locally (or run via Docker):
   ```sql
   CREATE USER postpilot_user WITH PASSWORD 'your_password';
   CREATE DATABASE postpilot OWNER postpilot_user;
   GRANT ALL PRIVILEGES ON DATABASE postpilot TO postpilot_user;
   ```
2. **Configure Database Environment Variables** in `.env` (copied from `.env.example`):
   - `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`
   - `DATABASE_URL` (`postgresql+asyncpg://...`) and `DATABASE_URL_SYNC` (`postgresql+psycopg2://...`)
   - Connection pool & timeout options: `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT`, `DB_POOL_RECYCLE`, `DB_CONNECT_TIMEOUT`, `DB_HEALTH_TIMEOUT`, `DB_ECHO`
3. **Run Alembic Migrations** from `backend/` (see [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) for table details):
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m alembic upgrade head
   ```
   Useful migration commands:
   - Preview PostgreSQL DDL without connecting: `.\.venv\Scripts\python.exe -m alembic upgrade head --sql`
   - Check migration history/current revision: `.\.venv\Scripts\python.exe -m alembic current`
   - Roll back one migration: `.\.venv\Scripts\python.exe -m alembic downgrade -1`
   - Generate a new revision after model edits: `.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "describe_change"`
4. **Troubleshooting Database Connectivity:**
   - Ensure PostgreSQL is listening on `POSTGRES_HOST:POSTGRES_PORT` (`5432` by default) and credentials match `.env`.
   - If PostgreSQL is stopped, the FastAPI server still starts cleanly and `GET /api/v1/health` reports `"database": "disconnected"` without crashing or exposing credentials.
   - Run the backend test suite (uses an isolated `aiosqlite` database and offline PostgreSQL DDL checks, safe without a live PostgreSQL instance):
     ```powershell
     cd backend
     .\.venv\Scripts\python.exe -m pytest -v
     ```

---

## 4. Backend Setup (FastAPI + ML Dependencies)

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

---

## 5. Frontend Setup (React + Vite + TypeScript + Tailwind CSS)

```powershell
cd frontend
Copy-Item .env.example .env.local   # Optional: customize VITE_API_BASE_URL (default http://localhost:8000/api/v1)
npm install
npm run dev
```

The frontend dev server runs at `http://localhost:5173` and connects to `VITE_API_BASE_URL` (`http://localhost:8000/api/v1` by default).

Available frontend verification commands (run inside `frontend/`):

```powershell
npm run typecheck   # Strict TypeScript check (tsc -b --noEmit)
npm run lint        # ESLint flat config verification
npm test            # Vitest + React Testing Library suite
npm run build       # TypeScript build check + Vite production bundle in frontend/dist/
npm run preview     # Preview production bundle locally
```

Deployment preparation:
- `frontend/vercel.json` configures SPA route rewrites (`/(.*) -> /index.html`) and strict static security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
- Never store secrets in `VITE_*` variables; set `VITE_API_BASE_URL` to your HTTPS production API URL before deploying.

### Running Integrated Frontend + Backend Locally (Stage 5)

1. Ensure root `.env` sets `FRONTEND_URL=http://localhost:5173` (and optional `CORS_ORIGINS`) matching your dev server origin.
2. Start PostgreSQL (when testing DB-backed persistence) and launch the FastAPI server (`http://localhost:8000`):
   ```powershell
   cd backend
   .\.venv\Scripts\uvicorn app.main:app --reload --port 8000
   ```
3. In a second terminal, launch the Vite frontend (`http://localhost:5173`):
   ```powershell
   cd frontend
   Copy-Item .env.example .env.local   # Contains VITE_API_BASE_URL and VITE_API_TIMEOUT_MS=15000
   npm run dev
   ```
4. Verify Stage 5–6 integration tests across both stacks:
   - Backend (`backend/`): `.\.venv\Scripts\python.exe -m pytest -v` (runs mocked Groq/Gemini provider tests and isolated `aiosqlite` + offline PostgreSQL DDL checks without real paid API calls)
   - Frontend (`frontend/`): `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`

### Stage 6 AI Content Generation Configuration (Backend Only)

- Provider API keys stay exclusively in backend `.env` (never add provider keys to `frontend/.env*`):
  - `GROQ_API_KEY`: Groq Cloud API key (primary provider, `GROQ_DEFAULT_MODEL=llama-3.1-8b-instant` or `GROQ_MODEL` override such as `llama-3.3-70b-versatile`)
  - `GEMINI_API_KEY`: Google Gemini API key (alternative provider, `GEMINI_DEFAULT_MODEL=gemini-2.0-flash` or `GEMINI_MODEL` override such as `gemini-2.5-flash`)
  - `AI_DEFAULT_PROVIDER`: `groq` (default) or `gemini`
  - `AI_FALLBACK_ENABLED`: `false` (default) or `true` to allow controlled fallback when default provider experiences retryable rate-limit/timeout/outage errors (explicit provider selection never silently switches)
  - `AI_REQUEST_TIMEOUT_SECONDS=30`, `AI_MAX_RETRIES=2`, `AI_GENERATION_MAX_CALLS_PER_MINUTE=20`
- Alembic schema revision `0003_stage6_generation_support` adds `user_id` ownership and Stage 6 generation metadata columns onto `generation_runs` and `generated_posts` (run `alembic upgrade head` against PostgreSQL before serving live requests). Real post generation requires valid non-placeholder Groq or Gemini API keys.

### Stage 7 Dataset Processing Configuration (Backend)

- Supported upload formats: `.csv` (UTF-8 / BOM) and `.json` (top-level array or object with `records`, `posts`, `data`, `items`, or `dataset`).
- Configurable backend limits & storage settings (`.env` / `backend/app/core/config.py`):
  - `DATASET_MAX_UPLOAD_BYTES=10485760` (10 MB default)
  - `DATASET_MAX_RECORDS=5000`
  - `DATASET_BATCH_SIZE=100`
  - `DATASET_STORAGE_DIR=./backend/storage/datasets` (private local storage for safe reprocessing, gitignored via `backend/storage/` and `storage/`)
  - `DATASET_DUPLICATE_STRATEGY=keep_first` (`keep_first` or `error`)
- Alembic schema revision `0004_stage7_datasets` adds `datasets` and `dataset_records` tables (isolated SQLite tests & offline PostgreSQL DDL verified; run `alembic upgrade head` against PostgreSQL before live use).
- Supported column aliases include `content`/`post_content`/`text`/`post`/`body`/`caption`, `title`/`headline`, `hashtags`/`tags`, `topic`/`topic_category`, `tone`/`writing_tone`, `audience`/`target_audience`, `engagement`, `likes`, `comments`, `shares`, `created_at`/`published_at`.
- Privacy notice: Users are responsible for holding valid rights to any uploaded datasets; uploaded records stay isolated per authenticated account and are not sent to external AI providers in Stage 7.
- Known Stage 7 limitations: Processing executes synchronously in bounded batches within upload size/record limits; distributed background workers, semantic/FAISS duplicate checks (Stage 8), and PostgreSQL live runtime migration execution remain pending.

### Stage 8 RAG & Few-Shot Learning Configuration (CPU Only)

- Install CPU-only PyTorch, Sentence Transformers, NumPy, and `faiss-cpu` into `backend/.venv` without GPU/CUDA dependencies:
  ```powershell
  backend\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple -r backend\requirements.txt
  ```
- Stage 8 backend configuration variables (`.env` / `backend/app/core/config.py`):
  - `EMBEDDING_MODEL_NAME=sentence-transformers/all-MiniLM-L6-v2` (384d CPU embedding model, lazily loaded & thread-cached on first use)
  - `RAG_INDEX_STORAGE_DIR=./backend/storage/rag_indexes` (isolated per-user/per-dataset directory containing `index.faiss` & `metadata.json`, gitignored via `backend/storage/`)
  - `RAG_EMBEDDING_DIMENSION=384`
  - `RAG_SIMILARITY_THRESHOLD=0.25` (cosine inner-product threshold on L2-normalized vectors)
  - `RETRIEVAL_TOP_K=3`
  - `RAG_MAX_EXEMPLARS=3`
  - `RAG_MAX_CONTEXT_CHARS=3200`
  - `RAG_INDEX_BATCH_SIZE=64`
  - `RAG_PRELOAD_EMBEDDER=false`
- Alembic schema revision `0005_stage8_rag_few_shot` adds `dataset_indexes` and `generation_runs.retrieval_metadata` (verified via isolated SQLite & offline PostgreSQL DDL; run `alembic upgrade head` against live PostgreSQL before deployment).
- Offline/air-gapped runtime note: The first un-cached Sentence Transformer run requires Hugging Face model weights cached locally for `sentence-transformers/all-MiniLM-L6-v2`; automated test suites verify real CPU FAISS `IndexFlatIP` vector operations using deterministic unit-basis embeddings when offline.

### Stage 9 Optional LoRA / QLoRA Fine-Tuning (External GPU Setup & CPU Safety)

- **Why Fine-Tuning is Optional:** LoRA (16-bit Low-Rank Adaptation) and QLoRA (4-bit NF4/FP4 quantized LoRA via `bitsandbytes`) allow adapting open-weight models (`Llama-3.2-3B-Instruct`, `Qwen2.5-3B-Instruct`, etc.) cleanly on an external GPU host (>= 8 GB VRAM for 3B QLoRA, >= 16 GB VRAM for LoRA/8B). On CPU-only laptops, Standard AI generation (Groq/Gemini) and Stage 8 RAG continue working without installing GPU dependencies or downloading weights.
- **CPU-Only Safety:** `backend/requirements.txt` remains CPU-only. Never install CUDA wheels or `bitsandbytes` on a non-GPU workstation. Attempting to launch training on CPU returns `503 TRAINING_HARDWARE_UNAVAILABLE` without starting heavy computation or creating fake jobs.
- **External GPU Dependencies (`ml/training/requirements-gpu.txt`):**
  ```powershell
  pip install -r ml/training/requirements-gpu.txt
  ```
  Installs optional `peft`, `trl`, `accelerate`, `bitsandbytes`, and `datasets` alongside CUDA-enabled PyTorch.
- **Stage 9 Backend Variables (`.env` / `backend/app/core/config.py`):**
  - `FINETUNING_STORAGE_DIR=./backend/storage/finetuning` (SFT JSONL splits, gitignored via `backend/storage/`)
  - `FINETUNING_ADAPTER_STORAGE_DIR=./backend/storage/adapters` (verified PEFT artifacts, gitignored)
  - `FINETUNING_ALLOW_CPU_TRAINING=false`
  - `FINETUNING_MIN_VRAM_GB_LORA=6.0`, `FINETUNING_MIN_VRAM_GB_QLORA=6.0`
  - `FINETUNING_MAX_TRAINING_EXAMPLES=10000`, `FINETUNING_DEFAULT_VAL_RATIO=0.15`
- **Migration & Testing Without Training:** Alembic revision `0006_stage9_finetuning` adds `fine_tuning_jobs` and `fine_tuned_adapters` (verified via offline PostgreSQL DDL and SQLite `upgrade head`/`check`/`downgrade base`). Automated backend tests (`pytest tests/test_stage9_finetuning.py -v`) and frontend tests (`vitest`) run completely offline using mocked hardware probes, mocked trainers, and mocked API payloads—no GPU or model downloads required.

---

## 6. ML Pipeline Setup (Datasets, FAISS, LoRA)

1. Prepare datasets (Phase 6–7):
   ```bash
   python ml/scripts/prepare_dataset.py
   ```
2. Build FAISS index & seed exemplars (Phase 8):
   ```bash
   python ml/scripts/build_faiss_index.py
   ```
3. Fine-tune LoRA adapter (Phase 9, GPU recommended):
   ```bash
   python ml/training/train_lora.py
   ```
4. Run offline evaluation (Phase 10):
   ```bash
   python ml/evaluation/evaluate_models.py
   ```

---

## 7. Stage 10 Evaluation Runtime Configuration & Verification

- **Stage 10 Backend Variables (`.env` / `backend/app/core/config.py`):**
  - `EVAL_MAX_EXAMPLES_PER_RUN=50`
  - `EVAL_MAX_DATASET_EXAMPLES=2000`
  - `EVAL_BERTSCORE_MODEL=roberta-large`
  - `EVAL_ALLOW_AUTO_MODEL_DOWNLOAD=false` (prevents silent Hugging Face weight downloads during tests/evaluation; `bert_score` and un-cached `semantic_similarity` report `unavailable` until optional dependencies/models are installed locally)
  - `EVAL_ENABLE_COST_ESTIMATION=false` (never fabricates USD costs)
- **Migration & Offline Testing:** Alembic revision `0007_stage10_evaluation` adds `evaluation_datasets`, `evaluation_examples`, `evaluation_runs`, `evaluation_results`, and `human_evaluations` (verified via offline PostgreSQL DDL and isolated SQLite `upgrade head` / `alembic check` / `downgrade base`). Backend tests (`pytest tests/test_stage10_evaluation.py -v`) and frontend tests (`vitest run src/test/evaluation.test.tsx`) run strictly without GPU, Docker, or live API keys using mocked providers and deterministic embedders.

---

## 8. Stage 11 Complete Application Migration & Verification

- **Database Schema Updates (`0008_stage11_complete_app`):** Adds `users.preferences_json`, `generated_posts.deleted_at` (soft-delete), and `user_activities` table (chaining cleanly from `0007_stage10_evaluation`). Verified via offline PostgreSQL DDL and isolated SQLite `upgrade head` / `alembic check` / `downgrade base`.
- **Full Regression Commands:**
  - Backend: `backend\.venv\Scripts\python.exe -m pytest -v` (isolated SQLite DBs + mocked AI providers, zero Docker or GPU required)
  - Frontend: `npm run typecheck`, `npm run lint`, `npm test`, `npm run build` in `frontend/` (mocked API flows).

---

## 9. Stage 12 Production Configuration & Documentation Reference

- **Hardening Settings (`.env.example`):** Configure `DB_SSL_MODE=require`, `AUTH_RATE_LIMIT_ENABLED=true`, `AUTH_TRUST_PROXY_HEADERS` (behind reverse proxies only), strong `SECRET_KEY`, and explicit `FRONTEND_URL`/`CORS_ORIGINS` before production boot. See [docs/ENVIRONMENT_VARIABLES.md](ENVIRONMENT_VARIABLES.md) and [docs/PRODUCTION_DEPLOYMENT_GUIDE.md](PRODUCTION_DEPLOYMENT_GUIDE.md).
- **Bundle Optimization:** `frontend/vite.config.ts` separates `vendor-react`, `vendor-charts`, and `vendor-icons` chunks for clean static delivery alongside security headers in `frontend/vercel.json`.
