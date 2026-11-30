# Product Requirements Document (PRD) — PostPilot AI

**Version:** 1.0  
**Status:** Approved (Phase 1)  
**Product:** PostPilot AI — Personalized LinkedIn Post Generator  

---

## 1. Executive Summary

PostPilot AI is a personalized LinkedIn post generation and AI benchmarking platform. It enables creators, founders, engineers, and technical marketers to generate authentic, high-engagement LinkedIn posts tailored to a specific writing persona and topic—while providing a controlled, reproducible comparison between two distinct AI adaptation strategies:

1. **Retrieval-Based Few-Shot Prompting (RAG + In-Context Learning):** Uses Sentence Transformers and FAISS to retrieve top-$k$ semantically similar exemplar posts matching the user's topic and persona, injecting them into structured prompts sent to hosted inference APIs (Groq or Google Gemini).
2. **Local Model Fine-Tuning (PEFT / LoRA / QLoRA):** Uses an open-weight base LLM fine-tuned locally with LoRA/QLoRA adapters via Hugging Face Transformers and PyTorch on curated English-language and synthetic LinkedIn post datasets.

> **Strict Data Ethics Policy:** PostPilot AI **does not scrape LinkedIn**. All training, retrieval, and evaluation corpora are sourced strictly from existing public English-language datasets and synthetic posts generated specifically for this project.

---

## 2. Problem Statement

Generic LLM prompts produce recognizable "AI-sounding" LinkedIn posts filled with clichés, flat pacing, and generic hooks. Creators want posts that reflect their specific voice, formatting cadence, and domain depth. However, engineering teams face a core architectural trade-off:
- **Few-shot RAG prompting** is fast to iterate and requires no GPU training, but relies on external APIs, incurs per-token latency/cost, and can drift from strict structural style.
- **Local LoRA/QLoRA fine-tuning** internalizes style and structure directly into adapter weights and runs privately, but requires dataset curation, training pipelines, and careful evaluation against base/API baselines.

PostPilot AI solves both the user-facing authoring problem and the engineering benchmarking problem in one unified application.

---

## 3. Target Users & Personas

1. **Technical Founder / Indie Hacker:** Wants concise, story-driven product updates, lessons learned, and architectural insights without sounding like a marketing template.
2. **Software Engineer / AI Researcher:** Wants clear, structured technical breakdowns, benchmark summaries, and career reflections in a natural voice.
3. **Developer Advocate / Content Strategist:** Wants to manage multiple brand/author personas, compare generation modes side-by-side, and export winning drafts.
4. **ML Engineer / Researcher (Internal Evaluator):** Wants quantitative and qualitative evaluation metrics comparing RAG few-shot prompting vs. local LoRA fine-tuning.

---

## 4. User Stories

| ID | As a... | I want to... | So that... | Priority |
| :--- | :--- | :--- | :--- | :--- |
| **US-01** | Creator | Create and edit custom writing personas (tone, role, hook style, formatting rules, sample posts) | Generated posts match my personal or brand voice | P0 |
| **US-02** | Creator | Enter a topic, key bullet points, target audience, and desired post length/format | I can steer the exact substance of the generated post | P0 |
| **US-03** | Creator | Generate a post using **Retrieval Few-Shot (Groq/Gemini)** | I get fast, contextually grounded drafts using retrieved exemplars | P0 |
| **US-04** | Creator | Generate a post using the **Local Fine-Tuned LoRA Model** | I get privacy-preserving, style-consistent drafts without external API calls | P0 |
| **US-05** | Creator / Researcher | Run a **Side-by-Side Comparison** generating outputs from both approaches for the exact same input | I can directly compare quality, style adherence, and latency | P0 |
| **US-06** | Creator | Inspect which retrieved exemplar posts were used in few-shot prompting | I have transparency into why the RAG prompt produced its output | P1 |
| **US-07** | Creator / Researcher | Rate generated outputs (1–5 stars, hook quality, tone match, naturalness, preferred winner) | Human preference data is persisted in PostgreSQL for evaluation | P0 |
| **US-08** | Creator | Edit, copy to clipboard, and save favorite generated posts in a history library | I can refine and reuse my drafts | P1 |
| **US-09** | ML Engineer | View an Evaluation Dashboard with automated metrics (ROUGE, BERTScore, readability, hashtag/hook compliance, latency) and human preference win-rates | I can objectively compare RAG vs. Fine-Tuning | P1 |
| **US-10** | ML Engineer | Manage and inspect the indexed exemplar corpus (filtered by category/persona, no LinkedIn scraping) | I can verify dataset quality and rebuild FAISS indices cleanly | P2 |

---

## 5. Functional Requirements

### 5.1 Persona & Voice Management
- CRUD operations for `PersonaProfile` records stored in PostgreSQL.
- Each persona defines: `name`, `role_title`, `industry`, `tone_tags`, `hook_style`, `formatting_preferences` (e.g., short-line cadence, emoji policy, CTA style, hashtag count), and optional reference writing samples.

### 5.2 Post Generation Engine
- **Input Parameters:** `persona_id`, `topic`, `key_points[]`, `post_format` (story, technical_breakdown, contrarian_take, announcement, listicle), `target_length` (short, medium, long), `generation_mode` (`rag_groq`, `rag_gemini`, `local_lora`, `compare_all`).
- **Retrieval Few-Shot Mode:** Embeds query (`topic + persona context`) using Sentence Transformers, queries FAISS top-$k$ exemplars, constructs structured few-shot prompt, calls Groq or Gemini API, and records retrieved exemplar IDs + similarity scores.
- **Local Fine-Tuned Mode:** Formats instruction prompt matching the fine-tuning template, runs inference via Hugging Face Transformers + PEFT LoRA adapter on PyTorch, and returns generated text + token/latency telemetry.

### 5.3 Side-by-Side Comparison & Human Evaluation
- Single API call or orchestrated dual-run that executes both Retrieval Few-Shot and Local LoRA with identical seed/inputs.
- Stores each generation in `generation_runs` and `generated_posts`, linked by a `comparison_session_id`.
- Allows users to submit blind or labeled preference votes and multi-criteria ratings (`evaluation_feedback`).

### 5.4 Evaluation & Analytics Dashboard
- Aggregates win-rates, average human scores, latency distributions, token counts, and offline benchmark metrics (lexical diversity, structural adherence, semantic similarity to persona/exemplars).

---

## 6. Non-Functional Requirements

- **Data Compliance:** Zero LinkedIn scraping; all datasets are licensed public English datasets or project-generated synthetic data.
- **Reproducibility:** Every generation logs model identifier, adapter version, prompt template version, retrieval top-$k$, and inference parameters.
- **Graceful Degradation:** If a local GPU is unavailable or the local LoRA adapter is not yet loaded, the backend reports clear readiness status via `/api/v1/models/status` without crashing the RAG/API modes.
- **Security:** API keys (`GROQ_API_KEY`, `GEMINI_API_KEY`, `HF_TOKEN`) stored strictly in environment variables (`.env`), never exposed to the frontend.
- **Performance:** RAG API generation target < 4s; local LoRA generation target < 15s on consumer GPU (or clearly reported on CPU fallback).

---

## 7. Out of Scope (v1.0)

- Direct OAuth publishing to LinkedIn API or automated scheduling/posting.
- Web scraping of LinkedIn profiles or feeds.
- Multi-language post generation (English-only in v1.0).
- Multi-tenant billing / SaaS subscription management.
