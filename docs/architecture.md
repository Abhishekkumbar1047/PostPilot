# System Architecture — PostPilot AI

## 1. Architectural Overview

PostPilot AI follows a modular, three-tier architecture separating the **Presentation Layer (React/Vite)**, **Application & Orchestration Layer (FastAPI/PostgreSQL)**, and **ML & Inference Layer (PyTorch/PEFT + FAISS/Sentence Transformers + Groq/Gemini)**.

```mermaid
flowchart TB
    subgraph Client["Frontend (React + Vite + Tailwind CSS)"]
        UI_Gen["Post Studio & Compare View"]
        UI_Persona["Persona Manager"]
        UI_Eval["Evaluation Dashboard"]
        UI_Hist["Post History Library"]
    end

    subgraph Backend["Backend API (Python + FastAPI)"]
        Router["REST API v1 (/api/v1/*)"]
        Orchestrator["Generation Orchestrator"]
        RagSvc["Retrieval Few-Shot Service"]
        LocalSvc["Local LoRA Inference Service"]
        EvalSvc["Evaluation & Metrics Service"]
        ORM["SQLAlchemy Async ORM + Alembic"]
    end

    subgraph Storage["Persistence & Vector Store"]
        PG[("PostgreSQL\n(Personas, Posts, Runs, Eval)")]
        FAISS[("FAISS Index\n(Exemplar Embeddings)")]
        Adapters[("Local Disk\n(PEFT LoRA Adapters)")]
    end

    subgraph External["External LLM Providers"]
        Groq["Groq API"]
        Gemini["Google Gemini API"]
    end

    Client -->|HTTPS JSON| Router
    Router --> Orchestrator
    Router --> EvalSvc
    Orchestrator --> RagSvc
    Orchestrator --> LocalSvc
    RagSvc -->|Embed & Top-K Search| FAISS
    RagSvc -->|Few-Shot Prompt| Groq
    RagSvc -->|Few-Shot Prompt| Gemini
    LocalSvc -->|Transformers + PEFT| Adapters
    Router --> ORM
    Orchestrator --> ORM
    EvalSvc --> ORM
    ORM --> PG
```

---

## 2. Layer Responsibilities

### 2.1 Frontend Layer (`frontend/`)
- **Framework:** React 18+ with TypeScript, Vite, and Tailwind CSS.
- **Responsibilities:**
  - Interactive Post Generation Studio (topic, key points, format, length, persona selector).
  - Side-by-Side Comparison Workspace (RAG Few-Shot vs. Local LoRA) with latency badges, retrieved exemplar inspection, and preference voting.
  - Persona CRUD interface.
  - Evaluation & Benchmark Dashboard visualizing human win-rates and automated metrics.
  - Post History & Draft Editor with one-click copy.

### 2.2 Backend Application Layer (`backend/`)
- **Framework:** FastAPI with Pydantic v2 schemas and async SQLAlchemy 2.0 + Alembic migrations.
- **Responsibilities:**
  - Input validation, persona lookup, and request orchestration.
  - **Retrieval Few-Shot Service:** Loads Sentence Transformer (`all-MiniLM-L6-v2`) and FAISS index at startup; retrieves top-$k$ exemplars filtered/ranked by semantic similarity and optional format/persona metadata; builds deterministic few-shot prompts; dispatches to Groq or Gemini SDK/HTTP clients.
  - **Local LoRA Service:** Lazily or eagerly loads the base Hugging Face model (4-bit QLoRA via `bitsandbytes` when CUDA is available) + PEFT LoRA adapter; formats instruction prompts; runs `model.generate()`; measures latency and token counts.
  - **Evaluation Service:** Computes automated text metrics (readability, structural checks, hook/CTA detection, lexical diversity) and aggregates human feedback from PostgreSQL.

### 2.3 ML & Data Pipeline Layer (`ml/`)
- **Offline / Batch Workflows:**
  - Dataset ingestion from public English-language datasets (no LinkedIn scraping).
  - Synthetic LinkedIn post generation using teacher LLMs with strict persona/format diversity controls.
  - Data cleaning, deduplication, PII scrubbing, and train/val/test splitting.
  - FAISS index builder (`ml/scripts/build_faiss_index.py`).
  - LoRA / QLoRA fine-tuning pipeline (`ml/training/train_lora.py`) using PyTorch, Transformers, PEFT, and TRL.
  - Offline benchmark evaluation (`ml/evaluation/evaluate_models.py`) comparing Zero-Shot, RAG Few-Shot, and Local LoRA on held-out test prompts.

### 2.4 Data & Persistence Layer
- **PostgreSQL:** Source of truth for personas, exemplar corpus metadata, generation runs, generated posts, comparison sessions, human evaluation feedback, and offline benchmark runs.
- **FAISS:** High-speed local vector similarity index storing normalized embeddings of curated exemplar posts.
- **Model Artifacts:** Local filesystem storage (`ml/artifacts/adapters/`) for LoRA adapter weights (`adapter_config.json`, `adapter_model.safetensors`).

---

## 3. Architectural Comparison: RAG Few-Shot vs. Local Fine-Tuning

| Dimension | Retrieval-Based Few-Shot (RAG) | Local Model Fine-Tuning (LoRA / QLoRA) |
| :--- | :--- | :--- |
| **Adaptation Mechanism** | In-context learning via top-$k$ FAISS exemplars | Weight-space adaptation via low-rank adapter matrices |
| **Inference Runtime** | Groq API / Google Gemini API | Local PyTorch + HF Transformers + PEFT |
| **Privacy** | Prompts sent to external API provider | 100% local execution; zero external data egress |
| **Update Agility** | Instant (add/remove exemplars in FAISS) | Requires retraining / adapter swap |
| **Prompt Token Overhead** | High (system + $k$ exemplar posts) | Low (compact instruction prompt) |
| **Hardware Requirement** | Minimal (CPU for Sentence Transformers) | GPU recommended (6–16 GB VRAM for 4-bit 3B–8B models) |

---

## 4. Deployment & Runtime Modes

1. **Development Mode:** Vite dev server (`:5173`) + Uvicorn FastAPI (`:8000`) + local PostgreSQL (`:5432`).
2. **CPU-Only / Light Mode:** RAG Few-Shot modes (`rag_groq`, `rag_gemini`) run with minimal RAM; local LoRA can be toggled off or run on small models (`1B–3B`).
3. **GPU Workstation Mode:** Full local 4-bit QLoRA training and inference alongside RAG API comparison.
