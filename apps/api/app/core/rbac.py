"""Canonical 8-role RBAC definitions and atomic permission catalog (Default Deny)."""

from __future__ import annotations

# Stable role codes matching IMPLEMENTATION_PLAN.md §9
ROLE_STUDENT = "student"
ROLE_SUPERVISOR = "supervisor"
ROLE_FACULTY_EVALUATOR = "faculty_evaluator"
ROLE_INDUSTRY_PARTNER = "industry_partner"
ROLE_INDUSTRY_EVALUATOR = "industry_evaluator"
ROLE_COORDINATOR = "fyp_coordinator"
ROLE_HOD_COMMITTEE = "hod_committee_approver"
ROLE_TECH_ADMIN = "technical_admin"

ROLES_CATALOG: list[tuple[str, str]] = [
    (ROLE_STUDENT, "Student (Group Member)"),
    (ROLE_SUPERVISOR, "Faculty Supervisor (DMS Full-Time)"),
    (ROLE_FACULTY_EVALUATOR, "Faculty Evaluation Panel Member"),
    (ROLE_INDUSTRY_PARTNER, "Industry Organization Partner"),
    (ROLE_INDUSTRY_EVALUATOR, "Authorized Industry Panel Evaluator"),
    (ROLE_COORDINATOR, "FYP Coordinator"),
    (ROLE_HOD_COMMITTEE, "HoD / Capstone Committee Approver"),
    (ROLE_TECH_ADMIN, "Technical Administrator"),
]

# Atomic permission catalog
PERMISSIONS_CATALOG: list[tuple[str, str]] = [
    # Identity, Users & Admin
    ("profile:self:read", "View own user profile and active sessions"),
    ("profile:self:write", "Update own non-restricted profile fields"),
    ("users:read", "List and inspect users within authorized scope"),
    ("users:academic_manage", "Create/manage academic users and academic role assignments"),
    ("users:tech_manage", "Manage account suspension, password resets, and system health"),
    ("audit:read", "Read scoped append-only audit logs"),
    ("jobs:manage", "Inspect and drain durable PostgreSQL background jobs"),
    # Academic Configuration & Eligibility
    ("config:read", "Read active batches, terms, policies, schemes, and rubrics"),
    ("config:write", "Create and manage versioned batches, terms, policies, schemes, and rubrics"),
    ("config:approve", "Approve/activate academic policies, grading schemes, and rubrics"),
    ("eligibility:self:submit", "Upload own transcript and course results for eligibility"),
    ("eligibility:verify", "Verify student transcripts, course results, and eligibility checks"),
    ("registration:self:submit", "Create and submit own FYP registration"),
    ("registration:decide", "Approve or reject FYP registrations and confirm COMSIS"),
    # Groups & Supervision
    ("groups:read", "Read FYP groups within authorized scope"),
    ("groups:write", "Create draft groups or manage group membership"),
    ("groups:admin", "Create/finalize groups, assign supervisors, and bulk import"),
    ("supervision:consent", "Record supervisor consent on group scope versions"),
    ("change_requests:submit", "Submit formal post-finalization group change requests"),
    ("change_requests:approve", "Approve or reject group change requests in authorized capacity"),
    ("resource_requests:submit", "Submit optional group hardware/software resource requests"),
    ("resource_requests:decide", "Approve or reject group resource requests"),
    # Ideas, Industry & Messaging
    ("ideas:read", "Browse approved or own project ideas"),
    ("ideas:submit", "Submit project ideas and manage own pre-cutoff drafts"),
    ("ideas:review", "Review, approve, or reject project ideas and resource visibility"),
    ("ideas:claim", "Claim an approved project idea for own group"),
    ("industry:manage", "Manage industry organizations and representative verification"),
    ("industry_messages:access", "Send and read private coordinator-industry messages"),
    # Scopes & Proposals
    ("scopes:write", "Draft, submit, and declare own group scope versions"),
    ("proposals:write", "Create and submit own group proposal versions"),
    ("proposals:archive_manage", "Import and manage archived historical proposals"),
    # Milestones, Panels & Evaluations
    ("milestones:read", "View milestones, deadlines, and schedules within scope"),
    ("milestones:manage", "Create batch milestones and approve group deadline overrides"),
    ("panels:manage", "Create panels, manage panel members, assign panels, schedule sessions"),
    ("evaluations:score", "Enter rubric scores and comments for assigned evaluation sessions"),
    ("evaluations:lock", "Lock, unlock (audited), release evaluations, and grant COI exceptions"),
    ("stage_decisions:decide", "Record official committee stage decisions"),
    ("supervisor_marks:write", "Enter supervisor marks (/40) for assigned groups"),
    # Documents, Compliance & Revisions
    ("files:upload", "Upload private files to quarantine pipeline"),
    ("files:download", "Request authorized short-lived download for clean files"),
    ("documents:submit", "Submit versioned milestone documents for own group"),
    ("documents:review", "Review submitted document versions"),
    ("compliance:manage", "Record handbook checks, Turnitin scores, and coordinator overrides"),
    ("revisions:respond", "Submit annotated reply responses to shared evaluation comments"),
    ("revisions:verify", "Verify student annotated reply revisions"),
    # Grading, Job Fair, Results & Exports
    ("job_fair:manage", "Record pre-job-fair readiness and job fair participation"),
    ("grade_adjustments:approve", "Approve discretionary penalties or grade overrides"),
    ("results:read", "View released results within authorized scope"),
    ("results:publish", "Calculate, close, and publish versioned cohort results"),
    ("reports:export", "Export scoped CSV/Excel/PDF institutional reports"),
    # Progress & Attendance
    ("progress:read", "Read supervision meetings, reports, tasks, and warnings within scope"),
    ("progress:write", "Record supervision meetings, group progress reports, tasks, and warnings"),
    ("progress:student_review", "Submit monthly individual progress review and acknowledge meetings"),
    # Similarity & RAG
    ("similarity:self_search", "Run metadata-only draft similarity search against archive"),
    ("similarity:manage", "Run formal similarity checks, manage rules, and approve overrides"),
    ("rag:query", "Query permission-filtered conversational RAG assistant when enabled"),
    ("rag:manage", "Curate approved RAG knowledge documents and role/group ACL rules"),
    # Feedback, Delivery, Notifications & Imports
    ("feedback:manage", "Generate, preview, hold, approve, and dispatch group feedback emails"),
    ("feedback:read", "Read released anonymized group feedback"),
    ("notifications:self", "Read and mark own in-app notifications"),
    ("imports:manage", "Upload, preview, and atomically commit bulk CSV/Excel imports"),
]

