# User Guide — Roles & Academic Workflows

The COMSATS BBD FYP Management System enforces **8 distinct institutional roles** with default-deny backend RBAC and resource-level ABAC.

## 1. Official Role Capabilities

1. **Student (`student`)**
   - Run derived credit eligibility checks and submit FYP-0/FYP-I/FYP-II registrations.
   - View and manage own group only (`2–4` members), claim approved project ideas, submit FYP-0 scopes and proposals, upload milestone documents, respond to Annotated Reply comments, view released anonymized feedback and own published results.
   - Run **metadata-only** draft similarity searches against historical archives (never exposing private student proposals or peer individual marks).
2. **Faculty Supervisor (`supervisor`)**
   - Full-time DMS faculty supervising up to **4 active groups**.
   - Record Scope consent, log supervision meetings and progress reports (45%/2-iteration FYP-I tracking), issue warnings, review documents, verify Annotated Replies, and enter supervisor marks (`/40`).
3. **Faculty Evaluation Panel Member (`faculty_evaluator`)**
   - Access ONLY assigned evaluation sessions and permitted group artifacts.
   - Enter rubric scores (Scope `/15`, Technical `/25` with UI/UX out of scope, Poster, Final Defense) and shareable/internal comments. Blocked from evaluating any group they supervise unless a non-self COI exception is recorded.
4. **Industry Organization Partner (`industry_partner`)**
   - Submit industry-sponsored project ideas for coordinator review and exchange private correspondence with the FYP Coordinator (`industry_messages`). Cannot view unrelated student groups or grades.
5. **Industry Panel Evaluator (`industry_evaluator`)**
   - Score assigned industrial evaluations (`/50` official Industry Evaluation rubric) without access to unrelated student groups.
6. **FYP Coordinator (`fyp_coordinator`)**
   - Full academic governance: configure versioned policies, batches, milestones, panels, and rubrics; verify eligibility and registrations; finalize groups and DMS supervisors; review ideas; run formal similarity checks and overrides; lock/unlock (audited) evaluations; generate/approve/release anonymized feedback; export institutional CSV/PDF reports; manage RAG corpus ACLs.
7. **HoD / Capstone Committee Approver (`hod_committee_approver`)**
   - Approve versioned academic policies and grading schemes, record committee stage decisions, approve discretionary grade adjustments (e.g., Job Fair penalty up to 35%), publish results, inspect audit logs, and export institutional reports.
8. **Technical Administrator (`technical_admin`)**
   - Strictly separated from academic grading, rubrics, and private student submissions.
   - Manages account activation/suspension, system background jobs (`background_jobs` monitor & drain), and append-only security audit inspection.

---

## 2. End-to-End Academic Lifecycle

1. **Eligibility & Registration (`/academic`)** — Coordinator activates versioned batch & registration window; students verify earned credits and submit registrations.
2. **Group & Idea Formation (`/groups`, `/ideas`)** — Groups of 2–4 members finalize with a full-time DMS supervisor (≤4 load) and optionally claim an approved industry/faculty idea.
3. **Scope, Proposal & Similarity (`/proposals`)** — Groups draft FYP-0 Scope & proposals; students run metadata-only archive checks; Coordinator runs formal `pgvector` similarity checks (≥75% flag, 3-year lock from `original_proposal_date`) — advisory only, distinct from Turnitin.
4. **Documents & Turnitin (`/documents`)** — Private uploads enter malware quarantine (`pending` -> scanned `clean` before download is permitted); official Turnitin `<= 17.00%` pass / `> 17.00%` fail compliance gate.
5. **Progress & Evaluations (`/progress`, `/evaluations`)** — Supervision meetings (≥2/milestone), progress reports, panel scheduling, rubric scoring, lock/audited unlock, and Annotated Reply revisions.
6. **Results & Feedback (`/results`)** — Deterministic `numeric(12,6)` aggregation (blocked if official TBC scheme parameters are NULL), controlled publication, anonymized `.docx`/`.pdf` feedback with hold/approve/release gate, email outbox, and formula-safe CSV/PDF exports.
