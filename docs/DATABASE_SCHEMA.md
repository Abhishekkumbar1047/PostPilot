# Database Schema & Architecture — PostPilot AI

## 1. Technology Selection & Rationale

PostPilot AI uses **PostgreSQL 15+** with **SQLAlchemy 2.0 (Async)** (`asyncpg` runtime driver), **Alembic** (`psycopg2-binary` synchronous driver) for schema migrations, and **`aiosqlite`** strictly for isolated automated testing when PostgreSQL is unavailable.

- **Why SQLAlchemy 2.0 Async + `asyncpg`:** Integrates natively with FastAPI async request lifecycles, provides typed `Mapped` ORM models, supports connection pooling (`pool_size`, `max_overflow`, `pool_pre_ping`, `pool_recycle`), and cleanly isolates transactions via request-scoped `AsyncSession` dependencies.
- **Why Alembic:** Provides deterministic, versioned schema migrations (`backend/alembic/versions/`) connected directly to `Settings.effective_database_url_sync` and `Base.metadata`, avoiding destructive auto-recreation.

---

## 2. Module Architecture (`backend/app/`)

- `backend/app/db/base.py`: `Base` (`AsyncAttrs`, `DeclarativeBase`), deterministic constraint `NAMING_CONVENTION`, `JSONBCompat` (`JSONB` on PostgreSQL, `JSON` on SQLite), and `UUIDPrimaryKeyMixin` / `CreatedAtMixin` / `TimestampMixin`.
- `backend/app/db/session.py`: `build_async_engine`, `build_session_factory`, and `DatabaseManager` (startup initialization, `SELECT 1` health probing with timeout, automatic rollback on error, and graceful shutdown pool disposal).
- `backend/app/db/init_db.py`: `verify_database_connection` and idempotent `seed_default_personas`.
- `backend/app/models/`: Modular ORM definitions (`user.py`, `refresh_token.py`, `persona.py`, `exemplar.py`, `generation.py`, `evaluation.py`).
- `backend/app/repositories/`: Generic async `BaseRepository[ModelT]` (`base.py`), `UserRepository` (`user_repository.py`), and `RefreshTokenRepository` (`refresh_token_repository.py`).
- `backend/app/api/dependencies.py`: FastAPI `get_db` request-scoped `AsyncSession` dependency and `get_current_user` / `get_current_active_user` Bearer JWT dependencies.

---

## 3. Schema Specification (9 Tables)

### 3.0 `users` (`User`)
Authenticated application user accounts (`0002_add_users_and_auth`).

| Column | PostgreSQL Type | Nullable | Constraints / Indexes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `PRIMARY KEY` |
| `email` | `VARCHAR(255)` | No | `UNIQUE`, `INDEX` |
| `full_name` | `VARCHAR(150)` | No | — |
| `hashed_password` | `VARCHAR(255)` | No | Argon2id password hash |
| `is_active` | `BOOLEAN` | No | Default `true` |
| `is_verified` | `BOOLEAN` | No | Default `false` |
| `role` | `VARCHAR(32)` | No | Default `'user'` |
| `created_at` | `TIMESTAMPTZ` | No | `server_default=CURRENT_TIMESTAMP` |
| `updated_at` | `TIMESTAMPTZ` | No | `server_default=CURRENT_TIMESTAMP` |

- **Relationships:** One-to-many with `refresh_token_sessions` (`CASCADE`), `persona_profiles`, and `comparison_sessions` (`ON DELETE SET NULL`).

### 3.0.1 `refresh_token_sessions` (`RefreshTokenSession`)
Persistent refresh-token sessions supporting rotation, revocation, and reuse detection (`0002_add_users_and_auth`).

