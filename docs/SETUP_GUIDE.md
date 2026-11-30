# Setup Guide — PostPilot AI

> **Note:** As of Phase 1, only the project structure and documentation are initialized. Follow this guide as each subsequent phase (Backend, ML Pipeline, Frontend) is implemented.

---

## 1. Prerequisites

- **Python:** 3.11+
- **Node.js:** 20+ (with `npm` or `pnpm`)
- **PostgreSQL:** 15+ running locally or via Docker
- **Git**
- **Optional (for Local LoRA Training/Inference):** NVIDIA GPU with CUDA 12.1+ and 8 GB+ VRAM (CPU fallback is supported for RAG/API modes)

---

## 2. Environment Configuration

1. Copy `.env.example` to `.env` at the repository root:
   ```bash
   cp .env.example .env
   ```
2. Update PostgreSQL credentials (`POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL`, `DATABASE_URL_SYNC`).
3. Add your external API keys:
   - `GROQ_API_KEY` (from Groq Console)
   - `GEMINI_API_KEY` (from Google AI Studio)
   - `HF_TOKEN` (if using gated Hugging Face models like Llama-3.2)

---

## 3. PostgreSQL Database Setup

Create the database and user (example using `psql`):
```sql
CREATE USER postpilot_user WITH PASSWORD 'your_password';
CREATE DATABASE postpilot OWNER postpilot_user;
GRANT ALL PRIVILEGES ON DATABASE postpilot TO postpilot_user;
```

Once backend Alembic migrations are added (Phase 3):
```bash
cd backend
alembic upgrade head
```

---

## 4. Backend Setup (FastAPI + ML Dependencies)

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

---

## 5. Frontend Setup (React + Vite + Tailwind CSS)

```bash
cd frontend
npm install
npm run dev
```

The frontend dev server runs at `http://localhost:5173` and connects to `VITE_API_BASE_URL` (`http://localhost:8000/api/v1`).

---

## 6. ML Pipeline Setup (Datasets, FAISS, LoRA)

1. Prepare datasets (Phase 6–7):
   ```bash
   python ml/scripts/prepare_dataset.py
   ```
2. Build FAISS index & seed exemplars (Phase 8):
   ```bash
   python ml/scripts/build_faiss_index.py
   ```
3. Fine-tune LoRA adapter (Phase 9, GPU recommended):
   ```bash
   python ml/training/train_lora.py
   ```
4. Run offline evaluation (Phase 10):
   ```bash
   python ml/evaluation/evaluate_models.py
   ```
