# Phase 2 Database Verification Report

**Project:** COMSATS University Islamabad — BS Business Data Analytics (BBD) FYP Management System  
**Database Engine:** Standard PostgreSQL 18.7 hosted on Neon (`ap-southeast-1`) with `pgvector`, `pgcrypto`, `btree_gist`  
**Driver / ORM / Migrations:** Psycopg 3 (`postgresql+psycopg://`) + SQLAlchemy 2.0 (async `NullPool`, `prepare_threshold=None`) + Alembic  
**Prohibited Databases Used:** None (Zero Supabase, Firebase, MongoDB, Redis, Pinecone, Elasticsearch, or SQLite substitutions)

---

## 1. Branch Isolation & Connection Security Verification

Both isolated Neon branches were independently verified via `apps/api/scripts/verify_db_branch.py` using non-destructive queries and client-side `libpq` TLS inspection (`pgconn.ssl_in_use`):

| Environment | Neon Endpoint Host | Connection Type | Verified Role | Non-Owner / Non-Superuser | TLS Active |
|---|---|---|---|---|---|
| **Test (Direct)** | `<TEST_NEON_DIRECT_HOST>.ap-southeast-1.aws.neon.tech` | Direct (unpooled) | `fyp_migrator` | `rolsuper=false` | Yes (`TLSv1.3` via `libpq`) |
| **Test (Runtime)** | `<TEST_NEON_POOLED_HOST>.ap-southeast-1.aws.neon.tech` | Pooled (PgBouncer) | `fyp_app` | `rolsuper=false`, owns **0 tables** | Yes (`TLSv1.3` via `libpq`) |
| **Development (Direct)** | `<DEV_NEON_DIRECT_HOST>.ap-southeast-1.aws.neon.tech` | Direct (unpooled) | `fyp_migrator` | `rolsuper=false` | Yes (`TLSv1.3` via `libpq`) |
| **Development (Runtime)** | `<DEV_NEON_POOLED_HOST>.ap-southeast-1.aws.neon.tech` | Pooled (PgBouncer) | `fyp_app` | `rolsuper=false`, owns **0 tables** | Yes (`TLSv1.3` via `libpq`) |
| **Production** | *Untouched / Not Configured* | N/A | N/A | N/A | N/A |

- **Secret Hygiene:** Zero credentials, connection strings, or API keys are printed, logged, hardcoded, or committed.
- **Neon Proxy TLS Note:** Neon terminates TLS at its cloud proxy, so server-side `pg_stat_ssl` reports internal proxy-to-compute hop status. `apps/api/app/db/safety.py` inspects the actual client `libpq` socket (`pgconn.ssl_in_use` and `ssl_attribute(b"protocol")`) to verify real client-to-Neon TLS enforcement.

---

## 2. Schema, Extensions, Constraints & Role Separation Summary

Verified directly on both `<TEST_NEON_BRANCH>` (TEST) and `<DEV_NEON_BRANCH>` (DEV):

- **PostgreSQL Extensions:** `btree_gist`, `pgcrypto`, `plpgsql`, `vector` (pgvector)
- **Alembic Revisions Applied:** `0001` through `0013` (13 topological waves; current head: `0013_role_grants_and_hardening`)
- **Physical Tables:** 104 application tables (all 99 ERD V4 logical entities + 4 `auth_*` tables + 1 `background_jobs` durable queue) + `alembic_version` = **105 tables**
- **Integrity Objects:**
  - **231** Foreign Keys (`ON DELETE RESTRICT` preserving academic history)
  - **30** Unique, partial-unique, and case-insensitive (`lower(btrim(...))`) indexes
  - **39** PostgreSQL triggers enforcing immutability, state gates, group/supervisor limits, COI rules, and append-only audit logs
  - **2** GiST Exclusion Constraints (`EXCLUDE USING gist`) preventing overlapping schedules and conflicting assignments
  - **2** 1536-dimensional `pgvector` HNSW cosine indexes (`proposal_embeddings` and `document_chunks`)
- **Database Role Privilege Matrix:**
  - `fyp_migrator`: Owns schema objects (`public` schema tables/types/functions); used strictly over direct Neon endpoints for Alembic migrations.
  - `fyp_app`: Pooled runtime application role; `SELECT/INSERT/UPDATE` on operational tables, **`INSERT/SELECT` ONLY on `audit_logs`** (no `UPDATE`/`DELETE`), **zero DDL/TRUNCATE/table ownership**.
  - `fyp_readonly`: Read-only reporting role (`SELECT` only).

