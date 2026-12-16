# API Documentation — PostPilot AI

**Base URL:** `http://localhost:8000/api/v1`  
**Content-Type:** `application/json`  
**Interactive Docs (when running):** `/docs` (Swagger UI), `/redoc` (ReDoc)

---

## 1. Health & Model Status

### `GET /health`
Check API server, PostgreSQL connectivity, FAISS index status, and local LoRA model readiness.

**Response `200 OK`:**
```json
{
  "status": "ok",
  "database": "connected",
  "faiss_index_loaded": true,
  "faiss_vector_count": 1200,
  "local_lora_loaded": true,
  "local_base_model": "meta-llama/Llama-3.2-3B-Instruct",
  "groq_configured": true,
  "gemini_configured": true
}
```

### `GET /models/status`
Detailed capability matrix for available generation backends (`rag_groq`, `rag_gemini`, `local_lora`).

---

## 1.5 Authentication (`/auth`)

### `POST /auth/register`
Create a new user account and return the user profile plus JWT access and refresh tokens (`201 Created`).
- Request fields: `email`, `full_name` (min 2 chars), `password` (min 8 chars, at least 1 letter and 1 digit).
- Duplicate email returns `409 Conflict` (`error_code: "EMAIL_ALREADY_EXISTS"`).

### `POST /auth/login`
Authenticate email/password credentials and return `TokenResponse` (`access_token`, `refresh_token`, `token_type: "bearer"`, `expires_in`).
- Invalid credentials return `401 Unauthorized` (`error_code: "INVALID_CREDENTIALS"`).
- Inactive accounts return `403 Forbidden` (`error_code: "INACTIVE_USER"`).

### `POST /auth/refresh`
Exchange a valid `refresh_token` for a rotated access and refresh token pair (`200 OK`).
- Validates against the persistent `refresh_token_sessions` table, atomically rotates the token, and revokes the entire session family (`401 TOKEN_REUSE_DETECTED`) if reuse of an already-rotated token is detected.

### `POST /auth/logout`
Revoke the refresh-token session family associated with the supplied `refresh_token` (`200 OK`).

### `GET /auth/me`
Return the authenticated user's profile (`UserResponse`) using `Authorization: Bearer <access_token>`.

---

## 2. Personas (`/personas`)

### `GET /personas`
List all persona profiles.

### `POST /personas`
Create a new persona profile.

**Request Body:**
```json
{
  "name": "Pragmatic Staff Engineer",
  "role_title": "Staff Backend Engineer",
  "industry": "Developer Tools & AI Infrastructure",
  "tone_tags": ["analytical", "candid", "concise"],
  "hook_style": "contrarian_observation",
  "formatting_rules": {
    "use_emojis": false,
    "max_hashtags": 3,
    "short_paragraphs": true,
    "include_cta": true
  },
  "sample_voice_notes": "Avoid hype. Lead with a concrete production lesson."
}
```

### `GET /personas/{persona_id}`
Retrieve a single persona by UUID.

### `PATCH /personas/{persona_id}`
Update persona fields.

### `DELETE /personas/{persona_id}`
Delete a persona profile (fails with `409 Conflict` if referenced by existing runs unless soft-deleted/archived).

---

## 3. Post Generation & Comparison (`/generate`)

### `POST /generate/single`
Generate a post using a single strategy (`rag_groq`, `rag_gemini`, or `local_lora`).

**Request Body:**
```json
{
  "persona_id": "550e8400-e29b-41d4-a716-446655440000",
  "topic": "Why we replaced our monolithic prompt with retrieval-based few-shot prompting",
  "key_points": [
    "Static prompts drifted on long-form technical posts",
    "FAISS top-3 retrieval improved structural consistency",
    "Latency stayed under 2 seconds on Groq"
  ],
  "post_format": "technical_breakdown",
  "target_length": "medium",
  "strategy": "rag_groq",
  "top_k": 3
}
```

**Response `201 Created`:**
```json
{
  "generation_run_id": "...",
  "generated_post_id": "...",
  "strategy": "rag_few_shot",
  "provider": "groq",
  "model_name": "llama-3.1-8b-instant",
  "content": "...",
  "metrics": {
    "word_count": 148,
    "char_count": 912,
    "has_hook": true,
    "has_cta": true,
    "hashtag_count": 3,
    "readability_score": 64.2,
    "latency_ms": 1340
  },
  "retrieved_exemplars": [
    {
      "exemplar_id": "...",
      "similarity_score": 0.84,
      "post_format": "technical_breakdown",
      "preview": "Most teams over-engineer their system prompt..."
    }
  ]
}
```