| Column | PostgreSQL Type | Nullable | Constraints / Indexes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `PRIMARY KEY` |
| `user_id` | `UUID` | No | `FK -> users.id (ON DELETE CASCADE)`, `INDEX` |
| `family_id` | `UUID` | No | `INDEX` |
| `jti` | `VARCHAR(64)` | No | `UNIQUE`, `INDEX` |
| `token_hash` | `VARCHAR(128)` | No | `UNIQUE` (HMAC-SHA256 digest) |
| `expires_at` | `TIMESTAMPTZ` | No | `INDEX` |
| `revoked_at` | `TIMESTAMPTZ` | Yes | `INDEX` |
| `revoked_reason` | `VARCHAR(64)` | Yes | `'rotated' \| 'logout' \| 'reuse_detected'` |
| `replaced_by_jti` | `VARCHAR(64)` | Yes | — |
| `created_at` | `TIMESTAMPTZ` | No | `server_default=CURRENT_TIMESTAMP` |

- **Relationships:** Many-to-one with `users`.

### 3.1 `persona_profiles` (`PersonaProfile`)
Reusable author/brand writing personas.

| Column | PostgreSQL Type | Nullable | Constraints / Indexes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `PRIMARY KEY` |
| `user_id` | `UUID` | Yes | `FK -> users.id (ON DELETE SET NULL)`, `INDEX` |
| `name` | `VARCHAR(120)` | No | `UNIQUE`, `INDEX` |
| `role_title` | `VARCHAR(150)` | No | — |
| `industry` | `VARCHAR(150)` | No | — |
| `tone_tags` | `JSONB` | No | Default `[]` |
| `hook_style` | `VARCHAR(100)` | No | — |
| `formatting_rules` | `JSONB` | No | Default `{}` |
| `sample_voice_notes` | `TEXT` | Yes | — |
| `is_default` | `BOOLEAN` | No | `INDEX`, default `false` |
| `created_at` | `TIMESTAMPTZ` | No | `server_default=CURRENT_TIMESTAMP` |
| `updated_at` | `TIMESTAMPTZ` | No | `server_default=CURRENT_TIMESTAMP` |

- **Relationships:** One-to-many with `exemplar_posts`, `comparison_sessions`, and `generation_runs`.

### 3.2 `exemplar_posts` (`ExemplarPost`)
Curated public English-language and synthetic posts indexed in FAISS.

| Column | PostgreSQL Type | Nullable | Constraints / Indexes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `PRIMARY KEY` |
| `persona_id` | `UUID` | Yes | `FK -> persona_profiles.id (ON DELETE SET NULL)`, `INDEX` |
| `source_type` | `VARCHAR(50)` | No | `'public_dataset' \| 'synthetic' \| 'user_sample'` |
| `dataset_name` | `VARCHAR(120)` | No | — |
| `post_format` | `VARCHAR(64)` | No | `INDEX` |
| `topic_category` | `VARCHAR(120)` | No | `INDEX` |
| `content` | `TEXT` | No | — |
| `word_count` | `INTEGER` | No | — |
| `faiss_vector_id` | `INTEGER` | Yes | `INDEX` |
| `metadata_json` | `JSONB` | No | Default `{}` |
| `created_at` | `TIMESTAMPTZ` | No | `server_default=CURRENT_TIMESTAMP` |

- **Relationships:** Many-to-one with `persona_profiles`; one-to-many with `retrieval_logs` (`CASCADE`).

### 3.3 `comparison_sessions` (`ComparisonSession`)
Groups side-by-side generation runs triggered from the same prompt.

| Column | PostgreSQL Type | Nullable | Constraints / Indexes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `PRIMARY KEY` |
| `user_id` | `UUID` | Yes | `FK -> users.id (ON DELETE SET NULL)`, `INDEX` |
| `persona_id` | `UUID` | No | `FK -> persona_profiles.id (ON DELETE RESTRICT)`, `INDEX` |
| `topic` | `VARCHAR(500)` | No | — |
| `key_points` | `JSONB` | No | Default `[]` |
| `post_format` | `VARCHAR(64)` | No | — |
| `target_length` | `VARCHAR(32)` | No | — |
| `winning_post_id` | `UUID` | Yes | Deferred `FK -> generated_posts.id (ON DELETE SET NULL)` |
| `created_at` | `TIMESTAMPTZ` | No | `server_default=CURRENT_TIMESTAMP` |

