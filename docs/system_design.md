# System Design & Database Schema — PostPilot AI

## 1. End-to-End Data Flows

### 1.1 Side-by-Side Generation & Comparison Flow

```mermaid
sequenceDiagram
    actor User
    participant FE as React Frontend
    participant API as FastAPI Backend
    participant FAISS as FAISS + Embedder
    participant LLM as Groq / Gemini API
    participant LoRA as Local PEFT Model
    participant DB as PostgreSQL

    User->>FE: Submit topic, persona, format, mode="compare_all"
    FE->>API: POST /api/v1/generate/compare
    API->>DB: Fetch PersonaProfile & create ComparisonSession
    
    par Retrieval Few-Shot Branch
        API->>FAISS: Encode query & search top-k exemplars
        FAISS-->>API: Return k exemplar posts + scores
        API->>LLM: Send structured few-shot prompt
        LLM-->>API: Return generated post + token usage
    and Local Fine-Tuned Branch
        API->>LoRA: Format instruction prompt & run generate()
        LoRA-->>API: Return generated post + latency/tokens
    end

    API->>DB: Persist GenerationRuns & GeneratedPosts
    API-->>FE: Return both outputs, retrieved exemplars, telemetry
    User->>FE: Submit preference vote & ratings
    FE->>API: POST /api/v1/evaluations/feedback
    API->>DB: Persist EvaluationFeedback
```

### 1.2 Offline Dataset & Training Flow

```text
Public English Datasets + Synthetic Generation (Groq/Gemini)
   │
   ▼
Cleaning, Deduplication & Schema Normalization (ml/scripts/prepare_dataset.py)
   │
   ├──► Train / Val / Test JSONL Splits (ml/datasets/processed/)
   │       ├──► Train Split ──► LoRA/QLoRA Trainer ──► ml/artifacts/adapters/
   │       └──► Test Split  ──► Offline Evaluator  ──► ml/evaluation/results/
   │
   └──► Curated Exemplar Corpus ──► Sentence Transformer + FAISS Builder ──► ml/artifacts/faiss_index/
```

---

## 2. PostgreSQL Database Design

All tables use UUID primary keys (or integer/UUID hybrid as specified), timezone-aware timestamps (`TIMESTAMPTZ`), and Alembic migrations.

### 2.1 Entity-Relationship Diagram

```mermaid
erDiagram
    PERSONA_PROFILES ||--o{ GENERATION_RUNS : "guides"
    PERSONA_PROFILES ||--o{ EXEMPLAR_POSTS : "optionally_tags"
    COMPARISON_SESSIONS ||--o{ GENERATION_RUNS : "groups"
    GENERATION_RUNS ||--|| GENERATED_POSTS : "produces"
    GENERATED_POSTS ||--o{ EVALUATION_FEEDBACK : "receives"
    EXEMPLAR_POSTS ||--o{ RETRIEVAL_LOGS : "referenced_in"
    GENERATION_RUNS ||--o{ RETRIEVAL_LOGS : "uses"

    PERSONA_PROFILES {
        uuid id PK
        string name
        string role_title
        string industry
        jsonb tone_tags
        string hook_style
        jsonb formatting_rules
        text sample_voice_notes
        boolean is_default
        timestamptz created_at
        timestamptz updated_at
    }

    EXEMPLAR_POSTS {
        uuid id PK
        uuid persona_id FK
        string source_type
        string dataset_name
        string post_format
        string topic_category
        text content
        int word_count
        int faiss_vector_id
        jsonb metadata_json
        timestamptz created_at
    }

    COMPARISON_SESSIONS {
        uuid id PK
        uuid persona_id FK
        string topic
        jsonb key_points
        string post_format
        string target_length
        uuid winning_post_id
        timestamptz created_at
    }

    GENERATION_RUNS {
        uuid id PK
        uuid comparison_session_id FK
        uuid persona_id FK
        string strategy
        string provider
        string model_name
        string adapter_version
        string prompt_template_version
        text final_prompt
        int latency_ms
        int prompt_tokens
        int completion_tokens
        string status
        text error_message
        timestamptz created_at
    }

    GENERATED_POSTS {
        uuid id PK
        uuid generation_run_id FK
        text content
        text edited_content
        int word_count
        int char_count
        boolean has_hook
        boolean has_cta
        int hashtag_count
        float readability_score
        boolean is_saved
        timestamptz created_at
        timestamptz updated_at
    }

    RETRIEVAL_LOGS {
        uuid id PK
        uuid generation_run_id FK
        uuid exemplar_post_id FK
        int rank_position
        float similarity_score
    }

    EVALUATION_FEEDBACK {
        uuid id PK
        uuid generated_post_id FK
        uuid comparison_session_id FK
        int overall_rating
        int hook_quality
        int tone_alignment
        int naturalness
        boolean is_preferred_winner
        text comments
        timestamptz created_at
    }
```