### `POST /generate/compare`
Execute a side-by-side comparison between Retrieval Few-Shot (`rag_groq` or `rag_gemini`) and Local Fine-Tuned LoRA (`local_lora`) for the same input.

**Request Body:**
```json
{
  "persona_id": "550e8400-e29b-41d4-a716-446655440000",
  "topic": "Lessons from quantizing a 3B model for local inference",
  "key_points": [
    "4-bit QLoRA cut VRAM usage by over 60%",
    "LoRA preserved formatting cadence without few-shot examples"
  ],
  "post_format": "technical_breakdown",
  "target_length": "medium",
  "rag_provider": "groq",
  "top_k": 3
}
```

**Response `201 Created`:**
Returns `comparison_session_id` and an array of `results` (one for RAG Few-Shot, one for Local LoRA) with full telemetry and retrieved exemplars.

---

## 4. Posts & History (`/posts`)

### `GET /posts`
Paginated list of generated posts with filters (`persona_id`, `strategy`, `is_saved`, `search`).

### `PATCH /posts/{post_id}`
Save/unsave a post or update `edited_content`.

### `DELETE /posts/{post_id}`
Delete a generated post.

---

## 5. Exemplars & Retrieval (`/exemplars`)

### `GET /exemplars`
List indexed exemplar posts with pagination and filtering by `source_type`, `post_format`, and `topic_category`.

### `POST /exemplars/search`
Debug semantic search endpoint: returns top-$k$ FAISS matches for a query string.

---

## 6. Evaluation & Analytics (`/evaluations`)

### `POST /evaluations/feedback`
Submit human rating and/or comparison winner vote.

**Request Body:**
```json
{
  "comparison_session_id": "...",
  "generated_post_id": "...",
  "overall_rating": 5,
  "hook_quality": 5,
  "tone_alignment": 4,
  "naturalness": 5,
  "is_preferred_winner": true,
  "comments": "Strong opening hook and realistic engineering tone."
}
```

### `GET /evaluations/summary`
Returns aggregated comparison metrics:
- Total comparison sessions and feedback count
- Human preference win-rate (`rag_few_shot` vs. `local_lora`)
- Average ratings by criterion (`overall`, `hook_quality`, `tone_alignment`, `naturalness`)
- Average latency (ms) and word count per strategy
- Latest offline benchmark summary (if available)

---

## 7. Error Format

All errors follow a consistent JSON envelope:
```json
{
  "detail": "Persona with id '...' was not found.",
  "error_code": "PERSONA_NOT_FOUND"
}
```

FastAPI request-validation failures (`422 Unprocessable Content`) include a structured `errors` list alongside `error_code: "VALIDATION_ERROR"` (`loc`, `msg`, `type`), which the frontend API client maps to inline field errors. Authentication endpoints also emit specific codes including `EMAIL_ALREADY_EXISTS` (`409`), `INVALID_CREDENTIALS` (`401`), `INACTIVE_USER` (`403`), `TOKEN_REVOKED` (`401`), and `TOKEN_REUSE_DETECTED` (`401`).

---

## 8. Stage 5–6 Live Implementation Status

- **Live Integrated Endpoints (Stages 1–6):**
  - Health & Readiness: `GET /api/v1/health`, `GET /api/v1/models/status`
  - Authentication: `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`
  - Stage 6 AI Generation (Requires Bearer JWT + user ownership):
    - `POST /api/v1/generate/single` (`201 Created`): accepts `topic`, `description`, `target_audience`, `tone`, `post_format`, `length`, `keywords`, `call_to_action`, optional `provider` (`"groq"` | `"gemini"`), `include_hashtags`, `include_emojis`; returns `generation_id`, `post_id`, `hook`, `content`, `edited_content`, `hashtags`, `call_to_action`, `provider`, `model`, `character_count`, `word_count`, `is_saved`, `created_at`, `updated_at`, and non-sensitive `generation_metadata`.
    - `POST /api/v1/generate/{generation_id}/regenerate` (`201 Created`): regenerates from an owned `generation_id` (`403 POST_ACCESS_DENIED` across users).
    - `GET /api/v1/posts/{post_id}` (`200 OK`) & `PATCH /api/v1/posts/{post_id}` (`200 OK`): read, edit `edited_content`/`hashtags`, and save (`is_saved`) posts owned by the authenticated user.
