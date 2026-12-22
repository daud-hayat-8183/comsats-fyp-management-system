# COMSATS University Islamabad — FYP Management System
## ERD V4: rules, change log and implementation handoff
**Status:** proposed logical design for coordinator/group review (not a deployed database).
**Scope:** BS Business Data Analytics, FYP-0, FYP-I and FYP-II; later extension for RAG.

**Inventory:** 99 logical entities; 777 attributes; 224 foreign keys across 11 domains. The diagram is intentionally modular. This expanded model includes operational entities and optional/support entities; it does not mandate hand-building authentication framework tables.

## 1. How to use the deliverables
- PDF: master map, cross-domain relationship matrix, eleven detailed domain diagrams and sign-off page. Zoom the vector detail sheets or print at large format.
- DBML: complete editable schema; import into a DBML-compatible diagram editor or attach it in Antigravity. All cross-domain FKs are explicit. DBML is an architectural definition; not SQL migrations. PKs are UUID logical identifiers; select framework-compatible physical implementation in the next phase.
- This file: per-entity rules, source references, FK cardinalities, and policy clarification checklist. No physical data, API keys, credentials, or production connection details included.

## 2. Primary sources and interpretation
1. FYP Management Website Requirements Document(1).docx — sections 1–8 and requirement IDs FR-A1 through FR-L5, functional priorities M/S/C.
2. FYP Handbook V2.1 - Capstone(1).docx — March 2026, scope presentation, execution tables, registration, evaluation, miscellaneous rules, responsibilities, monthly progress and attendance.
3. FYP0_Scope_Presentation_Form(1).docx — group, objectives, data, methods, supervisor consent, declaration, committee decision.
4. FYP0 _Scope_Presentation_Rubric(1).docx — five criteria, max 15, decision rule.
5. FYP_Idea_Submission_Form_Updated(1).docx — all submitter roles, resources, deliverables, skills.
6. FYPI-Proposal Format - Version 2.0(1).docx — versioned proposal, ML approach, business case, categories and project work plan.
7. FYPI-Technical_Evaluation_Rubric_FYP-I(1).docx and (2).docx — identical inputs; five criteria and scoring bands, total 25.
8. FYP1-Annotated Reply - Version 2.0(1).docx — reviewer comment, response, document reference.
9. FYPII - Pre Job Fair - Software Requirement Specification(1).docx — SRS revision history, committee comments, functional/nonfunctional requirements and interfaces.
10. FYP-II-Industry Expert Evaluation Rubric(1).docx — nine criteria, total 50.
11. FYPII-Final Report Template - Version 2.0(1).docx — report format, approvals, architecture, data dictionary, implementation, AI evidence, testing and deployment.

The website requirements define application scope; the handbook and exact rubrics govern academic rules. Examples in templates (such as cafeteria ordering) are examples, not additional FYP functional requirements. Full-text RAG is user-requested, not mandatory under the website specification. Where source documents conflict, configure an approved policy and block finalization rather than guessing.

## 3. Design decisions
- One user with many roles. Application-level permission checks are independent of the login framework and further constrained by assigned group, panel, organization, phase, and release state. A technical admin is not automatically a grade administrator.
- User email/mobile stored once. Student registration number and group code are stable business identifiers. UUID references preserve history when profile details change.
- A batch is a cohort, an academic term is a semester, a phase is FYP0/1/2, a milestone is an academic requirement, a session is an evaluation attempt. These must not be conflated.
- Proposed memberships are represented by invited/pending group_members; approval and dates establish current membership. Historical membership remains valid as a grade subject.
- Unified proposal registry replaces separate archive table: origin=live/imported, archived_at and origin metadata. Live/archive search targets the same proposal/version reference; for archive imports, use only known dates and references and flag missing dates. No duplicate active and archived copy.
- Each scope and proposal has immutable submitted versions. The session references exactly the version considered, and evaluation_session_documents freezes all reviewed file versions.
- Industry ideas and companies are separated. Faculty/student/individual accounts can submit ideas. A representative belongs to an organization. Claims are transactional; confidential resources stay restricted.
- Group-level and individual evaluator sheets use the same criteria and version. Individual override target is a historical membership rather than an unqualified student ID; calculate per evaluator/group/student, mean and weighting per approved aggregation policy. Store high precision and display two decimals.
- Scope rubric is non-credit. Grade calculation for FYP-I uses evaluation score × 0.6 + supervisor /40, subject to approved adjustments. FYP-II scheme interpretation must be approved. No hand-entered final result.
- Shared feedback does not include private individual marks of other members. Internal evaluator comments and identities must be suppressed from student outputs. Word/PDF files generated and released only after preview/approval; email send list frozen.
- Private submission storage, exact file hash, immutable versions, separate checklists for missing items, repeat compliance checks and explicitly approved overrides.
- Audit targets are intentionally polymorphic (entity_type/entity_key), so deletion or historical change does not erase evidence; no FK on that target. Actor FK is nullable for system jobs. No password hashes/secrets/AI prompts in audit fields.
- RAG logs minimal metadata; separate searchable proposal corpus and approved RAG knowledge sources. A student cannot use RAG to obtain full private archived/current proposals. External AI data transfer and hosting need institutional permission.

## 4. Changes from ERD V3 (all original entities accounted for)
| V3 entity | V4 treatment |
|---|---|
| `users` | Retained; identity separated from multi-role grants, permissions and faculty/industry profiles. |
| `audit_logs` | Retained; old/new values, reason, actor, timestamp; append-only. |
| `archive_proposals` | Merged into proposals + proposal_versions with origin, archive date and historical source metadata. |
| `scope_objectives` | Retained; tied to scope_versions, not mutable scope identity. |
| `students` | Retained; unique registration number, batch; credits derived from verified course attempts. |
| `group_members` | Retained; invited/approved history, individual grade targets. |
| `group_panel_assignments` | Retained; exact group_milestone, panel and validity period. |
| `industrials` | Split into industry_organizations and industry_representatives, separate roles. |
| `proposal_similarity_checks` | Split into similarity_check_runs, similarity_matches, rules, overrides and proposal_embeddings. |
| `scopes` | Retained as scope header + scope_versions and declarations. |
| `supervisor_marks` | Retained; per individual phase registration and supervisor assignment, linked progress evidence. |
| `batches` | Retained; policy, grading scheme, term-based registration/milestones. |
| `schemes` | Renamed grading_schemes; versioned scheme_phases and grade_bands. |
| `scheme_components` | Retained; phase-specific weights, raw maxima, milestone type. |
| `project_ideas` | Retained; submitters from multiple roles, reviews and allocations. |
| `proposals` | Retained; unified historical/current proposal with version records. |
| `document_submissions` | Retained as logical submission; checklist and immutable versions. |
| `batch_milestones` | Retained; academic term and stable milestone definition; per-group instances. |
| `milestones` | Renamed milestone_overrides, true deadline-extension history. |
| `panels` | Retained; batch and purpose. |
| `rubrics` | Retained; rubric version, milestone type, optional scheme component and acceptance threshold. |
| `project_idea_deliverables` | Retained; ordered list. |
| `project_idea_skills` | Retained; normalized labels. |
| `document_reviews` | Retained; review exact immutable upload, authorized reviewer. |
| `document_compliance_checks` | Retained; official Turnitin evidence, check type, limit and overrides. |
| `stage_decisions` | Retained; session-specific outcomes, reasons and supersession history. |
| `panel_members` | Retained; role, joined/left dates and conflict exceptions. |
| `rubric_criteria` | Retained; descriptions, CLO mapping, bands, scope minima. |
| `evaluations` | Retained; independent evaluator, group or membership target, session and release. |
| `project_idea_resources` | Retained; private resource visibility and approvals. |
| `feedback_recipients` | Retained; frozen recipient snapshot per delivery attempt. |
| `stage_feedback` | Retained; document version, template, hold, approval and release. |
| `supervisor_progress_reports` | Retained; historical group reports, individual reviews and attendance supplements. |
| `evaluation_scores` | Retained; criterion per evaluation with no duplicate criterion. |
| `fyp_groups` | Retained; permanent group code, status, batch, supervisor history. |

## 5. Requirements traceability
| Requirement IDs | Main entity coverage / implementation |
|---|---|
| A1–A4 | batches, grading_schemes, students, fyp_groups, group_members, change requests; unique codes, contacts and historical marks |
| A5–A6 | import_batches, users/students/groups and assignments; preview, error validation, atomic import and scoped search/export |
| B1–B5 | proposals/versions, similarity rules/runs/matches/overrides, proposal_embeddings; archive, lock, student search logging, metadata-only results |
| C1–C7 | rubrics/criteria/bands, grading schemes, sessions, evaluations/scores; version locks, group/individual target, multiple evaluators and criterion validation |
| C8–C11 | supervisor_marks, supervisor_progress_reports, evaluation signed_sheet_file_id, panel/session scoring, release and minimum evaluator requirement |
| D1–D4 | scheme phases/components, supervisor_marks, grade adjustments/bands, result_publications/student_results; computed marks, pending/missing flags, sheet exports |
| E1–E3 | document_requirements/checklist/submissions/versions/reviews/compliance checks and overrides; handbook checks and official Turnitin |
| F1–F2 | panels, members, allocations, evaluator_exceptions, evaluation_sessions (date/room optional), conflict warning and authorized exception |
| G1–G3 | milestone_definitions, batch/group milestones, milestone_overrides, notifications (deadline reminders optional) |
| H1 | feedback templates, stage_feedback, delivery batches, email logs, recipients, audit; previews, hold, retry, Word/PDF and export |
| I1–I5 | industry organizations/representatives, ideas/reviews/resources/skills/deliverables/allocations, private industry messages and explicitly assigned panel membership |
| J1–J3 | stored_files, document requirements, checklist, submission versions, receipt notification; history, late policy, ZIP/export backend |
| K1–K2 | scopes/versions/objectives, declarations, consent, group milestones, scope rubric/session/decision/override; non-credit gates and re-presentation |
| L1–L5 | windows, registrations, students, provisional group memberships, uploaded results, course attempts, prerequisite policy, eligibility checks and versioned scope |
| Handbook extra | academic_terms, supervisor meetings/attendees, monthly student progress, tasks/warnings, group changes/approvals, job fair participation and resource requests |
| Annotated reply | review_comments, revision_responses, document/submission history, supervisor verification |
| RAG extension | approved knowledge_documents, access_rules, document_chunks, processing_jobs, rag_query_logs and retrieval_sources |

Non-functional requirements are architecture and test obligations, not new relational entities: mobile/laptop accessibility, Urdu display, performance within 3 seconds for pages / 2 seconds recalculation, about 30 groups per cohort and five concurrent evaluators, backup and restore, private storage, approved hosting jurisdiction, recoverable drafts, HTTPS and permissions. Full offline system, university SIS integration and in-system plagiarism detection remain excluded.

## 6. Per-entity data dictionary and relationship constraints
Column notation: PK primary key, FK foreign key, UQ unique, NN mandatory, NULL nullable. For each FK: dependent row points to exactly one parent if required, otherwise zero or one; referenced row can have zero or many children except a unique FK, which allows zero or one. Minimum counts and conditional relationships are enforced at workflow checkpoints, not by crow-foot notation alone. All FK targets are PKs. Composite and partial uniqueness need database migrations.

### M01 — Identity & authorization

