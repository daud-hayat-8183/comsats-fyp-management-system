# Database Architecture & Operations Guide

## 1. Authoritative Design & Physical Schema

- **Logical Authority:** `docs/erd/COMSATS_FYP_ERD_V4.dbml` (99 logical entities preserved without arbitrary deletion or renaming).
- **Physical Application Tables:** **104** application tables (`99` ERD V4 entities + `4` authorized authentication tables `auth_credentials`, `auth_sessions`, `auth_verification_tokens`, `auth_login_events` + `1` durable zero-cost queue `background_jobs`) + `alembic_version` = **105** tables.
- **Change Traceability:** Every physical addition and constraint hardening is documented in [docs/SCHEMA_CHANGE_REGISTER.md](SCHEMA_CHANGE_REGISTER.md).
- **Driver & Pooling:** Psycopg 3 (`postgresql+psycopg://`) over Neon PgBouncer transaction pooling using SQLAlchemy `NullPool` and `connect_args={"prepare_threshold": None}`.

---

## 2. Topological Alembic Migration Sequence (13 Revisions)

| Revision | Wave | Purpose | Reversibility |
|---|---|---|---|
| `0001` | Wave 0 | Extensions (`pgcrypto`, `btree_gist`, `vector`) | Safe downgrade (drops extensions if unused) |
| `0002` | Wave 1 | Identity, RBAC, Auth & Industry tables (M01 + `auth_*`) | Destructive on downgrade if populated |
| `0003` | Wave 2 | Academic Config, Policies, Eligibility & Registrations (M02) | Destructive on downgrade if populated |
| `0004` | Wave 3 | Groups, Members, DMS Supervision & Requests (M03) | Destructive on downgrade if populated |
| `0005` | Wave 4 | Private Files, Requirements, Submissions & Compliance (M06) | Destructive on downgrade if populated |
| `0006` | Wave 5 | Project Ideas, Scopes & Unified Proposals (M04) | Destructive on downgrade if populated |
| `0007` | Wave 6 | Milestones, Panels, Sessions, Decisions & Job Fair (M05) | Destructive on downgrade if populated |
| `0008` | Wave 7 | Grading Schemes, Rubrics, Evaluations, Publications & Results (M07) | Destructive on downgrade if populated |
| `0009` | Wave 8 | Meetings, Attendance, Progress Reports, Tasks & Warnings (M08) | Destructive on downgrade if populated |
| `0010` | Wave 9 | Similarity Rules, 1536-dim `pgvector` HNSW & Matches (M09) | Destructive on downgrade if populated |
| `0011` | Wave 10 | Feedback, Email Outbox, Notifications, Audit Logs & `background_jobs` (M10) | Destructive on downgrade if populated |
| `0012` | Wave 11 | Feature-Flagged RAG Knowledge Docs, ACLs & HNSW Chunks (M11) | Destructive on downgrade if populated |
| `0013` | Wave 12 | 39 PostgreSQL Triggers, Functions, GiST Exclusions & Explicit Role `REVOKE`/`GRANT` | Safe re-application |

---

## 3. Database Role Separation (`apps/api/db/`)

1. **`fyp_migrator`**: Schema object owner; runs `alembic upgrade head` strictly over direct (unpooled) Neon endpoint. Never placed in deployed web service runtime environment.
2. **`fyp_app`**: Pooled runtime application role; **owns 0 tables**, has **no DDL or `TRUNCATE` privileges**, and holds **`SELECT` + `INSERT` ONLY on `audit_logs`** (no `UPDATE`/`DELETE`, reinforced by an `audit_logs` immutability trigger).
3. **`fyp_readonly`**: `SELECT`-only reporting/analytics role.

---

## 4. Key Database-Level Invariants

- **Group Size & Supervisor Capacity:** Triggers enforce 2–4 approved members on group finalization and ≤4 active groups per full-time DMS faculty supervisor.
- **Unresolved Academic Policy Blockers (`DEC-03`–`DEC-10`):** Triggers block eligibility finalization when `academic_policies.min_earned_credits IS NULL` and block result publication when any active `scheme_components.raw_max IS NULL` or grade bands are missing.
- **Evaluation Integrity:** Dual partial unique indexes (`group_id` vs individual `membership_id`), criterion score bounds, lock immutability, and mandatory audited unlock reasons.
- **History Preservation:** 231 foreign keys configured with `ON DELETE RESTRICT`; versioned scopes, proposals, submission versions, publications, and append-only `audit_logs`.
- **Concurrency:** Optimistic locking (`row_version`) on mutable academic entities + `SELECT ... FOR UPDATE SKIP LOCKED` on `background_jobs`.
