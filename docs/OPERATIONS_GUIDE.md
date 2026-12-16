# Operations & Troubleshooting Guide — PostPilot AI

---

## 1. Health Probes & Monitoring Endpoints

| Endpoint | Purpose | Success | Failure |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/health/live` | Container process liveness (does not query PostgreSQL) | `200 OK` (`status: "alive"`) | Process unresponsive |
| `GET /api/v1/health/ready` | Traffic readiness (runs `SELECT 1` DB check + latency) | `200 OK` (`status: "ready"`, `database: "connected"`) | `503 Service Unavailable` (`status: "not_ready"`, `database: "disconnected"`) |
| `GET /api/v1/health` | Full diagnostics (version, env, masked DB URL, latency) | `200 OK` (`status: "healthy"` or `"degraded"`) | `500` only on unexpected failure |
| `GET /api/v1/models/status` | AI API keys, FAISS artifact paths, LoRA readiness | `200 OK` (`status: "ok"`) | — |

> [!NOTE]
> `database_url` in `/api/v1/health` is always masked (`***`) by `settings.masked_database_url`; database passwords and API keys are never returned or logged.

---

## 2. Request Tracing & Structured JSON Logs

- Every HTTP response carries `X-Request-ID` and `X-Process-Time-Ms`.
- Client-supplied `X-Request-ID` headers are sanitized (`^[A-Za-z0-9._-]{1,64}$`; invalid headers are replaced with a fresh UUID4).
- All structured logs emit JSON records (`backend/app/core/logging.py`) containing `timestamp`, `level`, `logger`, `request_id`, `method`, `path`, `status_code`, and `duration_ms`. Trace any user-reported failure by searching backend logs for the returned `X-Request-ID`.

---

## 3. Common Startup & Runtime Failure Scenarios

### A. Startup Refuses to Boot in `production` / `staging`
- **Symptom:** `ValueError` in `lifespan` before serving requests mentioning `SECRET_KEY`.
- **Cause:** `SECRET_KEY` is empty, matches a known placeholder (`change-me-*`), is `< 32` chars, or has `< 8` unique characters.
- **Fix:** Set a cryptographically random `SECRET_KEY` (`>= 32` chars) in your secret manager and restart.

### B. `/api/v1/health/ready` Returns `503` (`database: "disconnected"`)
- **Checklist:**
  1. Confirm `DATABASE_URL` host, port, credentials, and firewall security groups.
  2. Check `DB_SSL_MODE` matches managed Postgres requirements (`require` for cloud managed DBs; `disable` only for local non-TLS tunnels).
  3. Inspect `DB_CONNECT_TIMEOUT` and pool limits (`DB_POOL_SIZE`, `DB_MAX_OVERFLOW`) if pool exhaustion occurs.

### C. Auth Returns `429 RATE_LIMIT_EXCEEDED` Legitimate Traffic Blocked Behind Proxy
- **Symptom:** All users share one rate-limit bucket (blocked simultaneously).
- **Cause:** `AUTH_TRUST_PROXY_HEADERS=false` while running behind a reverse proxy, so every request resolves `request.client.host` as the proxy IP.
- **Fix:** Enable `AUTH_TRUST_PROXY_HEADERS=true` **only** when the proxy strips/overwrites client-supplied `X-Forwarded-For` headers cleanly.

### D. AI Generation Returns `503` / Timeout / `429`
- **Cause:** Missing or expired `GROQ_API_KEY` / `GEMINI_API_KEY`, upstream rate limits, or `AI_REQUEST_TIMEOUT_SECONDS` (default `30s`) exceeded.
- **Fix:** Inspect provider readiness via `GET /api/v1/models/status`, verify provider console quota, or enable `AI_FALLBACK_ENABLED=true` if both providers are configured.

### E. Dataset Upload or FAISS Index Fails / Disappears After Restart
- **Cause:** Exceeding `DATASET_MAX_UPLOAD_BYTES` (10 MB) / `DATASET_MAX_RECORDS` (5000), un-writable `backend/storage/` directory, or ephemeral container disk wiped on redeploy.
- **Fix:** Mount a persistent volume to `backend/storage/`, inspect `GET /api/v1/rag/indexes` for stale/invalid artifacts, and trigger `Build Index` or `Reprocess` from `/datasets`.

### F. LoRA Fine-Tuning Blocked (`CUDA Unavailable`)
- **Cause:** Expected behavior on CPU servers (`FINETUNING_ALLOW_CPU_TRAINING=false`) or missing `ml/training/requirements-gpu.txt`.
- **Fix:** Execute actual fine-tuning jobs on an external CUDA GPU host (`>= 6 GB VRAM`) with GPU dependencies installed, rather than on a CPU API host or laptop.
