# COMSATS University Islamabad — FYP Management System
## Phase 1 Review Checkpoint Report (Database Foundation & Physical Schema)

- **Checkpoint Status:** **STOPPED FOR HUMAN APPROVAL** — Zero Neon migrations executed, zero external infrastructure provisioned, zero paid services enabled, zero frontend/auth/RAG/business endpoints built.
- **Tooling Verified on Host:** Python `3.14.8`, Node.js `v24.21.0`, npm `11.19.0`, Git `2.55.0.windows.5` (Docker & `psql` not installed locally; repository is not yet initialized with `git init`, so zero credentials or university documents are tracked by Git).
- **Backend Environment (`apps/api/.venv`):** SQLAlchemy `2.1.10`, Alembic `1.20.1`, Psycopg `3.3.10`, `pgvector`, `pydantic-settings`, `pytest`, `pytest-asyncio`, `ruff`.

---

## 1. Implemented Project Directory Structure

```text
COMSATS-FYP-Management-System/
├── .gitignore                                  # Excludes .env*, university .docx, .venv, node_modules, keys, dumps
├── .env.example                                # Safe placeholder-only environment template (ZERO real secrets)
├── docs/
│   ├── IMPLEMENTATION_PLAN.md                  # Approved architecture & phased delivery plan
│   ├── REQUIREMENTS_TRACEABILITY.md            # Complete 11-document FR/NFR traceability
│   ├── ACADEMIC_RULES_REGISTER.md              # Confirmed rules, 10 discrepancies, 10 open questions
│   ├── SCHEMA_CHANGE_REGISTER.md               # Physical schema additions & cardinality audit
│   ├── SECURITY_TEST_PLAN.md                   # Security, concurrency & 15 boundary test plan
│   ├── PHASE_1_REVIEW.md                       # This Phase 1 checkpoint report
│   ├── erd/                                    # Preserved verbatim (SHA-256 verified)
│   │   ├── COMSATS_FYP_ERD_V4.dbml
│   │   ├── COMSATS_FYP_ERD_V4_Design_Notes.md
│   │   └── COMSATS_FYP_ERD_V4.pdf
│   └── university-requirements/                # Preserved verbatim (11 .docx files, SHA-256 verified, gitignored)
├── apps/
│   ├── web/                                    # Placeholder directory only (no frontend code in Phase 1)
│   │   └── README.md
│   └── api/
│       ├── pyproject.toml                      # Phase 1 dependencies, pytest markers, ruff lint rules
│       ├── alembic.ini                         # Placeholder URL only; real Direct URL loaded from env
│       ├── alembic/
│       │   ├── env.py                          # Psycopg 3 Direct URL + non-production safety guard + offline SQL
│       │   ├── script.py.mako
│       │   └── versions/                       # 13 topological migrations: 0001..0013
│       ├── app/
│       │   ├── core/config.py                  # Pydantic Settings v2 (dev/test/direct/Gemini/storage/roles)
│       │   └── db/
│       │       ├── base.py                     # DeclarativeBase + PostgreSQL naming conventions
│       │       ├── engine.py                   # Psycopg 3 pooled (NullPool, prepare_threshold=None) & direct engines
│       │       ├── safety.py                   # Non-destructive branch/host verifier blocking prod targets
│       │       ├── triggers_sql.py             # 16 PL/pgSQL trigger functions
│       │       └── models/                     # 11 domain modules registering all 104 physical tables
│       │           ├── common.py
│       │           ├── m01_identity.py         # 8 ERD V4 + 4 physical auth tables
│       │           ├── m02_academic.py         # 11 ERD V4 tables
│       │           ├── m03_groups.py           # 7 ERD V4 tables
│       │           ├── m04_proposals.py        # 12 ERD V4 tables
│       │           ├── m05_milestones.py       # 11 ERD V4 tables
│       │           ├── m06_documents.py        # 11 ERD V4 tables
│       │           ├── m07_grading.py          # 13 ERD V4 tables
│       │           ├── m08_progress.py         # 6 ERD V4 tables
│       │           ├── m09_similarity.py       # 5 ERD V4 tables
│       │           ├── m10_feedback_audit.py   # 9 ERD V4 + 1 physical background_jobs table
│       │           ├── m11_rag.py              # 6 ERD V4 tables (gated in migration 0012)
│       │           └── __init__.py
│       ├── db/
│       │   ├── 01_create_roles.sql             # Template creating fyp_migrator, fyp_app, fyp_readonly
│       │   ├── 02_grant_privileges.sql         # Explicit REVOKE/GRANT least-privilege matrix
│       │   └── README_PRIVILEGES.md            # Privilege matrix documentation
│       ├── scripts/
│       │   └── verify_db_branch.py             # Non-destructive CLI branch/role verification script
│       └── tests/
│           ├── conftest.py                     # Psycopg 3 PostgreSQL fixtures (ZERO SQLite)
│           ├── unit/test_schema_and_config_parity.py
│           └── postgres/                       # 5 PostgreSQL integration, trigger, role & concurrency suites
├── packages/api-client/README.md               # Placeholder directory only
└── infra/                                      # Placeholder directory for future deployment blueprints
```