#### `users`
Central identity record; passwords are owned by the chosen auth framework.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `user_id` | `uuid` | PK NOT NULL | — |
| `full_name` | `varchar(150)` | NOT NULL | — |
| `email` | `varchar(255)` | NOT NULL UQ | — |
| `mobile` | `varchar(30)` | NULL | — |
| `account_status` | `varchar(24)` | NOT NULL | — |
| `email_verified_at` | `timestamptz` | NULL | — |
| `created_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** Case-insensitive email uniqueness; inactive accounts deny access; internal institutional email and external invitation rules. Physical authentication/session tables are framework-managed.

**Source:** Req §2, §8; FR-A3, I1

#### `roles`
Stable application role definitions.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `role_id` | `uuid` | PK NOT NULL | — |
| `role_code` | `varchar(40)` | NOT NULL UQ | — |
| `role_name` | `varchar(100)` | NOT NULL | — |

**Constraints / behavior:** Coordinator, student, supervisor, faculty evaluator, industry partner, authorized industry evaluator; HoD/committee approver and technical admin only where delegated.

**Source:** Req §2; Handbook Miscellaneous

#### `permissions`
Named atomic application permissions.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `permission_id` | `uuid` | PK NOT NULL | — |
| `permission_code` | `varchar(80)` | NOT NULL UQ | — |
| `description` | `text` | NOT NULL | — |

**Constraints / behavior:** Default deny; permission does not replace record/field scoping.

**Source:** Req §2, §8

#### `user_roles`
Multi-role assignment with provenance and revocation.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `user_role_id` | `uuid` | PK NOT NULL | — |
| `user_id` | `uuid` | FK NOT NULL | `users.user_id` |
| `role_id` | `uuid` | FK NOT NULL | `roles.role_id` |
| `granted_by` | `uuid` | FK  NULL | `users.user_id` |
| `granted_at` | `timestamptz` | NOT NULL | — |
| `revoked_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** At most one active grant per (user_id, role_id); only authorized grantor; audit all changes.

**Source:** Req §2

#### `role_permissions`
Many-to-many permission mapping.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `role_permission_id` | `uuid` | PK NOT NULL | — |
| `role_id` | `uuid` | FK NOT NULL | `roles.role_id` |
| `permission_id` | `uuid` | FK NOT NULL | `permissions.permission_id` |

**Constraints / behavior:** UQ(role_id, permission_id). Privilege changes audited.

**Source:** Req §2, §8

#### `faculty_profiles`
Verified faculty eligibility and specialization.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `faculty_id` | `uuid` | PK NOT NULL | — |
| `user_id` | `uuid` | FK NOT NULL UQ | `users.user_id` |
| `department` | `varchar(120)` | NOT NULL | — |
| `employment_type` | `varchar(30)` | NOT NULL | — |
| `is_active` | `boolean` | NOT NULL | — |
| `verified_by` | `uuid` | FK  NULL | `users.user_id` |
| `verified_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** Supervisor must be active verified full-time DMS faculty; approved external experts are not assumed to be supervisors.

**Source:** Handbook Scope; Step 1

#### `industry_organizations`
Organization identity, independent of individual representatives.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `organization_id` | `uuid` | PK NOT NULL | — |
| `company_name` | `varchar(200)` | NOT NULL | — |
| `sector` | `varchar(100)` | NULL | — |
| `contact_email` | `varchar(255)` | NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |

**Constraints / behavior:** Private organization records; authorized representative membership required.

**Source:** FR-I1–I5

#### `industry_representatives`
Industry users associated with organizations.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `representative_id` | `uuid` | PK NOT NULL | — |
| `user_id` | `uuid` | FK NOT NULL | `users.user_id` |
| `organization_id` | `uuid` | FK NOT NULL | `industry_organizations.organization_id` |
| `designation` | `varchar(100)` | NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `verified_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** UQ(user_id, organization_id); active verified relation; industrial evaluation needs explicit panel assignment.

**Source:** FR-I1–I5

### M02 — Academic eligibility & registration

#### `batches`
Cohort and versioned academic rules; never delete historical cohorts.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `batch_id` | `uuid` | PK NOT NULL | — |
| `batch_code` | `varchar(24)` | NOT NULL UQ | — |
| `batch_name` | `varchar(100)` | NOT NULL | — |
| `scheme_id` | `uuid` | FK NOT NULL | `grading_schemes.scheme_id` |
| `policy_id` | `uuid` | FK NOT NULL | `academic_policies.policy_id` |
| `start_date` | `date` | NOT NULL | — |
| `end_date` | `date` | NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |

**Constraints / behavior:** Dates ordered; freeze referenced scheme/policy versions; Fall 23 first load.

**Source:** FR-A1; Req §5

#### `academic_policies`
Versioned confirmed and unresolved academic parameters.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `policy_id` | `uuid` | PK NOT NULL | — |
| `version` | `varchar(30)` | NOT NULL UQ | — |
| `min_earned_credits` | `numeric(6,2)` | NULL | — |
| `turnitin_limit_pct` | `numeric(5,2)` | NOT NULL | — |
| `scope_word_limit` | `integer` | NULL | — |
| `progress_report_interval_days` | `integer` | NULL | — |
| `min_group_size` | `smallint` | NOT NULL | — |
| `max_group_size` | `smallint` | NOT NULL | — |
| `supervisor_capacity` | `smallint` | NOT NULL | — |
| `scope_max_attempts` | `smallint` | NOT NULL | — |
| `resubmission_days` | `smallint` | NOT NULL | — |
| `meeting_logs_min` | `smallint` | NOT NULL | — |
| `fyp1_expected_pct` | `numeric(5,2)` | NOT NULL | — |
| `fyp1_recommended_iterations` | `smallint` | NOT NULL | — |
| `job_fair_expected_pct` | `numeric(5,2)` | NOT NULL | — |
| `job_fair_penalty_cap_pct` | `numeric(5,2)` | NOT NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `approved_by` | `uuid` | FK  NULL | `users.user_id` |
| `approved_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** Seed documented group min/max 2/4, supervisor 4, scope attempts 2, resubmit 10 days, meeting min 2, progress 45%, iterations 2, job fair 80%, cap 35%, Turnitin 17%; scope about 500 words configurable. Minimum credits unresolved; do not auto-approve until configured. Activate immutable versions.

**Source:** FR-L3/L4; Handbook Scope, Misc, Responsibilities, pre-job fair

#### `students`
Student identity distinct from user credentials; registration number is permanent.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `student_id` | `uuid` | PK NOT NULL | — |
| `user_id` | `uuid` | FK NOT NULL UQ | `users.user_id` |
| `registration_no` | `varchar(40)` | NOT NULL UQ | — |
| `batch_id` | `uuid` | FK NOT NULL | `batches.batch_id` |
| `specialization` | `varchar(100)` | NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |

**Constraints / behavior:** Do not store manually computed credit hours as authoritative; missing contact details flagged in import.

**Source:** FR-A3, L1–L4

#### `courses`
Catalog of unique program course codes.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `course_id` | `uuid` | PK NOT NULL | — |
| `course_code` | `varchar(30)` | NOT NULL UQ | — |
| `course_title` | `varchar(200)` | NOT NULL | — |
| `default_credit_hours` | `numeric(5,2)` | NOT NULL | — |

**Constraints / behavior:** Positive credits; attempt credit hours preserve historic values.

**Source:** FR-L2/L3

#### `policy_prerequisites`
Course prerequisites required by a policy version.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `prerequisite_id` | `uuid` | PK NOT NULL | — |
| `policy_id` | `uuid` | FK NOT NULL | `academic_policies.policy_id` |
| `course_id` | `uuid` | FK NOT NULL | `courses.course_id` |

**Constraints / behavior:** UQ(policy_id, course_id); coordinator configures approved prerequisites.

**Source:** FR-L4

#### `academic_result_uploads`
Original transcript or result card, verification and evidence.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `upload_id` | `uuid` | PK NOT NULL | — |
| `student_id` | `uuid` | FK NOT NULL | `students.student_id` |
| `file_id` | `uuid` | FK NOT NULL | `stored_files.file_id` |
| `submitted_at` | `timestamptz` | NOT NULL | — |
| `verification_status` | `varchar(24)` | NOT NULL | — |
| `verified_by` | `uuid` | FK  NULL | `users.user_id` |
| `verified_at` | `timestamptz` | NULL | — |
| `verification_note` | `text` | NULL | — |

**Constraints / behavior:** Restricted to student and authorized coordinator; approved uploads are immutable records.

**Source:** FR-L2

#### `student_course_results`
Course attempts used for credits and eligibility.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `course_result_id` | `uuid` | PK NOT NULL | — |
| `student_id` | `uuid` | FK NOT NULL | `students.student_id` |
| `course_id` | `uuid` | FK NOT NULL | `courses.course_id` |
| `source_upload_id` | `uuid` | FK  NULL | `academic_result_uploads.upload_id` |
| `semester_code` | `varchar(24)` | NOT NULL | — |
| `attempt_no` | `smallint` | NOT NULL | — |
| `credit_hours` | `numeric(5,2)` | NOT NULL | — |
| `grade` | `varchar(12)` | NOT NULL | — |
| `outcome` | `varchar(20)` | NOT NULL | — |
| `verification_status` | `varchar(24)` | NOT NULL | — |
| `verified_by` | `uuid` | FK  NULL | `users.user_id` |
| `verified_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** UQ(student_id, course_id, attempt_no); attempt >=1; latest attempt only, passed credits counted once, source must belong to student. Derive earned credits; preserve prior attempts.

**Source:** FR-L2/L3

#### `registration_windows`
Registration access windows per batch and phase.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `window_id` | `uuid` | PK NOT NULL | — |
| `batch_id` | `uuid` | FK NOT NULL | `batches.batch_id` |
| `term_id` | `uuid` | FK NOT NULL | `academic_terms.term_id` |
| `phase` | `varchar(12)` | NOT NULL | — |
| `opens_at` | `timestamptz` | NOT NULL | — |
| `closes_at` | `timestamptz` | NOT NULL | — |
| `created_by` | `uuid` | FK NOT NULL | `users.user_id` |

**Constraints / behavior:** Phase FYP0, FYP1, FYP2; closes after opens; no overlapping active windows for same batch/phase.

**Source:** FR-L1; Handbook Step 1

#### `fyp_registrations`
Individual registration attempt and final decision across stages.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `registration_id` | `uuid` | PK NOT NULL | — |
| `student_id` | `uuid` | FK NOT NULL | `students.student_id` |
| `window_id` | `uuid` | FK NOT NULL | `registration_windows.window_id` |
| `group_id` | `uuid` | FK  NULL | `fyp_groups.group_id` |
| `attempt_no` | `smallint` | NOT NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `comsis_confirmed_at` | `timestamptz` | NULL | — |
| `submitted_at` | `timestamptz` | NULL | — |
| `decided_by` | `uuid` | FK  NULL | `users.user_id` |
| `decided_at` | `timestamptz` | NULL | — |
| `decision_reason` | `text` | NULL | — |

**Constraints / behavior:** UQ(student_id, window_id, attempt_no); only one active approved registration per student and academic phase; FYP1 gate accepted scope; FYP2 gate FYP1 pass and consecutive term unless approved policy exemption; verify external COMSIS registration manually (no integration).

**Source:** FR-L1–L4; Handbook Scope, Step 1, II