- **Relationships:** Many-to-one with `persona_profiles`; one-to-many with `generation_runs` (`CASCADE`) and `evaluation_feedback`.

### 3.4 `generation_runs` (`GenerationRun`)
Execution telemetry for every individual generation attempt.

| Column | PostgreSQL Type | Nullable | Constraints / Indexes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `PRIMARY KEY` |
| `comparison_session_id` | `UUID` | Yes | `FK -> comparison_sessions.id (ON DELETE CASCADE)`, `INDEX` |
| `persona_id` | `UUID` | No | `FK -> persona_profiles.id (ON DELETE RESTRICT)`, `INDEX` |
| `strategy` | `VARCHAR(64)` | No | `INDEX` (`'rag_few_shot' \| 'local_lora' \| 'zero_shot'`) |
| `provider` | `VARCHAR(64)` | No | — |
| `model_name` | `VARCHAR(150)` | No | `INDEX` |
| `adapter_version` | `VARCHAR(120)` | Yes | — |
| `prompt_template_version` | `VARCHAR(64)` | No | — |
| `final_prompt` | `TEXT` | No | — |
| `latency_ms` | `INTEGER` | Yes | — |
| `prompt_tokens` | `INTEGER` | Yes | — |
| `completion_tokens` | `INTEGER` | Yes | — |
| `status` | `VARCHAR(32)` | No | Default `'pending'` |
| `error_message` | `Text` | Yes | — |
| `created_at` | `TIMESTAMPTZ` | No | `server_default=CURRENT_TIMESTAMP` |

- **Relationships:** Many-to-one with `comparison_sessions` and `persona_profiles`; one-to-one with `generated_posts` (`CASCADE`); one-to-many with `retrieval_logs` (`CASCADE`).

### 3.5 `generated_posts` (`GeneratedPost`)
Generated LinkedIn post content, optional user edits, and heuristic metrics.

| Column | PostgreSQL Type | Nullable | Constraints / Indexes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `PRIMARY KEY` |
| `generation_run_id` | `UUID` | No | `UNIQUE`, `FK -> generation_runs.id (ON DELETE CASCADE)` |
| `content` | `TEXT` | No | — |
| `edited_content` | `TEXT` | Yes | — |
| `word_count` | `INTEGER` | No | — |
| `char_count` | `INTEGER` | No | — |
| `has_hook` | `BOOLEAN` | No | Default `false` |
| `has_cta` | `BOOLEAN` | No | Default `false` |
| `hashtag_count` | `INTEGER` | No | Default `0` |
| `readability_score` | `FLOAT` | Yes | — |
| `is_saved` | `BOOLEAN` | No | `INDEX`, default `false` |
| `created_at` | `TIMESTAMPTZ` | No | `server_default=CURRENT_TIMESTAMP` |
| `updated_at` | `TIMESTAMPTZ` | No | `server_default=CURRENT_TIMESTAMP` |

- **Relationships:** One-to-one with `generation_runs`; one-to-many with `evaluation_feedback` (`CASCADE`).

### 3.6 `retrieval_logs` (`RetrievalLog`)
Audit trail linking RAG generation runs to retrieved FAISS exemplars.

| Column | PostgreSQL Type | Nullable | Constraints / Indexes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `PRIMARY KEY` |
| `generation_run_id` | `UUID` | No | `FK -> generation_runs.id (ON DELETE CASCADE)`, `INDEX` |
| `exemplar_post_id` | `UUID` | No | `FK -> exemplar_posts.id (ON DELETE CASCADE)`, `INDEX` |
| `rank_position` | `INTEGER` | No | `UNIQUE (generation_run_id, rank_position)` |
| `similarity_score` | `FLOAT` | No | — |

### 3.7 `evaluation_feedback` (`EvaluationFeedback`)
Human 1–5 Likert ratings and comparison winner selections.

