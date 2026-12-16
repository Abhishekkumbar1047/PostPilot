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

---

## Project Management

All 18 development phases are tracked in `project-management/`:
- [CURRENT_TASK.md](project-management/CURRENT_TASK.md)
- [TASK_REMAINING.md](project-management/TASK_REMAINING.md)
- [TASK_COMPLETED.md](project-management/TASK_COMPLETED.md)
- [DEVELOPMENT_LOG.md](project-management/DEVELOPMENT_LOG.md)

---

## Current Status

- **Stages 1–8:** FastAPI backend, PostgreSQL schema/migrations, hardened JWT auth, React dashboard, frontend-backend integration, Groq/Gemini post generation, CSV/JSON dataset processing, and CPU FAISS RAG + Few-Shot prompting completed and merged on `main`.
- **Stage 9 (Optional LoRA / QLoRA Fine-Tuning):** Implemented hardware-aware capability probes, LoRA/QLoRA config validation, SFT dataset split preparation, fine-tuning job/adapter lifecycle management, optional `local_lora` generation mode, and `/fine-tuning` studio UI while keeping training strictly gated against CPU-only hosts and GPU dependencies isolated in [`ml/training/requirements-gpu.txt`](ml/training/requirements-gpu.txt).
- **Stage 10 (Model Evaluation, Benchmarking & Comparison):** Implemented evaluation dataset curation (manual + deterministic Stage 7 imports without auto-fabricating references), modular metrics (`bleu`, `rouge`, capability-gated `bert_score`, `semantic_similarity`, `relevance`, English-scoped `readability`, corpus `diversity`, runtime `performance`), bounded evaluation execution with partial-failure tracking & cancellation, comparability-gated side-by-side comparison, persisted 1–5 Likert human reviews, and an interactive `/evaluation` benchmarking studio.
- **Stage 11 (Complete Application Functionality):** Connected post history (`GET /api/v1/posts/history` with search, filters, sorting, and pagination), idempotent favorites (`POST`/`DELETE /api/v1/posts/{post_id}/favorite`), post editing with optimistic conflict checks & AI-origin preservation, provenance-preserving soft-deletion (`deleted_at` via `DELETE /api/v1/posts/{post_id}`), `.txt`/`.md` downloads, persistent user generation preferences (`users.preferences_json`), safe profile display-name updates (`PATCH /api/v1/users/me`), SQL-aggregated dashboard analytics (`/api/v1/dashboard/summary`), and deduplicated workspace activity logs (`user_activities` via `/api/v1/dashboard/activity`).