#### `eligibility_checks`
Historical recalculation and reviewer decision per registration.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `eligibility_id` | `uuid` | PK NOT NULL | — |
| `registration_id` | `uuid` | FK NOT NULL | `fyp_registrations.registration_id` |
| `policy_id` | `uuid` | FK NOT NULL | `academic_policies.policy_id` |
| `earned_credits` | `numeric(6,2)` | NOT NULL | — |
| `required_credits` | `numeric(6,2)` | NULL | — |
| `failed_or_missing` | `jsonb` | NOT NULL | — |
| `result_evidence` | `jsonb` | NOT NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `calculated_at` | `timestamptz` | NOT NULL | — |
| `reviewed_by` | `uuid` | FK  NULL | `users.user_id` |
| `reviewed_at` | `timestamptz` | NULL | — |
| `review_reason` | `text` | NULL | — |

**Constraints / behavior:** Evidence snapshot of verified results and requirement version; recompute on change; not eligible/pending/eligible; final approval by coordinator.

**Source:** FR-L3/L4

#### `academic_terms`
Chronological university semesters, independent of cohort.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `term_id` | `uuid` | PK NOT NULL | — |
| `term_code` | `varchar(24)` | NOT NULL UQ | — |
| `sequence_no` | `integer` | NOT NULL UQ | — |
| `starts_on` | `date` | NOT NULL | — |
| `ends_on` | `date` | NOT NULL | — |

**Constraints / behavior:** Dates ordered and nonoverlapping; consecutive term rule uses sequence_no; support repeat registrations in later terms.

**Source:** Handbook Miscellaneous; Steps 1, II

### M03 — Groups & supervision

#### `fyp_groups`
Stable group identity with lifecycle and permanent public code.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `group_id` | `uuid` | PK NOT NULL | — |
| `batch_id` | `uuid` | FK NOT NULL | `batches.batch_id` |
| `group_code` | `varchar(40)` | NOT NULL UQ | — |
| `group_title` | `varchar(250)` | NOT NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `finalized_at` | `timestamptz` | NULL | — |
| `created_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** Draft groups may be proposed; minimum 2 maximum 4 at scope submission/finalization; code never reused; approved title derived/synchronized from accepted proposal version.

**Source:** FR-A2/A4, L1/L5; Handbook Scope

#### `group_members`
Temporal membership including historical grading targets.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `membership_id` | `uuid` | PK NOT NULL | — |
| `group_id` | `uuid` | FK NOT NULL | `fyp_groups.group_id` |
| `student_id` | `uuid` | FK NOT NULL | `students.student_id` |
| `status` | `varchar(24)` | NOT NULL | — |
| `invited_at` | `timestamptz` | NOT NULL | — |
| `joined_at` | `timestamptz` | NULL | — |
| `left_at` | `timestamptz` | NULL | — |
| `approved_by` | `uuid` | FK  NULL | `users.user_id` |

**Constraints / behavior:** Prevent overlapping active approved membership in multiple groups; preserve prior membership for grading; group batch matches student registration unless authorized change. Proposed/invited rows support registration.

**Source:** FR-A3/A4, L1/L4

#### `supervisor_assignments`
Time-bound primary or approved co-supervisor assignment.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `supervisor_assignment_id` | `uuid` | PK NOT NULL | — |
| `group_id` | `uuid` | FK NOT NULL | `fyp_groups.group_id` |
| `faculty_id` | `uuid` | FK NOT NULL | `faculty_profiles.faculty_id` |
| `assignment_role` | `varchar(20)` | NOT NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `assigned_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `assigned_at` | `timestamptz` | NOT NULL | — |
| `ended_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** One active primary supervisor per group; verify DMS full-time; enforce capacity with transaction lock; co-supervision only if approved policy.

**Source:** Handbook Scope, Supervisor; Proposal template

#### `supervisor_consents`
Consent to supervise; tied to exact scope version.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `consent_id` | `uuid` | PK NOT NULL | — |
| `supervisor_assignment_id` | `uuid` | FK NOT NULL | `supervisor_assignments.supervisor_assignment_id` |
| `scope_version_id` | `uuid` | FK NOT NULL | `scope_versions.scope_version_id` |
| `consent_status` | `varchar(24)` | NOT NULL | — |
| `signed_at` | `timestamptz` | NULL | — |
| `evidence_file_id` | `uuid` | FK  NULL | `stored_files.file_id` |

**Constraints / behavior:** UQ(supervisor_assignment_id, scope_version_id); consent only by assigned supervisor; scope and assignment must match group.

**Source:** Scope form C; Handbook Scope

#### `group_change_requests`
Formal requests to change title/idea/member/supervisor, or exemption.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `request_id` | `uuid` | PK NOT NULL | — |
| `group_id` | `uuid` | FK NOT NULL | `fyp_groups.group_id` |
| `requested_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `request_type` | `varchar(30)` | NOT NULL | — |
| `proposed_change` | `jsonb` | NOT NULL | — |
| `reason` | `text` | NOT NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `submitted_at` | `timestamptz` | NOT NULL | — |
| `resolved_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** Structured payload with validated references; no direct change after finalization; preserve old records; required approvals depend on type and phase.

**Source:** Handbook Scope, Misc rules; FR-A4

#### `change_request_approvals`
Committee, supervisor, HoD decision records.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `approval_id` | `uuid` | PK NOT NULL | — |
| `request_id` | `uuid` | FK NOT NULL | `group_change_requests.request_id` |
| `approver_id` | `uuid` | FK NOT NULL | `users.user_id` |
| `approval_capacity` | `varchar(30)` | NOT NULL | — |
| `decision` | `varchar(24)` | NOT NULL | — |
| `reason` | `text` | NULL | — |
| `decided_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** UQ(request_id, approver_id, approval_capacity); enforce required approval policy and audit effective changes.

**Source:** Handbook Miscellaneous, Scope

#### `group_resource_requests`
Optional resource application for hardware/software and allocation case-by-case.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `resource_request_id` | `uuid` | PK NOT NULL | — |
| `group_id` | `uuid` | FK NOT NULL | `fyp_groups.group_id` |
| `requested_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `description` | `text` | NOT NULL | — |
| `availability` | `text` | NULL | — |
| `estimated_cost` | `numeric(12,2)` | NULL | — |
| `currency_code` | `char(3)` | NULL | — |
| `supervisor_approved_at` | `timestamptz` | NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `decided_by` | `uuid` | FK  NULL | `users.user_id` |
| `decided_at` | `timestamptz` | NULL | — |
| `decision_reason` | `text` | NULL | — |

**Constraints / behavior:** Not a procurement system; supervisor approval and authorized committee disposition; equipment provision is not guaranteed.

**Source:** Handbook Step 2 (supplementary)

### M04 — Project ideas, scope & proposals

#### `project_ideas`
Idea submissions from any eligible source, not only industry.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `idea_id` | `uuid` | PK NOT NULL | — |
| `submitted_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `representative_id` | `uuid` | FK  NULL | `industry_representatives.representative_id` |
| `title` | `varchar(250)` | NOT NULL | — |
| `problem_statement` | `text` | NOT NULL | — |
| `difficulty_level` | `varchar(24)` | NOT NULL | — |
| `data_available` | `text` | NULL | — |
| `duration` | `varchar(100)` | NULL | — |
| `confidentiality_notes` | `text` | NULL | — |
| `submission_cutoff` | `timestamptz` | NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `created_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** Representative must belong to submitter if linked. Confidential content private; edit only until cut-off and assignment. Approve before discovery.

**Source:** FR-I1–I4; Idea form

#### `idea_reviews`
Review history including changes requested, decisions and reasons.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `idea_review_id` | `uuid` | PK NOT NULL | — |
| `idea_id` | `uuid` | FK NOT NULL | `project_ideas.idea_id` |
| `reviewer_id` | `uuid` | FK NOT NULL | `users.user_id` |
| `decision` | `varchar(24)` | NOT NULL | — |
| `reason` | `text` | NULL | — |
| `reviewed_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** Coordinator decisions logged; approved public-facing content only.

**Source:** FR-I2

#### `project_idea_deliverables`
Expected artifacts for a suggested idea.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `deliverable_id` | `uuid` | PK NOT NULL | — |
| `idea_id` | `uuid` | FK NOT NULL | `project_ideas.idea_id` |
| `deliverable_description` | `text` | NOT NULL | — |
| `sequence` | `smallint` | NOT NULL | — |

**Constraints / behavior:** UQ(idea_id, sequence); positive sequence.

**Source:** FR-I1; Idea form

#### `project_idea_skills`
Prerequisite skills used for filtering.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `skill_id` | `uuid` | PK NOT NULL | — |
| `idea_id` | `uuid` | FK NOT NULL | `project_ideas.idea_id` |
| `skill_name` | `varchar(120)` | NOT NULL | — |

**Constraints / behavior:** UQ(idea_id, skill_name) using normalized skill name.

**Source:** FR-I1/I2; Idea form

#### `project_idea_resources`
References or approved private data resources.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `resource_id` | `uuid` | PK NOT NULL | — |
| `idea_id` | `uuid` | FK NOT NULL | `project_ideas.idea_id` |
| `resource_name` | `varchar(200)` | NOT NULL | — |
| `resource_url` | `text` | NULL | — |
| `file_id` | `uuid` | FK  NULL | `stored_files.file_id` |
| `resource_description` | `text` | NULL | — |
| `visibility` | `varchar(24)` | NOT NULL | — |
| `approved_by` | `uuid` | FK  NULL | `users.user_id` |

**Constraints / behavior:** 2–5 references requested by form; never expose company-supplied data without approval. Require URL or file.

**Source:** FR-I1/I4; Idea form

#### `idea_allocations`
Historical exclusive claim by a group.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `allocation_id` | `uuid` | PK NOT NULL | — |
| `idea_id` | `uuid` | FK NOT NULL | `project_ideas.idea_id` |
| `group_id` | `uuid` | FK NOT NULL | `fyp_groups.group_id` |
| `allocated_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `allocated_at` | `timestamptz` | NOT NULL | — |
| `released_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** At most one active allocation per exclusive idea and per group's selected idea; lock transaction; notify company.

**Source:** FR-I3

#### `proposals`
Canonical live and historical proposal identity; archived records stay searchable.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `proposal_id` | `uuid` | PK NOT NULL | — |
| `group_id` | `uuid` | FK  NULL | `fyp_groups.group_id` |
| `idea_id` | `uuid` | FK  NULL | `project_ideas.idea_id` |
| `origin` | `varchar(24)` | NOT NULL | — |
| `historical_batch` | `varchar(100)` | NULL | — |
| `original_proposal_date` | `date` | NULL | — |
| `source_reference` | `text` | NULL | — |
| `outcome` | `varchar(24)` | NOT NULL | — |
| `archived_at` | `timestamptz` | NULL | — |
| `created_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** Live proposals require group. Imported archive records may omit group and must have source/year; unknown date means reuse lock needs human review. One active accepted proposal per group. Replaces archive_proposals with unified searchable records.

**Source:** FR-B1/B2/B3/B5, I4

#### `proposal_versions`
Immutable proposal text/version used for checks and defenses.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `proposal_version_id` | `uuid` | PK NOT NULL | — |
| `proposal_id` | `uuid` | FK NOT NULL | `proposals.proposal_id` |
| `version_no` | `integer` | NOT NULL | — |
| `title` | `varchar(250)` | NOT NULL | — |
| `summary` | `text` | NOT NULL | — |
| `scope_version_id` | `uuid` | FK  NULL | `scope_versions.scope_version_id` |
| `submission_version_id` | `uuid` | FK  NULL | `submission_versions.submission_version_id` |
| `created_by` | `uuid` | FK  NULL | `users.user_id` |
| `submitted_at` | `timestamptz` | NULL | — |
| `created_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** UQ(proposal_id, version_no); draft editable until submitted; immutable submitted version. Link scope/submission within same group. Original date used in reuse rule.

