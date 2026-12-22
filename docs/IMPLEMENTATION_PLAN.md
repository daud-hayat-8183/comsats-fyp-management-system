# COMSATS University Islamabad — FYP Management System
## Revised Architecture Analysis & Implementation Plan (Revision 2)

- **Document Status:** Revised Planning Baseline — Awaiting Final Approval Before Phase 1 Implementation (Planning Mode Only — No Application Code, Packages, Migrations, Neon Changes, or Deployments Executed)
- **Target Program:** BS Business Data Analytics (BBD), Department of Management Sciences (DMS), COMSATS University Islamabad
- **Companion Planning Documents:**
  - [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md) — Complete 11-document inventory, SHA-256 duplicate audit, FR-A1..L5 & Handbook/NFR traceability
  - [ACADEMIC_RULES_REGISTER.md](ACADEMIC_RULES_REGISTER.md) — Confirmed rules with exact citations, 10 cross-document contradictions, and 10 coordinator confirmation questions
  - [SCHEMA_CHANGE_REGISTER.md](SCHEMA_CHANGE_REGISTER.md) — `scopes`/`document_submissions` cardinality audit, all 13 additive physical schema changes, partial uniques, locks, and Psycopg 3 + Neon specs
  - [SECURITY_TEST_PLAN.md](SECURITY_TEST_PLAN.md) — Acceptance tests for DB constraints, concurrency, auth/RBAC/IDOR, file quarantine, SQLi/CSRF, and all 15 ERD V4 boundary scenarios

