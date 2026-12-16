# Environment Variables Reference — PostPilot AI

All backend environment settings are validated through Pydantic v2 `Settings` (`backend/app/core/config.py`), and templates live in `.env.example` (root/backend) and `frontend/.env.example` (frontend).

> [!CAUTION]
> Never commit `.env`, `.env.local`, real API keys, database passwords, or JWT signing secrets to Git. Never prefix backend secrets with `VITE_`, or Vite will inline them into public client JavaScript bundles.

---

## 1. Backend Application & Security

| Variable | Required in Prod | Default | Notes |
| :--- | :--- | :--- | :--- |
| `APP_NAME` | No | `PostPilot AI` | Displayed in API metadata and health responses |
| `APP_ENV` | **Yes** | `development` | `development`, `test`, `staging`, or `production` |
| `DEBUG` | No | `true` (set `false` in prod) | Controls FastAPI debug mode and auto-enabled SQL telemetry |
| `API_V1_PREFIX` | No | `/api/v1` | API version prefix |
| `SECRET_KEY` | **Yes** | `change-me-to-a-secure-random-string` | **Must be `>= 32` chars, `>= 8` unique chars, non-placeholder** in `staging`/`production` (fail-fast at startup) |
| `JWT_ALGORITHM` | No | `HS256` | Locked to `HS256` in runtime verification |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | `30` | Short-lived JWT access token TTL |
| `REFRESH_TOKEN_EXPIRE_DAYS` | No | `7` | Persistent refresh session TTL |
| `LOG_LEVEL` | No | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |

## 2. Authentication Rate Limiting & Proxy Trust

| Variable | Required | Default | Notes |
| :--- | :--- | :--- | :--- |
| `AUTH_RATE_LIMIT_ENABLED` | No | `true` | Toggle sliding-window rate limits on `/auth/{register,login,refresh}` |
| `AUTH_REGISTER_MAX_ATTEMPTS_PER_MINUTE` | No | `10` | Per-IP 60s sliding-window limit on registration |
| `AUTH_LOGIN_MAX_ATTEMPTS_PER_MINUTE` | No | `10` | Per-IP 60s sliding-window limit on login |
| `AUTH_REFRESH_MAX_ATTEMPTS_PER_MINUTE` | No | `30` | Per-IP 60s sliding-window limit on refresh rotation |
| `AUTH_TRUST_PROXY_HEADERS` | Prod proxy only | `false` | Set `true` **only** when deployed behind a trusted proxy forwarding sanitized `X-Forwarded-For` / `X-Real-IP` |

## 3. CORS & Cross-Origin Hosting

| Variable | Required in Prod | Default | Notes |
| :--- | :--- | :--- | :--- |
| `FRONTEND_URL` | **Yes** | `http://localhost:5173` | Primary deployed frontend origin (e.g., `https://postpilot.vercel.app`) |
| `CORS_ORIGINS` | Optional | `[]` | Additional allowed origins (JSON array or comma-separated) |

## 4. PostgreSQL Database & Connection Pooling

| Variable | Required | Default | Notes |
| :--- | :--- | :--- | :--- |
| `DATABASE_URL` | **Yes (or `POSTGRES_*`)** | `None` (built from `POSTGRES_*` if unset) | Async SQLAlchemy DSN (`postgresql+asyncpg://...`) |
| `DATABASE_URL_SYNC` | Optional | `None` | Sync DSN used by Alembic when `DATABASE_URL` uses `asyncpg` |
| `POSTGRES_HOST` | If no `DATABASE_URL` | `localhost` | Database host |
| `POSTGRES_PORT` | If no `DATABASE_URL` | `5432` | Database port |
| `POSTGRES_DB` | If no `DATABASE_URL` | `postpilot` | Database name |
| `POSTGRES_USER` | If no `DATABASE_URL` | `postpilot_user` | Least-privilege application role |
| `POSTGRES_PASSWORD` | If no `DATABASE_URL` | `None` | Database password (always masked in logs) |
| `DB_POOL_SIZE` | No | `5` | SQLAlchemy persistent connection pool size |
| `DB_MAX_OVERFLOW` | No | `10` | Max temporary overflow connections |
| `DB_POOL_TIMEOUT` | No | `30` | Seconds waiting for pool checkout |
| `DB_POOL_RECYCLE` | No | `1800` | Seconds before recycling idle connections |
| `DB_CONNECT_TIMEOUT` | No | `5` | `asyncpg` initial connect timeout (seconds) |
| `DB_SSL_MODE` | **Yes (`require` in prod)** | `prefer` | `disable`, `prefer`, or `require` (`asyncpg` TLS) |
| `DB_ECHO` | No | `false` | SQL statement logging (keep `false` in production) |