**Source:** FR-B1/B5, J2, L5; Proposal format

#### `scopes`
Scope identity belonging to one group.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `scope_id` | `uuid` | PK NOT NULL | — |
| `group_id` | `uuid` | FK NOT NULL | `fyp_groups.group_id` |
| `created_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** UQ(group_id); version history holds revisions; accepted version determined by stage decision.

**Source:** FR-K1/K2, L5

#### `scope_versions`
Structured one-page/approx. 500-word scope versions.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `scope_version_id` | `uuid` | PK NOT NULL | — |
| `scope_id` | `uuid` | FK NOT NULL | `scopes.scope_id` |
| `version_no` | `integer` | NOT NULL | — |
| `title` | `varchar(250)` | NOT NULL | — |
| `problem_statement` | `text` | NOT NULL | — |
| `data_description` | `text` | NOT NULL | — |
| `methods` | `text` | NOT NULL | — |
| `expected_deliverables` | `text` | NOT NULL | — |
| `organization_id` | `uuid` | FK  NULL | `industry_organizations.organization_id` |
| `submission_version_id` | `uuid` | FK  NULL | `submission_versions.submission_version_id` |
| `created_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `submitted_at` | `timestamptz` | NULL | — |
| `created_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** UQ(scope_id, version_no); configured word limit; objectives 2–4 at submission; preserve submitted versions and exact scope upload (same group). Only one approved active version.

**Source:** FR-K1/K2/L5; Scope form B

#### `scope_objectives`
Ordered structured objectives for a particular scope version.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `objective_id` | `uuid` | PK NOT NULL | — |
| `scope_version_id` | `uuid` | FK NOT NULL | `scope_versions.scope_version_id` |
| `objective_text` | `text` | NOT NULL | — |
| `sequence` | `smallint` | NOT NULL | — |

**Constraints / behavior:** UQ(scope_version_id, sequence); 2–4 at submission.

**Source:** Scope form B

#### `scope_declarations`
Individual originality and finalization declaration.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `declaration_id` | `uuid` | PK NOT NULL | — |
| `scope_version_id` | `uuid` | FK NOT NULL | `scope_versions.scope_version_id` |
| `membership_id` | `uuid` | FK NOT NULL | `group_members.membership_id` |
| `declared_at` | `timestamptz` | NOT NULL | — |
| `evidence_file_id` | `uuid` | FK  NULL | `stored_files.file_id` |

**Constraints / behavior:** UQ(scope_version_id, membership_id); member must be in scope group; all active members consent before presentation.

**Source:** Scope form D

### M05 — Milestones, panels & decisions

#### `milestone_definitions`
Stable stage and milestone codes, shared with grading components.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `milestone_type_id` | `uuid` | PK NOT NULL | — |
| `milestone_code` | `varchar(50)` | NOT NULL UQ | — |
| `phase` | `varchar(12)` | NOT NULL | — |
| `title` | `varchar(200)` | NOT NULL | — |
| `is_evaluation` | `boolean` | NOT NULL | — |
| `default_week` | `smallint` | NULL | — |

**Constraints / behavior:** FYP0/1/2; distinct scope, proposal, technical, poster, report, progress, pre-job fair, industrial, final; week guidance not actual deadline.

**Source:** Handbook execution tables; FR-G1/K1

#### `batch_milestones`
Batch-level deadline, event window and late policy.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `batch_milestone_id` | `uuid` | PK NOT NULL | — |
| `batch_id` | `uuid` | FK NOT NULL | `batches.batch_id` |
| `term_id` | `uuid` | FK NOT NULL | `academic_terms.term_id` |
| `milestone_type_id` | `uuid` | FK NOT NULL | `milestone_definitions.milestone_type_id` |
| `title` | `varchar(200)` | NOT NULL | — |
| `description` | `text` | NULL | — |
| `opens_at` | `timestamptz` | NULL | — |
| `due_at` | `timestamptz` | NOT NULL | — |
| `late_policy` | `varchar(24)` | NOT NULL | — |
| `upload_link_expires_at` | `timestamptz` | NULL | — |
| `required_evaluators` | `smallint` | NULL | — |
| `created_by` | `uuid` | FK NOT NULL | `users.user_id` |

**Constraints / behavior:** UQ(batch_id, term_id, milestone_type_id); required evaluators configurable; links generated for authenticated uploads, no public access.

**Source:** FR-G1/G2, J1, C11

#### `group_milestones`
Instance of a batch milestone for a group; covers missing work.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `group_milestone_id` | `uuid` | PK NOT NULL | — |
| `group_id` | `uuid` | FK NOT NULL | `fyp_groups.group_id` |
| `batch_milestone_id` | `uuid` | FK NOT NULL | `batch_milestones.batch_milestone_id` |
| `status` | `varchar(24)` | NOT NULL | — |
| `completed_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** UQ(group_id, batch_milestone_id); same batch; derive effective due date from approved override; stage gates enforced.

**Source:** FR-E1, G2, J3, K2

#### `milestone_overrides`
Explicit group-specific extension or changed deadline history.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `override_id` | `uuid` | PK NOT NULL | — |
| `group_milestone_id` | `uuid` | FK NOT NULL | `group_milestones.group_milestone_id` |
| `previous_due_at` | `timestamptz` | NOT NULL | — |
| `revised_due_at` | `timestamptz` | NOT NULL | — |
| `decision_id` | `uuid` | FK  NULL | `stage_decisions.decision_id` |
| `reason` | `text` | NOT NULL | — |
| `approved_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `created_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** Newest valid approved override applies; no silent overwrite; links decision in same group. Atomic policy update.

**Source:** FR-K2, J2; Handbook re-evaluation

#### `panels`
Panel definition by batch, purpose and type.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `panel_id` | `uuid` | PK NOT NULL | — |
| `batch_id` | `uuid` | FK NOT NULL | `batches.batch_id` |
| `panel_name` | `varchar(150)` | NOT NULL | — |
| `panel_type` | `varchar(24)` | NOT NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |

**Constraints / behavior:** UQ(batch_id,panel_name); panel types scope/defense/technical/poster/industrial/etc.

**Source:** FR-F1

#### `panel_members`
Authorized panel seats with date history and convener role.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `panel_member_id` | `uuid` | PK NOT NULL | — |
| `panel_id` | `uuid` | FK NOT NULL | `panels.panel_id` |
| `user_id` | `uuid` | FK NOT NULL | `users.user_id` |
| `member_role` | `varchar(24)` | NOT NULL | — |
| `joined_at` | `timestamptz` | NOT NULL | — |
| `left_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** One active seat per panel/user; convener assigned where required; verified industry invite for industrial panel.

**Source:** FR-F1, I5; scope form

#### `group_panel_assignments`
Panel allocated to an exact group milestone.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `panel_assignment_id` | `uuid` | PK NOT NULL | — |
| `group_milestone_id` | `uuid` | FK NOT NULL | `group_milestones.group_milestone_id` |
| `panel_id` | `uuid` | FK NOT NULL | `panels.panel_id` |
| `assigned_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `assigned_at` | `timestamptz` | NOT NULL | — |
| `ended_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** Same batch and correct panel type; one active panel per group milestone unless approved multiple panels; historical allocations retained.

**Source:** FR-F1, K1

#### `evaluation_sessions`
Evaluation/re-evaluation attempt, schedule and exact input version.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `session_id` | `uuid` | PK NOT NULL | — |
| `group_milestone_id` | `uuid` | FK NOT NULL | `group_milestones.group_milestone_id` |
| `panel_assignment_id` | `uuid` | FK  NULL | `group_panel_assignments.panel_assignment_id` |
| `rubric_id` | `uuid` | FK NOT NULL | `rubrics.rubric_id` |
| `scope_version_id` | `uuid` | FK  NULL | `scope_versions.scope_version_id` |
| `proposal_version_id` | `uuid` | FK  NULL | `proposal_versions.proposal_version_id` |
| `attempt_no` | `smallint` | NOT NULL | — |
| `scheduled_at` | `timestamptz` | NULL | — |
| `room` | `varchar(100)` | NULL | — |
| `attendance_status` | `varchar(24)` | NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |

**Constraints / behavior:** UQ(group_milestone_id, attempt_no); schedule required for scope; same group and rubric milestone; version appropriate to stage. Scope attempt max policy; absence without approval counts rejection.

**Source:** FR-C1/C2/F2/K1; Handbook Scope

#### `evaluator_exceptions`
Explicit conflict-of-interest allowance, scoped to one evaluation session.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `exception_id` | `uuid` | PK NOT NULL | — |
| `session_id` | `uuid` | FK NOT NULL | `evaluation_sessions.session_id` |
| `evaluator_id` | `uuid` | FK NOT NULL | `users.user_id` |
| `approved_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `reason` | `text` | NOT NULL | — |
| `approved_at` | `timestamptz` | NOT NULL | — |
| `revoked_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** UQ(session_id,evaluator_id) for active exception; no self-approval; coordinator only.

**Source:** Req §2; FR-F1

#### `stage_decisions`
Committee outcome and progression gate for an evaluation attempt.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `decision_id` | `uuid` | PK NOT NULL | — |
| `session_id` | `uuid` | FK NOT NULL | `evaluation_sessions.session_id` |
| `decision` | `varchar(30)` | NOT NULL | — |
| `reason` | `text` | NULL | — |
| `adjustments_requested` | `text` | NULL | — |
| `next_deadline` | `timestamptz` | NULL | — |
| `decided_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `decided_at` | `timestamptz` | NOT NULL | — |
| `supersedes_decision_id` | `uuid` | FK  NULL | `stage_decisions.decision_id` |

**Constraints / behavior:** Append history; at most one current decision per session; scope accepted/rejected, changes as condition; other stage outcomes configurable. Must reference session for same group. Policy gate before next registration.

**Source:** FR-K1/K2; Handbook Scope, Steps 1–5, II

#### `job_fair_participations`
Group readiness decision, eligibility and attendance evidence.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `participation_id` | `uuid` | PK NOT NULL | — |
| `group_milestone_id` | `uuid` | FK NOT NULL UQ | `group_milestones.group_milestone_id` |
| `readiness_decision_id` | `uuid` | FK  NULL | `stage_decisions.decision_id` |
| `implementation_pct` | `numeric(5,2)` | NULL | — |
| `eligibility_status` | `varchar(24)` | NOT NULL | — |
| `participation_status` | `varchar(24)` | NOT NULL | — |
| `confirmed_by` | `uuid` | FK  NULL | `users.user_id` |
| `confirmed_at` | `timestamptz` | NULL | — |
| `absence_reason` | `text` | NULL | — |

**Constraints / behavior:** Pre-job fair clearance required, readiness expectation 80%; separate attendance record from industrial evaluation. Penalty is discretionary subject to approved rule and grade adjustment; no automatic failure.

**Source:** Handbook pre-job fair, job fair

### M06 — Documents, compliance & revision

#### `stored_files`
Private object storage metadata; one immutable reference per upload.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `file_id` | `uuid` | PK NOT NULL | — |
| `storage_key` | `text` | NOT NULL UQ | — |
| `original_name` | `varchar(255)` | NOT NULL | — |
| `media_type` | `varchar(120)` | NOT NULL | — |
| `size_bytes` | `bigint` | NOT NULL | — |
| `sha256` | `char(64)` | NOT NULL | — |
| `uploaded_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `scan_status` | `varchar(24)` | NOT NULL | — |
| `created_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** Positive size; malware scan and access gate; no public URL; signed short-lived download only after authorization.

**Source:** FR-J1/J2; Req §8