- **Stage 6 AI Error Codes:**
  - `503 AI_PROVIDER_NOT_CONFIGURED` (missing backend provider key), `502 AI_PROVIDER_AUTH_ERROR`, `429 AI_RATE_LIMIT_EXCEEDED`, `504 AI_PROVIDER_TIMEOUT`, `502 AI_PROVIDER_ERROR`, `403 POST_ACCESS_DENIED`, `404 GENERATION_NOT_FOUND` / `POST_NOT_FOUND`.
- **Pending Future-Stage Endpoints (Stages 10–11):**
  - `/api/v1/personas`, `/api/v1/generate/compare`, `GET /api/v1/posts` (full list/search/favorites), `/api/v1/exemplars`, `/api/v1/evaluations/*`, `PATCH /api/v1/auth/me`, and `/api/v1/auth/change-password` return `404` (`HTTP_404`) until later stages are implemented; the frontend renders honest pending/empty states rather than synthetic data.
- **CORS & Frontend Configuration:**
  - Backend `CORSMiddleware` allows explicit configured origins (`FRONTEND_URL` default `http://localhost:5173`, `CORS_ORIGINS`, plus `http://127.0.0.1:5173` in `development`) with `allow_credentials=True` (no wildcard `*`).
  - Frontend reads `VITE_API_BASE_URL` (default `http://localhost:8000/api/v1`) and `VITE_API_TIMEOUT_MS` (default `15000`) via `frontend/src/services/apiClient.ts` with single-flight `/auth/refresh` rotation on `401` and caller `AbortSignal` cleanup.

---

## 9. Stage 7 Dataset Processing Endpoints (`/datasets`)

All dataset endpoints require Bearer JWT authentication and strictly isolate records per authenticated `user_id` (`403 DATASET_ACCESS_DENIED` on cross-user access). Uploaded datasets are processed synchronously in bounded batches and never forwarded to external AI providers.

- **`POST /api/v1/datasets/upload`** (`201 Created`): Multipart upload (`file`: `.csv` or `.json`, `name`: optional display name). Enforces extension, MIME, UTF-8/BOM, binary NUL-byte, size (`DATASET_MAX_UPLOAD_BYTES`), and row-count (`DATASET_MAX_RECORDS`) limits. Returns `DatasetSummaryResponse` (`completed`, `partial_success`, or `failed` when zero valid records remain) plus genuine `metadata` (`available_columns`, `normalized_columns`, `cleaning_operations`, `missing_optional_fields`, non-fabricated `topic_distribution`/`tone_distribution`/`audience_distribution`/`date_range`/`engagement_statistics`, `duplicate_groups`, `issues`).
- **`GET /api/v1/datasets`** (`200 OK`): Paginated (`page`, `page_size`), sortable (`sort_by`: `created_at` | `name` | `total_records`, `sort_order`), filterable (`status`, `search`) list of user-owned datasets.
- **`GET /api/v1/datasets/{dataset_id}`** (`200 OK`): Retrieve dataset summary, statistics, and row-level warnings/errors.
- **`GET /api/v1/datasets/{dataset_id}/records`** (`200 OK`): Paginated (`page`, `page_size`) normalized `DatasetRecord` rows ordered by `source_row_number`.
- **`POST /api/v1/datasets/{dataset_id}/reprocess`** (`200 OK`): Re-runs the full Stage 7 cleaning/normalization/deduplication pipeline from the server-side retained source file inside a transaction without duplicate inserts.
- **`DELETE /api/v1/datasets/{dataset_id}`** (`200 OK`): Deletes dataset, cascades `dataset_records`, and removes retained storage artifacts.
- **Stage 7 Error Codes:** `400 EMPTY_DATASET_FILE`, `400 INVALID_UTF8_ENCODING`, `400 MALFORMED_CSV`, `400 MALFORMED_JSON`, `400 UNSUPPORTED_JSON_STRUCTURE`, `400 UNSUPPORTED_FILE_FORMAT`, `413 DATASET_FILE_TOO_LARGE`, `413 DATASET_RECORD_LIMIT_EXCEEDED`, `403 DATASET_ACCESS_DENIED`, `404 DATASET_NOT_FOUND`.

### Illustrative Sample Inputs (For Format Guidance Only)

**Illustrative CSV example:**
```csv
post_content,topic_category,writing_tone,target_audience,tags,like_count,published_at
"Keep async DB pools bounded under burst traffic.",Engineering,analytical,Developers,"#FastAPI, #PostgreSQL",42,2026-10-01
```