## 5. External AI Providers (Groq & Gemini)

| Variable | Required | Default | Notes |
| :--- | :--- | :--- | :--- |
| `GROQ_API_KEY` | For Groq | `None` | Server-side Groq secret key |
| `GROQ_DEFAULT_MODEL` / `GROQ_MODEL` | No | `llama-3.1-8b-instant` | Primary Groq chat model |
| `GEMINI_API_KEY` | For Gemini | `None` | Server-side Google Gemini API key |
| `GEMINI_DEFAULT_MODEL` / `GEMINI_MODEL` | No | `gemini-2.0-flash` | Primary Gemini model |
| `AI_DEFAULT_PROVIDER` | No | `groq` | `groq` or `gemini` |
| `AI_FALLBACK_ENABLED` | No | `false` | Controlled fallback when user does not override provider |
| `AI_REQUEST_TIMEOUT_SECONDS` | No | `30` | Provider HTTP request timeout |
| `AI_MAX_RETRIES` | No | `2` | Bounded retry attempts on transient errors |
| `AI_GENERATION_MAX_CALLS_PER_MINUTE` | No | `20` | Process-local per-user generation call cap |

## 6. Dataset Processing, RAG, LoRA Fine-Tuning & Evaluation

| Group | Variables & Defaults | Purpose |
| :--- | :--- | :--- |
| **Datasets (Stage 7)** | `DATASET_MAX_UPLOAD_BYTES=10485760`, `DATASET_MAX_RECORDS=5000`, `DATASET_BATCH_SIZE=100`, `DATASET_STORAGE_DIR=./backend/storage/datasets`, `DATASET_DUPLICATE_STRATEGY=keep_first` | Bounded CSV/JSON uploads & deduplication |
| **RAG / FAISS (Stage 8)** | `EMBEDDING_MODEL_NAME=sentence-transformers/all-MiniLM-L6-v2`, `FAISS_INDEX_PATH=./ml/artifacts/faiss_index/posts.index`, `FAISS_METADATA_PATH=./ml/artifacts/faiss_index/metadata.json`, `RETRIEVAL_TOP_K=3`, `RAG_INDEX_STORAGE_DIR=./backend/storage/rag_indexes`, `RAG_EMBEDDING_DIMENSION=384`, `RAG_SIMILARITY_THRESHOLD=0.25`, `RAG_MAX_EXEMPLARS=3`, `RAG_MAX_CONTEXT_CHARS=3200`, `RAG_INDEX_BATCH_SIZE=64`, `RAG_PRELOAD_EMBEDDER=false` | Semantic embedding & FAISS index behavior |
| **Fine-Tuning (Stage 9)** | `BASE_MODEL_NAME=meta-llama/Llama-3.2-3B-Instruct`, `LORA_ADAPTER_PATH=./ml/artifacts/adapters/postpilot-lora-v1`, `HF_TOKEN`, `USE_4BIT_QUANTIZATION=true`, `LOCAL_MAX_NEW_TOKENS=450`, `LOCAL_TEMPERATURE=0.7`, `FINETUNING_STORAGE_DIR=./backend/storage/finetuning`, `FINETUNING_ADAPTER_STORAGE_DIR=./backend/storage/adapters`, `FINETUNING_ALLOW_CPU_TRAINING=false`, `FINETUNING_MIN_VRAM_GB_LORA=6.0`, `FINETUNING_MIN_VRAM_GB_QLORA=6.0`, `FINETUNING_MAX_TRAINING_EXAMPLES=10000`, `FINETUNING_DEFAULT_VAL_RATIO=0.15` | Hardware-gated LoRA/QLoRA training & adapter loading |
| **Evaluation (Stage 10)** | `EVAL_RESULTS_DIR=./ml/evaluation/results`, `EVAL_MAX_EXAMPLES_PER_RUN=50`, `EVAL_MAX_DATASET_EXAMPLES=2000`, `EVAL_BERTSCORE_MODEL=roberta-large`, `EVAL_ALLOW_AUTO_MODEL_DOWNLOAD=false`, `EVAL_ENABLE_COST_ESTIMATION=false` | Controlled benchmarking & offline metrics |

## 7. Frontend (`frontend/.env.example`)

| Variable | Required in Prod | Default | Notes |
| :--- | :--- | :--- | :--- |
| `VITE_API_BASE_URL` | **Yes** | `http://localhost:8000/api/v1` | Deployed HTTPS FastAPI base URL including `/api/v1` |
| `VITE_API_TIMEOUT_MS` | No | `15000` | Frontend Axios/Fetch client timeout (ms) |
| `VITE_APP_NAME` | No | `PostPilot AI` | UI branding title |