#### `document_requirements`
Required artifact definitions and limits per batch milestone.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `document_requirement_id` | `uuid` | PK NOT NULL | — |
| `batch_milestone_id` | `uuid` | FK NOT NULL | `batch_milestones.batch_milestone_id` |
| `document_type` | `varchar(60)` | NOT NULL | — |
| `title` | `varchar(150)` | NOT NULL | — |
| `required` | `boolean` | NOT NULL | — |
| `allowed_media_types` | `jsonb` | NOT NULL | — |
| `max_bytes` | `bigint` | NOT NULL | — |
| `requires_supervisor_approval` | `boolean` | NOT NULL | — |
| `requires_turnitin` | `boolean` | NOT NULL | — |

**Constraints / behavior:** UQ(batch_milestone_id,document_type); positive limit; template requirements configurable.

**Source:** FR-E1/E2, J1; Handbook

#### `group_document_checklist`
Explicit expected/received/accepted document per group milestone.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `checklist_id` | `uuid` | PK NOT NULL | — |
| `group_milestone_id` | `uuid` | FK NOT NULL | `group_milestones.group_milestone_id` |
| `document_requirement_id` | `uuid` | FK NOT NULL | `document_requirements.document_requirement_id` |
| `status` | `varchar(24)` | NOT NULL | — |
| `received_at` | `timestamptz` | NULL | — |
| `verified_by` | `uuid` | FK  NULL | `users.user_id` |
| `verified_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** UQ(group_milestone_id,document_requirement_id); requirement shares batch milestone; missing is explicit; receipt derived from submissions, acceptance conditional.

**Source:** FR-E1, J3

#### `document_submissions`
Logical submission per required checklist item.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `submission_id` | `uuid` | PK NOT NULL | — |
| `checklist_id` | `uuid` | FK NOT NULL UQ | `group_document_checklist.checklist_id` |
| `created_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** One logical submission with many immutable versions; no physical delete historical submissions.

**Source:** FR-J1/J2

#### `submission_versions`
Versioned upload with uploader, receipt and due-date snapshot.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `submission_version_id` | `uuid` | PK NOT NULL | — |
| `submission_id` | `uuid` | FK NOT NULL | `document_submissions.submission_id` |
| `file_id` | `uuid` | FK NOT NULL | `stored_files.file_id` |
| `version_no` | `integer` | NOT NULL | — |
| `submitted_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `submitted_at` | `timestamptz` | NOT NULL | — |
| `effective_due_at` | `timestamptz` | NOT NULL | — |
| `is_late` | `boolean` | NOT NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |

**Constraints / behavior:** UQ(submission_id,version_no); member authorized; late handling according to effective deadline/policy; immutable uploaded bytes; atomically set current accepted/received state.

**Source:** FR-J2/J3

#### `document_reviews`
Review on exact submitted version with decision and supervisor approval evidence.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `review_id` | `uuid` | PK NOT NULL | — |
| `submission_version_id` | `uuid` | FK NOT NULL | `submission_versions.submission_version_id` |
| `reviewer_id` | `uuid` | FK NOT NULL | `users.user_id` |
| `review_capacity` | `varchar(24)` | NOT NULL | — |
| `review_status` | `varchar(24)` | NOT NULL | — |
| `comments` | `text` | NULL | — |
| `reviewed_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** Only assigned authorized reviewer; no edit of final review, use new record. Approval required if document requirement says so.

**Source:** FR-E1/E3; Handbook report approvals

#### `document_compliance_checks`
Checklist or official Turnitin result on exact version.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `compliance_id` | `uuid` | PK NOT NULL | — |
| `submission_version_id` | `uuid` | FK NOT NULL | `submission_versions.submission_version_id` |
| `check_type` | `varchar(30)` | NOT NULL | — |
| `check_code` | `varchar(60)` | NOT NULL | — |
| `result_status` | `varchar(24)` | NOT NULL | — |
| `similarity_pct` | `numeric(5,2)` | NULL | — |
| `limit_pct` | `numeric(5,2)` | NULL | — |
| `evidence_file_id` | `uuid` | FK  NULL | `stored_files.file_id` |
| `checked_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `checked_at` | `timestamptz` | NOT NULL | — |
| `notes` | `text` | NULL | — |

**Constraints / behavior:** 0–100 percent, Turnitin results entered not calculated; snapshot effective threshold (default 17); > limit blocks acceptance absent approved override. Checklist stores handbook criteria separately.

**Source:** FR-E2/E3; Req §5

#### `compliance_overrides`
Authorized exception to exact compliance check.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `override_id` | `uuid` | PK NOT NULL | — |
| `compliance_id` | `uuid` | FK NOT NULL | `document_compliance_checks.compliance_id` |
| `approved_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `reason` | `text` | NOT NULL | — |
| `approved_at` | `timestamptz` | NOT NULL | — |
| `revoked_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** One active override per failed check; coordinator only; reason mandatory, audit all.

**Source:** Req §5, FR-E2

#### `review_comments`
Actionable item from either document review or evaluation; separate internal visibility.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `comment_id` | `uuid` | PK NOT NULL | — |
| `review_id` | `uuid` | FK  NULL | `document_reviews.review_id` |
| `evaluation_id` | `uuid` | FK  NULL | `evaluations.evaluation_id` |
| `comment_type` | `varchar(24)` | NOT NULL | — |
| `comment_text` | `text` | NOT NULL | — |
| `share_with_students` | `boolean` | NOT NULL | — |
| `requires_response` | `boolean` | NOT NULL | — |
| `created_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** Exactly one source FK non-null; release gate and anonymize evaluator identity. Internal comments never student-visible.

**Source:** FR-H1; Handbook Step 2; Annotated Reply

#### `revision_responses`
Student response to each evaluation comment, with precise document reference.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `response_id` | `uuid` | PK NOT NULL | — |
| `comment_id` | `uuid` | FK NOT NULL | `review_comments.comment_id` |
| `submission_version_id` | `uuid` | FK NOT NULL | `submission_versions.submission_version_id` |
| `responded_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `response_text` | `text` | NOT NULL | — |
| `document_reference` | `text` | NOT NULL | — |
| `submitted_at` | `timestamptz` | NOT NULL | — |
| `verified_by` | `uuid` | FK  NULL | `users.user_id` |
| `verified_at` | `timestamptz` | NULL | — |
| `verification_status` | `varchar(24)` | NOT NULL | — |

**Constraints / behavior:** UQ(comment_id,submission_version_id); both records same group; supervisor verifies implemented revision; preserve earlier responses.

**Source:** Annotated Reply; Handbook Responsibilities

#### `evaluation_session_documents`
Exact submitted document versions considered by an evaluation attempt.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `session_document_id` | `uuid` | PK NOT NULL | — |
| `session_id` | `uuid` | FK NOT NULL | `evaluation_sessions.session_id` |
| `submission_version_id` | `uuid` | FK NOT NULL | `submission_versions.submission_version_id` |
| `added_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** UQ(session_id,submission_version_id); same group and authorized document version; freeze links on evaluation submission; preserve evidence reviewed even if later revisions are uploaded.

**Source:** Handbook evaluation forms; FR-C2/C9, J3

### M07 — Rubrics, grades & publication

#### `grading_schemes`
Immutable grading scheme version with policy-specific shares.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `scheme_id` | `uuid` | PK NOT NULL | — |
| `scheme_name` | `varchar(100)` | NOT NULL | — |
| `version` | `varchar(30)` | NOT NULL UQ | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `approved_by` | `uuid` | FK  NULL | `users.user_id` |
| `approved_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** Only approved scheme may be activated for batch; no editing once used; new version on change.

**Source:** FR-A1, C2, D1; Req §5

#### `scheme_phases`
Evaluation and supervisor shares by credit-bearing FYP phase.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `scheme_phase_id` | `uuid` | PK NOT NULL | — |
| `scheme_id` | `uuid` | FK NOT NULL | `grading_schemes.scheme_id` |
| `phase` | `varchar(12)` | NOT NULL | — |
| `evaluation_share_pct` | `numeric(5,2)` | NOT NULL | — |
| `supervisor_share_pct` | `numeric(5,2)` | NOT NULL | — |
| `supervisor_raw_max` | `numeric(7,2)` | NOT NULL | — |

**Constraints / behavior:** UQ(scheme_id,phase); FYP1 confirmed 60/40 and supervisor max 40; FYP2 handbook 60/40 but industrial heading interpretation unresolved; shares sum 100. No FYP0 grading.

**Source:** Req §5; Handbook Evaluation

#### `scheme_components`
Component raw maxima, weights and order scoped to stage scheme.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `component_id` | `uuid` | PK NOT NULL | — |
| `scheme_phase_id` | `uuid` | FK NOT NULL | `scheme_phases.scheme_phase_id` |
| `milestone_type_id` | `uuid` | FK NOT NULL | `milestone_definitions.milestone_type_id` |
| `component_name` | `varchar(150)` | NOT NULL | — |
| `raw_max` | `numeric(7,2)` | NULL | — |
| `weight_pct` | `numeric(6,2)` | NOT NULL | — |
| `sequence` | `smallint` | NOT NULL | — |

**Constraints / behavior:** UQ(scheme_phase_id,milestone_type_id), UQ(scheme_phase_id,sequence); per-phase weights sum 100 at activation; unresolved raw max NULL prevents finalizing. FYP1 proposal 15/15, technical 25/50, poster 75/10, report raw TBC/25; FYP2 progress TBC/20, industrial 50/50, final TBC/30.

**Source:** FR-C1/C2/D1/D4; Req §5; industrial rubric

#### `grade_bands`
Official letter-grade cutoffs, when confirmed.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `grade_band_id` | `uuid` | PK NOT NULL | — |
| `scheme_phase_id` | `uuid` | FK NOT NULL | `scheme_phases.scheme_phase_id` |
| `letter_grade` | `varchar(10)` | NOT NULL | — |
| `minimum_score` | `numeric(6,2)` | NOT NULL | — |
| `is_pass` | `boolean` | NOT NULL | — |

**Constraints / behavior:** UQ(scheme_phase_id,letter_grade), UQ(scheme_phase_id,minimum_score); 0–100; no grade publication until approved complete bands and pass criteria.

**Source:** Handbook Compilation of Results

#### `rubrics`
Versioned rubric tied to milestone; optional graded scheme component.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `rubric_id` | `uuid` | PK NOT NULL | — |
| `milestone_type_id` | `uuid` | FK NOT NULL | `milestone_definitions.milestone_type_id` |
| `component_id` | `uuid` | FK  NULL | `scheme_components.component_id` |
| `rubric_name` | `varchar(150)` | NOT NULL | — |
| `version` | `varchar(30)` | NOT NULL | — |
| `is_credit_bearing` | `boolean` | NOT NULL | — |
| `min_acceptance_total` | `numeric(7,2)` | NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `approved_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** UQ(milestone_type_id,rubric_name,version); component optional for non-credit scope; activated criteria sum equals confirmed raw max. No mutable rubric after evaluation.

**Source:** FR-C1/C2; Scope rubric

#### `rubric_criteria`
Criterion description, maximum and display order.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `criterion_id` | `uuid` | PK NOT NULL | — |
| `rubric_id` | `uuid` | FK NOT NULL | `rubrics.rubric_id` |
| `criterion_name` | `varchar(200)` | NOT NULL | — |
| `description` | `text` | NOT NULL | — |
| `max_marks` | `numeric(7,2)` | NOT NULL | — |
| `min_acceptance_marks` | `numeric(7,2)` | NULL | — |
| `sequence` | `smallint` | NOT NULL | — |
| `clo_codes` | `jsonb` | NULL | — |

