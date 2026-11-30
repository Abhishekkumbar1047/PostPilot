# User Guide — PostPilot AI

## 1. Overview

PostPilot AI helps you craft personalized LinkedIn posts and compare two AI generation approaches side-by-side:
- **Retrieval Few-Shot (Groq / Gemini):** Finds the closest exemplar posts in your curated FAISS library and uses them as in-context examples.
- **Local Fine-Tuned Model (LoRA):** Runs a locally fine-tuned model that has learned LinkedIn post structure and persona style directly in its weights.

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

## 5. Evaluation Dashboard & Post History

- **Evaluation Dashboard:** View aggregate win-rates between Retrieval Few-Shot and Local LoRA, average human ratings, latency comparisons, and offline benchmark metrics.
- **Post History:** Browse, search, filter, and export your saved drafts.