---

## 2. Final Physical Table Count

| Category | Count | Details |
|---|---:|---|
| **Authoritative ERD V4 Logical Entities Preserved** | **99** | 100% of M01–M11 entities and all **777** logical attributes preserved verbatim (verified by automated parity test) |
| **Authorized Physical Auth Tables (`SCR-01`)** | **4** | `auth_credentials`, `auth_sessions`, `auth_verification_tokens`, `auth_login_events` |
| **Authorized Zero-Cost Job Queue Table (`SCR-07`)** | **1** | `background_jobs` |
| **Total Application Physical Tables** | **104** | Plus Alembic's internal `alembic_version` tracking table (`105` total `CREATE TABLE` statements in offline SQL) |
| **Foreign Keys / Unique Indexes / Triggers / Exclusions / HNSW** | **231 / 30 / 39 / 2 / 2** | 231 FKs, 30 unique/partial-unique/CI indexes, 39 PostgreSQL triggers, 2 `EXCLUDE USING gist` constraints, 2 `pgvector` 1536-dim HNSW cosine indexes |

---

## 3. Mapping of All 99 Logical Entities to Physical Tables

Every ERD V4 logical entity maps **1:1** to a PostgreSQL physical table of the **exact same name**:

| ERD Domain | Logical Count | Physical Table Names (1:1 Preserved) | SQLAlchemy Module | Physical Additions in Domain |
|---|---:|---|---|---|
| **M01 Identity & Auth** | 8 | `users`, `roles`, `permissions`, `user_roles`, `role_permissions`, `faculty_profiles`, `industry_organizations`, `industry_representatives` | `app/db/models/m01_identity.py` | +4 physical auth tables (`auth_credentials`, `auth_sessions`, `auth_verification_tokens`, `auth_login_events`); `users` adds `updated_at`/`row_version` |
| **M02 Academic Eligibility** | 11 | `batches`, `academic_policies`, `students`, `courses`, `policy_prerequisites`, `academic_result_uploads`, `student_course_results`, `registration_windows`, `fyp_registrations`, `eligibility_checks`, `academic_terms` | `app/db/models/m02_academic.py` | `fyp_registrations.phase` + composite FK (`SCR-04`); `EXCLUDE USING gist` on terms/windows; `updated_at`/`row_version` on `academic_policies` & `fyp_registrations` |
| **M03 Groups & Supervision** | 7 | `fyp_groups`, `group_members`, `supervisor_assignments`, `supervisor_consents`, `group_change_requests`, `change_request_approvals`, `group_resource_requests` | `app/db/models/m03_groups.py` | `updated_at`/`row_version` on 5 mutable tables; group-size (2–4) & supervisor-cap (≤4) row-locked triggers |
| **M04 Ideas, Scope & Proposals** | 12 | `project_ideas`, `idea_reviews`, `project_idea_deliverables`, `project_idea_skills`, `project_idea_resources`, `idea_allocations`, `proposals`, `proposal_versions`, `scopes`, `scope_versions`, `scope_objectives`, `scope_declarations` | `app/db/models/m04_proposals.py` | `UNIQUE(group_id)` on `scopes` (`SCR-02`); `proposals` origin CHECK; submitted immutability & same-group triggers |
| **M05 Milestones, Panels & Decisions** | 11 | `milestone_definitions`, `batch_milestones`, `group_milestones`, `milestone_overrides`, `panels`, `panel_members`, `group_panel_assignments`, `evaluation_sessions`, `evaluator_exceptions`, `stage_decisions`, `job_fair_participations` | `app/db/models/m05_milestones.py` | `updated_at`/`row_version` on 3 mutable tables; same-batch trigger; linear `stage_decisions` supersession partial UQs |
| **M06 Documents & Revision** | 11 | `stored_files`, `document_requirements`, `group_document_checklist`, `document_submissions`, `submission_versions`, `document_reviews`, `document_compliance_checks`, `compliance_overrides`, `review_comments`, `revision_responses`, `evaluation_session_documents` | `app/db/models/m06_documents.py` | `stored_files` adds 6 private storage/quarantine fields (`SCR-06`); `document_submissions` retained 1:0..1 (`DEC-12`); `review_comments` XOR & internal visibility CHECKs; immutability triggers |
| **M07 Rubrics, Grades & Publication** | 13 | `grading_schemes`, `scheme_phases`, `scheme_components`, `grade_bands`, `rubrics`, `rubric_criteria`, `rubric_performance_bands`, `evaluations`, `evaluation_scores`, `supervisor_marks`, `grade_adjustments`, `result_publications`, `student_results` | `app/db/models/m07_grading.py` | Dual partial UQs on `evaluations` (`SCR-03`); score-bounds, lock-guard, result-publication gate & append-only `student_results` triggers |
| **M08 Progress & Attendance** | 6 | `supervisor_meetings`, `meeting_attendees`, `supervisor_progress_reports`, `student_progress_reviews`, `student_task_allocations`, `student_warnings` | `app/db/models/m08_progress.py` | Period-ordering & bounds CHECKs; query indexes |
| **M09 Proposal Similarity** | 5 | `similarity_rules`, `proposal_embeddings`, `similarity_check_runs`, `similarity_matches`, `similarity_overrides` | `app/db/models/m09_similarity.py` | 1536-dim partial expression HNSW cosine index + `vector_dims(embedding) = dimensions` CHECK (`SCR-11`) |
| **M10 Feedback, Delivery & Audit** | 9 | `feedback_templates`, `stage_feedback`, `feedback_delivery_batches`, `email_delivery_logs`, `feedback_recipients`, `notifications`, `industry_messages`, `import_batches`, `audit_logs` | `app/db/models/m10_feedback_audit.py` | +1 physical `background_jobs` table (`SCR-07`); `audit_logs` append-only trigger + DB role restriction; hold/approval release CHECK |
| **M11 Optional RAG Extension** | 6 | `knowledge_documents`, `knowledge_access_rules`, `document_chunks`, `document_processing_jobs`, `rag_query_logs`, `rag_retrieval_sources` | `app/db/models/m11_rag.py` | Lease/retry columns on `document_processing_jobs` (`SCR-07`); 1536-dim HNSW index; isolated in gated migration `0012` |

