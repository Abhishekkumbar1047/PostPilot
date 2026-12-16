# Production Deployment Guide & Runbook — PostPilot AI

This guide covers deploying PostPilot AI with a **FastAPI backend**, **managed PostgreSQL**, and **static React/Vite frontend**. Live cloud provisioning, DNS edits, and live production database migrations were intentionally **not** run from the local development laptop during Stage 12; follow the runbook and checklist below when provisioning hosting.

---

## 1. Reference Production Topology

```text
User Browser (HTTPS)
   ├── Static Frontend (Vercel / Netlify / Cloudflare Pages) ──► Security Headers + SPA Fallback
   └── HTTPS API Proxy / Render / Railway / Fly.io / VM ────────► Reverse Proxy (TLS + Edge Rate Limits)
                                                                       │ X-Forwarded-For (trusted)
                                                                       ▼
                                                             Uvicorn / Gunicorn FastAPI (backend/)
                                                                ├── Managed PostgreSQL (DB_SSL_MODE=require)
                                                                ├── Persistent Volume: backend/storage/
                                                                ├── Groq / Gemini HTTPS APIs
                                                                └── Optional External GPU Worker (LoRA)
```

---

## 2. Managed PostgreSQL Setup & Migration Runbook

1. Provision a PostgreSQL 15/16 database instance and create a least-privilege application database role (`postpilot_app` — no superuser privileges).
2. Configure connection strings with TLS enabled:
   ```env
   DATABASE_URL=postgresql+asyncpg://<user>:<password>@<host>:5432/<db>
   DB_SSL_MODE=require
   DB_POOL_SIZE=5
   DB_MAX_OVERFLOW=10
   DB_POOL_TIMEOUT=30
   DB_POOL_RECYCLE=1800
   DB_CONNECT_TIMEOUT=5
   ```
3. Before running migrations in production, **take a database snapshot/backup**.
4. Apply the verified Alembic migration chain (`0001_initial_schema` through `0008_stage11_complete_app`) from `backend/`:
   ```bash
   cd backend
   alembic upgrade head
   alembic check
   ```
5. Schedule automated daily managed snapshots and verify restore drills prior to user onboarding.

---

## 3. Backend Deployment (FastAPI + ASGI)

### Build & Dependencies
- Install core runtime dependencies from `backend/requirements.txt` (`python -m pip install -r backend/requirements.txt`) inside Python 3.11+.
- Note on CPU vs. GPU: `backend/requirements.txt` installs `faiss-cpu` and CPU inference tools without CUDA/bitsandbytes. Keep `ml/training/requirements-gpu.txt` strictly isolated to external GPU training machines unless deploying a dedicated GPU inference worker.

### Critical Production Environment Settings
- `APP_ENV=production`
- `DEBUG=false`
- `SECRET_KEY`: generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"` (minimum 32 chars / 8 distinct chars; FastAPI `lifespan` rejects weak/placeholder keys at startup).
- `FRONTEND_URL=https://<your-frontend-domain>` and optional `CORS_ORIGINS` (exact origin scheme + host, no trailing slash).
- `AUTH_RATE_LIMIT_ENABLED=true` and `AUTH_TRUST_PROXY_HEADERS=true` **only** when running behind a reverse proxy that overwrites/sanitizes `X-Forwarded-For`.
- `GROQ_API_KEY` and/or `GEMINI_API_KEY` stored exclusively in hosting secret storage.

### Startup & Health Probes
- Example production ASGI command (single worker if relying on in-process FAISS cache/rate limit buckets, or multi-worker with reverse-proxy/Redis rate limiting):
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips="*"
  ```
- Configure orchestrator probes:
  - **Liveness probe:** `GET /api/v1/health/live` (returns `200 OK` without touching DB)
  - **Readiness probe:** `GET /api/v1/health/ready` (returns `200 OK` when PostgreSQL responds; `503 Service Unavailable` otherwise)
- Mount persistent disk storage onto `backend/storage/` (`datasets`, `rag_indexes`, `finetuning`, `adapters`) if deploying onto ephemeral containers; otherwise uploaded datasets and FAISS indexes will reset across container restarts.

### Multi-Worker & Hosting Trade-Offs
- `SlidingWindowRateLimiter` (`auth` endpoints) and `AI_GENERATION_MAX_CALLS_PER_MINUTE` operate **in-memory per Python worker**. If scaling horizontally (`--workers > 1` or auto-scaling replicas), enforce IP rate limits at Cloudflare / Nginx / API Gateway.
- If using `RAG` (`sentence-transformers`) on low-RAM instances (e.g. 512 MB free tiers), Hugging Face embedding models may exceed RAM during inference; provision at least 2 GB RAM for backend instances serving semantic indexing (`RAG_PRELOAD_EMBEDDER=false` keeps idle memory lower until first use).

---

## 4. Frontend Deployment (React + Vite Static Bundle)

1. Build `frontend/` locally or in CI/CD with production env vars:
   ```env
   VITE_API_BASE_URL=https://<your-backend-domain>/api/v1
   VITE_API_TIMEOUT_MS=15000
   VITE_APP_NAME=PostPilot AI
   ```
2. Run build verification:
   ```bash
   cd frontend
   npm ci
   npm run typecheck
   npm run build
   ```
3. Host `frontend/dist/` on Vercel, Netlify, Cloudflare Pages, or an Nginx static site:
   - `frontend/vercel.json` is pre-configured with SPA rewrites (`/(.*) -> /index.html`) and response security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`).
   - Verify HTTPS redirect is enforced and custom domain matches backend `FRONTEND_URL`.

---

## 5. Pre/During/Post Deployment Checklist

> [!IMPORTANT]
> **Status:** Not yet executed against live cloud infrastructure (`[ ]` items below are ready for operator execution upon hosting provisioning).

### Before Deployment
- [ ] Provision managed PostgreSQL 15/16 instance with TLS (`DB_SSL_MODE=require`) and least-privilege user.
- [ ] Generate fresh `SECRET_KEY` (>= 32 chars, >= 8 distinct chars) and store in hosting secret manager.
- [ ] Configure `FRONTEND_URL`, `CORS_ORIGINS`, `GROQ_API_KEY` / `GEMINI_API_KEY`, and `VITE_API_BASE_URL`.
- [ ] Run `pip-audit` and `bandit -r backend/app` in CI/CD (tools not preinstalled in local `.venv`).
- [ ] Confirm persistent volume attachment for `backend/storage/` or document ephemeral storage constraint.

### During Deployment
- [ ] Backup/snapshot target PostgreSQL database (if non-empty).
- [ ] Execute `alembic upgrade head` and `alembic check` inside `backend/`.
- [ ] Deploy backend ASGI service and verify startup logs show clean `validate_runtime_security()` pass.
- [ ] Deploy `frontend/dist/` static bundle with SPA fallback & HTTPS.

### After Deployment
- [ ] Verify `GET /api/v1/health/live` -> `200 OK` and `GET /api/v1/health/ready` -> `200 OK` (`database: "connected"`).
- [ ] Verify `POST /api/v1/auth/register`, `login`, `refresh`, `logout`, and rate-limit `429` (`Retry-After`) against HTTPS domain.
- [ ] Verify `Strict-Transport-Security` (`production`/`staging`) and CORS headers reject unauthorized origins.
- [ ] Verify AI post generation (`groq`/`gemini`), dataset CSV/JSON upload + FAISS RAG, and history soft-delete end-to-end.
