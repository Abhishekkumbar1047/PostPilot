# Development Log — PostPilot AI

> Chronological log of all phases, architectural decisions, changes, and verification results.

---

## [2026-11-30] Phase 1 — Project Initialization and Documentation
- **Role:** Senior Software Architect & Technical Project Manager
- **Actions Taken:**
  - Created the monorepo directory structure (`frontend/`, `backend/`, `ml/`, `docs/`, `project-management/`, `scripts/`).
  - Created root `README.md`, `.env.example`, and `.gitignore`.
  - Authored all 9 documentation files in `docs/`:
    - `PRD.md`, `architecture.md`, `system_design.md`, `API_DOCUMENTATION.md`, `DATASET_GUIDE.md`, `MODEL_TRAINING_GUIDE.md`, `EVALUATION_METHODOLOGY.md`, `SETUP_GUIDE.md`, `USER_GUIDE.md`.
  - Created `project-management/` tracking files (`TASK_COMPLETED.md`, `TASK_REMAINING.md`, `CURRENT_TASK.md`, `DEVELOPMENT_LOG.md`) with all 18 development phases and strict task management rules.
- **Decisions Recorded:**
  - Strict no-LinkedIn-scraping policy: all datasets sourced from permissive public English datasets and project-generated synthetic posts.
  - PostgreSQL + async SQLAlchemy 2.0 + Alembic chosen as the transactional store for personas, exemplar metadata, generation runs, and human evaluation feedback.
  - Dual-paradigm comparison architecture: FAISS + Sentence Transformers + Groq/Gemini (Retrieval Few-Shot) vs. PyTorch + HF Transformers + PEFT/QLoRA (Local Fine-Tuning).
- **Verification:** All directories, configuration files, 9 documentation files, and 4 project management files verified on disk. No application code implemented in Phase 1.

---

## [2026-12-15] Phase 2 — Backend Core Scaffolding & Configuration (Stage 1)
- **Role:** Senior Backend Engineer
- **Branch:** `feature/backend-foundation`
- **Actions Taken:**
  - Added `backend/requirements.txt` and created isolated `backend/.venv` using Python 3.13.15.
  - Implemented `Settings` (`app/core/config.py`) loading root `.env` with CORS origin normalization and placeholder API key detection.
  - Implemented structured text/JSON logging (`app/core/logging.py`) and `RequestContextMiddleware` (`app/core/middleware.py`) for `X-Request-ID` and `X-Process-Time-Ms` headers.
  - Implemented custom `AppException` hierarchy and global JSON error handlers (`app/core/exceptions.py`).
  - Implemented `app/api/dependencies.py`, `app/schemas/health.py`, `app/api/v1/router.py`, and `app/api/v1/endpoints/health.py` (`/api/v1/health`, `/api/v1/models/status`).
  - Implemented FastAPI factory and lifespan hooks in `app/main.py` with `CORSMiddleware` and OpenAPI docs (`/docs`, `/redoc`, `/api/v1/openapi.json`).
  - Added 18 automated tests across `backend/tests/test_config.py`, `backend/tests/test_health_and_models.py`, `backend/tests/test_exceptions_and_logging.py`, and `backend/tests/test_safety.py` (covering secret masking, CORS untrusted origin blocking, `X-Request-ID` sanitization, and settings bounds validation).
- **Fixes Applied During Testing:**
  - Updated `get_app_settings` to read `request.app.state.settings` before falling back to `get_settings()` so isolated test/factory settings resolve properly through `Depends`.
  - Removed `debug=resolved_settings.DEBUG` from `FastAPI(...)` so Starlette's `ServerErrorMiddleware` invokes the registered 500 JSON exception handler rather than rendering plain-text tracebacks.
  - Reordered `request_id_ctx.reset(token)` in `RequestContextMiddleware` so access logs include the request ID, and added strict `X-Request-ID` sanitization (`^[A-Za-z0-9._-]{1,64}$`).
- **Verification:** Live Uvicorn endpoint + safety checks and `pytest -v` (18 passed) verified after final edits.