**Constraints / behavior:** UQ(rubric_id,sequence); max >0; exact scope /15, technical /25 and industry /50 seeds; scope min acceptance total 9, relevance/feasibility 2, all other criteria 1. CLO codes supplied where present.

**Source:** FR-C1/C7; all supplied rubrics

#### `rubric_performance_bands`
Criterion-specific scoring descriptions, either points or percentages.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `band_id` | `uuid` | PK NOT NULL | — |
| `criterion_id` | `uuid` | FK NOT NULL | `rubric_criteria.criterion_id` |
| `band_name` | `varchar(40)` | NOT NULL | — |
| `score_scale` | `varchar(16)` | NOT NULL | — |
| `min_score` | `numeric(7,2)` | NULL | — |
| `max_score` | `numeric(7,2)` | NULL | — |
| `descriptor` | `text` | NOT NULL | — |
| `sequence` | `smallint` | NOT NULL | — |

**Constraints / behavior:** UQ(criterion_id,sequence); scale POINT/PERCENT; band range ordered and within scale; preserve official ranges (gaps flagged for clarification).

**Source:** FR-C1; technical and industry rubrics

#### `evaluations`
One evaluator sheet for a group or a specific historical membership.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `evaluation_id` | `uuid` | PK NOT NULL | — |
| `session_id` | `uuid` | FK NOT NULL | `evaluation_sessions.session_id` |
| `evaluator_id` | `uuid` | FK NOT NULL | `users.user_id` |
| `membership_id` | `uuid` | FK  NULL | `group_members.membership_id` |
| `status` | `varchar(24)` | NOT NULL | — |
| `overall_comment` | `text` | NULL | — |
| `signed_sheet_file_id` | `uuid` | FK  NULL | `stored_files.file_id` |
| `created_at` | `timestamptz` | NOT NULL | — |
| `submitted_at` | `timestamptz` | NULL | — |
| `locked_at` | `timestamptz` | NULL | — |
| `released_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** Two partial UQ rules: (session,evaluator) for group target and (session,evaluator,membership) for individual target. Member belongs to group's session; evaluator authorized via active panel or coordinator and conflict exception. Draft/submitted/locked; no post-lock edit without audited unlock. Derive total from scores.

**Source:** FR-C3–C7/C9/C11

#### `evaluation_scores`
Criterion marks on a single evaluator sheet.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `score_id` | `uuid` | PK NOT NULL | — |
| `evaluation_id` | `uuid` | FK NOT NULL | `evaluations.evaluation_id` |
| `criterion_id` | `uuid` | FK NOT NULL | `rubric_criteria.criterion_id` |
| `obtained_marks` | `numeric(7,2)` | NOT NULL | — |
| `comments` | `text` | NULL | — |

**Constraints / behavior:** UQ(evaluation_id,criterion_id); 0 ≤ marks ≤ criterion max; criterion belongs to session rubric; all required criteria before submit. Scope /3 integer marks; no manual total.

**Source:** FR-C3/C7; Scope rubric

#### `supervisor_marks`
Individual supervisor score for a credit-bearing stage registration.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `supervisor_mark_id` | `uuid` | PK NOT NULL | — |
| `registration_id` | `uuid` | FK NOT NULL | `fyp_registrations.registration_id` |
| `supervisor_assignment_id` | `uuid` | FK NOT NULL | `supervisor_assignments.supervisor_assignment_id` |
| `scheme_phase_id` | `uuid` | FK NOT NULL | `scheme_phases.scheme_phase_id` |
| `progress_report_id` | `uuid` | FK  NULL | `supervisor_progress_reports.report_id` |
| `marks` | `numeric(7,2)` | NOT NULL | — |
| `notes` | `text` | NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `entered_at` | `timestamptz` | NOT NULL | — |
| `locked_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** UQ(registration_id,supervisor_assignment_id); phase must match batch scheme/registration, assignment same group valid for phase. Marks within approved raw max. Co-supervisor aggregation requires policy confirmation.

**Source:** FR-C8/C10; Handbook Evaluation

#### `grade_adjustments`
Authorized individual penalty or override with evidence.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `adjustment_id` | `uuid` | PK NOT NULL | — |
| `registration_id` | `uuid` | FK NOT NULL | `fyp_registrations.registration_id` |
| `adjustment_type` | `varchar(30)` | NOT NULL | — |
| `job_fair_participation_id` | `uuid` | FK  NULL | `job_fair_participations.participation_id` |
| `adjustment_value` | `numeric(7,2)` | NULL | — |
| `override_grade` | `varchar(10)` | NULL | — |
| `reason` | `text` | NOT NULL | — |
| `approved_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `approved_at` | `timestamptz` | NOT NULL | — |
| `revoked_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** Explicit approved semantics (points/percent/grade); no automatic unconfirmed penalty; evidence in audit; 35% cap for job fair subject to approved formula.

**Source:** Handbook Misc, Job fair; Req §5

#### `result_publications`
Versioned batch-level results release or closure.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `publication_id` | `uuid` | PK NOT NULL | — |
| `batch_id` | `uuid` | FK NOT NULL | `batches.batch_id` |
| `scheme_phase_id` | `uuid` | FK NOT NULL | `scheme_phases.scheme_phase_id` |
| `revision_no` | `integer` | NOT NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `closed_at` | `timestamptz` | NULL | — |
| `released_at` | `timestamptz` | NULL | — |
| `released_by` | `uuid` | FK  NULL | `users.user_id` |

**Constraints / behavior:** UQ(batch_id,scheme_phase_id,revision_no); current released version only. Before closure missing components remain pending; only documented closure counts missing as zero.

**Source:** FR-D1/D3/D4; Req §5

#### `student_results`
Derived, immutable publication snapshot, never manually keyed.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `result_id` | `uuid` | PK NOT NULL | — |
| `publication_id` | `uuid` | FK NOT NULL | `result_publications.publication_id` |
| `registration_id` | `uuid` | FK NOT NULL | `fyp_registrations.registration_id` |
| `evaluation_score` | `numeric(12,6)` | NULL | — |
| `supervisor_score` | `numeric(12,6)` | NULL | — |
| `final_score` | `numeric(12,6)` | NULL | — |
| `letter_grade` | `varchar(10)` | NULL | — |
| `is_pass` | `boolean` | NULL | — |
| `calculation_details` | `jsonb` | NOT NULL | — |
| `calculated_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** UQ(publication_id,registration_id); snapshot source score IDs, scheme/rubric versions, adjustments and calculation; same batch/phase; append revised publication after change; student sees own only. Display rounding 2 decimals.

**Source:** FR-D1/D2/D4; Req §5

### M08 — Progress & attendance

#### `supervisor_meetings`
Scheduled and completed supervision meetings associated with milestones.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `meeting_id` | `uuid` | PK NOT NULL | — |
| `group_id` | `uuid` | FK NOT NULL | `fyp_groups.group_id` |
| `supervisor_assignment_id` | `uuid` | FK NOT NULL | `supervisor_assignments.supervisor_assignment_id` |
| `group_milestone_id` | `uuid` | FK  NULL | `group_milestones.group_milestone_id` |
| `scheduled_at` | `timestamptz` | NOT NULL | — |
| `held_at` | `timestamptz` | NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `discussion_notes` | `text` | NULL | — |
| `verified_at` | `timestamptz` | NULL | — |
| `evidence_file_id` | `uuid` | FK  NULL | `stored_files.file_id` |

**Constraints / behavior:** Assignment and milestone belong to group; verify meeting logs; min two before each evaluation milestone (policy).

**Source:** Handbook Regular Meetings, Attendance Log

#### `meeting_attendees`
Per-member attendance and acknowledgement.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `attendee_id` | `uuid` | PK NOT NULL | — |
| `meeting_id` | `uuid` | FK NOT NULL | `supervisor_meetings.meeting_id` |
| `membership_id` | `uuid` | FK NOT NULL | `group_members.membership_id` |
| `attendance_status` | `varchar(24)` | NOT NULL | — |
| `acknowledged_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** UQ(meeting_id,membership_id); attendee belongs to group valid at meeting date.

**Source:** Handbook Attendance Log

#### `supervisor_progress_reports`
Dated group progress notes, implementation, iterations and next steps.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `report_id` | `uuid` | PK NOT NULL | — |
| `group_id` | `uuid` | FK NOT NULL | `fyp_groups.group_id` |
| `supervisor_assignment_id` | `uuid` | FK NOT NULL | `supervisor_assignments.supervisor_assignment_id` |
| `period_start` | `date` | NOT NULL | — |
| `period_end` | `date` | NOT NULL | — |
| `work_done` | `text` | NOT NULL | — |
| `implementation_pct` | `numeric(5,2)` | NOT NULL | — |
| `iterations_completed` | `integer` | NOT NULL | — |
| `issues` | `text` | NULL | — |
| `next_steps` | `text` | NULL | — |
| `attachment_file_id` | `uuid` | FK  NULL | `stored_files.file_id` |
| `created_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** Period order, 0–100 implementation, iterations nonnegative; supervisor assignment valid; overdue report flag from configured interval.

**Source:** FR-C10; Handbook Supervisor

#### `student_progress_reviews`
Monthly individual student review, supervisor verification and signatures.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `student_review_id` | `uuid` | PK NOT NULL | — |
| `membership_id` | `uuid` | FK NOT NULL | `group_members.membership_id` |
| `meeting_id` | `uuid` | FK  NULL | `supervisor_meetings.meeting_id` |
| `supervisor_assignment_id` | `uuid` | FK NOT NULL | `supervisor_assignments.supervisor_assignment_id` |
| `period_start` | `date` | NOT NULL | — |
| `period_end` | `date` | NOT NULL | — |
| `student_progress` | `text` | NOT NULL | — |
| `problems` | `text` | NULL | — |
| `next_month_plan` | `text` | NULL | — |
| `supervisor_comments` | `text` | NULL | — |
| `student_ack_at` | `timestamptz` | NULL | — |
| `supervisor_verified_at` | `timestamptz` | NULL | — |
| `submitted_at` | `timestamptz` | NULL | — |
| `evidence_file_id` | `uuid` | FK  NULL | `stored_files.file_id` |

**Constraints / behavior:** Monthly review, send progress report 3 working days before review recommended; submit within week; authorized supervisor verifies.

**Source:** Handbook Monthly Progress Review form

#### `student_task_allocations`
Individual contribution and work allocation evidence.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `task_id` | `uuid` | PK NOT NULL | — |
| `membership_id` | `uuid` | FK NOT NULL | `group_members.membership_id` |
| `report_id` | `uuid` | FK  NULL | `supervisor_progress_reports.report_id` |
| `assigned_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `task_description` | `text` | NOT NULL | — |
| `assigned_at` | `timestamptz` | NOT NULL | — |
| `due_at` | `timestamptz` | NULL | — |
| `completed_at` | `timestamptz` | NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |

**Constraints / behavior:** Membership/group alignment with report; preserve monthly work evidence.

**Source:** Handbook Supervisor; Proposal work division