---

## 3. Executed Commands & Sanitized Verification Results

### 3.1 Test Branch Migration & Rollback Verification
```powershell
$env:APP_ENV = "test"
apps\api\.venv\Scripts\python.exe -m alembic upgrade head
```
- **Result:** Succeeded cleanly (`0001` → `0013`). Reversibility verified automatically in `tests/integration/test_01_migrations_and_schema.py` (downgrade → re-upgrade → Alembic `compare_metadata` zero drift).

### 3.2 Live PostgreSQL Integration & Unit Test Suite (Phase 2)
```powershell
$env:APP_ENV = "test"
apps\api\.venv\Scripts\python.exe -m pytest -v
```
- **Result:** **22 passed, 0 failed, 0 skipped** against live Neon TEST PostgreSQL (`<TEST_NEON_BRANCH>`):
  - `tests/unit/test_schema_and_config_parity.py` (6 tests): 104 physical tables, 231 FKs, Psycopg 3 URL enforcement, TLS & pooled-host safety checks.
  - `tests/integration/test_01_migrations_and_schema.py`: Live `alembic` upgrade/downgrade/re-upgrade + zero SQLAlchemy metadata drift.
  - `tests/integration/test_02_roles_and_audit_immutability.py`: `audit_logs` append-only trigger rejection of `UPDATE`/`DELETE`, `fyp_app` non-owner DDL & `TRUNCATE` denial.
  - `tests/integration/test_03_constraints_and_triggers.py`: Case-insensitive uniqueness, `RESTRICT` FK protection, GiST exclusion constraints, XOR checks, group 2–4 member bounds, DMS supervisor ≤4 cap, single approved registration per phase.
  - `tests/integration/test_04_workflow_and_policy_gates.py`: `scopes` uniqueness & immutability, dual partial unique `evaluations`, score bounds, lock/audited unlock, academic policy blockers (`required_credits IS NULL` and `raw_max IS NULL` block finalization), `stage_feedback` hold gate.
  - `tests/integration/test_05_concurrency_and_boundaries.py`: Concurrent group join race condition, `SKIP LOCKED` durable job claiming, `row_version` optimistic concurrency control.

### 3.3 Development Branch Migration & Synthetic Seeding
```powershell
$env:APP_ENV = "development"
apps\api\.venv\Scripts\python.exe -m alembic upgrade head
apps\api\.venv\Scripts\python.exe apps\api\seeds\seed_dev_data.py
```
- **Result:**
  - DEV branch (`<DEV_NEON_BRANCH>`) migrated to `0013` head cleanly.
  - Synthetic seed executed via restricted `fyp_app` pooled role:
    `{'roles': 8, 'permissions': 61, 'users': 14, 'groups': 2, 'rubrics': 5}`
  - Contains strictly synthetic `@demo.comsats.local` accounts covering all 8 roles, official Scope (`/15`), Technical (`/25`), and Industry (`/50`) rubrics, clearly labeled synthetic demonstration policy vs. official-TBC policy (`DEC-03`–`DEC-10` preserved as configurable/blocking), 2 sample FYP groups, project ideas, scopes, live & archive proposals with 1536-dim embeddings, evaluations, meetings, progress reports, notifications, and synthetic approved RAG chunks.
  - Zero real student, faculty, grade, or confidential university records exist in DEV or TEST databases.

---

## 4. Known Technical Notes & Resolved Issues

1. **Windows Psycopg 3 Async Event Loop:** Python 3.14 defaults to `ProactorEventLoop` on Windows, which Psycopg 3 async rejects. Resolved via `ensure_windows_selector_event_loop()` and `loop_factory=asyncio.SelectorEventLoop` in CLI scripts and the API launcher.
2. **Async Engine `pgvector` Codec Warning:** Removed redundant sync `register_vector` listener inside `create_runtime_async_engine` (`apps/api/app/db/engine.py`) because SQLAlchemy's `pgvector.sqlalchemy.Vector` handles text-format vector serialization cleanly with Psycopg 3 async.
3. **Unresolved University Academic Policies (`DEC-03`–`DEC-10`):** Remain preserved in versioned policy/scheme tables without invented official defaults; dependent finalization workflows remain blocked when official mandatory parameters are `NULL` or unapproved.
