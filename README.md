# COMSATS University Islamabad — BS Business Data Analytics (BBD) FYP Management System

A production-oriented, zero-additional-cost university demonstration web application implementing the complete Final Year Project (FYP-0, FYP-I, and FYP-II) academic lifecycle for the Department of Management Sciences (DMS), COMSATS University Islamabad.

> **Status Distinction:** This system is a **complete, functional, production-oriented university demonstration** backed by live Neon PostgreSQL 18.7 (`pgvector`), FastAPI, Psycopg 3, and Next.js 15. It is **not yet an officially production-certified institutional deployment** pending institutional confirmation of unresolved academic policy parameters (`DEC-03`–`DEC-10`), institutional sign-off on external AI/email/ClamAV/S3 infrastructure, and formal penetration testing.

---

## Core Architecture & Stack

- **Frontend (`apps/web/`):** Next.js 15.5.31 (App Router) + React 19 + TypeScript + Tailwind CSS. Proxies `/api/v1/*` same-origin to FastAPI so `HttpOnly` cookies and CSRF double-submit tokens operate cleanly without exposing PostgreSQL to the browser.
- **Backend (`apps/api/`):** Python 3.14 + FastAPI + SQLAlchemy 2.0 (async) + Alembic + **Psycopg 3** (`postgresql+psycopg://`) + Pydantic v2 (`extra="forbid"`).
- **Database:** Standard PostgreSQL 18.7 hosted on **Neon** (`pgvector`, `pgcrypto`, `btree_gist`) implementing all **99 ERD V4 logical entities** across **104 physical application tables** (+ `alembic_version`), 231 foreign keys, 30 specialized/CI/partial unique indexes, 39 PostgreSQL triggers, 2 GiST exclusion constraints, and 2 `pgvector` 1536-dimensional HNSW indexes.
- **Zero Prohibited Services:** Zero Supabase, Firebase, MongoDB, Redis, Pinecone, Elasticsearch, or SQLite test substitutions.
- **AI Capabilities:** Server-side Gemini API (`gemini-embedding-001` at 1536 dims with L2 normalization) for **Proposal Semantic Similarity** (core, distinct from official Turnitin) and independently feature-flagged **Permission-Filtered RAG** (SQL pre-retrieval ACLs + source citations).
- **Storage & Background Jobs:** Provider-agnostic private S3-compatible object storage (`Neon S3` primary; private local vault fallback for `$0` dev) with strict malware quarantine (never releasing unscanned/infected files) + durable PostgreSQL `background_jobs` queue (`SKIP LOCKED`, leases, retries, dead-letter, local CLI worker + bounded drain).

---

## Quick Local Start

See [docs/LOCAL_SETUP.md](docs/LOCAL_SETUP.md) for complete setup instructions.

```powershell
# 1. Start FastAPI Backend (Windows SelectorEventLoop wrapper for Psycopg 3)
$env:APP_ENV = "development"
Push-Location apps\api
.\.venv\Scripts\python.exe scripts\run_dev_api.py

# 2. Start Next.js Portal (in second terminal)
$env:API_INTERNAL_ORIGIN = "http://127.0.0.1:8000"
Push-Location apps\web
npm run start -- -H 127.0.0.1 -p 3000
```

- **Portal URL:** `http://127.0.0.1:3000`
- **API OpenAPI Docs (dev only):** `http://127.0.0.1:8000/api/docs`

---

## Documentation Index

- [docs/LOCAL_SETUP.md](docs/LOCAL_SETUP.md) — Exact local installation, seeding, worker, and startup instructions
- [docs/ENVIRONMENT_VARIABLES.md](docs/ENVIRONMENT_VARIABLES.md) — Complete placeholder variable reference (zero secrets)
- [docs/DATABASE_GUIDE.md](docs/DATABASE_GUIDE.md) — ERD V4 mapping, 13 migrations, role separation, triggers & verification
- [docs/DATABASE_VERIFICATION_REPORT.md](docs/DATABASE_VERIFICATION_REPORT.md) — Live Neon DEV/TEST branch verification evidence
- [docs/API_GUIDE.md](docs/API_GUIDE.md) — 100 OpenAPI routes across 10 domain modules, auth, CSRF & error format
- [docs/USER_GUIDE.md](docs/USER_GUIDE.md) — All 8 official roles and academic workflows
- [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md) — Render Free Tier configuration, limitations, and separate migration procedure
- [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md) — OWASP security review, verified controls, and remaining hardening items
- [docs/TEST_REPORT.md](docs/TEST_REPORT.md) — Exact executed unit, live PostgreSQL, FastAPI security, and headless Chrome E2E test results
- [docs/FINAL_REQUIREMENTS_MATRIX.md](docs/FINAL_REQUIREMENTS_MATRIX.md) — Honest requirement-by-requirement traceability classification
- [docs/FINAL_PROJECT_REPORT.md](docs/FINAL_PROJECT_REPORT.md) — Executive project handover and manual institutional actions