#### `student_warnings`
Formal supervisor warning and escalation for missed appointments/contribution.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `warning_id` | `uuid` | PK NOT NULL | — |
| `membership_id` | `uuid` | FK NOT NULL | `group_members.membership_id` |
| `issued_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `warning_reason` | `text` | NOT NULL | — |
| `issued_at` | `timestamptz` | NOT NULL | — |
| `acknowledged_at` | `timestamptz` | NULL | — |
| `escalated_to` | `uuid` | FK  NULL | `users.user_id` |
| `escalated_at` | `timestamptz` | NULL | — |
| `resolution` | `text` | NULL | — |

**Constraints / behavior:** Record warning before escalation; removal/debarment and F grade require authorized workflow, not automatic.

**Source:** Handbook Miscellaneous; Responsibilities

### M09 — Proposal similarity

#### `similarity_rules`
Immutable policy threshold, reuse lock and scoring configuration.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `similarity_rule_id` | `uuid` | PK NOT NULL | — |
| `version` | `varchar(30)` | NOT NULL UQ | — |
| `flag_threshold_pct` | `numeric(5,2)` | NOT NULL | — |
| `reuse_lock_years` | `smallint` | NOT NULL | — |
| `algorithm_version` | `varchar(120)` | NOT NULL | — |
| `approved_by` | `uuid` | FK  NULL | `users.user_id` |
| `approved_at` | `timestamptz` | NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |

**Constraints / behavior:** Documented 75% inclusive and 3 calendar years. Score mapping and threshold calibration must be validated; do not equate to plagiarism. Approved version selected per run.

**Source:** FR-B3/B5; Req §5

#### `proposal_embeddings`
Versioned embeddings of authorized proposal text for similarity.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `embedding_id` | `uuid` | PK NOT NULL | — |
| `proposal_version_id` | `uuid` | FK NOT NULL | `proposal_versions.proposal_version_id` |
| `model_id` | `varchar(120)` | NOT NULL | — |
| `model_version` | `varchar(80)` | NOT NULL | — |
| `dimensions` | `integer` | NOT NULL | — |
| `content_hash` | `char(64)` | NOT NULL | — |
| `embedding` | `vector` | NOT NULL | — |
| `created_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** UQ(proposal_version_id,model_id,model_version,content_hash); dimensions positive and consistent with vector; compare only compatible model versions. No member identity in embeddings.

**Source:** FR-B3/B5; technical design

#### `similarity_check_runs`
Formal proposal check or self-service search with auditable metadata.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `run_id` | `uuid` | PK NOT NULL | — |
| `similarity_rule_id` | `uuid` | FK NOT NULL | `similarity_rules.similarity_rule_id` |
| `requested_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `proposal_version_id` | `uuid` | FK  NULL | `proposal_versions.proposal_version_id` |
| `scope_version_id` | `uuid` | FK  NULL | `scope_versions.scope_version_id` |
| `search_kind` | `varchar(24)` | NOT NULL | — |
| `query_digest` | `char(64)` | NOT NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `requested_at` | `timestamptz` | NOT NULL | — |
| `completed_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** Formal check targets exact submitted proposal or scope version (XOR); self-service draft not a submission, digest-only by default for privacy. Query executed against authorized searchable corpus. Exclude own proposal/version.

**Source:** FR-B3/B5, L5

#### `similarity_matches`
Ranked match with score, original date and lock calculation.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `match_id` | `uuid` | PK NOT NULL | — |
| `run_id` | `uuid` | FK NOT NULL | `similarity_check_runs.run_id` |
| `matched_proposal_version_id` | `uuid` | FK NOT NULL | `proposal_versions.proposal_version_id` |
| `similarity_pct` | `numeric(5,2)` | NOT NULL | — |
| `match_rank` | `integer` | NOT NULL | — |
| `matched_original_date` | `date` | NULL | — |
| `flagged` | `boolean` | NOT NULL | — |
| `lock_until` | `date` | NULL | — |
| `evidence` | `jsonb` | NULL | — |

**Constraints / behavior:** UQ(run_id,matched_proposal_version_id), UQ(run_id,match_rank); score 0–100; flag ≥ threshold; 3 years from matched original date, not run date; dates unknown require review; self-service output titles/years/scores/status only.

**Source:** FR-B3/B5; Req §5

#### `similarity_overrides`
Coordinator exception to a specific proposal similarity finding.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `override_id` | `uuid` | PK NOT NULL | — |
| `match_id` | `uuid` | FK NOT NULL | `similarity_matches.match_id` |
| `approved_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `reason` | `text` | NOT NULL | — |
| `decision` | `varchar(24)` | NOT NULL | — |
| `approved_at` | `timestamptz` | NOT NULL | — |
| `revoked_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** One active override per match; mandatory reason; self-service searches cannot authorize reuse; formal submitted proposal clearance checks all current locked matches.

**Source:** FR-B4; Req §5

### M10 — Feedback, delivery & audit

#### `feedback_templates`
Versioned Word/PDF and email template metadata.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `template_id` | `uuid` | PK NOT NULL | — |
| `template_name` | `varchar(150)` | NOT NULL | — |
| `template_kind` | `varchar(24)` | NOT NULL | — |
| `version` | `varchar(30)` | NOT NULL | — |
| `template_file_id` | `uuid` | FK  NULL | `stored_files.file_id` |
| `subject_template` | `text` | NULL | — |
| `body_template` | `text` | NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |

**Constraints / behavior:** UQ(template_name,template_kind,version); only authorized edits; activated version immutable. No untrusted template execution.

**Source:** FR-H1; Req §7

#### `stage_feedback`
Versioned per-group feedback artifact, hold/approval and milestone.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `feedback_id` | `uuid` | PK NOT NULL | — |
| `group_milestone_id` | `uuid` | FK NOT NULL | `group_milestones.group_milestone_id` |
| `decision_id` | `uuid` | FK  NULL | `stage_decisions.decision_id` |
| `template_id` | `uuid` | FK NOT NULL | `feedback_templates.template_id` |
| `version_no` | `integer` | NOT NULL | — |
| `word_file_id` | `uuid` | FK  NULL | `stored_files.file_id` |
| `pdf_file_id` | `uuid` | FK  NULL | `stored_files.file_id` |
| `generated_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `status` | `varchar(24)` | NOT NULL | — |
| `hold` | `boolean` | NOT NULL | — |
| `generated_at` | `timestamptz` | NOT NULL | — |
| `approved_by` | `uuid` | FK  NULL | `users.user_id` |
| `approved_at` | `timestamptz` | NULL | — |
| `released_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** UQ(group_milestone_id,version_no); preview and approval before send; internal remarks omitted, names withheld; shared group doc cannot expose another member's private individual grade. Personal marks through authorized individual view.

**Source:** FR-H1; Req §7; Handbook Step 2

#### `feedback_delivery_batches`
Coordinator-approved selected send list and template.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `delivery_batch_id` | `uuid` | PK NOT NULL | — |
| `email_template_id` | `uuid` | FK NOT NULL | `feedback_templates.template_id` |
| `created_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `status` | `varchar(24)` | NOT NULL | — |
| `created_at` | `timestamptz` | NOT NULL | — |
| `confirmed_by` | `uuid` | FK  NULL | `users.user_id` |
| `confirmed_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** Preview and explicit confirmation required; freeze recipient list and item attachment version at confirmation; enforce hold exclusions.

**Source:** Req §7

#### `email_delivery_logs`
Per-group email attempt, retry and provider delivery status.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `delivery_id` | `uuid` | PK NOT NULL | — |
| `delivery_batch_id` | `uuid` | FK NOT NULL | `feedback_delivery_batches.delivery_batch_id` |
| `feedback_id` | `uuid` | FK NOT NULL | `stage_feedback.feedback_id` |
| `attempt_no` | `integer` | NOT NULL | — |
| `subject` | `text` | NOT NULL | — |
| `body` | `text` | NOT NULL | — |
| `delivery_status` | `varchar(24)` | NOT NULL | — |
| `provider_message_id` | `varchar(200)` | NULL | — |
| `sent_at` | `timestamptz` | NULL | — |
| `error_summary` | `text` | NULL | — |

**Constraints / behavior:** UQ(delivery_batch_id,feedback_id,attempt_no); retries separate records; no send until confirmed; provider webhook authenticated; sent/failed/bounced tracked.

**Source:** FR-H1; Req §7

#### `feedback_recipients`
Frozen To/Cc recipient snapshot for each delivery.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `recipient_id` | `uuid` | PK NOT NULL | — |
| `delivery_id` | `uuid` | FK NOT NULL | `email_delivery_logs.delivery_id` |
| `user_id` | `uuid` | FK NOT NULL | `users.user_id` |
| `email_snapshot` | `varchar(255)` | NOT NULL | — |
| `recipient_kind` | `varchar(12)` | NOT NULL | — |
| `delivery_status` | `varchar(24)` | NULL | — |

**Constraints / behavior:** UQ(delivery_id,email_snapshot,recipient_kind); members To, assigned supervisor Cc; no other group data. Export email list only to authorized coordinator.

**Source:** Req §7

#### `notifications`
In-app and queued notification records for receipts, deadlines and idea status.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `notification_id` | `uuid` | PK NOT NULL | — |
| `recipient_id` | `uuid` | FK NOT NULL | `users.user_id` |
| `group_id` | `uuid` | FK  NULL | `fyp_groups.group_id` |
| `notification_type` | `varchar(50)` | NOT NULL | — |
| `message` | `text` | NOT NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `created_at` | `timestamptz` | NOT NULL | — |
| `read_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** Recipient scoped, no confidential grades in untrusted channels; deduplicate background jobs. Email reminders optional FR-G3; submission receipts and idea allocation notifications required.

**Source:** FR-G3, I3, J2

#### `industry_messages`
Private coordinator-partner correspondence.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `message_id` | `uuid` | PK NOT NULL | — |
| `representative_id` | `uuid` | FK NOT NULL | `industry_representatives.representative_id` |
| `sender_id` | `uuid` | FK NOT NULL | `users.user_id` |
| `recipient_id` | `uuid` | FK NOT NULL | `users.user_id` |
| `idea_id` | `uuid` | FK  NULL | `project_ideas.idea_id` |
| `message_text` | `text` | NOT NULL | — |
| `sent_at` | `timestamptz` | NOT NULL | — |
| `read_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** Only representative and authorized coordinator; no other company's ideas or student private information.

**Source:** Req §2 industry partner

#### `import_batches`
Bulk workbook/CSV import preview, validation and atomic commit.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `import_id` | `uuid` | PK NOT NULL | — |
| `batch_id` | `uuid` | FK NOT NULL | `batches.batch_id` |
| `file_id` | `uuid` | FK NOT NULL | `stored_files.file_id` |
| `uploaded_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `status` | `varchar(24)` | NOT NULL | — |
| `preview_errors` | `jsonb` | NULL | — |
| `created_at` | `timestamptz` | NOT NULL | — |
| `confirmed_at` | `timestamptz` | NULL | — |
| `committed_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** Preview and errors before confirmation; atomic commit or clearly reconciled rows; idempotency by import identifier/file; avoid importing secrets.

**Source:** FR-A5