### 2.2 Table Specifications & Indexing

1. **`persona_profiles`**
   - Stores reusable author/brand personas.
   - Index on `name` (unique) and `is_default`.
2. **`exemplar_posts`**
   - Stores curated English-language and synthetic posts used for FAISS retrieval.
   - `source_type`: `'public_dataset'` | `'synthetic'` | `'user_sample'`.
   - Index on `faiss_vector_id`, `post_format`, `topic_category`.
3. **`comparison_sessions`**
   - Groups 2+ `generation_runs` triggered from the same user prompt for A/B comparison.
4. **`generation_runs`**
   - Records execution telemetry for every single generation (`strategy`: `'rag_few_shot'` | `'local_lora'` | `'zero_shot'`).
   - Index on `strategy`, `model_name`, `created_at`.
5. **`generated_posts`**
   - Stores raw model output (`content`), optional user edits (`edited_content`), and fast heuristic structural metrics (`word_count`, `has_hook`, `has_cta`, `hashtag_count`, `readability_score`).
6. **`retrieval_logs`**
   - Audit trail linking a RAG `generation_run` to the exact `exemplar_posts` retrieved from FAISS and their cosine similarity scores.
7. **`evaluation_feedback`**
   - Stores human 1–5 ratings (`overall_rating`, `hook_quality`, `tone_alignment`, `naturalness`) and comparison winner selections.

---

## 3. Prompt Engineering & Instruction Templates

### 3.1 Retrieval Few-Shot Prompt Structure
- **System Message:** Role definition, LinkedIn formatting constraints (no cliché filler, scannable line breaks, strong opening hook), and persona attributes (`tone_tags`, `hook_style`, `formatting_rules`).
- **Few-Shot Block:** $k$ retrieved exemplar posts formatted as `<example_i topic="..." format="...">...</example_i>`.
- **User Request:** Target `topic`, `key_points`, `post_format`, `target_length`.

### 3.2 Local LoRA Instruction Template
Uses a standardized chat/instruction format (e.g., Llama-3 / Qwen chat template):
- **System:** Concise persona & formatting directive.
- **User:** `Write a {target_length} LinkedIn post in a {post_format} format about "{topic}". Key points: {key_points}. Persona: {persona_summary}.`
- **Assistant:** Target LinkedIn post text (learned during SFT/LoRA training).

---

## 4. Error Handling & Reliability

- **External API Failures (Groq/Gemini):** Exponential backoff retry (max 2 retries on 429/5xx), structured error logging in `generation_runs.status = 'failed'`, and clear HTTP 502/503 responses to the frontend.
- **Local Model Unavailable:** If CUDA OOM or missing adapter weights occur, `LocalLoRAService` returns a graceful degraded status rather than crashing the FastAPI worker.
- **FAISS Index Missing:** Health/status endpoints report `faiss_ready: false`; RAG endpoints return actionable 503 guidance pointing to `build_faiss_index.py`.
