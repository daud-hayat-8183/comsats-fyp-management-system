# COMSATS University Islamabad — FYP Management System
## Requirements Traceability & Document Inventory Register

- **Status:** Planning Artifact (Updated after full inspection of all 11 official COMSATS `.docx` documents and 3 ERD V4 files)
- **Program Scope:** BS Business Data Analytics (BBD), Department of Management Sciences (DMS), COMSATS University Islamabad

---

## 1. Source Document Inventory & Duplicate Verification

> **Workspace Path Note:** At the time of this audit, all 11 official `.docx` files and 3 ERD V4 files reside in the repository root (`D:\COMSATS-FYP-Management-System\`) rather than inside `docs/university-requirements/` and `docs/erd/`. Because the project remains strictly in planning mode, no files were moved. Relocating them into `docs/university-requirements/` and `docs/erd/` is scheduled as Step 1 of Phase 0/1 repository housekeeping.

### 1.1 Complete File Inventory & SHA-256 Verification

| # | Document Filename | Size (Bytes) | SHA-256 (Prefix) | Document Role | Duplicate / Version Status |
|---|---|---:|---|---|---|
| 1 | `FYP Handbook V2.1 - Capstone.docx` | 123,180 | `44d92af77127cd85` | Authoritative academic policy manual (March 2026) | Unique. **Note:** TOC lists 9 forms & 3 sections (pp. 15–45) not present in body; only *Monthly Progress Review Form* and *Attendance Log* appear in body. |
| 2 | `FYP Management Website Requirements Document.docx` | 34,036 | `de2d3a3fd290f367` | Authoritative web application functional & NFR specification (Sections 1–8, FR-A1 through FR-L5) | Unique. Replaces the manual "FYP Master Tracker – Business Data Analytics" workbook. |
| 3 | `FYP-II-Industry Expert Evaluation Rubric.docx` | 38,252 | `c67ec22a3db07241` | Official FYP-II Industrial Panel rubric (9 criteria, 50 marks, CLO-1/2/3/5) | Unique. Contradicts Handbook 60/40 share wording on subtitle ("50% Weightage of Final Grade"). |
| 4 | `FYP0 _Scope_Presentation_Rubric.docx` | 16,077 | `86b4bffe6cc2f379` | Official 6th-semester Scope Presentation rubric (5 criteria × 3 = 15, non-credit) | Unique. *(Note space before underscore in filename.)* |
| 5 | `FYP0_Scope_Presentation_Form.docx` | 16,719 | `21b6dccf212a8715` | Official 6th-semester Scope Presentation form (Sections A–E) | Unique. |
| 6 | `FYP1-Annotated Reply - Version 2.0.docx` | 47,289 | `1e8d3107f13dc9a0` | Official revision tracking & response table for defense comments | Unique. Header includes `[Names of the examiners]`, which conflicts with Handbook evaluator anonymity. |
| 7 | `FYPI-Proposal Format - Version 2.0.docx` | 413,977 | `54dc1aa699c8bb37` | Official FYP-I Proposal template (18 sections + Appendix A WBS/Mockups) | Unique. Header carries legacy label `Scope Document for <Project>`. Includes Co-Supervisor line & Turnitin section. |
| 8 | `FYPI-Technical_Evaluation_Rubric_FYP-I.docx` | 24,958 | `fd3943a27251e1eb` | Official FYP-I Technical Evaluation rubric (5 criteria, 25 marks, % bands) | Unique. The `(2)` duplicate noted in ERD V4 Design Notes §2 has already been removed from the workspace. |
| 9 | `FYPII - Pre Job Fair - Software Requirement Specification.docx` | 7,072,561 | `486e56fad424e9bc` | Official FYP-II Pre-Job Fair SRS template (7 sections + Appendix A) | **Overlaps with Doc #10** (see §1.2 below); **distinct file & distinct content**. |
| 10 | `FYPII-Final Report Template - Version 2.0.docx` | 2,797,617 | `7a6f497cc72ce92e` | Official FYP-II Final Report template (8 chapters + Appendices A–E) | **Overlaps with Doc #9** (see §1.2 below); **distinct file & distinct content**. |
| 11 | `FYP_Idea_Submission_Form_Updated.docx` | 27,915 | `108343542c9a75eb` | Official FYP Idea Submission Form (all submitter roles, 7 fields) | Unique. |
| — | `COMSATS_FYP_ERD_V4.dbml` / `_Design_Notes.md` / `.pdf` | — | — | Authoritative logical ERD V4 (99 entities, 777 attributes, 224 FKs) | Unique canonical logical design artifacts. |

### 1.2 Duplicate & Cross-Document Overlap Verification

- **Byte-Level Duplicate Check:** **Zero** byte-identical duplicates exist among the 11 `.docx` files (all 11 SHA-256 hashes are distinct). The earlier duplicate `FYPI-Technical_Evaluation_Rubric_FYP-I(2).docx` mentioned in `COMSATS_FYP_ERD_V4_Design_Notes.md` §2 is no longer present.
- **Substantive Content Overlap Check (`Doc #9 SRS` vs. `Doc #10 Final Report Template v2.0`):**
  - **Shared content:** Both reuse the same COMSATS software-engineering boilerplate for Operating Environment, Design Constraints, NFR guidelines (Wiegers & Beatty 3rd ed. footnote), External Interfaces, and sample diagrams (Cafeteria Ordering System, Appointment System, Highway Intersection Event-Response Table). These embedded domain examples are instructional examples only and **not** FYP Management System functional requirements.
  - **Confirmed differences:**
    1. `Doc #9 (SRS)` includes a **Revision History** table, an **Application Evaluation History** table explicitly referencing `"Comments (by committee) *include the ones given at scope time both in doc and presentation"`, and formal **Use Case + Table 1 FR specification** (`Identifier, Title, Requirement, Source, Rationale, Business Rule, Dependencies, Priority`).
    2. `Doc #10 (Final Report Template v2.0)` adds **Declaration**, **Certificate of Approval** (Supervisor + Head of Department, referencing optional Co-Supervisor), **Business Viability & Value Proposition** (7 mandatory BDA subsections), **Mockup-Based Requirement Analysis** (Ch. 2), **Design & Architecture** (Ch. 3), **Implementation & Mandatory AI/ML Training Results & Model Evaluation** (Ch. 4), **Testing & Evaluation** (Ch. 5: Unit, Functional, Business Rules Decision Table, Integration), **Conclusion & Future Work** (Ch. 6), **References** (Ch. 7), and **Plagiarism Report** (Ch. 8).
- **Missing Official Rubrics/Forms Referenced in Handbook V2.1 TOC (Not Supplied):**
  1. Capstone Project Registration Form (TOC p. 31)
  2. Proposal Defense Evaluation Rubric /15 (referenced in Website Req §5 & Handbook TOC p. 32)
  3. Poster Evaluation Rubric /75 & Poster Guidelines (referenced in FR-C11, Website Req §5 & Handbook TOC p. 15)
  4. FYP-I Report Evaluation Rubric (referenced in Handbook Evaluation table & TOC p. 34; raw max unconfirmed)
  5. FYP-II Progress Evaluation Rubric & FYP-II Final Report Evaluation Rubric (referenced in Handbook Evaluation table & TOC pp. 35–36; raw maxima unconfirmed)
  6. Capstone Project Change Request Form (TOC p. 43)

---

## 2. Complete Functional Requirements Traceability Matrix (FR-A1 through FR-L5)

| Req ID | Priority | Authoritative Source(s) | Requirement Summary | Backend Module (`apps/api`) | Frontend Route (`apps/web`) | Primary ERD V4 Tables | Delivery Phase |
|---|---|---|---|---|---|---|---|
| **FR-A1** | M | Website Req §4, §5 | Create batch (e.g., Fall 23) and attach versioned grading scheme & policy | `batches`, `grading` | `/coordinator/batches` | `batches`, `grading_schemes`, `academic_policies` | Phase 2 |
| **FR-A2** | M | Website Req §4; Handbook Step 1 | Create group with permanent unique `group_code` (e.g., `FA23-01`), title, supervisor, panel, status; IDs never reused | `groups`, `supervision`, `panels` | `/coordinator/groups` | `fyp_groups`, `supervisor_assignments`, `group_panel_assignments` | Phase 2 |
| **FR-A3** | M | Website Req §3, §4 | Add students with unique `registration_no`, name, email, mobile; flag missing email/mobile | `users`, `students`, `groups` | `/coordinator/groups`, `/coordinator/students` | `users`, `students`, `group_members` | Phase 2 |
| **FR-A4** | S | Website Req §4; Handbook Misc | Move or remove student via formal change workflow while preserving historical marks | `groups` | `/coordinator/change-requests` | `group_members`, `group_change_requests`, `change_request_approvals` | Phase 2 |
| **FR-A5** | M | Website Req §4 | Bulk import groups/students from Excel/CSV with preview, validation errors, idempotent atomic commit | `imports` | `/coordinator/imports` | `import_batches`, `stored_files`, `users`, `students`, `fyp_groups`, `group_members` | Phase 2 |
| **FR-A6** | M | Website Req §4 | Search/filter groups by batch, supervisor, panel, status (role-scoped) | `groups` | `/groups` | `fyp_groups`, `batches`, `supervisor_assignments`, `group_panel_assignments` | Phase 2 |
| **FR-B1** | M | Website Req §4; Proposal Format v2.0 | Store versioned proposals (title, summary, members via group, outcome: accepted/revise/rejected) linked to group | `proposals` | `/group/proposal`, `/coordinator/proposals` | `proposals`, `proposal_versions` | Phase 3 |
| **FR-B2** | M | Website Req §4 | Maintain historical proposal archive (including legacy/removed batches) for similarity checks only | `proposals`, `imports` | `/coordinator/proposals/archive` | `proposals` (`origin='imported'`), `proposal_versions` | Phase 6 |
| **FR-B3** | M | Website Req §4, §5 | Semantic similarity check against archive; flag ≥ 75% inclusive; 3-year reuse lock from original proposal date | `similarity` | `/coordinator/similarity` | `similarity_rules`, `proposal_embeddings`, `similarity_check_runs`, `similarity_matches`, `document_processing_jobs` | Phase 6 |
| **FR-B4** | S | Website Req §4, §5 | Record coordinator similarity override decisions with mandatory reason | `similarity`, `audit` | `/coordinator/similarity` | `similarity_overrides`, `audit_logs` | Phase 6 |
| **FR-B5** | M | Website Req §4 | Student self-service draft similarity search; returns titles, years, similarity %, status (`clear`/`review`/`locked until`) only; no member names or full text; logged, not a submission | `similarity` | `/student/similarity-search` | `similarity_check_runs` (`search_kind='self_service'`), `similarity_matches` | Phase 6 |
| **FR-C1** | M | Website Req §4; Scope, Technical & Industry Rubrics | Define stage rubrics with criteria, max marks, CLO codes, and performance band descriptors | `rubrics` | `/coordinator/rubrics` | `rubrics`, `rubric_criteria`, `rubric_performance_bands`, `milestone_definitions` | Phase 4 |
| **FR-C2** | M | Website Req §4, §5 | Version rubrics; immutable once used; every evaluation links to exact rubric version | `rubrics`, `evaluations` | `/coordinator/rubrics` | `rubrics`, `evaluation_sessions` | Phase 4 |
| **FR-C3** | M | Website Req §4 | Stage evaluation entry form showing rubric criteria & bands; auto-calculated total (never hand-keyed) | `evaluations` | `/evaluator/sessions/[id]` | `evaluations`, `evaluation_scores` | Phase 4 |
| **FR-C4** | M | Website Req §4, §5; Handbook Coordinator Note | Mark whole group or individual students; individual evaluation overrides group default | `evaluations`, `grading` | `/evaluator/sessions/[id]` | `evaluations` (`membership_id` NULL vs NOT NULL) | Phase 4 |
| **FR-C5** | M | Website Req §4, §5 | Multiple independent evaluators per stage; store each sheet separately and compute mean | `evaluations`, `grading` | `/evaluator/sessions/[id]`, `/coordinator/evaluations` | `evaluations`, `evaluation_scores` | Phase 4 |
| **FR-C6** | M | Website Req §4, §5 | `draft`, `submitted`, and `locked` states; only coordinator can unlock (audited with reason) | `evaluations`, `audit` | `/evaluator/sessions/[id]`, `/coordinator/evaluations` | `evaluations`, `audit_logs` | Phase 4 |
| **FR-C7** | M | Website Req §4 | Reject marks above criterion max or missing criteria on submit; enforce criterion-sum consistency | `evaluations` | `/evaluator/sessions/[id]` | `evaluation_scores`, `rubric_criteria` (DB trigger + API validation) | Phase 4 |
| **FR-C8** | M | Website Req §4, §5; Handbook Evaluation | Supervisor enters individual feedback mark (`/40`) and notes for supervised groups | `supervision`, `evaluations` | `/supervisor/groups/[id]/marks` | `supervisor_marks`, `supervisor_assignments` | Phase 5 |
| **FR-C9** | S | Website Req §4 | Upload photo/scan of signed rubric sheet attached to evaluation | `files`, `evaluations` | `/evaluator/sessions/[id]` | `evaluations.signed_sheet_file_id`, `stored_files` | Phase 4 |
| **FR-C10** | M | Website Req §4; Handbook Supervisor | Dated supervisor progress reports (work done, implementation %, iterations, issues, next steps, attachment); overdue alert flag | `progress` | `/supervisor/groups/[id]/progress`, `/coordinator/progress` | `supervisor_progress_reports`, `supervisor_marks.progress_report_id` | Phase 5 |
| **FR-C11** | M | Website Req §4, §8 | Mobile/laptop poster evaluation (`/75`), auto-saving drafts, mean across evaluators, flag below required evaluator count, coordinator release | `evaluations`, `panels` | `/evaluator/poster-day`, `/coordinator/evaluations` | `evaluation_sessions`, `batch_milestones.required_evaluators`, `evaluations`, `evaluation_scores` | Phase 4 |
| **FR-D1** | M | Website Req §4, §5; Handbook Evaluation | Automatic weighted component scores, FYP-I evaluation `/100`, 60% share + supervisor `/40`, full internal precision (`numeric(12,6)`), 2-decimal display | `grading`, `results` | `/coordinator/results`, `/student/results` | `grading_schemes`, `scheme_phases`, `scheme_components`, `evaluations`, `supervisor_marks`, `result_publications`, `student_results` | Phase 5 |
| **FR-D2** | M | Website Req §4, §7 | Batch marks sheet with components in columns, group filter, Excel export | `results`, `exports` | `/coordinator/results` | `result_publications`, `student_results` | Phase 5 |
| **FR-D3** | M | Website Req §4, §5 | Missing marks dashboard; blank/Pending before closure, zero only on documented batch closure | `results` | `/coordinator/results/missing` | `group_milestones`, `evaluations`, `result_publications` | Phase 5 |
| **FR-D4** | S | Website Req §4, §5; Handbook Evaluation; Industry Rubric | FYP-II totals (Progress 20%, Industry Panel 50%, Final Report 30%) using approved FYP-II scheme version | `grading`, `results` | `/coordinator/results` | `scheme_phases`, `scheme_components`, `grade_bands`, `grade_adjustments`, `student_results` | Phase 5 |
| **FR-E1** | M | Website Req §4 | Per-group document checklist marking expected/received/verified with timestamp and file | `documents` | `/coordinator/checklists`, `/group/documents` | `document_requirements`, `group_document_checklist`, `document_submissions`, `submission_versions` | Phase 3 |
| **FR-E2** | M | Website Req §4, §5; Handbook Coordinator; Proposal/Report Templates | Record official Turnitin similarity % per report version; > 17% blocks acceptance absent audited coordinator override | `compliance`, `audit` | `/coordinator/compliance` | `document_compliance_checks`, `compliance_overrides`, `stored_files` | Phase 3 |
| **FR-E3** | S | Website Req §4, §5; Handbook Step 5 & Report Template | Handbook compliance checklist per group (FYP-I Ch. 1–2 + FYP-II plan, 45% implementation, 2 iterations, report sections) | `compliance`, `documents` | `/supervisor/reviews`, `/coordinator/compliance` | `document_compliance_checks` (`check_type='handbook'`), `document_reviews` | Phase 3 |
| **FR-F1** | M | Website Req §2, §4 | Create panels with members; allocate groups; detect & block supervisor-evaluator conflict unless coordinator approves non-self exception | `panels`, `audit` | `/coordinator/panels` | `panels`, `panel_members`, `group_panel_assignments`, `evaluator_exceptions` | Phase 4 |
| **FR-F2** | C | Website Req §4; Handbook Step 2 | Record defense dates, times, and rooms (optional for general stages, required for Scope scheduling) | `panels`, `evaluations` | `/coordinator/schedules` | `evaluation_sessions` (`scheduled_at`, `room`) | Phase 4 |
| **FR-G1** | M | Website Req §4; Handbook Tables 1A/1B | Set batch milestones, deadlines, late policies, and authenticated upload link expiry | `milestones` | `/coordinator/milestones` | `milestone_definitions`, `batch_milestones`, `group_milestones`, `milestone_overrides` | Phase 3 |
| **FR-G2** | M | Website Req §4 | Display next milestone, effective deadline, and submission link on student dashboard | `milestones` | `/student/dashboard` | `group_milestones`, `batch_milestones`, `milestone_overrides` | Phase 3 |
| **FR-G3** | C | Website Req §4 | Optional pre-deadline email/in-app reminders | `notifications` | `/notifications` | `notifications` | Phase 7 |
| **FR-H1** | M | Website Req §4, §7; Handbook Step 2 | Compile per-group anonymized Word & PDF feedback docs; preview/hold/approve gate; batch email with To/Cc snapshot, retry logs & mail-merge CSV export | `feedback`, `exports` | `/coordinator/feedback`, `/group/feedback` | `feedback_templates`, `stage_feedback`, `feedback_delivery_batches`, `email_delivery_logs`, `feedback_recipients`, `review_comments` | Phase 7 |
| **FR-I1** | M | Website Req §4; Idea Submission Form | Industry partner registration/invitation & multi-role idea submission (title, difficulty, problem, 2–5 references, deliverables, skills, data, duration, NDA notes) | `industry`, `ideas` | `/industry/ideas`, `/ideas/new` | `industry_organizations`, `industry_representatives`, `project_ideas`, `project_idea_deliverables`, `project_idea_skills`, `project_idea_resources` | Phase 3 |
| **FR-I2** | M | Website Req §4 | Coordinator review (approve, request changes, reject with reason); students browse approved ideas by sector/skills/status | `ideas` | `/coordinator/ideas`, `/ideas` | `project_ideas`, `idea_reviews` | Phase 3 |
| **FR-I3** | M | Website Req §4 | Group claims an approved idea transactionally; marked taken, linked to group/company, company notified | `ideas`, `notifications` | `/ideas/[id]` | `idea_allocations`, `proposals`, `notifications` | Phase 3 |
| **FR-I4** | S | Website Req §4 | Industry ideas subject to similarity check; private across companies; company datasets hidden without coordinator approval | `ideas`, `similarity` | `/ideas/[id]` | `project_ideas`, `project_idea_resources` (`visibility`, `approved_by`), `proposals` | Phase 3 & 6 |
| **FR-I5** | C | Website Req §4; Industry Expert Rubric | Invite verified company representative to industrial panel to score assigned FYP-II group (`/50`) | `panels`, `evaluations` | `/evaluator/sessions/[id]` | `industry_representatives`, `panel_members`, `evaluations`, `evaluation_scores` | Phase 4 |
| **FR-J1** | M | Website Req §4 | In-app authenticated file upload per milestone; coordinator sets allowed MIME types, max size, and deadline | `files`, `documents` | `/group/submissions` | `stored_files`, `document_requirements`, `document_submissions` | Phase 3 |
| **FR-J2** | M | Website Req §4 | Record uploader, timestamp, version #, effective due date; keep prior versions; block/tag late per policy; on-screen + email receipt | `documents`, `notifications` | `/group/submissions` | `submission_versions`, `notifications` | Phase 3 |
| **FR-J3** | M | Website Req §4 | Coordinator submission tracker (submitted/late/missing), scoped ZIP download & list export; supervisor/panel read own groups; feeds FR-E1/E2 | `documents`, `exports` | `/coordinator/submissions` | `group_document_checklist`, `submission_versions`, `evaluation_session_documents` | Phase 3 |
| **FR-K1** | M | Website Req §4; Handbook Scope; Scope Form & Rubric | 6th-semester Scope stage: upload scope form, schedule presentation, assign panel, score `/15` rubric, record committee outcome & comments | `scopes`, `evaluations`, `milestones` | `/group/scope`, `/coordinator/scope` | `scopes`, `scope_versions`, `scope_objectives`, `scope_declarations`, `supervisor_consents`, `evaluation_sessions`, `stage_decisions` | Phase 3 & 4 |
| **FR-K2** | M | Website Req §4; Handbook Scope | Link scope decision to group/proposal & feedback; rejected scope gets 10-day re-presentation deadline & new version; non-credit by default unless scheme weight configured | `scopes`, `milestones`, `feedback` | `/group/scope`, `/coordinator/scope` | `stage_decisions`, `milestone_overrides`, `scope_versions`, `proposal_versions` | Phase 4 |
| **FR-L1** | M | Website Req §4; Handbook Step 1 | Registration window per batch/phase; draft/submit student registration with contact info, proposed group, supervisor/idea choice, manual COMSIS confirmation | `registrations` | `/student/registration`, `/coordinator/windows` | `registration_windows`, `fyp_registrations`, `group_members` | Phase 2 |
| **FR-L2** | M | Website Req §4 | Upload transcript/result cards (PDF/image) or enter courses (code, title, credits, grade, semester); coordinator verifies against official record | `eligibility`, `files` | `/student/registration/results`, `/coordinator/eligibility` | `academic_result_uploads`, `student_course_results`, `courses`, `stored_files` | Phase 2 |
| **FR-L3** | M | Website Req §4 | Derive earned credits (latest attempt only, passed courses counted once), show deficit & failed/missing courses, auto-recalculate on change | `eligibility` | `/student/registration`, `/coordinator/eligibility` | `student_course_results`, `eligibility_checks` | Phase 2 |
| **FR-L4** | M | Website Req §4 | Coordinator sets min earned credits & prerequisites; status `eligible`/`not_eligible`/`pending_verification`; approve/reject with reason; approved students finalize into group | `eligibility`, `registrations`, `groups` | `/coordinator/eligibility` | `academic_policies`, `policy_prerequisites`, `eligibility_checks`, `fyp_registrations`, `group_members` | Phase 2 |
| **FR-L5** | M | Website Req §4; Scope Form B | Structured project title + ~500-word scope (configurable limit, live counter, 2–4 objectives, data, methods, deliverables); editable until deadline with version history; feeds similarity, scope presentation, group list & feedback | `scopes`, `similarity` | `/group/scope` | `scopes`, `scope_versions`, `scope_objectives`, `proposals` | Phase 3 |

---

## 3. Additional Official Handbook & Template Requirements Traceability

| Source Document & Section | Official Requirement | Backend Module | Primary ERD V4 Tables | Phase |
|---|---|---|---|---|
| **Handbook V2.1** — *Regular Meetings & Attendance Log* | Minimum 2 verified supervisor meeting logs before each evaluation milestone; signed attendance log per member | `progress` | `supervisor_meetings`, `meeting_attendees` | Phase 5 |
| **Handbook V2.1** — *Monthly Progress Review Form* | Monthly individual student review (Sections 1–4): student submits 3 working days prior, verified by supervisor, submitted within 1 week | `progress` | `student_progress_reviews` | Phase 5 |
| **Handbook V2.1** — *Supervisor Responsibilities* & **Proposal Format** §14 | Monthly task allocation / module-based work division per student | `progress` | `student_task_allocations` | Phase 5 |
| **Handbook V2.1** — *Miscellaneous Rules* & *Responsibilities* | Formal supervisor warning for missed appointments/non-contribution prior to HoD/In-charge referral; debarment/F requires HoD approval | `progress`, `audit` | `student_warnings`, `grade_adjustments` | Phase 5 |
| **Handbook V2.1** — *Step 2 (Lab Resources)* | Optional supervisor-approved hardware/software resource request (description, availability, cost) reviewed case-by-case | `groups` | `group_resource_requests` | Phase 5 |
| **Handbook V2.1** — *Pre-Job Fair & Job Fair* | 7th-week Pre-Job Fair demo + SRS submission, 9th-week re-eval, 80% readiness gate, Job Fair attendance & discretionary penalty up to 35% | `job_fair`, `grading` | `job_fair_participations`, `stage_decisions`, `grade_adjustments` | Phase 5 |
| **Handbook V2.1** — *Miscellaneous Rules* | Consecutive FYP-I → FYP-II registration (no frozen semester unless exempted); supervisor/idea/group change approval hierarchy (Supervisor + Committee + HoD) | `registrations`, `groups` | `academic_terms`, `fyp_registrations`, `group_change_requests`, `change_request_approvals` | Phase 2 & 4 |
| **FYP1-Annotated Reply v2.0** & **SRS** *App. Eval History* | Actionable defense/review comments tracked item-by-item with student response, exact document page/section reference, and supervisor verification | `revisions` | `review_comments`, `revision_responses`, `submission_versions` | Phase 4 |
| **Website Req §2** — *Industry Partner* | Private partner↔coordinator messaging thread without cross-company or student data exposure | `messaging` | `industry_messages` | Phase 3 |
| **User-Requested Extension** *(Not in COMSATS Docs)* | Feature-flagged RAG assistant over coordinator-approved corpus with pre-retrieval SQL ACLs and provenance | `rag` | `knowledge_documents`, `knowledge_access_rules`, `document_chunks`, `rag_query_logs`, `rag_retrieval_sources` | Phase 8 *(Gated)* |

---

## 4. Non-Functional Requirements Traceability (Website Req §8)

| NFR Area | Official Target (Website Req §8) | Architectural Mechanism | Verification Method |
|---|---|---|---|
| **Scale** | ~30 groups/batch, multi-batch retention, ≥ 5 concurrent evaluators | Indexed PostgreSQL schema, `NullPool` + Neon PgBouncer, row-level locks | Phase 7 concurrency & load benchmark |
| **Performance** | Page load `< 3s`; marks recalculation `< 2s` | Indexed SQL queries, deterministic single-transaction recalculation | Automated latency & cohort recalc test |
| **Security** | University email login, RBAC, hashed passwords, HTTPS only | Argon2id, HttpOnly/Secure/SameSite cookies, rotating refresh, default-deny RBAC+ABAC | `SECURITY_TEST_PLAN.md` suites S1–S12 |
| **Privacy** | Emails/mobiles/marks scoped to permitted roles; students never see other groups; approved hosting jurisdiction | Server-side ABAC `WHERE` predicates, separate audience DTOs, institutional hosting gate (`DEC-15`) | IDOR & field-redaction security tests |
| **Audit** | Every mark, lock, unlock, override, email send logged; append-only | DB role `fyp_app` (`INSERT, SELECT` only) + PostgreSQL immutability trigger on `audit_logs` | DB-level `UPDATE`/`DELETE` rejection test |
| **Backup** | Daily automatic backup; tested restore before go-live; full export | Neon PITR + scheduled logical `pg_dump` export; documented restore drill | Phase 7 restore drill (Production gate) |
| **Usability & Offline** | Laptop & mobile browsers; mark entry `< 5 min`; recoverable drafts on disconnect | Responsive Tailwind CSS UI; auto-saved server drafts + `localStorage` form recovery (non-sensitive form state only) | Playwright mobile/desktop + reconnect E2E |
| **Compatibility & Urdu** | Modern browsers; Word 2016+ `.docx`; correct Urdu display in comments & PDFs | UTF-8 end-to-end, `python-docx`, bundled `Noto Nastaliq Urdu` / `Noto Naskh Arabic` fonts | Urdu rendering visual & DOCX open test |
| **Maintainability** | Schemes, rubrics, thresholds (`75%`, `17%`, `3 yrs`), templates as DB settings, not code | Versioned `academic_policies`, `grading_schemes`, `rubrics`, `similarity_rules`, `feedback_templates` | Policy-version change regression tests |