> **Workspace Organization Note:** All 11 official COMSATS `.docx` documents and 3 ERD V4 files were read in full (every paragraph, table, rubric, textbox, header, footer, and footnote). At present they sit in the repository root (`D:\COMSATS-FYP-Management-System\`) rather than inside `docs/university-requirements/` and `docs/erd/`. Because we remain strictly in planning mode, no files were moved; relocating them cleanly is included as Step 1 of Phase 1 housekeeping.

---

## Table of Contents

- [1. Mandatory Technology Stack & Compatibility Verification](#1-mandatory-technology-stack--compatibility-verification)
- [2. Zero-Cost Demonstration Architecture vs. Production Readiness](#2-zero-cost-demonstration-architecture-vs-production-readiness)
- [3. Provider-Agnostic Private Document Storage & Malware Quarantine](#3-provider-agnostic-private-document-storage--malware-quarantine)
- [4. Summary of Official Document Audit & Academic Policy Governance](#4-summary-of-official-document-audit--academic-policy-governance)
- [5. Database Schema, Migrations & Physical Safeguards](#5-database-schema-migrations--physical-safeguards)
- [6. Proposed Monorepo Directory Structure](#6-proposed-monorepo-directory-structure)
- [7. Separate Environments, Credentials & Non-Owner DB Role Strategy](#7-separate-environments-credentials--non-owner-db-role-strategy)
- [8. Authentication & Authorization Architecture](#8-authentication--authorization-architecture)
- [9. Role-Permission Matrix](#9-role-permission-matrix)
- [10. AI Proposal Similarity & Feature-Flagged RAG Governance](#10-ai-proposal-similarity--feature-flagged-rag-governance)
- [11. Phased Delivery Overview (Phases 1–8)](#11-phased-delivery-overview-phases-18)
- [12. Decision Status Register (DEC-01 through DEC-16)](#12-decision-status-register-dec-01-through-dec-16)
- [13. Detailed Phase 1 Implementation Plan](#13-detailed-phase-1-implementation-plan)

---

## 1. Mandatory Technology Stack & Compatibility Verification

**Prohibited platforms:** Supabase, Firebase, and MongoDB remain strictly prohibited across database, authentication, storage, and notifications.

| Layer | Mandatory Choice | Verification Status & Implementation Requirements |
|---|---|---|
| **Frontend** | **Next.js (App Router) + TypeScript + Tailwind CSS** | **Verified Compatible.** Presentation layer only — **never** connects to PostgreSQL, **never** holds DB/Gemini/S3 secrets. Consumes generated OpenAPI TypeScript client from FastAPI. Tailwind CSS handles responsive laptop/mobile layouts and RTL/Urdu typography (`Noto Nastaliq Urdu` / `Noto Naskh Arabic`). |
| **Backend API** | **Python 3.12+ FastAPI + Pydantic v2** | **Verified Compatible.** Single server-side authority for authentication, RBAC + ABAC authorization, transactions, validation, file authorization, audit logging, and Gemini orchestration. Strict `extra="forbid"` schemas prevent mass assignment. |
| **ORM & Migrations** | **SQLAlchemy 2.0 (Async) + Alembic** | **Verified Compatible.** Parameterized queries exclusively. Alembic runs sync/direct migrations against Neon Direct URL. |
| **PostgreSQL Driver** | **Psycopg 3 (`psycopg[binary]>=3.2`)** | **Verified Compatible — With 3 Mandatory Guards:**<br>1. **Neon PgBouncer (`-pooler`):** Set `connect_args={"prepare_threshold": None}` and `poolclass=NullPool` on the pooled runtime engine (do **NOT** use `asyncpg`'s `statement_cache_size=0`).<br>2. **Windows Local Dev:** Psycopg 3 async requires `asyncio.WindowsSelectorEventLoopPolicy()` on Windows (`ProactorEventLoop` fails). Enforced in API startup & `pytest` `conftest.py`.<br>3. **`pgvector`:** Register vector codec via `pgvector.psycopg.register_vector_async` + `pgvector.sqlalchemy.Vector`. |
| **Database** | **Standard PostgreSQL 16+ hosted on Neon** | **Verified Compatible.** Supports `pgcrypto`, `pgvector`, and `btree_gist` natively, plus isolated `dev` / `test` / `prod` branches and separate non-owner runtime DB roles. |
| **Object Storage** | **Neon S3-Compatible Object Storage** *(behind `ObjectStorageProvider`)* | **Verified Compatible & \$0 Free Tier.** Generally Available (GA), private buckets, `boto3` S3 API + presigned GET/PUT URLs, 5 GB storage + 5 GB transfer free, branches alongside Neon DB branches. Abstracted for future R2/AWS S3/MinIO migration. |
| **Vector Search** | **`pgvector` on Neon PostgreSQL** | **Verified Compatible.** Provisional 1536-dim vectors with partial expression HNSW cosine index (`WHERE dimensions = 1536 AND model_id = ...`), well within `pgvector`'s 2,000-dim `vector` HNSW limit. |
| **AI Integration** | **Gemini API (`google-genai` Python SDK)** | **Verified Compatible.** `gemini-embedding-001` officially supports `output_dimensionality=1536` (range 128–3072); requires **mandatory server-side L2 normalization** when truncated from 3072 to 1536. Wrapped behind `EmbeddingProvider` with offline deterministic mock for CI/tests. |
| **Deployment (Later)** | **Render (Free Tier for Demo) + Private GitHub Repo** | **Verified Compatible with Zero-Cost Job Queue Revision (Section 2).** No paid Render Background Worker required during demo. |

---

## 2. Zero-Cost Demonstration Architecture vs. Production Readiness

**Operating Cost Target for University Demonstration:** **\$0 additional cost.** No paid services, upgraded subscriptions, or paid Render background workers are introduced.

### 2.1 Durable PostgreSQL Job Queue (Replaces Dedicated Paid Render Worker)

Instead of requiring a continuously running paid Render Background Worker, all asynchronous workloads (malware scanning, proposal embedding generation, Word/PDF feedback rendering, feedback email dispatch, ZIP/import jobs) use durable PostgreSQL tables (`background_jobs` and `document_processing_jobs` — see `SCHEMA_CHANGE_REGISTER.md` `SCR-07`):

- **Claiming:** Atomic `SELECT ... FROM ... WHERE status IN ('queued', 'retry_scheduled') AND next_run_at <= now() FOR UPDATE SKIP LOCKED LIMIT :batch`.
- **Job Leases & Crash Recovery:** Claimed jobs record `locked_by` and `lease_expires_at = now() + interval '5 minutes'`. A lease-reaper step reclaims stale jobs whose `lease_expires_at < now()` and re-schedules them.
- **Retry & Dead-Letter Policy:** Exponential backoff (`next_run_at`), bounded `max_attempts` (default `5`), idempotency via `UNIQUE(idempotency_key)`, sanitized `last_error_code` / `error_summary`, and terminal `dead_letter` status with coordinator inspection/retry.
- **Execution Modes:**
  1. **Local Development & Live Demo CLI Worker:** `python -m app.workers.runner` runs continuously on the developer/demo machine against the Neon `dev` branch.
  2. **Render Free-Tier Bounded Demo Processing Mode (`WORKER_MODE=bounded_inline`):** On Render Free Web Service (no dedicated worker), jobs are still written durably to PostgreSQL first; a bounded in-process background task (or authenticated coordinator/cron-triggered `POST /api/v1/internal/jobs/drain` endpoint with strict concurrency cap `= 1` and max runtime `<= 20s` per batch) drains pending jobs using the exact same PostgreSQL lease & `SKIP LOCKED` semantics.
  3. **Future Production Scale-Up (`WORKER_MODE=dedicated`):** Deploying the exact same `python -m app.workers.runner` as a dedicated continuous Render Background Worker requires **zero code changes**.

### 2.2 Explicit Boundary: University Demonstration vs. Production Readiness

| Capability | Free-Tier University Demonstration (\$0) | Institutional Production Readiness (Future Upgrade) |
|---|---|---|
| **Web & API Hosting (Render)** | Render Free Web Services (spins down after ~15 min idle; cold start 30–60s on first request after idle) | Always-on Render Standard/Pro instances; zero cold starts; meets `< 3s` SLA continuously |
| **Async Job Processing** | Local CLI worker (`python -m app.workers.runner`) + Render Free bounded lease-locked drain | Dedicated continuous Render Background Worker (always polling `SKIP LOCKED` queue) |
| **Database (Neon PostgreSQL)** | Neon Free Plan (isolated `dev`/`test` branches, 0.5 GB storage, auto-suspend after 5 min idle) | Neon Launch/Scale with scale-to-zero disabled, extended PITR retention, tested restore drills |
| **Private Object Storage** | Neon Object Storage Free Tier (5 GB private bucket, 5 GB/mo transfer) or local MinIO in dev | Neon Object Storage paid quota or institutional AWS S3 / Cloudflare R2 with retention lifecycle & KMS |
| **Malware Scanning** | Local Docker ClamAV (`clamd`) in dev/demo; **never** silently bypasses quarantine — if scanner is offline, uploads stay quarantined (`scan_failed`) and downloads stay blocked | Dedicated continuously running ClamAV sidecar / institutional AV scanning service |
| **Email Delivery** | Mailpit (local dev) or free-tier sandboxed transactional relay (e.g., Resend free tier / Gmail app-sandbox for synthetic test addresses only) | Official COMSATS institutional SMTP relay or AWS SES/Postmark with DKIM/SPF/DMARC & verified bounce webhooks |
| **AI / Data Privacy** | Synthetic test data only; Gemini API free tier or deterministic offline mock | Written COMSATS institutional approval for cloud residency, data retention, and Gemini API processing of real proposals |

---

## 3. Provider-Agnostic Private Document Storage & Malware Quarantine

### 3.1 Storage Provider Evaluation & Selection

1. **Primary Selection — Neon S3-Compatible Object Storage (Evaluated First per Directive #3):**
   - **Pros:** Native to Neon (no extra vendor or billing account), **5 GB storage + 5 GB transfer free (\$0)**, explicit **`private` bucket** mode, standard AWS S3 API (`boto3`) with presigned GET/PUT URLs, copy-on-write branching synchronized with Neon `dev`/`test`/`prod` branches, and compute-independent serving (doesn't wake DB compute unnecessarily).
   - **Limitation to Track:** Shared 5 GB/month free egress across Postgres + Object Storage — ample for university demo; monitor egress before production rollout.
2. **Swappable Abstraction (`apps/api/app/integrations/storage/`):**
   - Abstract `ObjectStorageProvider` protocol (`put_object`, `head_object`, `copy_object`, `delete_object`, `generate_presigned_download_url`).
   - Concrete `S3CompatibleStorageProvider` (`boto3`) works identically against **Neon Object Storage**, **Cloudflare R2**, **AWS S3**, and local **MinIO** solely via environment configuration (`STORAGE_PROVIDER`, `STORAGE_ENDPOINT_URL`, `STORAGE_BUCKET`, `STORAGE_REGION`).

### 3.2 Mandatory File Security & Quarantine Lifecycle (Zero Bypass)

1. **Synchronous Pre-Storage Validation (FastAPI):** Authenticated + RBAC/ABAC authorized upload → enforce per-requirement `max_bytes` → verify true file format via **magic bytes** (not file extension or `Content-Type` header alone) → compute `sha256` → generate random UUID `storage_key` (never trust `original_name` for storage paths).
2. **Quarantine First:** Store bytes in a private quarantine prefix (`quarantine/{uuid}`), persist `stored_files` with `scan_status = 'pending'`, write upload `audit_logs` row, and enqueue a malware scan job.
3. **Malware Scanning Gate:**
   - Clean result → promote object to `clean/{uuid}`, update `scan_status = 'clean'`, `scanned_at = now()`, `scanner_engine`, and audit.
   - Infected result → retain/destroy per quarantine policy, set `scan_status = 'infected'`, `quarantine_reason`, log security alert in `audit_logs`.
   - Scanner unavailable/error → set `scan_status = 'scan_failed'` and retry with backoff.
4. **Hard Download Gate:** **No endpoint may ever issue a presigned download URL or attach a file to an evaluation unless:**
   - Caller passes server-side RBAC + ABAC record-level authorization on the owning entity, **AND**
   - `stored_files.scan_status == 'clean'`.
   - Every issued presigned URL has a short TTL (`60–120s`), forces `Content-Disposition: attachment`, and writes an access record to `audit_logs`. **Unscanned files are NEVER released as safe.**

---

## 4. Summary of Official Document Audit & Academic Policy Governance

Full details live in [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md) and [ACADEMIC_RULES_REGISTER.md](ACADEMIC_RULES_REGISTER.md). Key findings from reading all 11 official `.docx` documents completely:

- **Duplicate Audit:** All 11 `.docx` files have unique SHA-256 digests (the duplicate `FYPI-Technical_Evaluation_Rubric_FYP-I(2).docx` noted in ERD V4 Design Notes has already been removed). `Doc #9 (Pre-Job Fair SRS)` and `Doc #10 (Final Report Template v2.0)` share software-engineering example boilerplate (Cafeteria Ordering System, Highway Intersection — examples only, not FYP requirements) while differing significantly in requirements technique and report chapters.
- **Confirmed Seedable Rubrics:** Exact criteria and bands extracted verbatim for **Scope Presentation (`/15`)**, **FYP-I Technical Evaluation (`/25`, UI/UX explicitly out of scope)**, and **FYP-II Industry Expert Evaluation (`/50`, 9 criteria, CLO-1/2/3/5)**.
- **10 Documented Discrepancies & 10 Unresolved Coordinator Questions:** Including FYP-II Industrial Panel weightage contradiction (`50% of Final Grade` on rubric vs. `60% Committee × 50%` in Handbook), missing official rubrics/raw maxima (Proposal `/15`, Poster `/75`, FYP-I Report, FYP-II Progress & Final Report), missing eligibility credits/prerequisites, missing letter-grade cutoffs, Scope multi-evaluator aggregation, Annotated Reply examiner anonymity conflict, co-supervision policy, and Job Fair discretionary penalty formula.
- **Enforcement Rule:** Versioned policy/scheme tables preserve the exact version used for every historical decision and **block dependent finalization** whenever mandatory settings (`min_earned_credits`, `raw_max`, `grade_bands`) are `NULL` or unapproved.

---

## 5. Database Schema, Migrations & Physical Safeguards

Full details live in [SCHEMA_CHANGE_REGISTER.md](SCHEMA_CHANGE_REGISTER.md).

- **Logical Preservation:** All **99 ERD V4 entities** remain intact with zero arbitrary deletions, merges, or renames.
- **Cardinality Reviews Completed Against Official Docs:**
  - `scopes`: `fyp_groups 1 : 0..1 scopes` (`UNIQUE(group_id)` added as `SCR-02`) → `1 : N scope_versions`. Confirmed against Handbook Scope & Scope Form.
  - `document_submissions`: `group_document_checklist 1 : 0..1 document_submissions` (`UNIQUE(checklist_id)`) → `1 : N submission_versions`. Confirmed against FR-E1/J1/J2/J3 — retained unchanged.
- **Physical Additions (13 Documented Changes `SCR-01`..`SCR-13`):** 4 physical auth tables (`auth_credentials`, `auth_sessions`, `auth_verification_tokens`, `auth_login_events`), `background_jobs` + lease columns on `document_processing_jobs`, `scopes.group_id` UQ, `evaluations` dual partial UQs, `fyp_registrations` composite `(window_id, phase)` FK + active phase partial UQ, `updated_at`/`row_version` optimistic concurrency, `stored_files` storage/quarantine fields, functional case-insensitive UQs, `btree_gist` exclusion constraints, `CHECK` constraints, immutability & cross-table triggers, 1536-dim partial HNSW vector indexes, and non-owner DB role grants (`fyp_migrator` / `fyp_app` / `fyp_readonly`).
- **Topological Migration Order (12 Waves — Verified DAG):**
  - **Wave 0 (`0001`):** Extensions (`pgcrypto`, `vector`, `btree_gist`) & DB role grant setup
  - **Wave 1 (`0002`):** M01 Identity/RBAC (8) + Physical Auth (4) = 12 tables
  - **Wave 2 (`0003`):** `stored_files`, `audit_logs`, `background_jobs` = 3 tables
  - **Wave 3 (`0004`):** `courses`, `academic_terms`, `academic_policies`, `policy_prerequisites`, `milestone_definitions`, `grading_schemes`, `scheme_phases`, `scheme_components`, `grade_bands`, `batches`, `students`, `registration_windows` = 12 tables
  - **Wave 4 (`0005`):** `fyp_groups`, `group_members`, `supervisor_assignments`, `group_change_requests`, `change_request_approvals`, `group_resource_requests`, `academic_result_uploads`, `student_course_results`, `fyp_registrations`, `eligibility_checks` = 10 tables
  - **Wave 5 (`0006`):** `project_ideas`, `idea_reviews`, `project_idea_deliverables`, `project_idea_skills`, `project_idea_resources`, `idea_allocations`, `scopes`, `proposals`, `batch_milestones`, `group_milestones`, `panels`, `panel_members`, `group_panel_assignments`, `document_requirements`, `group_document_checklist`, `document_submissions`, `submission_versions` = 17 tables
  - **Wave 6 (`0007`):** `scope_versions`, `scope_objectives`, `scope_declarations`, `proposal_versions`, `supervisor_consents`, `document_reviews`, `document_compliance_checks`, `compliance_overrides`, `rubrics`, `rubric_criteria`, `rubric_performance_bands` = 11 tables
  - **Wave 7 (`0008`):** `evaluation_sessions`, `evaluator_exceptions`, `stage_decisions`, `milestone_overrides`, `job_fair_participations`, `evaluation_session_documents`, `evaluations`, `evaluation_scores`, `review_comments`, `revision_responses` = 10 tables
  - **Wave 8 (`0009`):** `supervisor_meetings`, `meeting_attendees`, `supervisor_progress_reports`, `student_progress_reviews`, `student_task_allocations`, `student_warnings`, `supervisor_marks`, `grade_adjustments`, `result_publications`, `student_results` = 10 tables
  - **Wave 9 (`0010`):** `similarity_rules`, `proposal_embeddings`, `similarity_check_runs`, `similarity_matches`, `similarity_overrides`, `document_processing_jobs` = 6 tables
  - **Wave 10 (`0011`):** `feedback_templates`, `stage_feedback`, `feedback_delivery_batches`, `email_delivery_logs`, `feedback_recipients`, `notifications`, `industry_messages`, `import_batches` = 8 tables
  - **Wave 11 (`0012`, Feature-Flagged / Gated):** `knowledge_documents`, `knowledge_access_rules`, `document_chunks`, `rag_query_logs`, `rag_retrieval_sources` = 5 tables
  - **Total Physical Tables:** 99 ERD V4 + 4 Physical Auth + 1 `background_jobs` = **104 physical tables**.

---

## 6. Proposed Monorepo Directory Structure

```text
COMSATS-FYP-Management-System/
├── .github/workflows/          # ci-backend.yml, ci-frontend.yml, ci-e2e.yml, security-scan.yml (gitleaks)
├── docs/
│   ├── IMPLEMENTATION_PLAN.md
│   ├── REQUIREMENTS_TRACEABILITY.md
│   ├── ACADEMIC_RULES_REGISTER.md
│   ├── SCHEMA_CHANGE_REGISTER.md
│   ├── SECURITY_TEST_PLAN.md
│   ├── erd/                    # Canonical ERD V4 DBML, Design Notes, PDF (relocated in Phase 1 Step 1)
│   └── university-requirements/# Official 11 COMSATS .docx documents (relocated in Phase 1 Step 1)
├── apps/
│   ├── web/                    # Next.js (App Router) + TypeScript + Tailwind CSS (ZERO DB access)
│   │   ├── src/app/(auth)/     # login, verify-email, reset-password, accept-invite
│   │   ├── src/app/(dashboard)/# Role-scoped layouts & domain pages
│   │   ├── src/components/     # Accessible Tailwind UI components (RTL/Urdu-safe)
│   │   ├── src/features/       # Domain feature modules
│   │   └── src/lib/            # Generated OpenAPI client, CSRF/cookie fetch helper
│   └── api/                    # FastAPI + SQLAlchemy 2.0 + Alembic + Psycopg 3
│       ├── alembic/versions/   # 0001..0012 topological migrations
│       ├── app/core/           # Settings, Argon2id/JWT/cookies, CSRF, rate limiter, error handlers, logging
│       ├── app/db/             # Psycopg 3 async engine (NullPool + prepare_threshold=None), direct migrator engine
│       ├── app/modules/        # Domain modules (auth, users, rbac, files, audit, jobs, batches, ..., rag)
│       ├── app/integrations/   # ObjectStorageProvider (Neon S3/R2/S3/MinIO), MalwareScanner, EmailProvider, EmbeddingProvider
│       ├── app/workers/        # Local CLI runner (python -m app.workers.runner) + bounded demo drainer
│       ├── seeds/              # Idempotent seeds (roles, permissions, milestone defs, confirmed rubrics)
│       └── tests/              # unit/, integration/, concurrency/, security/, boundary/
├── packages/api-client/        # Auto-generated TypeScript API client from FastAPI OpenAPI spec
├── infra/
│   ├── docker-compose.dev.yml  # Local Postgres+pgvector, MinIO, Mailpit, ClamAV for $0 local dev
│   └── render.yaml             # Render Free-Tier demo blueprint + documented production scaling comments
├── .env.example                # Placeholder variable names only (ZERO real secrets)
└── .gitignore
```

---

## 7. Separate Environments, Credentials & Non-Owner DB Role Strategy

| Environment | Database (Neon) | Object Storage | Email | AI Provider | Malware Scanner |
|---|---|---|---|---|---|
| **Development (`dev`)** | Isolated Neon `dev` branch (`fyp_app` pooled + `fyp_migrator` direct) or local Docker Postgres+pgvector | Neon `dev` branch private bucket (or local MinIO) | Mailpit (local) | Offline mock or dev Gemini key (synthetic data only) | Local Docker ClamAV |
| **Testing / CI (`test`)** | Ephemeral Neon `test` branch or CI Docker `pgvector/pgvector:pg16` (rebuilt via `alembic upgrade head`) | Local MinIO / fake S3 adapter | In-memory fake | Deterministic offline mock (zero external calls) | Deterministic EICAR test scanner |
| **Production (`prod`)** | Protected Neon `prod` branch (never touched in dev/CI) | Neon `prod` private bucket (or approved R2/S3) | Approved institutional SMTP / transactional provider | Institutional-approved Gemini key (only after sign-off) | Dedicated ClamAV service |

### Secrets & DB Role Controls
- **Zero secrets** in code, docs, terminal output, or Git; enforced by pre-commit + GitHub Actions `gitleaks`.
- **Non-owner DB runtime:** FastAPI and workers connect **exclusively** as `fyp_app` (never the Neon owner role `neondb_owner`). `fyp_migrator` is used solely by Alembic on `DATABASE_DIRECT_URL`.
- **Psycopg 3 Pooled Config:** `DATABASE_POOLED_URL` uses `postgresql+psycopg://...?sslmode=require` with `poolclass=NullPool` and `connect_args={"prepare_threshold": None}`.
- **Browser Isolation:** Only `NEXT_PUBLIC_API_BASE_URL` and `NEXT_PUBLIC_APP_ENV` are exposed to Next.js client code.

---

## 8. Authentication & Authorization Architecture

### 8.1 Authentication (Retained & Verified)
We retain the FastAPI-owned **Argon2id + HttpOnly Cookie Access JWT (15m) + DB-Backed Rotating Refresh Session (`auth_sessions`)** architecture:
- **Argon2id Password Hashing:** OWASP-compliant parameters (`argon2-cffi` / `pwdlib`), min 12-char password policy, zero password logging.
- **Secure Cookie Sessions:** Access JWT (`Ed25519`/`RS256`, 15 min) + opaque 256-bit refresh token (hashed SHA-256 in `auth_sessions`, 7-day expiry) sent strictly in `HttpOnly`, `Secure` (prod/HTTPS), `SameSite=Lax` cookies — never `localStorage`.
- **Refresh Token Rotation & Reuse Detection:** Every `/auth/refresh` rotates the refresh token inside the same `family_id`. Replay of any previously consumed token immediately revokes the entire `family_id`, forces re-login, and writes a security alert to `audit_logs`.
- **Account Recovery, Verification & Invites:** Single-use hashed tokens (`auth_verification_tokens`, 30m reset / 24h invite & verification), non-enumerating recovery responses, immediate revocation of all sessions on password change or account suspension.
- **Throttling & CSRF:** DB/IP rate limiting + progressive lockout (`auth_login_events`), plus double-submit `X-CSRF-Token` header and `Origin` verification on all cookie-authenticated state-changing requests.

### 8.2 Four-Layer Default-Deny Authorization
1. **Authentication + Active Status Check:** Rejects missing/expired tokens and any `account_status != 'active'`.
2. **Atomic RBAC Permission Check:** FastAPI `RequirePermission("...")` queries active (`revoked_at IS NULL`) grants in `user_roles → role_permissions → permissions`. Default deny on every route.
3. **Record-Level ABAC Scoping (in SQL `WHERE`):** Students see own group/registration/released own results only; supervisors see assigned groups only; evaluators see assigned panel sessions only (with hard conflict-of-interest block on own supervised groups unless active non-self-approved `evaluator_exceptions` exists); industry users see own org/ideas/messages only; technical admins cannot access/modify academic marks or publish grades.
4. **Field-Level & Release-State DTO Redaction:** Distinct Pydantic response schemas per role strip evaluator names, internal remarks (`share_with_students=false`), unreleased marks, and peer members' private individual grades server-side before serialization.

---

## 9. Role-Permission Matrix

**Legend:** `C` Create | `R` Read | `U` Update | `A` Approve/Lock/Decide | `X` Execute/Export | `—` Denied

| Capability / Domain | Student | Supervisor | Faculty Evaluator | Industry Partner | Industry Evaluator | FYP Coordinator | HoD / Committee | Technical Admin | Scope & Guardrails |
|---|---|---|---|---|---|---|---|---|---|
| **Own Profile & Sessions** | R/U | R/U | R/U | R/U | R/U | R/U | R/U | R/U | Own record only; cannot self-edit `registration_no` or `account_status` |
| **Users & Role Assignments** | — | — | — | — | — | C/R/U (academic) | R | C/R/U (support) | Tech Admin cannot grant academic/grade roles; all changes audited |
| **Batches, Policies, Schemes, Rubrics** | R (active) | R (active) | R (assigned) | — | R (assigned) | C/R/U/A | R/A | — | Immutable once active/used; new version required |
| **Transcripts, Eligibility & Registration** | C/R (own) | R (assigned) | — | — | — | R/U/A | R | — | Auto-approval blocked if `min_earned_credits` is NULL |
| **Groups, Members & Change Requests** | C/R (own) | R/A (sup step) | — | — | — | C/R/U/A | R/A | — | 2–4 members lock; post-finalization edits via change requests only |
| **Supervisor Assignment & Consent** | R (own) | A (consent) | — | — | — | C/R/U/A | R/A (unmatched) | — | DMS full-time verified only; max 4 groups row lock |
| **Project Ideas & Industry Messages** | C/R/Claim | C/R | R (approved) | C/R/U (own) | R (own org) | C/R/U/A | R | — | Industry private across companies; edit blocked post-cutoff/allocation |
| **FYP-0 Scope & Declarations** | C/R/U (draft) | R/A (consent) | R (assigned) | — | — | R/A | R/A | — | Immutable on submit; all active members declare |
| **Proposals & Similarity Search** | C/R (own), Self-search | R (assigned) | R (assigned) | — | — | R/X/A (override) | R | — | Self-search metadata-only (no members/full text); excludes own proposal |
| **Milestones, Panels & Schedules** | R (own) | R (assigned) | R (assigned) | — | R (assigned) | C/R/U/A | R | — | Conflict exception requires Coordinator; no self-approval |
| **Submissions, Turnitin & Reviews** | C/R (own) | C/R (assigned) | R (frozen docs) | R (own ideas) | R (frozen docs) | C/R/A/X | R | — | `scan_status='clean'` mandatory; Turnitin >17% blocked absent override |
| **Evaluations & Supervisor Marks** | — | C/R/U (own `/40`) | C/R/U (draft) | — | C/R/U (industrial) | R/A (lock/unlock) | R | — | Conflict blocked; sibling sheets hidden pre-release; unlock audited |
| **Progress, Meetings, Warnings, Job Fair** | R/A/C (own) | C/R/U (assigned) | — | — | — | C/R/U/A | R/A (debar/penalty) | — | Zero auto-fail; warnings & penalties require authorized workflow |
| **Result Publications & Exports** | R (own released) | R (assigned) | — | — | — | C/R/A/X | R/A | — | Derived read-only snapshots; peer private marks hidden |
| **Feedback Docs & Bulk Email** | R (released) | R (Cc released) | — | — | — | C/R/U/A/X | R | — | Preview + hold check + confirm required; anonymized evaluators |
| **Audit Logs** | — | — | — | — | — | R (scoped) | R (scoped) | R (security/sys) | Append-only; **zero** `UPDATE`/`DELETE` for any role |
| **Optional RAG (Phase 8, Flagged)** | X (ACL) | X (ACL) | X (ACL) | — | — | C/R/A/X | R | — | SQL pre-filtered ACLs; zero transcripts/grades/private proposals |

---

## 10. AI Proposal Similarity & Feature-Flagged RAG Governance

1. **Strict Capability Separation:**
   - **Proposal Similarity Checking (M09 — Core, Phase 6):** Matches submitted/draft proposals against unified live+archived proposals (`FR-B2..B5`), flags ≥ 75% inclusive, enforces 3-year reuse lock from `original_proposal_date`, requires human coordinator review for unknown dates/overrides, and returns **metadata-only** for student self-searches. **Never equated with official Turnitin plagiarism results.**
   - **Conversational RAG Assistant (M11 — Optional, Phase 8):** Separately feature-flagged (`FEATURE_RAG_ENABLED=false`), deployed only after institutional approval, over coordinator-curated `knowledge_documents` with mandatory SQL pre-retrieval `knowledge_access_rules` filtering, source citations (`rag_retrieval_sources`), and prompt-injection isolation (read-only LLM, zero tool writes).
2. **Embedding Specification (Provisionally Approved):**
   - Model: `gemini-embedding-001` with `output_dimensionality=1536` (verified officially supported: range `128–3072`, recommended `768`/`1536`/`3072`).
   - **Mandatory Normalization:** Server-side L2 normalization (`v / ||v||_2`) applied before storing truncated 1536-dim vectors so cosine distance in `pgvector` is exact.
   - **Model Provenance:** Store `(model_id, model_version, dimensions, content_hash)` on every row; similarity queries strictly filter on identical `(model_id, model_version, dimensions)` so incompatible embeddings are never compared.
3. **Institutional Data-Transfer Guard:** **No genuine student proposals, transcripts, or university-confidential documents** may be sent to external Gemini APIs without explicit written COMSATS approval (`DEC-15`). Development and CI use synthetic data and/or offline deterministic mock embeddings.

---

## 11. Phased Delivery Overview (Phases 1–8)

*(Detailed testing & acceptance criteria for every phase are governed by [SECURITY_TEST_PLAN.md](SECURITY_TEST_PLAN.md).)*

- **Phase 1 (Detailed in Section 13):** Monorepo scaffold, doc relocation, Waves 0–2 migrations (`0001`–`0003`), Psycopg 3 + Neon non-owner roles, Argon2id/cookie auth + refresh rotation, RBAC core, append-only `audit_logs`, Neon S3 private storage + malware quarantine, durable PostgreSQL job queue + local worker & bounded demo drain, Next.js + Tailwind auth/admin shell.
- **Phase 2:** Waves 3–4 (`0004`–`0005`), batches, terms, versioned policies, courses, registration windows, transcript verification, derived credit-hour eligibility engine, group formation (2–4 cap), DMS supervisor assignment (4-group cap), change requests & multi-party approvals, idempotent Excel/CSV bulk imports (`FR-A1..A6`, `FR-L1..L4`).
- **Phase 3:** Waves 5–6 (`0006`–`0007`), industry organizations/reps, multi-role project ideas, transactional exclusive claims, private industry messaging, FYP-0 structured scopes (`~500` words, 2–4 objectives, declarations, supervisor consents), milestones & overrides, document checklists, immutable submission versions, reviews, handbook & Turnitin (>17%) compliance (`FR-B1`, `FR-E1..E3`, `FR-G1..G2`, `FR-I1..I4`, `FR-J1..J3`, `FR-K1`, `FR-L5`).
- **Phase 4:** Wave 7 (`0008`), versioned rubrics (seeded Scope `/15`, Technical `/25`, Industry `/50`), panels, conflict-of-interest hard block & coordinator exceptions, evaluation sessions & frozen session documents, group & individual scoring sheets (including mobile poster `/75` with draft recovery), lock/audited unlock, committee stage decisions, FYP-I/II progression gates, Annotated Reply revision workflow (`FR-C1..C7/C9/C11`, `FR-F1..F2`, `FR-I5`, `FR-K1..K2`).
- **Phase 5:** Wave 8 (`0009`), supervision meetings & attendance logs, dated group progress reports (`45%`/`2` iterations alerts), monthly individual progress reviews, task allocations, formal warnings (no auto-fail), optional resource requests, Job Fair readiness (`80%`) & discretionary penalties, individual supervisor marks (`/40`), `numeric(12,6)` grading engine, versioned result publications (pending vs closure zeros), Excel/PDF exports (`FR-C8/C10`, `FR-D1..D4`, Handbook extras).
- **Phase 6:** Wave 9 (`0010`), `pgvector` 1536-dim HNSW proposal embeddings, Gemini/mock `EmbeddingProvider`, formal & student metadata-only similarity checks (`≥75%`, 3-year lock from `original_proposal_date`), legacy archive import, coordinator overrides (`FR-B2..B5`).
- **Phase 7:** Wave 10 (`0011`), versioned safe templates, Urdu-capable `.docx`/`.pdf` anonymized group feedback generator, preview/hold/approve gate, frozen delivery batches, email retry/webhook logs, mail-merge CSV export, in-app notifications, full E2E + concurrency + performance (`<3s` / `<2s`) + backup/restore drill (`FR-G3`, `FR-H1`).
- **Phase 8 *(Gated on `DEC-15`)*:** Wave 11 (`0012`), feature-flagged RAG assistant with SQL pre-filtered ACLs, citations, and prompt-injection tests.

---

## 12. Decision Status Register (`DEC-01` through `DEC-16`)

| ID | Topic | Current Status | Resolution / Next Action |
|---|---|---|---|
| **DEC-01** | Official 11 `.docx` university documents & ERD V4 files | **Partially Resolved (Pending Relocation)** | All 11 `.docx` files and 3 ERD V4 files are present in repo root and have been completely read & verified. Moving them into `docs/university-requirements/` and `docs/erd/` is Step 1 of Phase 1. |
| **DEC-02** | Release 1 scope (Phases 1–7 core vs. Phase 8 Optional RAG) | **Approved** | Core FYP lifecycle (Phases 1–7) proceeds in order; RAG (Phase 8) remains strictly separate and feature-flagged. |
| **DEC-03** | Eligibility: min earned credits, prerequisite courses, passing grades | **Awaiting Coordinator Confirmation** | Confirmed absent from all 11 `.docx` files (`ACADEMIC_RULES_REGISTER.md` `Q-01`). System keeps `min_earned_credits = NULL` and blocks auto-approval until configured. |
| **DEC-04** | Missing rubrics & raw maxima (Proposal `/15`, Poster `/75`, FYP-I Report, FYP-II Progress/Report) + band score gaps | **Awaiting Coordinator Confirmation** | Confirmed absent/gapped in official docs (`Q-02`, `DISC-04`, `DISC-06`, `DISC-10`). Seed confirmed Scope/Technical/Industry rubrics; block finalization where `raw_max IS NULL`. |
| **DEC-05** | FYP-II grading formula reconciliation (`50% of Final Grade` vs `60/40` split) | **Awaiting Coordinator Confirmation** | Exact verbatim contradiction verified between `FYP-II-Industry Expert Evaluation Rubric.docx` and `FYP Handbook V2.1` (`DISC-01`, `Q-03`). Block FYP-II publication until approved. |
| **DEC-06** | Official COMSATS letter-grade cutoffs (`grade_bands`), pass cutoff & rounding | **Awaiting Coordinator Confirmation** | Confirmed absent from all 11 `.docx` files (`Q-04`). Block official grade publication until approved `grade_bands` exist. |
| **DEC-07** | Scope multi-evaluator aggregation, non-credit status & Annotated Reply examiner anonymity | **Partially Resolved by University Docs / Confirmation Pending** | Handbook & Scope Rubric unambiguously confirm non-credit binary Accepted/Rejected (`DISC-02`). Multi-evaluator aggregation & Annotated Reply examiner-name suppression (`DISC-03`, `Q-05`) await coordinator confirmation. |
| **DEC-08** | Mixed group/individual override aggregation order, min evaluators/stage & attempt supersession | **Awaiting Coordinator Confirmation** | Configurable per stage; exact mixed-sheet order & minimum counts (`Q-06`) await confirmation before Phase 5 finalization. |
| **DEC-09** | Co-supervision permission, capacity counting & mark aggregation | **Awaiting Coordinator Confirmation** | Templates mention optional Co-Supervisor while Handbook defines single DMS supervisor (`DISC-08`, `Q-07`). Default primary-only until confirmed. |
| **DEC-10** | Job Fair absence penalty formula (up to 35%), late "F" conversion & repeated-term rules | **Awaiting Coordinator Confirmation** | Discretionary up to 35% confirmed by Handbook; exact formula, authority & retake rules (`Q-08`) await confirmation. Zero automatic penalties. |
| **DEC-11** | Physical schema additions (`auth_*`, `scopes` UQ, `evaluations` dual partial UQ, `fyp_registrations` phase FK, `row_version`, `stored_files` quarantine, `background_jobs`) | **Conditionally Approved (Revised)** | Fully documented with justifications in `SCHEMA_CHANGE_REGISTER.md` (`SCR-01`..`SCR-13`); zero logical entities deleted/merged/renamed. Ready for final Phase 1 sign-off. |
| **DEC-12** | `document_submissions` (M06) and `scopes` (M04) cardinalities | **Resolved by University Documentation** | Both cardinalities verified directly against Handbook + Website Req (`SCHEMA_CHANGE_REGISTER.md` §1): keep `document_submissions` 1:0..1 unchanged and add `UNIQUE(group_id)` on `scopes`. |
| **DEC-13** | Private Object Storage & Transactional Email Provider (Zero-Cost) | **Revised** | Primary private storage revised to **Neon S3-Compatible Object Storage** (5 GB free, private buckets, `boto3` abstraction swappable to R2/S3/MinIO). Email uses Mailpit locally / free sandboxed relay for demo; institutional SMTP/SES for production. |
| **DEC-14** | `pgvector` Embedding Model (`gemini-embedding-001`) & 1536-dim vectors + 75% calibration | **Provisionally Approved (Verified)** | `gemini-embedding-001` verified to support `output_dimensionality=1536` with mandatory server-side L2 normalization. Threshold calibration (`Q-09`) scheduled before live Phase 6 enforcement. |
| **DEC-15** | Institutional Cloud Residency, Data Retention, External Gemini Transfer & Optional RAG | **Awaiting Institutional Confirmation** | Synthetic data only in dev/demo; real student/university data strictly blocked from external AI APIs until written COMSATS approval (`Q-10`). `FEATURE_RAG_ENABLED=false`. |
| **DEC-16** | Institutional Email Domain Allowlist & Privileged MFA | **Awaiting Confirmation** | Recommend institutional domain allowlist for internal onboarding (`@comsats.edu.pk` / campus student domains) + optional TOTP MFA for Coordinator/HoD/Admin (fields provisioned in `auth_credentials`). |

---

## 13. Detailed Phase 1 Implementation Plan

**Phase 1 Goal:** Deliver the secure, zero-cost foundational platform — monorepo, verified Neon PostgreSQL + Psycopg 3 dual-role database layer (Waves 0–2), authentication with Argon2id & rotating refresh sessions, default-deny RBAC, immutable `audit_logs`, provider-agnostic Neon S3 private storage with malware quarantine, durable PostgreSQL job queue (CLI worker + bounded demo drain), Next.js + Tailwind CSS auth/admin UI, and full automated Phase 1 security/migration tests.

### 13.1 Exact Execution Order

1. **Step 1.1 — Repository Organization & Monorepo Bootstrap**
   - Relocate the 11 `.docx` files to `docs/university-requirements/` and the 3 ERD V4 files to `docs/erd/` (preserving exact filenames and SHA-256 checksums).
   - Scaffold `apps/api` (FastAPI, SQLAlchemy 2.0, Alembic, `psycopg[binary]`, `pgvector`, `pydantic-settings`, `argon2-cffi`, `boto3`, `python-magic`/`filetype`, `pytest`), `apps/web` (Next.js App Router, TypeScript, Tailwind CSS, `vitest`), `infra/docker-compose.dev.yml` (Postgres+pgvector, MinIO, Mailpit, ClamAV), `.env.example`, `.gitignore`, and GitHub Actions CI + `gitleaks`.
2. **Step 1.2 — Database Engine, Neon Roles & Alembic Migrations (Waves 0–2)**
   - Configure Psycopg 3 dual-engine setup (`DATABASE_DIRECT_URL` for Alembic `fyp_migrator`; `DATABASE_POOLED_URL` with `NullPool` + `prepare_threshold=None` for runtime `fyp_app`; Windows `WindowsSelectorEventLoopPolicy` guard).
   - Author reversible Alembic migrations:
     - `0001_extensions_and_roles`: `pgcrypto`, `vector`, `btree_gist`, role privilege helper.
     - `0002_core_identity_and_auth`: 8 M01 tables + 4 `auth_*` tables, case-insensitive email UQ, partial active `user_roles` UQ, `CHECK` constraints, `updated_at`/`row_version`.
     - `0003_storage_audit_and_jobs`: `stored_files` (with storage/quarantine columns), `audit_logs` (with `BEFORE UPDATE OR DELETE` immutability trigger + `fyp_app` `INSERT, SELECT`-only grant), `background_jobs` (with `SKIP LOCKED` lease/retry/idempotency columns).
   - Create idempotent seed script for the 8 stable `roles` and Phase 1 atomic `permissions` + `role_permissions`.
3. **Step 1.3 — Core Security Middleware, Audit Service & Durable Job Queue**
   - Structured JSON logging with secret/PII scrubbing, `correlation_id` middleware, RFC 7807 safe error handlers, security headers, CORS allowlist, double-submit CSRF middleware, and DB-backed rate limiter.
   - `AuditService` writing sanitized `old_value`/`new_value`/`reason`/`correlation_id` inside the caller's DB transaction.
   - `JobQueueService` (`enqueue` with idempotency, `claim_batch` via `SKIP LOCKED` + lease, exponential backoff retry, stale-lease reaper, `dead_letter`) + CLI entrypoint `python -m app.workers.runner` + bounded demo drainer (`WORKER_MODE=bounded_inline`).
4. **Step 1.4 — Authentication & User/RBAC Management API**
   - Endpoints: `POST /auth/login`, `POST /auth/refresh` (with rotation & reuse detection), `POST /auth/logout`, `POST /auth/logout-all`, `GET /auth/me`, `POST /auth/verify-email`, `POST /auth/forgot-password`, `POST /auth/reset-password`, `POST /auth/accept-invite`.
   - `RequirePermission` FastAPI dependency + Coordinator/Admin user & role-grant endpoints (enforcing Technical Admin vs. Coordinator boundary) + read-only scoped `GET /audit-logs`.
5. **Step 1.5 — Provider-Agnostic Private Object Storage & Malware Quarantine Pipeline**
   - Implement `ObjectStorageProvider` + `S3CompatibleStorageProvider` (supporting Neon Object Storage, MinIO, R2, AWS S3 via env vars).
   - Implement `MalwareScanner` adapter (`ClamAVScanner` for local Docker/production + `TestEICARScanner` strictly restricted to `APP_ENV=test` — never silently approving unscanned files).
   - Endpoints: authenticated upload (magic-byte + size + SHA-256 → quarantine prefix → enqueue scan job), scan status endpoint, and authorized short-lived presigned download endpoint (hard-blocked unless `scan_status == 'clean'` and caller passes record-level authz; audited).
6. **Step 1.6 — Frontend Foundation (Next.js + TypeScript + Tailwind CSS)**
   - Generate typed OpenAPI client into `packages/api-client`.
   - Build responsive, accessible Tailwind UI screens: Login, Password Reset, Email Verification / Industry Invite Acceptance, Authenticated Role-Aware Dashboard Shell (with Urdu font test badge), Coordinator/Admin User & Role Management, Private File Upload/Quarantine Status Demo Console, and Audit Log Viewer.
7. **Step 1.7 — Phase 1 Verification Suite**
   - Execute full T1–T4 test suites (migration upgrade/rollback, `fyp_app` non-owner DB privilege & `audit_logs` immutability tests, Argon2id & refresh replay revocation, CSRF & rate-limiting, RBAC/IDOR negative tests, magic-byte & EICAR quarantine tests, `SKIP LOCKED` job concurrency/lease recovery tests, and `gitleaks` scan).

### 13.2 Phase 1 Concrete Deliverables

- Organized monorepo with `apps/api`, `apps/web`, `packages/api-client`, `infra/docker-compose.dev.yml`, `.env.example`, and CI workflows.
- Alembic revisions `0001`, `0002`, `0003` (15 physical tables + extensions + triggers + `fyp_app` restricted grants) + idempotent role/permission seeds.
- Complete FastAPI Auth, RBAC, User/Faculty/Industry Profile, Private Storage/Quarantine, Audit Log, and PostgreSQL Job Queue modules + `python -m app.workers.runner`.
- Next.js + Tailwind CSS Auth & Admin/Audit UI consuming the generated OpenAPI client (zero DB connections).
- Automated `pytest` + `vitest` test suite covering all Phase 1 items in [SECURITY_TEST_PLAN.md](SECURITY_TEST_PLAN.md).

### 13.3 Phase 1 Acceptance Criteria (Mandatory Exit Gate Before Phase 2)

1. **Migration & Driver Gate:** `alembic upgrade head` → `alembic downgrade base` → `alembic upgrade head` succeeds cleanly on empty PostgreSQL 16 + `pgvector` via Psycopg 3 Direct URL; runtime API connects exclusively via `fyp_app` role on Pooled URL (`NullPool`, `prepare_threshold=None`) with zero prepared-statement errors.
2. **Non-Owner & Audit Immutability Gate (`DB-02`):** `fyp_app` cannot execute DDL (`CREATE/ALTER/DROP`) and PostgreSQL rejects `UPDATE`/`DELETE`/`TRUNCATE` on `audit_logs` via both role privileges and trigger.
3. **Auth & Session Security Gate (`SEC-AUTH-01..06`):** Passwords stored as `$argon2id$`; access & refresh tokens delivered via `HttpOnly`/`SameSite` cookies; replaying a rotated refresh token revokes the entire session family and writes an audit alert; inactive/suspended accounts immediately lose access; CSRF missing/mismatched requests return `403`; brute-force login attempts trigger throttling/lockout.
4. **RBAC Boundary Gate (`SEC-AUTHZ-08..09`):** Default-deny confirmed across all endpoints; Technical Admin cannot self-grant `fyp_coordinator` or access academic-only endpoints; Pydantic `extra="forbid"` rejects mass-assignment fields (`422`).
5. **Private Storage & Quarantine Gate (`SEC-FILE-01..04`):** Spoofed MIME/extension uploads rejected by magic bytes; oversized uploads rejected (`413`); EICAR test payload quarantined (`scan_status='infected'`) and download denied; any file with `scan_status IN ('pending', 'scan_failed', 'infected')` is **strictly blocked from download**; clean files issue short-lived presigned URLs only after server-side authz and write an `audit_logs` entry.
6. **Zero-Cost Job Queue Gate (`DB-10`):** Two concurrent workers claim jobs with zero duplicate execution (`SKIP LOCKED`); simulated crashed worker's expired lease is reclaimed and retried; exhausted jobs transition to `dead_letter`; both CLI worker and bounded demo drain succeed at **\$0** operating cost.
7. **Zero-Secrets Gate:** `gitleaks` passes with zero findings; zero real credentials in repository, logs, or frontend bundle.

---

*Remaining strictly in planning mode. Awaiting your explicit approval of these five planning documents and the Phase 1 implementation plan before creating any application code, installing packages, or touching Neon `dev`.*