---

## 4. Migration Inventory, Execution Order & Rollback Safety

All 13 Alembic revisions verified with zero FK ordering violations via offline `alembic upgrade head --sql` (2,733 SQL lines) and `alembic downgrade head:base --sql` (397 SQL lines):

| Rev | File | Tables Created | Key DB Objects | Rollback Safety |
|---|---|---:|---|---|
| `0001` | `0001_extensions_and_db_functions.py` | 0 | Extensions `pgcrypto`, `vector`, `btree_gist` + 3 core PL/pgSQL functions | Safe on empty DB; fails if dependent vector/gist objects exist |
| `0002` | `0002_m01_identity_and_physical_auth.py` | 12 | M01 (8) + `auth_*` (4), CI email UQ, partial active `user_roles` UQ | **DESTRUCTIVE DATA LOSS** once users/credentials exist |
| `0003` | `0003_storage_audit_and_job_queue.py` | 3 | `stored_files`, `audit_logs` (append-only trigger), `background_jobs` (`SKIP LOCKED` indexes) | **DESTRUCTIVE DATA LOSS** (audit history unrecoverable) |
| `0004` | `0004_academic_and_scheme_foundations.py` | 12 | M02/M05/M07 base, `EXCLUDE USING gist` terms/windows, policy/scheme immutability triggers | **DESTRUCTIVE DATA LOSS** once cohorts/students exist |
| `0005` | `0005_groups_supervision_registrations.py` | 10 | M03 + M02 reg/eligibility, group 2–4 & supervisor ≤4 lock triggers, active-phase partial UQ | **DESTRUCTIVE DATA LOSS** once registrations/groups exist |
| `0006` | `0006_ideas_milestones_panels_docs_base.py` | 17 | M04/M05/M06 base, `scopes` UQ fix, submission immutability & same-batch triggers | **DESTRUCTIVE DATA LOSS** once ideas/docs exist |
| `0007` | `0007_versions_consents_compliance_rubrics.py` | 11 | Scope/proposal versions, consents, Turnitin compliance, rubrics, immutability triggers | **DESTRUCTIVE DATA LOSS** once versions/rubrics exist |
| `0008` | `0008_sessions_evaluations_decisions_revisions.py` | 10 | Evaluation sessions, dual partial UQ `evaluations`, score bounds & lock-guard triggers | **DESTRUCTIVE DATA LOSS** once marks/decisions exist |
| `0009` | `0009_progress_supervisor_marks_results.py` | 10 | M08 progress, `supervisor_marks`, `result_publications` policy gate, append-only `student_results` | **DESTRUCTIVE DATA LOSS** once progress/results exist |
| `0010` | `0010_proposal_similarity_pgvector.py` | 5 | M09 similarity + 1536-dim partial HNSW cosine index | **DESTRUCTIVE DATA LOSS** once similarity runs/overrides exist |
| `0011` | `0011_feedback_delivery_messaging_imports.py` | 8 | M10 feedback/email/notifications/messaging/imports + hold/confirm gates | **DESTRUCTIVE DATA LOSS** once feedback/email logs exist |
| `0012` | `0012_optional_rag_extension.py` *(Gated)* | 6 | M11 Optional RAG (6 tables + 1536-dim HNSW index) | Safe to roll back before RAG activation; **DESTRUCTIVE** after corpus ingestion |
| `0013` | `0013_role_privileges_and_hardening.py` | 0 | Explicit least-privilege `REVOKE`/`GRANT` enforcement for `fyp_app` & `fyp_readonly` | **Safe without data loss** (grants only) |

