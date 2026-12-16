# User Guide — PostPilot AI

## 1. Overview

PostPilot AI helps you craft personalized LinkedIn posts and compare two AI generation approaches side-by-side:
- **Retrieval Few-Shot (Groq / Gemini):** Finds the closest exemplar posts in your curated FAISS library and uses them as in-context examples.
- **Local Fine-Tuned Model (LoRA):** Runs a locally fine-tuned model that has learned LinkedIn post structure and persona style directly in its weights.

---

## 1.5 Authentication, Telemetry & Stage 5 Live Features

- **Account Registration & Login:** Sign up (`/register`) or sign in (`/login`) via the live FastAPI authentication endpoints. Checking **Keep me signed in** stores session tokens in `localStorage` across browser restarts; leaving it unchecked restricts tokens to `sessionStorage` for the current tab session.
- **Session Restoration & Token Refresh:** Reloading protected routes restores your session from `GET /api/v1/auth/me` and automatically rotates expired access tokens once in single-flight mode (`POST /api/v1/auth/refresh`). Signing out calls `POST /api/v1/auth/logout` to revoke the backend token family.
- **Dashboard Health & Model Readiness:** The Dashboard displays live backend reachability, PostgreSQL connectivity, and configured provider/model status (`GET /api/v1/health`, `GET /api/v1/models/status`).
- **Stage 6 AI Post Generation (`/generator`):** Enter a topic, optional description/context, audience preset or custom audience, writing tone (`professional`, `conversational`, `inspirational`, `educational`, `thought_leadership`, `friendly`, `storytelling`, `persuasive`), format (`standard`, `storytelling`, `educational`, `list_based`, `thought_leadership`, `problem_solution`, `personal_experience`, `announcement`), target length (`short`, `medium`, `long`), optional keywords, CTA, and provider (`Default`, `Groq Cloud API`, or `Google Gemini API`). Generated posts can be copied, edited inline (content & hashtags), regenerated (`POST /api/v1/generate/{id}/regenerate`), and saved to your account (`PATCH /api/v1/posts/{id}`). Real AI generation requires configured backend Groq or Gemini API keys.
- **Stage 7 Dataset Management (`/datasets`):** Drag-and-drop or browse UTF-8 `.csv` or `.json` files (up to 10 MB) to preview locally and upload for server-side cleaning, SHA-256 normalized deduplication, column alias mapping, metadata computation, and batch database storage. Inspect real processing summaries (valid, invalid, duplicate, and accepted rows plus row warnings/errors), paginate through cleaned records, reprocess stored files, or permanently delete datasets. Only upload datasets you have the rights to process; datasets remain private to your account.
- **Stage 8 Semantic Indexing & RAG + Few-Shot Generation (`/datasets` & `/generator`):** Build or rebuild CPU FAISS semantic indexes per dataset directly from Dataset Management (`Build Index` / `Rebuild Index` / `Remove Index`). In the Post Generator, switch **Generation Mode** to **RAG + Few-Shot**, pick specific indexed datasets (or search all indexed datasets), adjust `Top-K` and `Min Similarity`, click **Preview Retrieved Examples** to inspect real cosine similarity matches beforehand, and generate posts grounded in your reference examples with an expandable provenance drawer (`Reference Examples Used`). If no datasets are indexed or no examples meet the similarity threshold, PostPilot reports the exact reason transparently rather than fabricating examples.
- **Stage 9 Optional LoRA / QLoRA Fine-Tuning Studio (`/fine-tuning` & `/generator`):** View honest hardware and dependency readiness (`CUDA Unavailable` on CPU-only laptops), build leakage-free train/validation supervised fine-tuning (SFT) splits from your Stage 7 datasets, validate LoRA or 4-bit QLoRA hyperparameters cleanly before external GPU runs, and inspect registered jobs/adapters. When an actual GPU training run produces verified adapter weights, select **Local LoRA** in the Post Generator to generate posts using that adapter cleanly (or view honest guidance when no trained adapters exist).
- **Pending Backend Stages & Browser-Only Settings:** Full multi-item post history search/filtering (`/history`), evaluation benchmarks & side-by-side comparison (`/evaluation`, Stage 10), profile updates, and password updates depend on later stages and display honest empty/pending notices until wired. Writing defaults in **Settings** are stored strictly in browser-local storage (`Browser-Only`).

