# Current Task — PostPilot AI

- **Active Phase:** Stage 7 — Dataset Processing (Verified across backend and frontend suites; committing and merging cleanly)
- **Next Scheduled Phase:** Stage 8 — RAG & Few-Shot Learning (Sentence Transformers + FAISS Retrieval)
- **Branch:** `feature/dataset-processing` (synced to verified `main` `83ff19c`)
- **Status:** Stage 7 implemented and verified (`pytest` 50 passed, `typecheck` 0 errors, `lint` 0 errors, `vitest` 25 passed, `vite build` succeeded); live PostgreSQL migration execution not run locally.

## Pre-Implementation Checklist for Next Phase
1. Confirm clean working tree on `main` and `development` after Stage 7 merge.
2. Check Stage 8 branch state before implementing embedding & FAISS retrieval services.
3. Read `docs/DATASET_GUIDE.md`, `backend/app/models/dataset.py`, and `backend/app/models/exemplar.py`.
