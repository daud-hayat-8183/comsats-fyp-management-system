# Local Development Setup Guide

## 1. Prerequisites

Verified on Windows 11 with:
- **Python** `3.12+` (verified on `3.14.8`)
- **Node.js** `20+` (verified on `v24.21.0`) and **npm** `10+` (`11.19.0`)
- **Git** `2.40+`
- Isolated **Neon PostgreSQL 16/18** branches for `development` and `test` (NEVER connect local dev to production)

> **Windows App Control Note:** On Windows environments where `.venv\Scripts\*.exe` entry-point shims are blocked by Application Control, invoke Python CLI tools via `apps\api\.venv\Scripts\python.exe -m <module>` (e.g., `-m alembic`, `-m pytest`, `-m ruff`, `-m uvicorn`).

---

## 2. Environment Bootstrap

1. Copy `.env.example` to `.env` at the repository root (`.env` is strictly gitignored).
2. Populate private connection URLs (`DATABASE_POOLED_URL`, `DATABASE_DIRECT_URL`, `TEST_DATABASE_URL`, `TEST_DATABASE_DIRECT_URL`), generated Ed25519 JWT keys, `AUTH_COOKIE_SECRET`, and optional `GEMINI_API_KEY`.
3. Never commit `.env` or paste secrets into documentation, logs, or chat transcripts.

---

## 3. Backend Setup, Verification, Migration & Synthetic Seeding

```powershell
# Create & populate virtual environment (if not already present)
python -m venv apps\api\.venv
apps\api\.venv\Scripts\python.exe -m pip install -e "apps\api[dev]"

# Verify Neon branch isolation & TLS before running migrations
$env:APP_ENV = "development"
Push-Location apps\api
.\.venv\Scripts\python.exe scripts\verify_db_branch.py

# Run all 13 Alembic migrations against DEV direct endpoint (fyp_migrator)
.\.venv\Scripts\python.exe -m alembic upgrade head

# Seed 100% synthetic demonstration data (uses restricted fyp_app pooled role)
.\.venv\Scripts\python.exe seeds\seed_dev_data.py
Pop-Location
```

### Synthetic Demonstration Accounts (Local DEV Only — NEVER for Production)

All seeded accounts use domain `@demo.comsats.local` and the synthetic local password `DemoUser#2026!`:
- **FYP Coordinator:** `coordinator@demo.comsats.local`
- **HoD / Capstone Committee:** `hod@demo.comsats.local`
- **Technical Administrator:** `admin@demo.comsats.local`
- **Supervisor + Faculty Evaluator:** `supervisor1@demo.comsats.local`
- **Supervisor (Group 2 only):** `supervisor2@demo.comsats.local`
- **Faculty Evaluator:** `evaluator1@demo.comsats.local`
- **Industry Partner:** `industry1@demo.comsats.local`
- **Industry Evaluator:** `industry.eval@demo.comsats.local`
- **Students (Group 1):** `student1@demo.comsats.local`, `student2@demo.comsats.local`, `student3@demo.comsats.local`
- **Students (Group 2):** `student4@demo.comsats.local`, `student5@demo.comsats.local`
- **Unassigned Student:** `student6@demo.comsats.local`

---

## 4. Starting the Local Application Stack

### Terminal 1 — FastAPI Backend (`http://127.0.0.1:8000`)
```powershell
$env:APP_ENV = "development"
$env:FEATURE_RAG_ENABLED = "true"
Push-Location apps\api
.\.venv\Scripts\python.exe scripts\run_dev_api.py
```

### Terminal 2 — Next.js Frontend (`http://127.0.0.1:3000`)
```powershell
$env:API_INTERNAL_ORIGIN = "http://127.0.0.1:8000"
Push-Location apps\web
npm install
npm run build
npm run start -- -H 127.0.0.1 -p 3000
```

### Terminal 3 (Optional) — Local Durable PostgreSQL Background Worker
```powershell
$env:APP_ENV = "development"
Push-Location apps\api
# Drain one bounded batch and exit:
.\.venv\Scripts\python.exe -m app.workers.runner --once
# Or poll continuously locally:
.\.venv\Scripts\python.exe -m app.workers.runner --poll-sec 5
```

---

## 5. Running the Full Test Suites

```powershell
# Backend Unit + Live Neon TEST PostgreSQL + FastAPI Security Tests (27 tests)
$env:APP_ENV = "test"
Push-Location apps\api
.\.venv\Scripts\python.exe -m pytest -v
Pop-Location

# Frontend Typecheck, Build & Live Headless Chrome E2E Suite
Push-Location apps\web
npm run typecheck
npm run build
npm run test:e2e
Pop-Location
```