> **Deployment Flexibility for Optional RAG:** To deploy Release 1 core tables **without** M11 RAG, run `alembic upgrade 0011` followed by `apps/api/db/02_grant_privileges.sql`. When RAG is approved (`DEC-15`), run `alembic upgrade head`.

---

## 5. Database Privilege Matrix

Defined in `apps/api/db/01_create_roles.sql`, `apps/api/db/02_grant_privileges.sql`, `apps/api/db/README_PRIVILEGES.md`, and migration `0013`:

| Role | Endpoint | Owner / DDL | `audit_logs` & `student_results` | `auth_credentials` / `auth_sessions` / tokens | Historical Version Tables | Operational Tables | `alembic_version` |
|---|---|---|---|---|---|---|---|
| **`fyp_migrator`** | Neon **Direct** | **Yes** (`USAGE, CREATE`) | Owner | Owner | Owner | Owner | Owner |
| **`fyp_app`** | Neon **Pooled** | **No** (`REVOKE CREATE`) | **`SELECT, INSERT` ONLY** (NO `UPDATE`/`DELETE`/`TRUNCATE` + trigger) | `SELECT, INSERT, UPDATE` (`DELETE` tokens only) | `SELECT, INSERT, UPDATE` (**NO `DELETE`**) | `SELECT, INSERT, UPDATE` (scoped `DELETE` on 9 draft child tables only) | `SELECT` only |
| **`fyp_readonly`** | Neon Pooled / Read | **No** | `SELECT` | **DENIED** (`REVOKE SELECT`) | `SELECT` | `SELECT` | `SELECT` |

---

## 6. Automated Test Inventory (`apps/api/tests/`)

**Total Collected Tests:** **22** (`6` offline unit/parity tests **PASSED**; `16` live PostgreSQL tests **SKIPPED** cleanly awaiting authorized `TEST_DATABASE_DIRECT_URL`). Zero SQLite used anywhere. `ruff check`: **0 errors**.