**Illustrative JSON example:**
```json
{
  "records": [
    {
      "text": "Keep async DB pools bounded under burst traffic.",
      "topic": "Engineering",
      "hashtags": ["#FastAPI", "#PostgreSQL"],
      "likes": 42
    }
  ]
}
```

---

## 10. Stage 8 RAG & Few-Shot Retrieval Endpoints (`/rag`) & Extended Generation

All Stage 8 endpoints require Bearer JWT authentication, enforce strict per-user dataset ownership (`403 DATASET_ACCESS_DENIED`), run strictly on CPU (`sentence-transformers/all-MiniLM-L6-v2` + `faiss-cpu` `IndexFlatIP` cosine similarity on L2-normalized vectors), and never fabricate retrieved examples or silently downgrade RAG mode to standard generation when no relevant examples match.

- **`GET /api/v1/rag/indexes`** (`200 OK`): Lists FAISS `DatasetIndexResponse` status objects for datasets owned by the authenticated user.
- **`POST /api/v1/rag/datasets/{dataset_id}/index`** (`200 OK`): Embeds all valid cleaned/normalized `DatasetRecord` rows of an owned dataset using the configured CPU SentenceTransformer model and saves an atomic per-user/per-dataset FAISS `IndexFlatIP` bundle + mapping metadata.
- **`GET /api/v1/rag/datasets/{dataset_id}/index`** (`200 OK`): Returns real index state (`not_indexed`, `indexing`, `indexed`, `failed`), model name, dimension, `vector_count`, `indexed_records`, `skipped_records`, and `last_indexed_at`.
- **`DELETE /api/v1/rag/datasets/{dataset_id}/index`** (`200 OK`): Deletes FAISS index artifacts on disk and `dataset_indexes` DB metadata for an owned dataset.
- **`POST /api/v1/rag/retrieve`** (`200 OK`): Embeds the request topic/audience/tone/format/description/keywords query, searches authorized user FAISS indexes, applies cosine threshold filtering + deduplication + diversity-aware few-shot selection, and returns `RAGRetrieveResponse` (`summary`, ranked `examples` with `similarity_score` & `combined_score`, and untrusted-data `context_preview`). Returns `summary.status="no_relevant_examples"` cleanly when zero candidates pass threshold.
- **Extended `POST /api/v1/generate/single` & `/generate/{id}/regenerate`:** Accepts optional `generation_mode` (`"standard"` default | `"rag_few_shot"`), `dataset_ids`, `retrieval_top_k`, and `similarity_threshold`. In `rag_few_shot` mode, retrieved exemplars are injected inside a delimited `<REFERENCE_EXAMPLES_DATA_ONLY>` prompt block with prompt-injection sanitization, persisted to `generation_runs.retrieval_metadata`, and returned inside `generation_metadata.retrieval_summary` + `generation_metadata.retrieved_examples`.
- **Stage 8 Error Codes:** `400 RAG_NO_INDEXED_DATASETS`, `400 RAG_DATASET_NOT_INDEXED`, `400 RAG_NO_RELEVANT_EXAMPLES`, `400 RAG_INDEX_DIMENSION_MISMATCH`, `400 RAG_INDEX_MODEL_MISMATCH`, `400 DATASET_HAS_NO_INDEXABLE_RECORDS`, `403 DATASET_ACCESS_DENIED`, `503 EMBEDDING_MODEL_UNAVAILABLE`.

---

## 11. Stage 9 Optional LoRA / QLoRA Fine-Tuning Endpoints (`/finetuning`) & Adapter Generation

All Stage 9 endpoints require Bearer JWT authentication, enforce strict user ownership (`403 DATASET_ACCESS_DENIED`, `JOB_ACCESS_DENIED`, `ADAPTER_ACCESS_DENIED`), remain completely optional (never disturbing Standard AI or Stage 8 RAG), and refuse local CPU-only training cleanly rather than creating fake jobs or adapter artifacts.

