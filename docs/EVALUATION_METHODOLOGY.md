# Evaluation Methodology — PostPilot AI

## 1. Research Question

How does **Retrieval-Based Few-Shot Prompting (FAISS + Groq/Gemini)** compare against **Local LoRA/QLoRA Fine-Tuning** on personalized LinkedIn post generation across:
1. Content & style quality
2. Persona & format adherence
3. Latency, token efficiency, and privacy
4. Human preference win-rates

---

## 2. Experimental Arms

Every evaluation prompt in the held-out test set is evaluated across up to three arms:
1. **Baseline (Zero-Shot API):** Same hosted model without FAISS exemplars.
2. **Retrieval Few-Shot (RAG API):** Sentence Transformer + FAISS top-$k$ ($k=3$) exemplars injected into Groq/Gemini prompt.
3. **Local Fine-Tuned (LoRA/QLoRA):** Local base model + PostPilot LoRA adapter with zero few-shot examples.

---

## 3. Automated Quantitative Metrics

### 3.1 Reference & Semantic Metrics
- **ROUGE-L:** Measures structural and n-gram overlap against held-out reference posts.
- **Embedding Cosine Similarity (Persona/Reference Alignment):** Cosine similarity between generated post embedding and target reference/persona exemplar centroid using Sentence Transformers.

### 3.2 Structural & LinkedIn-Specific Heuristics
- **Length Compliance Rate:** Whether word count falls within target band (`short`: 50–110w, `medium`: 110–220w, `long`: 220–350w).
- **Hook Presence:** First 1–2 lines contain a non-generic opening (< 20 words, strong statement/question/metric).
- **CTA Presence:** Closing line invites discussion or action when `include_cta = true`.
- **Hashtag Compliance:** Hashtag count $\le$ persona `max_hashtags`.
- **Readability:** Flesch Reading Ease score (target: 55–75 for scannable professional prose).
- **Lexical Diversity:** Distinct-1 and Distinct-2 n-gram ratios (detects repetitive or template-bound generation).
- **Cliché Rate:** Frequency of banned generic AI filler phrases per 100 posts.

### 3.3 Operational Telemetry
- **End-to-End Latency (ms):** Includes FAISS retrieval + API/local generation.
- **Prompt & Completion Tokens:** Measures context overhead of few-shot prompting vs. compact LoRA prompts.

---

## 4. Human Evaluation Protocol

Implemented directly in the PostPilot AI Compare UI (`evaluation_feedback` table):
- **Blind / Labeled Side-by-Side Comparison:** Users inspect Output A vs. Output B for the exact same input.
- **1–5 Likert Ratings:**
  1. `overall_rating` (publish-readiness)
  2. `hook_quality` (scroll-stopping first two lines)
  3. `tone_alignment` (faithfulness to selected persona)
  4. `naturalness` (free of robotic AI phrasing)
- **Pairwise Winner Selection:** `is_preferred_winner` (`rag_few_shot` vs. `local_lora` vs. tie).

---

## 5. Reporting & Integrity Rules

- **No Fabricated Results:** All metrics reported in `ml/evaluation/results/` and the Evaluation Dashboard must come strictly from executed test runs and persisted PostgreSQL feedback.
- **Reproducibility:** Every evaluation run records dataset split hash, model IDs, adapter version, `top_k`, and decoding parameters (`temperature`, `top_p`, `max_new_tokens`).