| Column | PostgreSQL Type | Nullable | Constraints / Indexes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `PRIMARY KEY` |
| `generated_post_id` | `UUID` | No | `FK -> generated_posts.id (ON DELETE CASCADE)`, `INDEX` |
| `comparison_session_id` | `UUID` | Yes | `FK -> comparison_sessions.id (ON DELETE SET NULL)`, `INDEX` |
| `overall_rating` | `INTEGER` | No | `CHECK (overall_rating BETWEEN 1 AND 5)` |
| `hook_quality` | `INTEGER` | No | `CHECK (hook_quality BETWEEN 1 AND 5)` |
| `tone_alignment` | `INTEGER` | No | `CHECK (tone_alignment BETWEEN 1 AND 5)` |
| `naturalness` | `INTEGER` | No | `CHECK (naturalness BETWEEN 1 AND 5)` |
| `is_preferred_winner` | `BOOLEAN` | No | Default `false` |
| `comments` | `TEXT` | Yes | — |
| `created_at` | `TIMESTAMPTZ` | No | `server_default=CURRENT_TIMESTAMP` |

---

## 4. Stage 8 RAG Extensions (`0005_stage8_rag_few_shot`)

### 4.1 `dataset_indexes` (`DatasetIndex`)
Tracks per-dataset CPU FAISS vector index status, embedding model/dimension, vector counts, and error state.

| Column | PostgreSQL Type | Nullable | Constraints / Indexes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `PRIMARY KEY` |
| `dataset_id` | `UUID` | No | `UNIQUE`, `FK -> datasets.id (ON DELETE CASCADE)`, `INDEX` |
| `user_id` | `UUID` | No | `FK -> users.id (ON DELETE CASCADE)`, `INDEX` |
| `status` | `VARCHAR(32)` | No | `INDEX` (`not_indexed`, `indexing`, `indexed`, `failed`) |
| `embedding_model` | `VARCHAR(200)` | No | — |
| `embedding_dimension` | `INTEGER` | No | — |
| `vector_count` | `INTEGER` | No | Default `0` |
| `indexed_records` | `INTEGER` | No | Default `0` |
| `skipped_records` | `INTEGER` | No | Default `0` |
| `storage_key` | `VARCHAR(255)` | Yes | Internal server-side storage relative prefix |
| `index_metadata` | `JSONB` | No | Default `{}` |
| `last_indexed_at` | `TIMESTAMPTZ` | Yes | — |
| `last_error` | `TEXT` | Yes | — |
| `created_at` | `TIMESTAMPTZ` | No | `server_default=CURRENT_TIMESTAMP` |
| `updated_at` | `TIMESTAMPTZ` | No | `server_default=CURRENT_TIMESTAMP` |

### 4.2 `generation_runs.retrieval_metadata`
- Nullable `JSONB` (`JSON` fallback on SQLite) column storing `generation_mode`, `rag_enabled`, requested `dataset_ids`, `retrieval_summary`, and compact `retrieved_examples` provenance for `rag_few_shot` runs without modifying Stage 2 `retrieval_logs` foreign keys.

---

## 5. Stage 9 Fine-Tuning Extensions (`0006_stage9_finetuning`)

### 5.1 `fine_tuning_jobs` (`FineTuningJob`)
Tracks validated LoRA/QLoRA fine-tuning jobs, split stats, hardware snapshots, execution timestamps, and errors.

| Column | PostgreSQL Type | Nullable | Constraints / Indexes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `PRIMARY KEY` |
| `user_id` | `UUID` | No | `FK -> users.id (ON DELETE CASCADE)`, `INDEX` |
| `source_dataset_id` | `UUID` | Yes | `FK -> datasets.id (ON DELETE SET NULL)`, `INDEX` |
| `job_name` | `VARCHAR(200)` | No | — |
| `method` | `VARCHAR(16)` | No | `INDEX` (`lora` \| `qlora`) |
| `base_model` | `VARCHAR(200)` | No | — |
| `status` | `VARCHAR(32)` | No | `INDEX` (`queued` \| `running` \| `completed` \| `failed` \| `cancelled`) |
| `dataset_stats` | `JSONB` | No | Default `{}` |
| `config_json` | `JSONB` | No | Default `{}` |
| `hardware_snapshot` | `JSONB` | No | Default `{}` |
| `metrics_json` | `JSONB` | Yes | Null until verified trainer completion |
| `error_code` | `VARCHAR(64)` | Yes | — |
| `error_message` | `TEXT` | Yes | — |
| `started_at` / `completed_at` / `cancelled_at` | `TIMESTAMPTZ` | Yes | Lifecycle timestamps |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | No | `server_default=CURRENT_TIMESTAMP` |