| File | Marker | Tests Implemented | Current Status |
|---|---|---|---|
| `tests/unit/test_schema_and_config_parity.py` | `unit` | 6 tests: 99-table/777-column ERD V4 parity, `scopes`/`document_submissions` UQ checks, `evaluations` dual partial UQ check, prohibited DB driver rejection (SQLite/`asyncpg`/Mongo), production/pooled safety block, offline Alembic upgrade & downgrade SQL verification | **6 PASSED** |
| `tests/postgres/test_01_migrations_and_roles.py` | `postgres` | 3 tests: Alembic upgrade/downgrade/re-upgrade + SQLAlchemy metadata parity, `audit_logs` append-only trigger rejection, `fyp_app` non-owner DDL & `TRUNCATE` denial | Implemented & collected; **awaiting live Postgres test DB** |
| `tests/postgres/test_02_integrity_and_duplicates.py` | `postgres` | 4 tests: case-insensitive email duplicate prevention, `ON DELETE RESTRICT` referential integrity, overlapping terms `EXCLUDE USING gist`, `proposals` origin & `review_comments` XOR CHECKs | Implemented & collected; **awaiting live Postgres test DB** |
| `tests/postgres/test_03_groups_supervision_registrations.py` | `postgres` | 3 tests: group min 2 / max 4 & single active group per student, supervisor cap 4 & DMS full-time trigger, single active approved registration per `(student_id, phase)` + composite FK | Implemented & collected; **awaiting live Postgres test DB** |
| `tests/postgres/test_04_scopes_submissions_evaluations_policies.py` | `postgres` | 3 tests: `scopes` UQ & submitted `scope_versions` immutability, `evaluations` dual partial UQ + score bounds + wrong rubric + lock/audited unlock, academic policy finalization gates (`eligibility_checks` & `result_publications`) | Implemented & collected; **awaiting live Postgres test DB** |
| `tests/postgres/test_05_concurrency_and_boundaries.py` | `postgres` | 3 tests: concurrent group join race (`asyncio.gather` against cap 4), concurrent `background_jobs` `SKIP LOCKED` claiming, optimistic `row_version` bump/stale-write conflict & `stage_feedback` hold release gate | Implemented & collected; **awaiting live Postgres test DB** |

---

## 7. Differences from ERD V4 & Justifications

Zero logical entities were deleted, merged, or renamed. All differences are documented in [SCHEMA_CHANGE_REGISTER.md](SCHEMA_CHANGE_REGISTER.md):
1. **+4 Physical Auth Tables (`SCR-01`):** `auth_credentials`, `auth_sessions`, `auth_verification_tokens`, `auth_login_events` — required because Supabase/Firebase are prohibited and FastAPI owns authentication.
2. **+1 Physical Job Queue Table (`SCR-07`):** `background_jobs` + lease/retry columns (`locked_by`, `lease_expires_at`, `next_run_at`, `max_attempts`, `last_error_code`) on `document_processing_jobs` — required for zero-cost PostgreSQL `SKIP LOCKED` worker architecture.
3. **`scopes.group_id` `UNIQUE` (`SCR-02`):** Fixes DBML omission so schema matches ERD V4 Design Notes `UQ(group_id)`.
4. **`evaluations` Dual Partial Unique Indexes (`SCR-03`):** Enforces uniqueness for both `membership_id IS NULL` (group) and `IS NOT NULL` (individual) under PostgreSQL `NULL` semantics.
5. **`fyp_registrations.phase` + Composite FK (`SCR-04`):** Mirrors `registration_windows.phase` so PostgreSQL natively enforces one active approved registration per `(student_id, phase)`.
6. **`updated_at` + `row_version` on 15 Mutable Tables (`SCR-05`):** Enforces optimistic concurrency control without altering append-only history tables.
7. **`stored_files` Storage & Quarantine Fields (`SCR-06`):** Adds `storage_provider`, `storage_bucket`, `quarantine_key`, `scanner_engine`, `scanned_at`, `quarantine_reason` for provider-agnostic Neon S3/R2/S3/MinIO storage and strict malware quarantine.
8. **1536-dim Partial Expression HNSW Indexes (`SCR-11`):** Supports `pgvector` HNSW indexing while allowing zero-downtime future model/dimension upgrades.

---

## 8. Outstanding Academic Policy Questions (Not Invented)

