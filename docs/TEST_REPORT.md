# Automated Verification & Test Report

All results below are **actual observed outputs** from commands executed in this workspace against live Neon PostgreSQL 18.7 (`<TEST_NEON_BRANCH>` TEST branch and `<DEV_NEON_BRANCH>` DEV branch) and live Chrome headless rendering. Zero tests were fabricated or substituted with SQLite.

---

## 1. Backend Unit, Live PostgreSQL Integration & FastAPI Security Suite

**Environment:** `APP_ENV=test` against isolated Neon TEST branch (`<TEST_NEON_BRANCH>`)

| Suite | Command | Result | Coverage Highlights |
|---|---|---|---|
| **Static Linting (`ruff`)** | `apps\api\.venv\Scripts\python.exe -m ruff check app` | **PASSED (0 errors)** | Style, bugbear, security (`S`), imports across all 10 backend modules |
| **OpenAPI Schema Verification** | `app.openapi()` export to `apps/api/openapi.json` | **PASSED** | **100 routes**, **70 schemas** generated cleanly |
| **Unit & Config Parity (`tests/unit/`)** | `pytest tests/unit -v` | **6/6 PASSED (0 skipped)** | 104 physical tables, 231 FKs, Psycopg 3 enforcement, TLS & pooled-host safety |
| **Live PostgreSQL Integration (`tests/integration/`)** | `pytest tests/integration -v` | **16/16 PASSED (0 skipped)** | Alembic upgrade/downgrade/re-upgrade & zero drift, `audit_logs` immutability, `fyp_app` DDL/`TRUNCATE` denial, CI uniqueness, `RESTRICT` FKs, GiST exclusions, 2–4 group & ≤4 DMS supervisor triggers, dual partial UQ evaluations, policy blockers (`required_credits IS NULL`, `raw_max IS NULL`), concurrent join race, `SKIP LOCKED` jobs, `row_version` optimistic locking, `stage_feedback` hold gate |
| **Live FastAPI HTTP, Security & AI (`tests/api/`)** | `pytest tests/api -v` | **5/5 PASSED (0 skipped)** | Health/readiness/headers, login/CSRF/refresh rotation/reuse detection/logout/SQLi/mass-assignment, 8-role RBAC/ABAC/IDOR boundaries, `.exe`/spoofed-PDF/quarantine/EICAR/HMAC-download/Turnitin 17.00% vs 17.01%, formal similarity + metadata-only self-search + RAG feature-flag + SQL pre-retrieval ACL canary isolation + OWASP CSV formula neutralization |
| **Live Gemini 1536-dim Embedding Smoke Test** | Synthetic text -> `generate_embedding(..., provider='gemini')` | **PASSED** | `provider=gemini`, `model=gemini-embedding-001`, `dims=1536`, `L2_norm=1.0` |

**Backend Automated Total:** **27/27 pytest tests PASSED (0 failed, 0 skipped)** + live Gemini embedding verified.

---

## 2. Frontend Build & Live Headless Chrome E2E Verification

**Environment:** Next.js 15.5.31 (`http://127.0.0.1:3000`) -> FastAPI (`http://127.0.0.1:8000`) -> Live Neon DEV branch (`<DEV_NEON_BRANCH>`)

| Check | Command | Result | Observed Details |
|---|---|---|---|
| **TypeScript & Production Build** | `npx tsc --noEmit && npm run build` | **PASSED (0 errors)** | All **21/21** App Router routes (including `/icon.svg`) compiled & linted cleanly |
| **Live Headless Chrome E2E (`apps/web/tests/e2e.mjs`)** | `npm run test:e2e` | **19/19 PASSED (0 failed)** | Verified login redirect, Coordinator live Neon metrics & 10 routes (`/dashboard`, `/academic`, `/groups`, `/ideas`, `/proposals`, `/evaluations`, `/progress`, `/documents`, `/results`, `/admin`), live RAG query, Student nav RBAC, Student Group ABAC (`DEMO-FA23-01` only, `DEMO-FA23-02` excluded), Student metadata-only self-search, Mobile viewport (`390×844`, zero overflow), Technical Admin separation, **0 browser console/page errors**, and **0 HTTP 5xx responses**. |