### 5.2 `fine_tuned_adapters` (`FineTunedAdapter`)
Tracks user-owned registered LoRA/QLoRA adapters, compatibility metadata, and private `storage_key` (omitted from API responses).

| Column | PostgreSQL Type | Nullable | Constraints / Indexes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `PRIMARY KEY` |
| `user_id` | `UUID` | No | `FK -> users.id (ON DELETE CASCADE)`, `INDEX` |
| `job_id` | `UUID` | Yes | `UNIQUE`, `FK -> fine_tuning_jobs.id (ON DELETE SET NULL)` |
| `source_dataset_id` | `UUID` | Yes | `FK -> datasets.id (ON DELETE SET NULL)`, `INDEX` |
| `name` | `VARCHAR(200)` | No | — |
| `method` | `VARCHAR(16)` | No | `INDEX` (`lora` \| `qlora`) |
| `base_model` | `VARCHAR(200)` | No | — |
| `status` | `VARCHAR(32)` | No | `INDEX` (`training` \| `ready` \| `failed` \| `deleted`) |
| `storage_key` | `VARCHAR(255)` | Yes | Contained relative prefix `{user_id}/{adapter_id}` |
| `config_json` | `JSONB` | No | Default `{}` |
| `compatibility_json` | `JSONB` | No | Default `{}` |
| `training_metrics` | `JSONB` | Yes | — |
| `error_message` | `TEXT` | Yes | — |
| `completed_at` / `created_at` / `updated_at` | `TIMESTAMPTZ` | Mixed | Standard timestamps |

---

## 6. Stage 10 Evaluation & Human Review Tables (Migration `0007_stage10_evaluation`)

Stage 10 introduces five normalized evaluation benchmarking tables while preserving Stage 2 `evaluation_feedback` untouched.

### 6.1 `evaluation_datasets` (`EvaluationDataset`)
Stores user-owned evaluation cohorts (`manual` or deterministic `stage7_import` splits), split parameters, duplicate/exclusion counters, and explicit reference counts.

| Column | PostgreSQL Type | Nullable | Constraints / Indexes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `PRIMARY KEY` |
| `user_id` | `UUID` | No | `FK -> users.id (ON DELETE CASCADE)`, `INDEX` |
| `source_dataset_id` | `UUID` | Yes | `FK -> datasets.id (ON DELETE SET NULL)`, `INDEX` |
| `name` | `VARCHAR(200)` | No | — |
| `source_type` | `VARCHAR(32)` | No | Default `'manual'` |
| `split_seed` / `split_ratio` | `INTEGER` / `DOUBLE PRECISION` | Yes | Deterministic split provenance |
| `total_examples` / `eligible_examples` / `excluded_examples` / `duplicates_removed` / `reference_count` | `INTEGER` | No | Default `0` |
| `metadata_json` | `JSONB` | No | Default `{}` |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | No | `server_default=CURRENT_TIMESTAMP` |

### 6.2 `evaluation_examples` (`EvaluationExample`)
| Column | PostgreSQL Type | Nullable | Constraints / Indexes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `PRIMARY KEY` |
| `evaluation_dataset_id` | `UUID` | No | `FK -> evaluation_datasets.id (ON DELETE CASCADE)`, `INDEX` |
| `source_dataset_id` / `source_record_id` | `UUID` | Yes | `ON DELETE SET NULL` provenance |
| `prompt_text` / `topic` | `TEXT` / `VARCHAR(300)` | No | Normalized prompt inputs |
| `reference_post` | `TEXT` | Yes | Only present when explicitly supplied/opted in |
| `dedup_hash` | `VARCHAR(64)` | No | `INDEX` |
| `eligible` / `exclusion_reason` | `BOOLEAN` / `VARCHAR(255)` | No / Yes | Explicit eligibility filter metadata |

