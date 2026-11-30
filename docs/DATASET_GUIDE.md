# Dataset Guide — PostPilot AI

## 1. Data Sourcing Policy

**PostPilot AI strictly does NOT scrape LinkedIn.**  
All training, retrieval, and evaluation datasets are built exclusively from:
1. **Existing Public English-Language Datasets** (e.g., open Hugging Face text/social/blog/professional writing datasets with permissive licenses such as Apache-2.0, MIT, or CC-BY).
2. **Project-Generated Synthetic LinkedIn Posts** produced via controlled teacher-LLM generation (Groq/Gemini) across diverse personas, industries, and post formats.

---

## 2. Corpus Composition & Target Scale

| Split / Role | Source Mix | Target Volume | Purpose |
| :--- | :--- | :--- | :--- |
| **FAISS Exemplar Corpus** | Curated public + synthetic posts | 500 – 2,000 posts | Semantic top-$k$ retrieval for Few-Shot Prompting |
| **SFT Training Set** | Instruction-formatted public + synthetic pairs | 1,500 – 5,000 examples | LoRA / QLoRA fine-tuning |
| **Validation Set** | Stratified hold-out (10%) | 150 – 500 examples | Early stopping & hyperparameter tuning |
| **Test Benchmark Set** | Stratified hold-out (10%, unseen topics/personas) | 150 – 300 prompts | Head-to-head offline evaluation |

---

## 3. Canonical Data Schema

Every processed record in `ml/datasets/processed/*.jsonl` follows a unified JSONL schema:

```json
{
  "id": "pp-syn-000142",
  "source_type": "synthetic",
  "dataset_name": "postpilot_synthetic_v1",
  "persona_archetype": "Staff Software Engineer",
  "tone_tags": ["analytical", "candid", "concise"],
  "post_format": "technical_breakdown",
  "target_length": "medium",
  "topic": "Reducing P99 latency in FastAPI async database pools",
  "key_points": [
    "Connection pool exhaustion caused tail spikes",
    "Tuning pool_size and max_overflow stabilized P99"
  ],
  "post_content": "Most API latency spikes aren't caused by slow Python code...",
  "word_count": 142,
  "has_hook": true,
  "has_cta": true,
  "hashtag_count": 3
}
```

---

## 4. Data Cleaning & Quality Pipeline (`ml/scripts/prepare_dataset.py`)

1. **Language Filtering:** Enforce English-only text (`langdetect` / fastText heuristic).
2. **Length & Structure Filtering:** Filter out posts < 40 words or > 600 words; normalize excessive whitespace while preserving intentional LinkedIn line breaks.
3. **Deduplication:**
   - Exact hash deduplication (SHA-256 on normalized text).
   - Near-duplicate removal using Sentence Transformer cosine similarity threshold (`> 0.92`).
4. **PII & Safety Scrubbing:** Strip or anonymize synthetic emails, phone numbers, and real-person identifiers.
5. **Anti-Cliché Filtering:** Flag/downweight synthetic generations overusing repetitive AI clichés (e.g., *"In today's fast-paced digital landscape"*).
6. **Stratified Splitting:** Group-aware split by `topic` and `persona_archetype` so near-identical topics do not leak across train and test sets.

---

## 5. FAISS Index Construction (`ml/scripts/build_faiss_index.py`)

1. Load curated exemplar posts from `ml/datasets/processed/exemplars.jsonl`.
2. Encode `topic + " | " + post_format + " | " + post_content` using `sentence-transformers/all-MiniLM-L6-v2` (384-dim, L2-normalized).
3. Build `faiss.IndexFlatIP` (Inner Product on normalized vectors = exact cosine similarity).
4. Persist `posts.index` and `metadata.json` to `ml/artifacts/faiss_index/`, and sync metadata rows into PostgreSQL `exemplar_posts`.