---

## 2. Managing Personas

1. Navigate to **Personas** in the sidebar.
2. Click **New Persona** and define:
   - **Name & Role:** e.g., *Pragmatic Staff Engineer*
   - **Industry & Tone Tags:** e.g., `analytical`, `candid`, `concise`
   - **Hook Style:** e.g., `contrarian_observation`, `story_opener`, `metric_lead`
   - **Formatting Rules:** Emoji toggle, max hashtags, short-paragraph cadence, Call-to-Action (CTA) toggle.
3. Save the persona. You can select it in the Post Studio at any time.

---

## 3. Generating a Single Post

1. Open **Post Studio**.
2. Select a **Persona**, **Post Format** (e.g., *Technical Breakdown*, *Story*, *Contrarian Take*), and **Target Length** (*Short*, *Medium*, *Long*).
3. Enter your **Topic** and optional **Key Points** (bullet points you want covered).
4. Choose a **Generation Mode**:
   - `Retrieval Few-Shot (Groq)`
   - `Retrieval Few-Shot (Gemini)`
   - `Local Fine-Tuned (LoRA)`
5. Click **Generate Post**. Review the generated draft, edit inline if desired, and click **Copy** or **Save to Library**.

---

## 4. Side-by-Side Comparison & Rating

1. In **Post Studio**, switch to **Compare Mode** (or click **Compare Approaches**).
2. Enter your topic, key points, and persona, then click **Run Comparison**.
3. PostPilot AI displays both outputs side-by-side:
   - **Panel A:** Retrieval Few-Shot (with expandable *Retrieved Exemplars* showing similarity scores)
   - **Panel B:** Local Fine-Tuned LoRA
4. Inspect latency, word count, hook/CTA detection, and readability badges.
5. Submit your **1–5 Star Ratings** (Overall, Hook Quality, Tone Alignment, Naturalness) and select the **Preferred Winner**. Your feedback is saved to PostgreSQL and updates the **Evaluation Dashboard**.

---

## 5. Evaluation Dashboard (`/evaluation`) & Post History

- **Evaluation Capabilities & Metric Readiness:** Inspect whether Standard LLM, RAG + Few-Shot, and Local LoRA/QLoRA adapters are ready in your current environment along with all 8 metrics (`BLEU`, `ROUGE`, `BERTScore`, `Semantic Similarity`, `Relevance`, `Readability`, `Diversity`, `Performance`) and their reference requirements or limitations.
- **Evaluation Datasets:** Create manual evaluation prompt suites (with optional reference posts) or import deterministic held-out splits from Stage 7 datasets (`treat_stage7_content_as_reference` remains off by default so ordinary posts are not assumed to be ground truth).
- **Controlled Benchmarking & Fair Comparison:** Validate method/metric readiness, launch bounded comparison runs, inspect aligned prompt-by-prompt outputs and Recharts metric summaries, review honest `Comparable` vs `Not Comparable` warnings (with no artificial winner declared across failed/incomplete runs), and submit **1–5 Likert human reviews** per completed output.
- **Content History (`/history`):** Search generated posts, filter by format, tone, AI provider, generation mode, date range, or favorites, sort by newest/oldest/recently updated, toggle persistent favorites, edit drafts while preserving original AI text, copy to clipboard, download as safe `.txt` or `.md` files, or soft-delete unwanted posts.
- **Dashboard (`/dashboard`), Profile (`/profile`) & Settings (`/settings`):** View SQL-aggregated post totals, weekly/monthly counts, top tone/format, generation-mode breakdown, recent drafts, and persisted workspace activity; update display name safely; configure database-persisted generation preferences (`Settings`) that automatically initialize **Post Generator** defaults.
- **Stage 12 Security & Rate Limiting Notice:** Authentication endpoints (`register`, `login`, `refresh`) apply sliding-window rate limits and return a timed retry notice (`429`) when repeatedly triggered from the same client IP. Wait for the indicated cooldown window (`Retry-After`) before retrying.