### 6.3 `evaluation_runs`, `evaluation_results`, and `human_evaluations`
- `evaluation_runs`: Stores `user_id` (`ON DELETE CASCADE`), `evaluation_dataset_id` (`ON DELETE SET NULL`), `run_name`, `status`, `selected_methods`, `selected_metrics`, `config_json`, `examples_{total,processed,succeeded,failed}`, `metrics_summary`, `provenance_json`, and `started_at` / `completed_at` / `cancelled_at`.
- `evaluation_results`: Stores per-(example, method) outputs (`evaluation_run_id`, `evaluation_example_id`, `generation_run_id`, `method`, `provider`, `model_name`, `adapter_id`, `status`, `generated_content`, `hashtags`, `metrics_json`, observed `latency_ms`/`retrieval_latency_ms`/token counts, nullable `estimated_cost_usd`, and `error_code`/`error_message`).
- `human_evaluations`: Stores `evaluation_result_id` (`FK -> evaluation_results.id ON DELETE CASCADE`), `evaluation_run_id` (`FK -> evaluation_runs.id ON DELETE CASCADE`), `reviewer_user_id` (`FK -> users.id ON DELETE CASCADE`), 6 Likert integer ratings constrained via `BETWEEN 1 AND 5` check constraints (`relevance`, `readability`, `professional_tone`, `engagement_potential`, `originality`, `overall_quality`), and optional `comment`.

---

## 7. Stage 11 Complete Application Additions (Migration `0008_stage11_complete_app`)

- **`users.preferences_json`**: `JSONB` (`NOT NULL`, `server_default='{}'`) persisting validated AI generation defaults per user.
- **`generated_posts.deleted_at`**: Nullable `TIMESTAMPTZ` (indexed) enabling provenance-safe soft-deletion so deleted posts are excluded from active history, search, favorites, and dashboard metrics while leaving parent `generation_runs` and `evaluation_results` intact.
- **`user_activities` (`UserActivity`)**:

| Column | PostgreSQL Type | Nullable | Constraints / Indexes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `PRIMARY KEY` |
| `user_id` | `UUID` | No | `FK -> users.id (ON DELETE CASCADE)`, `INDEX` |
| `event_type` | `VARCHAR(64)` | No | `INDEX` (`post_generated`, `post_edited`, `post_favorited`, `post_unfavorited`, `post_deleted`, `dataset_uploaded`, `evaluation_completed`, `finetuning_job_completed`, `preferences_updated`, `profile_updated`) |
| `resource_type` | `VARCHAR(64)` | Yes | — |
| `resource_id` | `UUID` | Yes | `INDEX` |
| `dedup_key` | `VARCHAR(128)` | Yes | `UNIQUE (user_id, event_type, dedup_key)` (`uq_user_activities_dedup`) |
| `metadata_json` | `JSONB` | No | Allowlisted safe display metadata (never secrets or full post text) |
| `created_at` | `TIMESTAMPTZ` | No | Composite index `(user_id, created_at)` (`ix_user_activities_user_created`) |

---

## Stage 12 Schema & Production Database Summary

- **Schema Status:** No additional tables or columns were required in Stage 12 (`0008_stage11_complete_app` remains the linear Alembic `head` across all 20 tables and 8 sequential revisions `0001`–`0008`).
- **PostgreSQL TLS & Pooling:** `build_async_engine` (`backend/app/db/session.py`) applies `DB_SSL_MODE` (`prefer` default, `require` for cloud-managed TLS in production, `disable` for local tunnels), `DB_CONNECT_TIMEOUT`, and `pool_pre_ping=True`. Live production execution (`alembic upgrade head && alembic check`) awaits provisioned cloud PostgreSQL hosting (see [docs/PRODUCTION_DEPLOYMENT_GUIDE.md](PRODUCTION_DEPLOYMENT_GUIDE.md)).