ROLE_PERMISSION_MAP: dict[str, list[str]] = {
    ROLE_STUDENT: [
        "profile:self:read",
        "profile:self:write",
        "config:read",
        "eligibility:self:submit",
        "registration:self:submit",
        "groups:read",
        "groups:write",
        "change_requests:submit",
        "resource_requests:submit",
        "ideas:read",
        "ideas:submit",
        "ideas:claim",
        "scopes:write",
        "proposals:write",
        "milestones:read",
        "files:upload",
        "files:download",
        "documents:submit",
        "revisions:respond",
        "results:read",
        "progress:read",
        "progress:student_review",
        "similarity:self_search",
        "rag:query",
        "feedback:read",
        "notifications:self",
    ],
    ROLE_SUPERVISOR: [
        "profile:self:read",
        "profile:self:write",
        "config:read",
        "groups:read",
        "supervision:consent",
        "change_requests:approve",
        "resource_requests:decide",
        "ideas:read",
        "ideas:submit",
        "milestones:read",
        "files:upload",
        "files:download",
        "documents:review",
        "compliance:manage",
        "revisions:verify",
        "supervisor_marks:write",
        "results:read",
        "progress:read",
        "progress:write",
        "rag:query",
        "feedback:read",
        "notifications:self",
    ],
    ROLE_FACULTY_EVALUATOR: [
        "profile:self:read",
        "profile:self:write",
        "config:read",
        "groups:read",
        "ideas:read",
        "milestones:read",
        "files:upload",
        "files:download",
        "evaluations:score",
        "rag:query",
        "notifications:self",
    ],
    ROLE_INDUSTRY_PARTNER: [
        "profile:self:read",
        "profile:self:write",
        "ideas:read",
        "ideas:submit",
        "industry_messages:access",
        "files:upload",
        "files:download",
        "notifications:self",
    ],
    ROLE_INDUSTRY_EVALUATOR: [
        "profile:self:read",
        "profile:self:write",
        "config:read",
        "groups:read",
        "milestones:read",
        "files:upload",
        "files:download",
        "evaluations:score",
        "notifications:self",
    ],
    ROLE_COORDINATOR: [
        p[0]
        for p in PERMISSIONS_CATALOG
        if p[0] != "users:tech_manage"
    ],
    ROLE_HOD_COMMITTEE: [
        "profile:self:read",
        "profile:self:write",
        "users:read",
        "audit:read",
        "config:read",
        "config:approve",
        "groups:read",
        "groups:admin",
        "change_requests:approve",
        "resource_requests:decide",
        "ideas:read",
        "milestones:read",
        "stage_decisions:decide",
        "job_fair:manage",
        "grade_adjustments:approve",
        "results:read",
        "results:publish",
        "reports:export",
        "progress:read",
        "rag:query",
        "feedback:read",
        "notifications:self",
    ],
    # Technical Admin strictly separated from academic grading/rubrics/results
    ROLE_TECH_ADMIN: [
        "profile:self:read",
        "profile:self:write",
        "users:read",
        "users:tech_manage",
        "audit:read",
        "jobs:manage",
        "notifications:self",
    ],
}
