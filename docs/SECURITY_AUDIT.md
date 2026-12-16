# Security Audit & Production Hardening Report — PostPilot AI

**Audit Scope:** Stage 12 Final Security Verification (`feature/final-verification-deployment-readiness`)  
**Review Method:** Code inspection, runtime security header/rate-limiter/JWT/config regression tests (`backend/tests/test_safety.py`, `backend/tests/test_auth.py`, `backend/tests/test_stage12_hardening.py`), frontend/backend lint & typechecks, and `.gitignore`/`.env.example`/`frontend/src` secret hygiene verification.

> [!NOTE]
> **Static Scanner Availability:** Neither `bandit` nor `pip-audit` is installed in the project Python virtual environment (`backend/.venv`). Automated vulnerability scanning was **not** fabricated; dependency/code security checks in this audit rely on manual code audit, `eslint` + `tsc -b --noEmit`, and automated pytest security assertions. Run `pip-audit` and `bandit -r backend/app` in CI/CD prior to production release.

---

## 1. Authentication & Token Security

| Control | Implementation | Verification |
| :--- | :--- | :--- |
| **Password Hashing** | Argon2id (`pwdlib.PasswordHash.recommended()`) in `backend/app/core/security.py` | Verified via `test_auth.py` |
| **Login Timing Equalization** | `_DUMMY_PASSWORD_HASH` Argon2id verification executes even when email is unknown (`backend/app/services/auth_service.py`) | Verified by code review |
| **JWT Signing Algorithm** | Strictly locked to `HS256` (`JWT_ALGORITHM = "HS256"`). Rejects `alg=none`, `HS384`/`HS512`, wrong issuer, wrong token type, malformed UUID `sub`, and missing `jti`. | Verified via `test_strict_hs256_enforcement_and_type_isolation` |
| **Fail-Fast Secret Validation** | `settings.validate_runtime_security()` executes in FastAPI `lifespan` **before** database initialization; rejects missing/placeholder secrets, `< 32` characters, or `< 8` distinct characters in `production`/`staging`. | Verified via `test_startup_secret_validation_by_environment` & `test_safety.py` |
| **Refresh Token Sessions & Reuse Detection** | Persisted in `refresh_token_sessions` using keyed HMAC-SHA256 hashes (raw token never stored). Atomic conditional rotation revokes the entire token family immediately if a rotated token is replayed. | Verified via `test_persistent_refresh_rotation_reuse_detection_and_logout` & concurrency tests |
| **Inactive User Lockout** | Disabled users receive `403 INACTIVE_USER` on login, refresh, and bearer-authenticated routes. | Verified via `test_stage5_integration.py` |

---

## 2. Authentication Rate Limiting (Stage 12 Hardening)

- **Implementation:** `SlidingWindowRateLimiter` in `backend/app/core/rate_limit.py`, applied to:
  - `POST /api/v1/auth/register` (`AUTH_REGISTER_MAX_ATTEMPTS_PER_MINUTE=10`)
  - `POST /api/v1/auth/login` (`AUTH_LOGIN_MAX_ATTEMPTS_PER_MINUTE=10`)
  - `POST /api/v1/auth/refresh` (`AUTH_REFRESH_MAX_ATTEMPTS_PER_MINUTE=30`)
- **HTTP Response:** Returns `429 Too Many Requests` (`error_code: "RATE_LIMIT_EXCEEDED"`) with a computed `Retry-After` header and identical behavior regardless of whether the email exists (zero account enumeration).
- **Proxy IP Hardening (`AUTH_TRUST_PROXY_HEADERS`):** Defaults to `false`, ignoring client-spoofed `X-Forwarded-For` / `X-Real-IP` headers unless explicitly enabled behind a trusted reverse proxy/load balancer, and validates candidate strings with `ipaddress.ip_address`.
- **Important Deployment Limitation:** The limiter stores buckets in **process-local memory per ASGI worker**. Multi-worker (`--workers > 1`) or multi-instance production deployments MUST layer shared rate limiting at the reverse proxy (Nginx/Cloudflare/API Gateway) or via Redis.

---

## 3. Transport, Headers & CORS

- **Security Response Headers (`backend/app/core/middleware.py`):** Every HTTP response emits:
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Referrer-Policy: strict-origin-when-cross-origin`
  - `Permissions-Policy: camera=(), microphone=(), geolocation=()`
  - `Strict-Transport-Security: max-age=31536000; includeSubDomains` *(emitted automatically in `production` and `staging`)*
- **Frontend Edge Headers (`frontend/vercel.json`):** Adds equivalent `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and `Permissions-Policy` rules alongside SPA rewrites.
- **CORS (`backend/app/main.py` & `backend/app/core/config.py`):**
  - Explicit methods (`GET`, `POST`, `PATCH`, `PUT`, `DELETE`, `OPTIONS`) and explicit request headers (`Authorization`, `Content-Type`, `X-Request-ID`, `Accept`) — wildcard `*` removed.
  - `expose_headers`: `["X-Request-ID", "X-Process-Time-Ms", "Retry-After"]`.
  - In `production` / `staging`, `cors_origins_list` includes **only** explicitly configured `FRONTEND_URL` and `CORS_ORIGINS` (no implicit `localhost` origins).

---

## 4. Data Isolation, Input Validation & Prompt Safety

- **User Ownership Enforcement:** Generated posts, history, favorites, datasets, dataset records, FAISS indexes, fine-tuning jobs/adapters, evaluation suites/runs/reviews, dashboard metrics, and activity logs scope every query/mutation by `current_user.id`. Soft-delete (`generated_posts.deleted_at`) excludes deleted drafts from user queries without breaking foreign-key provenance.
- **Parameterized SQL & ORM:** All runtime queries use SQLAlchemy 2.0 ORM and bound parameters; dynamic query interpolation (`f-string` SQL) is not used in application code.
- **File Path Containment & Upload Caps:** Uploaded datasets enforce size (`DATASET_MAX_UPLOAD_BYTES=10485760`), row caps (`DATASET_MAX_RECORDS=5000`), extension checks (`.csv`/`.json`), and resolved storage roots (`backend/storage/datasets`, `rag_indexes`, `finetuning`, `adapters`), preventing directory traversal outside `user_id` directories.
- **Prompt Injection Defense (Stage 8 RAG):** Retrieved exemplar texts are delimited as reference material and scrubbed before prompt injection in `PromptBuilder`.
- **Database TLS (`DB_SSL_MODE`):** `build_async_engine` propagates `DB_SSL_MODE` (`prefer` default, `require` recommended in production managed PostgreSQL, `disable` only for local/private tunnels).

---

## 5. Secrets & Repository Hygiene

- `.gitignore` excludes `.env`, `.env.local`, `.env.*.local`, `*.pem`, `*.key`, `.venv/`, `backend/storage/`, `ml/artifacts/*`, `frontend/dist/`, and `*.db`/`*.sqlite*`.
- `.env.example` and `frontend/.env.example` contain placeholders only (`change-me-*`, `your_*_api_key_here`).
- `config.masked_database_url` masks PostgreSQL credentials in health/log output.
- Frontend `src/` contains zero server-only variable references (`SECRET_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `DATABASE_URL`, `HF_TOKEN`, `POSTGRES_PASSWORD`).
- Remaining runtime hygiene checks before go-live: ensure reverse proxy TLS termination (`HTTPS`), rotate initial staging keys before production launch, and enforce container/OS non-root execution in hosting.