- **`GET /api/v1/finetuning/capabilities`** (`200 OK`): Safe CPU-compatible hardware & package probe returning Python/OS/CPU/RAM, CUDA GPU presence & VRAM, package install states (`transformers`, `peft`, `accelerate`, `trl`, `bitsandbytes`, `datasets`), separate `lora_supported` / `qlora_supported` / `training_ready` flags, and human-readable blockers.
- **`POST /api/v1/finetuning/datasets/prepare`** & **`GET /api/v1/finetuning/datasets/{dataset_id}/preview`** (`200 OK`): Deduplicates & cleans owned Stage 7 records prior to deterministic seeded splitting (`val_ratio`, `seed`), preventing train/val leakage and formatting verified SFT `instruction`/`input`/`output` examples with Stage 7 provenance (without exposing internal storage paths).
- **`POST /api/v1/finetuning/config/validate`** (`200 OK`): Validates `LoRAConfigSchema` and `QLoRAConfigSchema` (`load_in_4bit=True`, `nf4`/`fp4`, double quantization, compute dtype), checks base model module expectations, and reports hardware compatibility errors cleanly.
- **`POST /api/v1/finetuning/jobs`** (`201 Created` when ready / `503 TRAINING_HARDWARE_UNAVAILABLE` when CPU-only or dependencies missing), **`GET /api/v1/finetuning/jobs`**, **`GET /api/v1/finetuning/jobs/{job_id}`**, **`POST /api/v1/finetuning/jobs/{job_id}/cancel`**: Manage real training runs and cancellation cleanly (`400 JOB_NOT_CANCELLABLE` on terminal jobs).
- **`GET /api/v1/finetuning/adapters`**, **`GET /api/v1/finetuning/adapters/{adapter_id}`**, **`DELETE /api/v1/finetuning/adapters/{adapter_id}`**: Manage verified LoRA/QLoRA adapter metadata (`artifact_verified=True` only when real config + weights exist cleanly in contained storage).
- **Extended `POST /api/v1/generate/single` (`generation_mode="local_lora"`):** Optional `adapter_id` parameter; verifies ownership & real adapter artifacts before inference and raises `503 FINE_TUNED_MODEL_UNAVAILABLE` if no verified adapter or local runtime is available (never falls back silently to Groq/Gemini).

---

## 12. Stage 10 Model Evaluation, Benchmarking & Comparison Endpoints (`/evaluations`)

All Stage 10 endpoints require Bearer JWT authentication, enforce strict per-user ownership (`403 EVALUATION_DATASET_ACCESS_DENIED`, `EVALUATION_RUN_ACCESS_DENIED`, `EVALUATION_RESULT_ACCESS_DENIED`), preserve `404` on legacy unimplemented `/evaluations/summary`, and distinguish `available`, `unavailable`, `not_configured`, `completed`, `partially_completed`, `failed`, and `cancelled` honestly without fabricating scores, costs, or winners.

- **`GET /api/v1/evaluations/capabilities`** (`200 OK`): Inspects live readiness across `standard_llm`, `rag_few_shot`, and `local_lora` plus all 8 metrics (`bleu`, `rouge`, `bert_score`, `semantic_similarity`, `relevance`, `readability`, `diversity`, `performance`), documenting reference requirements and runtime limitations (e.g., `bert_score` disabled when optional `bert-score` package/weights are absent; auto model downloads & cost estimation off by default).
- **`POST /api/v1/evaluations/datasets`**, **`GET /api/v1/evaluations/datasets`**, **`GET /api/v1/evaluations/datasets/{dataset_id}`**, **`POST /api/v1/evaluations/datasets/{dataset_id}/examples`**, **`GET /api/v1/evaluations/datasets/{dataset_id}/examples`**, **`DELETE /api/v1/evaluations/datasets/{dataset_id}`**: Create/inspect/delete evaluation suites manually or import deterministic splits (`split_seed`, `split_ratio`) from owned Stage 7 datasets. Ordinary Stage 7 posts are **not** treated as reference ground truth unless `treat_stage7_content_as_reference=True` is explicitly supplied. Deduplicates exact keys and records example eligibility/exclusion reasons.
- **`POST /api/v1/evaluations/config/validate`** (`200 OK`): Pre-validates selected methods, metrics, reference availability, sample bounds (`EVAL_MAX_EXAMPLES_PER_RUN`), and blocked approaches before execution.
- **`POST /api/v1/evaluations/runs`** (`201 Created` when runnable / `503 EVALUATION_METHODS_UNAVAILABLE`), **`GET /api/v1/evaluations/runs`**, **`GET /api/v1/evaluations/runs/{run_id}`**, **`POST /api/v1/evaluations/runs/{run_id}/cancel`**, **`GET /api/v1/evaluations/runs/{run_id}/results`**: Execute bounded comparative runs over identical prompts cleanly recording partial failures (`partially_completed`) without masking errors, run provenance, observed latency/token telemetry (`estimated_cost_usd` kept `null` unless pricing enabled), and non-terminal run cancellation.
- **`POST /api/v1/evaluations/compare`** (`200 OK`): Aggregates per-method averages, metric sample counts, human review averages, and prompt-by-prompt aligned outputs (`aligned_examples`), explicitly reporting `comparable=false` and withholding `winner_declaration` when methods failed or prompt coverage differs.
- **`POST /api/v1/evaluations/results/{result_id}/reviews`** (`201 Created`) & **`GET /api/v1/evaluations/results/{result_id}/reviews`** (`200 OK`): Persist and aggregate user-owned 1–5 Likert ratings (`relevance`, `readability`, `professional_tone`, `engagement_potential`, `originality`, `overall_quality`) and qualitative comments.

