# Database Roles & Least-Privilege Matrix

## Role Separation

| PostgreSQL Role | Connection Endpoint | Table Owner? | Schema DDL (`CREATE/ALTER/DROP`) | Purpose |
|---|---|---|---|---|
| **`fyp_migrator`** | Neon **Direct** (`DATABASE_DIRECT_URL`) | **Yes** | **Yes** (`USAGE, CREATE` on `public`) | Runs Alembic migrations (`alembic upgrade/downgrade`) only. Never used by FastAPI runtime. |
| **`fyp_app`** | Neon **Pooled** (`DATABASE_POOLED_URL`) | **No** | **Denied** (`REVOKE CREATE`) | FastAPI runtime & PostgreSQL job worker. Least-privilege operational access. |
| **`fyp_readonly`** | Neon Pooled or Read Replica | **No** | **Denied** | Reporting, analytics, and backup verification. Denied access to `auth_credentials`, `auth_sessions`, `auth_verification_tokens`. |

## Table-Class Privilege Matrix

| Table Class | Examples | `fyp_migrator` | `fyp_app` | `fyp_readonly` | Defense-in-Depth Trigger |
|---|---|---|---|---|---|
| **Append-Only Audit & Results** | `audit_logs`, `student_results` | Owner | `SELECT, INSERT` (**NO `UPDATE`, NO `DELETE`, NO `TRUNCATE`**) | `SELECT` | `BEFORE UPDATE OR DELETE` trigger raises `42501` |
| **Migration Metadata** | `alembic_version` | Owner | `SELECT` only | `SELECT` | — |
| **Sensitive Auth Secrets** | `auth_credentials`, `auth_sessions`, `auth_verification_tokens` | Owner | `SELECT, INSERT, UPDATE` (`DELETE` on tokens only) | **Denied** (`REVOKE SELECT`) | — |
| **Immutable History Versions** | `submission_versions`, `scope_versions`, `proposal_versions`, `email_delivery_logs`, `feedback_recipients`, `stage_decisions`, `milestone_overrides`, `result_publications` | Owner | `SELECT, INSERT, UPDATE` (**NO `DELETE`**) | `SELECT` | Immutability triggers block editing submitted/approved versions |
| **Draft-Editable Child Items** | `scope_objectives`, `project_idea_skills`, `evaluation_scores` | Owner | `SELECT, INSERT, UPDATE, DELETE` | `SELECT` | `evaluation_scores` trigger blocks edits/deletes when parent evaluation is `locked` |
| **All Other Operational Tables** | `users`, `fyp_groups`, `evaluations`, `stored_files`, `background_jobs` | Owner | `SELECT, INSERT, UPDATE` (**NO `DELETE`, NO `TRUNCATE`**) | `SELECT` | Optimistic concurrency (`row_version`), capacity & policy triggers |