All 10 open questions remain tracked in [ACADEMIC_RULES_REGISTER.md](ACADEMIC_RULES_REGISTER.md) (`Q-01`–`Q-10`) and are enforced as database/policy blockers until coordinator configuration:
- `Q-01 / DEC-03`: Minimum earned credit hours, mandatory prerequisite courses, passing grades.
- `Q-02 / DEC-04`: Missing official rubrics & raw maxima (Proposal `/15`, Poster `/75`, FYP-I Report, FYP-II Progress & Final Report) and numeric score-band gaps.
- `Q-03 / DEC-05`: FYP-II Industrial Panel weightage contradiction (`50% of Final Grade` vs `60% Committee × 50%`).
- `Q-04 / DEC-06`: Official COMSATS letter-grade cutoffs (`grade_bands`), pass threshold, and rounding rule.
- `Q-05 / DEC-07`: Scope multi-evaluator committee aggregation rule & Annotated Reply examiner anonymity.
- `Q-06 / DEC-08`: Mixed group/individual sheet aggregation precedence, minimum required evaluators per stage, attempt supersession.
- `Q-07 / DEC-09`: Co-supervision permission, capacity counting, and mark aggregation.
- `Q-08 / DEC-10`: Discretionary Job Fair absence penalty formula (up to 35%), approval authority, late-report `F` rule, and repeated-term/retake rules.
- `Q-09 / DEC-14`: 75% semantic similarity calibration dataset & legacy unknown-date handling.
- `Q-10 / DEC-15`: Institutional cloud hosting region, data retention, external Gemini transfer approval, and Optional RAG authorization.

---

## 9. Exact Commands Proposed for Database Initialization & Testing (DO NOT RUN UNTIL APPROVED)

After you **manually** create `.env` (copied from `.env.example`) on your machine with isolated Neon **`dev`** and **`test`** branch credentials (never production, never pasted into chat):

```powershell
# 1. Run role creation template ONCE in Neon Console on DEV and TEST branches
#    (edit placeholder passwords locally before executing apps/api/db/01_create_roles.sql)

# 2. Non-destructive branch & role verification BEFORE any migration
cd d:\COMSATS-FYP-Management-System\apps\api
.\.venv\Scripts\python.exe scripts\verify_db_branch.py --mode direct
.\.venv\Scripts\python.exe scripts\verify_db_branch.py --mode runtime

# 3. Preview generated SQL offline (optional sanity check)
.\.venv\Scripts\python.exe -m alembic upgrade head --sql

# 4. Run migrations on DEV branch (use `0011` + 02_grant_privileges.sql if deferring RAG, or `head` for all 104 tables)
.\.venv\Scripts\python.exe -m alembic upgrade head

# 5. Execute full PostgreSQL integration, concurrency, trigger & role test suite against isolated TEST branch
$env:APP_ENV = "test"
.\.venv\Scripts\python.exe -m pytest -v
```

---

## 10. Incomplete, Untested, or Deferred Items at This Checkpoint

1. **Live PostgreSQL Integration Tests (`16` tests in `tests/postgres/`):** Implemented, lint-clean, and collected cleanly by `pytest`, **not yet executed live** because: (a) Neon migrations/modifications are explicitly forbidden prior to approval, and (b) Docker / local PostgreSQL is not installed on this Windows host.
2. **Database Roles (`fyp_migrator`, `fyp_app`, `fyp_readonly`):** SQL scripts (`01_create_roles.sql`, `02_grant_privileges.sql`) and migration `0013` are prepared and verified offline, **not yet applied to Neon**.
3. **Git Initialization:** No `.git` repository existed at Phase 1 start; `.gitignore` is in place (protecting `.env*` and `docs/university-requirements/*.docx`), and `git init` has not yet been run so you can verify the directory layout first.
4. **Python 3.14 Deprecation Warning Note:** Python 3.14 logs a `DeprecationWarning` for `asyncio.WindowsSelectorEventLoopPolicy` (scheduled for removal in Python 3.16), which is currently still required by Psycopg 3 async on Windows.
5. **Intentionally Out of Phase 1 Scope:** Frontend application (`apps/web`), FastAPI HTTP routers, authentication workflows, storage/email/AI runtime adapters, and RAG assistant remain unimplemented per Phase 1 boundaries.