---

## 13. Stage 11 Post Management, User Profile, Preferences & Dashboard Endpoints

All Stage 11 endpoints require Bearer JWT authentication, enforce strict user ownership (`403 POST_ACCESS_DENIED`), preserve legacy `404` on `/api/v1/posts` (for Stage 5 unimplemented-route contract stability), and never expose secrets or private content in activity feeds.

- **`GET /api/v1/posts/history`** (`200 OK`): Paginated (`page >= 1`, `1 <= page_size <= 50`), user-scoped history of non-deleted generated posts (`deleted_at IS NULL`) supporting parameterized `search` (`topic`, `description`, `content`, `edited_content`, `target_audience`), filters (`tone`, `post_format`, `provider`, `generation_mode`, `is_saved`, `date_from`, `date_to`), and deterministic `sort_by` (`newest`, `oldest`, `recently_updated`).
- **`PATCH /api/v1/posts/{post_id}`** (`200 OK` / `409 POST_CONFLICT`): Extends Stage 6 edit/save endpoint with optional `expected_updated_at` optimistic concurrency checks while preserving original `content`, `provider`, `model`, and prompt telemetry.
- **`POST /api/v1/posts/{post_id}/favorite`** & **`DELETE /api/v1/posts/{post_id}/favorite`** (`200 OK`): Idempotently toggle persistent favorite status (`is_saved`) without creating duplicate rows or activity logs.
- **`DELETE /api/v1/posts/{post_id}`** (`200 OK`): Sets `generated_posts.deleted_at` (soft-delete) so posts vanish from active history/dashboard/search while keeping parent `generation_runs` and `evaluation_results` provenance intact.
- **`PATCH /api/v1/users/me`** (`200 OK`): Updates permitted display field (`full_name`) strictly using `extra="forbid"` (immutable `email`, `role`, `is_active`, and credentials).
- **`GET /api/v1/users/me/preferences`** & **`PATCH /api/v1/users/me/preferences`** (`200 OK`): Load and persist validated AI generation defaults in `users.preferences_json` (`extra="forbid"` rejects invalid providers, modes, or secret fields).
- **`GET /api/v1/dashboard/summary`** (`200 OK`): Returns SQL-aggregated user-scoped counts (`total_posts`, `posts_this_week`, `posts_this_month`, `total_favorites`, `most_used_tone`, `most_used_format`, `mode_breakdown`, `provider_breakdown`, `datasets_count`, `evaluation_runs_count`, and up to 5 recent non-deleted posts).
- **`GET /api/v1/dashboard/activity`** (`200 OK`): Returns newest `limit` (`1..50`) `UserActivity` events owned by `current_user` with sanitized non-sensitive display metadata.

---

## 14. Stage 12 Security Hardening & Operational Probes

- **`GET /api/v1/health/live`** (`200 OK`): Process liveness probe returning `{"status": "alive", "app_name": "...", "environment": "..."}` without querying the database.
- **`GET /api/v1/health/ready`** (`200 OK` / `503 Service Unavailable`): Readiness probe running a live `SELECT 1` check with latency measurement (`status: "ready"` when connected, `503` `status: "not_ready"` when database is unreachable).
- **Auth Rate Limiting (`429 RATE_LIMIT_EXCEEDED`):** `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, and `POST /api/v1/auth/refresh` enforce configurable per-IP 60-second sliding-window budgets (`AUTH_REGISTER_MAX_ATTEMPTS_PER_MINUTE`, `AUTH_LOGIN_MAX_ATTEMPTS_PER_MINUTE`, `AUTH_REFRESH_MAX_ATTEMPTS_PER_MINUTE`) and return `Retry-After` headers when exceeded.
- **Security Headers:** All API responses emit `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`, and `Strict-Transport-Security` in `production`/`staging`.
