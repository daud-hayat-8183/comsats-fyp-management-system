# Backend API Guide

- **Framework:** FastAPI (OpenAPI 3.1 exported to `apps/api/openapi.json` — **100 routes**, **70 schemas**)
- **Base Prefix:** `/api/v1`
- **Authentication:** `HttpOnly` Ed25519 JWT access cookie (`fyp_access`, 15 min) + rotating refresh cookie (`fyp_refresh`, 7 days, family reuse detection) + double-submit CSRF cookie (`fyp_csrf`) verified via `X-CSRF-Token` header on all cookie-authenticated mutations.
- **Error Format:** RFC 7807 Problem Details (`type`, `title`, `status`, `code`, `detail`, `correlation_id`, optional `errors[]`) — never exposes stack traces, SQL internals, or secrets.

---

## Domain Module Endpoints

| Domain Module | Prefix / Key Routes | Primary Controls |
|---|---|---|
| **System** | `GET /api/v1/health`, `GET /api/v1/ready` | Zero infrastructure disclosure |
| **Auth** | `POST /auth/login`, `/refresh`, `/logout`, `/logout-all`, `GET/PATCH /auth/me`, `/change-password`, `/forgot-password`, `/reset-password`, `/verify-email`, `/accept-invite`, `/mfa/setup`, `/mfa/enable` | Argon2id, brute-force throttling, refresh reuse revocation, TOTP MFA |
| **Admin** | `GET /admin/users`, `POST /admin/users/invite`, `POST /admin/users/{id}/roles`, `PATCH /admin/users/{id}/status`, `GET /admin/audit-logs`, `GET /admin/jobs`, `POST /admin/jobs/drain`, `POST /admin/imports/csv` | Strict separation between `technical_admin` and academic roles |
| **Academic** | `GET /academic/overview`, `POST /academic/policies`, `POST /academic/batches`, `POST /academic/students/{id}/course-results`, `POST /academic/students/{id}/eligibility-check`, `GET/POST /academic/registrations`, `POST /academic/registrations/{id}/decide` | Derived latest-attempt credit check; TBC policy blockers |
| **Groups** | `GET/POST /groups`, `GET /groups/{id}`, `POST /groups/{id}/members`, `POST /groups/{id}/finalize`, `POST /groups/{id}/supervisors`, `GET /groups/faculty/workload`, `GET/POST /groups/{id}/change-requests`, `POST /groups/{id}/resource-requests` | Role-scoped ABAC, 2–4 members, DMS ≤4 cap |
| **Ideas & Proposals** | `GET/POST /ideas`, `POST /ideas/{id}/review`, `POST /ideas/{id}/claim`, `GET/POST /industry/messages`, `POST /groups/{id}/scopes`, `GET/POST /proposals`, `POST /proposals/archive-import` | Atomic exclusive idea claim; private coordinator-industry messaging |
| **Milestones & Evaluations** | `GET/POST /milestones`, `GET/POST /panels`, `GET/POST /evaluation-sessions`, `POST /evaluation-sessions/{id}/score`, `POST /evaluations/{id}/lock`, `POST /evaluations/{id}/unlock`, `POST /stage-decisions`, `GET/POST /groups/{id}/revisions` | COI hard guard, official Scope `/15` rules, anonymized student views |
| **Progress & Grading** | `GET /groups/{id}/progress`, `POST /groups/{id}/meetings`, `POST /groups/{id}/progress-reports`, `POST /groups/{id}/warnings`, `POST /supervisor-marks`, `POST /grade-adjustments`, `POST /results/publish`, `GET /results` | Deterministic `numeric(12,6)` grading engine; blocks unapproved TBC schemes |
| **Documents & Compliance** | `POST /files/upload`, `GET /files`, `POST /files/{id}/download-link`, `GET /files/{id}/content`, `GET/POST /document-requirements`, `GET /groups/{id}/submissions`, `POST /submissions`, `POST /submissions/{id}/reviews`, `POST /submissions/{id}/compliance` | Magic-byte check, quarantine block for unscanned/infected files, Turnitin `<=17.00%` |
| **Similarity & RAG** | `GET/POST /similarity/rules`, `GET /similarity/runs`, `POST /similarity/formal-check`, `POST /similarity/self-search`, `POST /similarity/matches/{id}/override`, `GET /rag/status`, `GET/POST /rag/documents`, `POST /rag/query` | `pgvector` 1536-dim cosine, ≥75%/3-yr lock, metadata-only student search, SQL pre-retrieval ACLs |
| **Feedback, Notifications & Reports** | `GET/POST /feedback/templates`, `GET /feedback`, `POST /feedback/generate`, `PATCH /feedback/{id}`, `POST /feedback/delivery-batches`, `GET /feedback/outbox`, `GET /notifications`, `GET /reports/analytics`, `GET /reports/export` | Anonymized `.docx`/`.pdf`, hold/approval gate, OWASP CSV formula neutralization |