#### `audit_logs`
Append-only privileged activity history and sanitized old/new evidence.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `audit_id` | `uuid` | PK NOT NULL | — |
| `actor_id` | `uuid` | FK  NULL | `users.user_id` |
| `action` | `varchar(100)` | NOT NULL | — |
| `entity_type` | `varchar(80)` | NOT NULL | — |
| `entity_key` | `text` | NOT NULL | — |
| `old_value` | `jsonb` | NULL | — |
| `new_value` | `jsonb` | NULL | — |
| `reason` | `text` | NULL | — |
| `correlation_id` | `uuid` | NULL | — |
| `created_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** Polymorphic audit target intentionally no FK; append-only application role with restricted read; redact secrets and protected raw documents, preserve mark/lock/unlock/override/email evidence. DB and backup enforcement needed.

**Source:** Req §6/8, §5

### M11 — Optional RAG extension

#### `knowledge_documents`
Approved RAG knowledge source independent of student search corpus.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `knowledge_document_id` | `uuid` | PK NOT NULL | — |
| `file_id` | `uuid` | FK  NULL | `stored_files.file_id` |
| `proposal_version_id` | `uuid` | FK  NULL | `proposal_versions.proposal_version_id` |
| `title` | `varchar(250)` | NOT NULL | — |
| `source_type` | `varchar(30)` | NOT NULL | — |
| `source_reference` | `text` | NOT NULL | — |
| `visibility` | `varchar(24)` | NOT NULL | — |
| `approved_by` | `uuid` | FK  NULL | `users.user_id` |
| `approved_at` | `timestamptz` | NULL | — |
| `revoked_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** Exactly one file or approved proposal version source. Student-visible proposal source limited to authorized metadata, never full text. No raw transcripts, evaluation sheets or confidential company data in general RAG.

**Source:** User requested extension; FR-B5, I4 privacy restrictions

#### `knowledge_access_rules`
Explicit role/group scope on approved RAG content.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `access_rule_id` | `uuid` | PK NOT NULL | — |
| `knowledge_document_id` | `uuid` | FK NOT NULL | `knowledge_documents.knowledge_document_id` |
| `role_id` | `uuid` | FK  NULL | `roles.role_id` |
| `group_id` | `uuid` | FK  NULL | `fyp_groups.group_id` |
| `granted_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `granted_at` | `timestamptz` | NOT NULL | — |
| `revoked_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** Require scoped role or group; both non-null means both predicates; no default access; authorize before retrieval, re-check source at generation. Deny confidentiality overrides.

**Source:** User extension; Req §2/8

#### `document_chunks`
Indexed text slices with source location and compatible embedding model.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `chunk_id` | `uuid` | PK NOT NULL | — |
| `knowledge_document_id` | `uuid` | FK NOT NULL | `knowledge_documents.knowledge_document_id` |
| `chunk_no` | `integer` | NOT NULL | — |
| `source_location` | `varchar(150)` | NOT NULL | — |
| `content_text` | `text` | NOT NULL | — |
| `content_hash` | `char(64)` | NOT NULL | — |
| `model_id` | `varchar(120)` | NOT NULL | — |
| `model_version` | `varchar(80)` | NOT NULL | — |
| `dimensions` | `integer` | NOT NULL | — |
| `embedding` | `vector` | NOT NULL | — |
| `created_at` | `timestamptz` | NOT NULL | — |

**Constraints / behavior:** UQ(knowledge_document_id,chunk_no,model_id,model_version); immutable indexed source; delete/invalidate index on revocation according to policy; no retrieval of unauthorized row.

**Source:** User requested RAG

#### `document_processing_jobs`
Durable asynchronous processing, retries and provenance.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `job_id` | `uuid` | PK NOT NULL | — |
| `knowledge_document_id` | `uuid` | FK  NULL | `knowledge_documents.knowledge_document_id` |
| `proposal_version_id` | `uuid` | FK  NULL | `proposal_versions.proposal_version_id` |
| `job_type` | `varchar(30)` | NOT NULL | — |
| `idempotency_key` | `varchar(180)` | NOT NULL UQ | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `attempt_count` | `integer` | NOT NULL | — |
| `created_at` | `timestamptz` | NOT NULL | — |
| `completed_at` | `timestamptz` | NULL | — |
| `error_summary` | `text` | NULL | — |

**Constraints / behavior:** Exactly one target source; retry safely; sanitize errors; index only approved/authorized content; may support proposal vectors without RAG feature.

**Source:** Technical design; user extension

#### `rag_query_logs`
Minimal retrieval request metadata (no raw sensitive prompts by default).

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `query_id` | `uuid` | PK NOT NULL | — |
| `requested_by` | `uuid` | FK NOT NULL | `users.user_id` |
| `query_digest` | `char(64)` | NOT NULL | — |
| `model_version` | `varchar(120)` | NOT NULL | — |
| `status` | `varchar(24)` | NOT NULL | — |
| `requested_at` | `timestamptz` | NOT NULL | — |
| `completed_at` | `timestamptz` | NULL | — |

**Constraints / behavior:** Retain minimal metadata per university policy; no transcript/grade content in prompt logs. Treat retrieved content as untrusted; no automatic write tools.

**Source:** User requested RAG

#### `rag_retrieval_sources`
Evidence of retrieved chunk references for a query.

| Column | Logical PostgreSQL type | Keys / nullability | FK target |
|---|---|---|---|
| `retrieval_id` | `uuid` | PK NOT NULL | — |
| `query_id` | `uuid` | FK NOT NULL | `rag_query_logs.query_id` |
| `chunk_id` | `uuid` | FK NOT NULL | `document_chunks.chunk_id` |
| `rank` | `integer` | NOT NULL | — |
| `relevance_score` | `numeric(9,6)` | NULL | — |

**Constraints / behavior:** UQ(query_id,chunk_id), UQ(query_id,rank); query actor must have been allowed at retrieval; revoked references never redisplayed without current permission.

**Source:** User requested RAG

## 7. Database enforcement and transactional checks (next phase)
- Every FK defaults to RESTRICT/NO ACTION on deletion unless a documented lifecycle allows otherwise. Prefer archive/deactivate over deleting academic history. Use unique indexes on normalized emails and registration/group codes.
- Index all common FK access paths, and composite queries for batch/group/stage, active membership, evaluator/session/status, due time, versions, audit event and archive title. Choose pgvector vector dimensions and index types after the evaluation model is selected; raw schema intentionally uses logical vector type.
- Plain CHECK constraints: positive counters, percentage 0–100, positive raw maxima when configured, date/period ordering, allowed values, required XOR links (review_comments, processing jobs, knowledge source), phase statuses.
- Partial unique: only one active group membership per student; one active primary supervisor per group; one active role grant/seat/idea claim/current decision/override where appropriate; group and individual evaluator uniqueness separately.
- Cross-record checks need transactional service logic plus applicable DB triggers/constraints: group size, supervisor capacity, group/panel/batch/term matching, review and rubric match, eligibility latest attempt, pre/post deadline submission, phase and approval gates, scores ≤ max, component weights total 100, distinct members and no unauthorized self-supervisor evaluation.
- Append-only audit/immutable versions and locked evaluations must be enforced with restricted database grants and reviewed backend service paths, not only UI hiding. Coordinator unlock creates audit evidence; ordinary app cannot update audit rows. Avoid granting table-owner privileges to the application.
- Use least privilege for record-level controls on list, detail, mutation, download, search, import/export and AI retrieval. Use framework authentication, safe query parameterization, input validation, HTTPS, CSRF/session configuration, rate limits, file scanning, secrets management, backup/restore tests. Verify cloud data residency and third-party API terms before using real records.
- DBML is not executable DDL; rule notes describe expected constraints. Generate versioned ORM migrations and tests only after logical design approval. Do not infer deployment readiness from schema validation.

## 8. Approved defaults / unresolved items
| Rule | V4 treatment |
|---|---|
| Group 2–4, preference 4, supervisor cap 4 | Confirmed handbook; policy version and transactional enforcement |
| Scope /15, ≥9, all nonzero, relevance/feasibility ≥2 | Confirmed rubric; candidate rule per evaluator; final committee aggregation pending |
| Scope attempts twice; re-present within 10 days | Confirmed handbook; maintain attempt and term |
| Scope is non-credit versus website optional grading | Default non-credit, no scheme component; do not enable grade unless policy clarification |
| Proposal similarity ≥75%, reuse restriction 3 years | Confirmed website; calibrate algorithm before deploying threshold; unknown dates require review |
| Turnitin 17% | Store official result; >17 blocked unless authorized override |
| Minimum credit hours, prerequisite list, pass mapping | UNRESOLVED; policy field may be NULL until verified |
| FYP-I raw/weight | Proposal 15/15; technical 25/50; poster 75/10; report maximum unconfirmed/25 |
| FYP-I final | 60% evaluation + supervisor raw /40; confirm official grade band thresholds and penalty rules |
| FYP-II | Progress 20, industrial 50, report 30 weights; industrial rubric /50, website provisional maxima 100; confirm 60/40 interpretation, report/progress raw maxima and supervisor marking rules |
| Panel marks | Mean submitted totals; individual override vs group default; approval needed for ordering across mixed sheets and attempt supersession |
| Scope wording | Accepted/rejected with requested adjustments; website three-status phrase treated as outcome + revision condition |
| Job fair 80%, penalty up to 35% | Readiness expected; no automatic penalty absent approved formula and authority |
| 45% implementation, 2 iterations | FYP-I expectation and recommended iteration count; alert, not automatic failure absent policy |
| Co-supervisors and capacity | Design supports consent/assignment roles; confirm marking aggregation, cap and authorization |
| Required evaluator count and poster/report full rubrics | Missing complete official values; coordinator configures/approves |
| Retakes, grade deductions, application data retention and hosting region | Approval required; no invented grade policy or region |
| RAG chatbot | Additional user request, not mandated by supplied docs; separate approval and restricted corpus |

## 9. Boundary test checklist before SQL approval
1. Registration rejects missing eligibility configuration; latest failed course attempt does not count earned credits and duplicate attempts do not double count.
2. Group with one/five active members cannot finalize; two/four can; concurrent group joins and fifth supervisor-group assignment cannot violate limits.
3. Scope [2,2,2,2,1] accepted, [3,3,1,3,3] rejected, any zero rejected, third attempt blocked for same term. Final committee aggregation approved before automation.
4. FYP-I registration blocked without accepted scope; FYP-II registration blocked without released FYP-I pass or confirmed consecutive term/approved exception.
5. Proposal scores 74.99 and 75.00 exercise boundary; lock expires relative to original proposal date; missing date requires review; search ignores own proposal and never exposes members or full text.
6. Turnitin 17.00 allowed, 17.01 blocks acceptance absent approved override. Each report version has separate compliance history.
7. Student cannot read another group, another member private grade, unpublished marks, internal comments or unsigned URLs. Industry partner may edit only own unallocated idea before cutoff. Unauthorized role escalation denied.
8. Panel evaluator cannot read unassigned group/other evaluator marks before release; own-supervised group blocked absent active approved exception; signed sheet access scoped.
9. Duplicate criterion rejected; score above max rejected; incomplete sheet cannot submit; concurrent lock/unlock and edit paths audited. Correct rubric and session input version enforced.
10. Group-default and individual marks supported; average validated across submitted sheets; missing marks remain pending, only approved closure treats them as zero. Result recalculation creates new publication revision.
11. New document version preserves prior file/checks; permission and deadline enforced on both upload and retrieval. ZIP/export obeys same record scoping.
12. Feedback preview and confirmation required before send; hold excludes group; retry creates a new delivery attempt. No evaluator names or private peer marks in group PDF.
13. Audit events recorded on grade correction, role change, conflict exception, approval, lock/unlock, export and send. App cannot alter history.
14. RAG lookup filters ACL before retrieval; revoked sources no longer returned; source citations refer only to allowed chunks; hostile document instructions cannot trigger privileged actions.
15. Verify backup restores, simultaneous evaluators, draft reconnect, 3s page targets, 2s marks calculation, and file malware rejection.

## 10. Validation summary
Programmatically checked all 224 FK source/target references, target uniqueness/PK and type consistency; all 99 tables have one unique primary-key column and no repeated column names. All domain pages are generated from the same schema source as DBML and checked for entity labels. No database was created, no SQL migrations or production credentials were used, and no claim of production security is made. Review the approval gates before schema implementation.
