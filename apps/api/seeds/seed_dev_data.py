"""Idempotent synthetic development database seeder for COMSATS FYP Management System.

Populates the isolated DEV branch with realistic, 100% SYNTHETIC demonstration records:
- All 8 official RBAC roles and full atomic permission catalog.
- 11 synthetic demo accounts covering all 8 roles (including dual-role supervisor + evaluator).
- Official confirmed rubrics (Scope /15, Technical /25, Industry /50) + clearly labeled demo rubrics.
- Clearly labeled synthetic demo policy & grading scheme PLUS unconfigured official TBC versions
  demonstrating policy finalization blockers.
- Synthetic cohort (DEMO-FA23), terms, courses, students, transcript uploads, course results,
  eligibility checks, registrations, 3 FYP groups, supervisor assignments, industry orgs & ideas,
  scopes, proposals (live + historical archive with deterministic 1536-dim vectors), milestones,
  panels, evaluations, comments, revision responses, meetings, progress reports, notifications,
  approved synthetic RAG knowledge documents + ACL rules + chunks, and audit logs.

NEVER run against production. NEVER seed real student or university confidential data.
"""

from __future__ import annotations

import asyncio
import hashlib
import math
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.rbac import (
    PERMISSIONS_CATALOG,
    ROLE_COORDINATOR,
    ROLE_FACULTY_EVALUATOR,
    ROLE_HOD_COMMITTEE,
    ROLE_INDUSTRY_EVALUATOR,
    ROLE_INDUSTRY_PARTNER,
    ROLE_PERMISSION_MAP,
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
    ROLE_TECH_ADMIN,
    ROLES_CATALOG,
)
from app.core.security import hash_password, sha256_hex
from app.db.engine import (
    create_runtime_async_engine,
    create_session_factory,
    ensure_windows_selector_event_loop,
)
from app.db.models.m01_identity import (
    AuthCredential,
    FacultyProfile,
    IndustryOrganization,
    IndustryRepresentative,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)
from app.db.models.m02_academic import (
    AcademicPolicy,
    AcademicResultUpload,
    AcademicTerm,
    Batch,
    Course,
    EligibilityCheck,
    FypRegistration,
    PolicyPrerequisite,
    RegistrationWindow,
    Student,
    StudentCourseResult,
)
from app.db.models.m03_groups import (
    FypGroup,
    GroupMember,
    SupervisorAssignment,
    SupervisorConsent,
)
from app.db.models.m04_proposals import (
    IdeaAllocation,
    IdeaReview,
    ProjectIdea,
    ProjectIdeaDeliverable,
    ProjectIdeaResource,
    ProjectIdeaSkill,
    Proposal,
    ProposalVersion,
    Scope,
    ScopeDeclaration,
    ScopeObjective,
    ScopeVersion,
)
from app.db.models.m05_milestones import (
    BatchMilestone,
    EvaluationSession,
    GroupMilestone,
    GroupPanelAssignment,
    JobFairParticipation,
    MilestoneDefinition,
    Panel,
    PanelMember,
    StageDecision,
)
from app.db.models.m06_documents import (
    DocumentComplianceCheck,
    DocumentRequirement,
    DocumentReview,
    DocumentSubmission,
    GroupDocumentChecklist,
    ReviewComment,
    RevisionResponse,
    StoredFile,
    SubmissionVersion,
)
from app.db.models.m07_grading import (
    Evaluation,
    EvaluationScore,
    GradeBand,
    GradingScheme,
    Rubric,
    RubricCriterion,
    RubricPerformanceBand,
    SchemeComponent,
    SchemePhase,
    SupervisorMark,
)
from app.db.models.m08_progress import (
    MeetingAttendee,
    StudentProgressReview,
    StudentTaskAllocation,
    SupervisorMeeting,
    SupervisorProgressReport,
)
from app.db.models.m09_similarity import (
    ProposalEmbedding,
    SimilarityCheckRun,
    SimilarityMatch,
    SimilarityRule,
)
from app.db.models.m10_feedback_audit import (
    AuditLog,
    FeedbackTemplate,
    IndustryMessage,
    Notification,
)
from app.db.models.m11_rag import (
    DocumentChunk,
    KnowledgeAccessRule,
    KnowledgeDocument,
)
from app.db.safety import assert_non_production_target

# Local synthetic demonstration password ONLY (never for production!)
DEMO_SYNTHETIC_PASSWORD = "DemoUser#2026!"  # noqa: S105

SYNTHETIC_DEMO_ACCOUNTS: list[tuple[str, str, list[str]]] = [
    ("coordinator@demo.comsats.local", "Dr. Nadia Coordinator (Demo)", [ROLE_COORDINATOR]),
    ("hod@demo.comsats.local", "Prof. Tariq HoD (Demo)", [ROLE_HOD_COMMITTEE]),
    ("admin@demo.comsats.local", "Salman Tech Admin (Demo)", [ROLE_TECH_ADMIN]),
    (
        "supervisor1@demo.comsats.local",
        "Dr. Ayesha Supervisor (Demo)",
        [ROLE_SUPERVISOR, ROLE_FACULTY_EVALUATOR],
    ),
    ("supervisor2@demo.comsats.local", "Dr. Bilal Supervisor (Demo)", [ROLE_SUPERVISOR]),
    ("evaluator1@demo.comsats.local", "Dr. Kamran Evaluator (Demo)", [ROLE_FACULTY_EVALUATOR]),
    ("industry1@demo.comsats.local", "Zainab Partner (Demo Corp)", [ROLE_INDUSTRY_PARTNER]),
    (
        "industry.eval@demo.comsats.local",
        "Hamza Industry Expert (Demo)",
        [ROLE_INDUSTRY_PARTNER, ROLE_INDUSTRY_EVALUATOR],
    ),
    ("student1@demo.comsats.local", "Ali Student 1 (Demo)", [ROLE_STUDENT]),
    ("student2@demo.comsats.local", "Sara Student 2 (Demo)", [ROLE_STUDENT]),
    ("student3@demo.comsats.local", "Usman Student 3 (Demo)", [ROLE_STUDENT]),
    ("student4@demo.comsats.local", "Hira Student 4 (Demo)", [ROLE_STUDENT]),
    ("student5@demo.comsats.local", "Omar Student 5 (Demo)", [ROLE_STUDENT]),
    ("student6@demo.comsats.local", "Fatima Student 6 (Demo)", [ROLE_STUDENT]),
]


def deterministic_demo_embedding(text_seed: str, dims: int = 1536) -> list[float]:
    """Generate deterministic L2-normalized 1536-dim synthetic vector for demo/offline use."""
    vals: list[float] = []
    block = 0
    while len(vals) < dims:
        digest = hashlib.sha256(f"{text_seed}:{block}".encode()).digest()
        for i in range(0, len(digest), 2):
            if len(vals) >= dims:
                break
            raw = int.from_bytes(digest[i : i + 2], "big")
            vals.append((raw / 32767.5) - 1.0)
        block += 1
    norm = math.sqrt(sum(v * v for v in vals)) or 1.0
    return [v / norm for v in vals]


async def seed_all(db: AsyncSession) -> dict[str, int]:
    """Idempotently seed roles, permissions, official rubrics, and synthetic demo data."""
    now = datetime.now(UTC)

    # 1. Roles & Permissions (always idempotent)
    roles_by_code: dict[str, Role] = {}
    for code, name in ROLES_CATALOG:
        role = (await db.execute(select(Role).where(Role.role_code == code))).scalar_one_or_none()
        if role is None:
            role = Role(role_code=code, role_name=name)
            db.add(role)
            await db.flush()
        roles_by_code[code] = role

    perms_by_code: dict[str, Permission] = {}
    for code, desc in PERMISSIONS_CATALOG:
        perm = (
            await db.execute(select(Permission).where(Permission.permission_code == code))
        ).scalar_one_or_none()
        if perm is None:
            perm = Permission(permission_code=code, description=desc)
            db.add(perm)
            await db.flush()
        perms_by_code[code] = perm

    for role_code, p_codes in ROLE_PERMISSION_MAP.items():
        role_id = roles_by_code[role_code].role_id
        existing_pids = set(
            (
                await db.execute(
                    select(RolePermission.permission_id).where(RolePermission.role_id == role_id)
                )
            )
            .scalars()
            .all()
        )
        for pcode in p_codes:
            pid = perms_by_code[pcode].permission_id
            if pid not in existing_pids:
                db.add(RolePermission(role_id=role_id, permission_id=pid))
    await db.flush()

    # Check if synthetic batch DEMO-FA23 already exists -> skip duplicate synthetic records
    existing_batch = (
        await db.execute(select(Batch).where(Batch.batch_code == "DEMO-FA23"))
    ).scalar_one_or_none()
    if existing_batch is not None:
        return {"status_already_seeded": 1, "roles": len(roles_by_code), "permissions": len(perms_by_code)}

    # 2. Synthetic Users, Argon2id Credentials & Role Assignments
    pw_hash = hash_password(DEMO_SYNTHETIC_PASSWORD)
    users_by_email: dict[str, User] = {}
    for email, full_name, _role_codes in SYNTHETIC_DEMO_ACCOUNTS:
        user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if user is None:
            user = User(
                full_name=full_name,
                email=email,
                mobile="+92-300-0000000",
                account_status="active",
                email_verified_at=now,
            )
            db.add(user)
            await db.flush()
            db.add(
                AuthCredential(
                    user_id=user.user_id,
                    password_hash=pw_hash,
                    hash_algorithm="argon2id",
                    password_changed_at=now,
                )
            )
        users_by_email[email] = user

    coord = users_by_email["coordinator@demo.comsats.local"]
    for email, _name, role_codes in SYNTHETIC_DEMO_ACCOUNTS:
        u = users_by_email[email]
        for rc in role_codes:
            db.add(
                UserRole(
                    user_id=u.user_id,
                    role_id=roles_by_code[rc].role_id,
                    granted_by=coord.user_id,
                    granted_at=now,
                )
            )
    await db.flush()

    # 3. Faculty Profiles (verified DMS full-time) & Industry Organizations/Reps
    sup1_profile = FacultyProfile(
        user_id=users_by_email["supervisor1@demo.comsats.local"].user_id,
        department="Department of Management Sciences (DMS)",
        employment_type="full_time",
        is_active=True,
        verified_by=coord.user_id,
        verified_at=now,
    )
    sup2_profile = FacultyProfile(
        user_id=users_by_email["supervisor2@demo.comsats.local"].user_id,
        department="Department of Management Sciences (DMS)",
        employment_type="full_time",
        is_active=True,
        verified_by=coord.user_id,
        verified_at=now,
    )
    eval1_profile = FacultyProfile(
        user_id=users_by_email["evaluator1@demo.comsats.local"].user_id,
        department="Department of Management Sciences (DMS)",
        employment_type="full_time",
        is_active=True,
        verified_by=coord.user_id,
        verified_at=now,
    )
    db.add_all([sup1_profile, sup2_profile, eval1_profile])

    org1 = IndustryOrganization(
        company_name="Synthetic Analytics Labs Pvt Ltd (Demo)",
        sector="Retail & Supply Chain Analytics",
        contact_email="contact@demo-analytics.local",
        status="active",
    )
    org2 = IndustryOrganization(
        company_name="FinPulse Data Systems (Demo)",
        sector="FinTech & Risk Modeling",
        contact_email="partners@demo-finpulse.local",
        status="active",
    )
    db.add_all([org1, org2])
    await db.flush()

    rep1 = IndustryRepresentative(
        user_id=users_by_email["industry1@demo.comsats.local"].user_id,
        organization_id=org1.organization_id,
        designation="Head of Data Engineering",
        status="active",
        verified_at=now,
    )
    rep2 = IndustryRepresentative(
        user_id=users_by_email["industry.eval@demo.comsats.local"].user_id,
        organization_id=org2.organization_id,
        designation="Principal ML Architect",
        status="active",
        verified_at=now,
    )
    db.add_all([rep1, rep2])
    await db.flush()

    # 4. Courses, Academic Terms & Policies (Synthetic Demo + Unconfigured Official TBC)
    courses = [
        Course(course_code="BDA-201", course_title="Statistical Inference for Business", default_credit_hours=Decimal("3.00")),
        Course(course_code="BDA-302", course_title="Machine Learning for Analytics", default_credit_hours=Decimal("3.00")),
        Course(course_code="BDA-305", course_title="Database Systems & Warehousing", default_credit_hours=Decimal("4.00")),
        Course(course_code="BDA-310", course_title="Business Intelligence & Visualization", default_credit_hours=Decimal("3.00")),
    ]
    db.add_all(courses)

    term_sp26 = AcademicTerm(term_code="SP26", sequence_no=1, starts_on=date(2026, 2, 1), ends_on=date(2026, 6, 30))
    term_fa26 = AcademicTerm(term_code="FA26", sequence_no=2, starts_on=date(2026, 9, 1), ends_on=date(2027, 1, 31))
    term_sp27 = AcademicTerm(term_code="SP27", sequence_no=3, starts_on=date(2027, 2, 1), ends_on=date(2027, 6, 30))
    db.add_all([term_sp26, term_fa26, term_sp27])

    # Clearly labeled synthetic demo policy (90 credits configured for demo workflow)
    policy_demo = AcademicPolicy(
        version="v2.1-demo-synthetic",
        min_earned_credits=Decimal("90.00"),
        turnitin_limit_pct=Decimal("17.00"),
        scope_word_limit=500,
        progress_report_interval_days=30,
        min_group_size=2,
        max_group_size=4,
        supervisor_capacity=4,
        scope_max_attempts=2,
        resubmission_days=10,
        meeting_logs_min=2,
        fyp1_expected_pct=Decimal("45.00"),
        fyp1_recommended_iterations=2,
        job_fair_expected_pct=Decimal("80.00"),
        job_fair_penalty_cap_pct=Decimal("35.00"),
        status="active",
        approved_by=coord.user_id,
        approved_at=now,
    )
    # Official TBC policy keeping unresolved min_earned_credits = NULL (blocks auto-approval!)
    policy_tbc = AcademicPolicy(
        version="v2.1-official-pending-credits",
        min_earned_credits=None,
        turnitin_limit_pct=Decimal("17.00"),
        scope_word_limit=500,
        progress_report_interval_days=30,
        min_group_size=2,
        max_group_size=4,
        supervisor_capacity=4,
        scope_max_attempts=2,
        resubmission_days=10,
        meeting_logs_min=2,
        fyp1_expected_pct=Decimal("45.00"),
        fyp1_recommended_iterations=2,
        job_fair_expected_pct=Decimal("80.00"),
        job_fair_penalty_cap_pct=Decimal("35.00"),
        status="draft",
    )
    db.add_all([policy_demo, policy_tbc])
    await db.flush()

    db.add(PolicyPrerequisite(policy_id=policy_demo.policy_id, course_id=courses[1].course_id))
    db.add(PolicyPrerequisite(policy_id=policy_demo.policy_id, course_id=courses[2].course_id))

    # 5. Milestone Definitions (aligned with Handbook V2.1 Execution Tables 1A/1B)
    milestones_defs = {
        "FYP0_SCOPE": MilestoneDefinition(milestone_code="FYP0_SCOPE", phase="FYP0", title="Pre-Capstone Scope Presentation", is_evaluation=True, default_week=13),
        "FYP1_PROPOSAL": MilestoneDefinition(milestone_code="FYP1_PROPOSAL", phase="FYP1", title="FYP-I Proposal Defense", is_evaluation=True, default_week=6),
        "FYP1_TECHNICAL": MilestoneDefinition(milestone_code="FYP1_TECHNICAL", phase="FYP1", title="FYP-I Technical Evaluation (Mid-Term)", is_evaluation=True, default_week=11),
        "FYP1_POSTER": MilestoneDefinition(milestone_code="FYP1_POSTER", phase="FYP1", title="FYP-I Poster Evaluation", is_evaluation=True, default_week=12),
        "FYP1_REPORT": MilestoneDefinition(milestone_code="FYP1_REPORT", phase="FYP1", title="FYP-I Final Report Evaluation", is_evaluation=True, default_week=15),
        "FYP2_PRE_JOB_FAIR": MilestoneDefinition(milestone_code="FYP2_PRE_JOB_FAIR", phase="FYP2", title="FYP-II Pre-Job Fair SRS & Demo", is_evaluation=True, default_week=7),
        "FYP2_PROGRESS": MilestoneDefinition(milestone_code="FYP2_PROGRESS", phase="FYP2", title="FYP-II Progress Evaluation", is_evaluation=True, default_week=9),
        "FYP2_INDUSTRIAL": MilestoneDefinition(milestone_code="FYP2_INDUSTRIAL", phase="FYP2", title="FYP-II Industrial Panel Evaluation", is_evaluation=True, default_week=12),
        "FYP2_FINAL_REPORT": MilestoneDefinition(milestone_code="FYP2_FINAL_REPORT", phase="FYP2", title="FYP-II Final Report Evaluation", is_evaluation=True, default_week=14),
    }
    db.add_all(milestones_defs.values())
    await db.flush()

    # 6. Grading Schemes (Demo + Official TBC) & Grade Bands
    scheme_demo = GradingScheme(
        scheme_name="BBD Scheme v2.0 (Synthetic Demo)",
        version="v2.0-demo-synthetic",
        status="active",
        approved_by=coord.user_id,
        approved_at=now,
    )
    scheme_tbc = GradingScheme(
        scheme_name="BBD Scheme v2.0 (Official Pending Raw Maxima)",
        version="v2.0-official-tbc",
        status="draft",
    )
    db.add_all([scheme_demo, scheme_tbc])
    await db.flush()

    sp_fyp1 = SchemePhase(
        scheme_id=scheme_demo.scheme_id,
        phase="FYP1",
        evaluation_share_pct=Decimal("60.00"),
        supervisor_share_pct=Decimal("40.00"),
        supervisor_raw_max=Decimal("40.00"),
    )
    sp_fyp2 = SchemePhase(
        scheme_id=scheme_demo.scheme_id,
        phase="FYP2",
        evaluation_share_pct=Decimal("60.00"),
        supervisor_share_pct=Decimal("40.00"),
        supervisor_raw_max=Decimal("40.00"),
    )
    sp_tbc_fyp1 = SchemePhase(
        scheme_id=scheme_tbc.scheme_id,
        phase="FYP1",
        evaluation_share_pct=Decimal("60.00"),
        supervisor_share_pct=Decimal("40.00"),
        supervisor_raw_max=Decimal("40.00"),
    )
    db.add_all([sp_fyp1, sp_fyp2, sp_tbc_fyp1])
    await db.flush()

    comp_prop = SchemeComponent(scheme_phase_id=sp_fyp1.scheme_phase_id, milestone_type_id=milestones_defs["FYP1_PROPOSAL"].milestone_type_id, component_name="Proposal Defense", raw_max=Decimal("15.00"), weight_pct=Decimal("15.00"), sequence=1)
    comp_tech = SchemeComponent(scheme_phase_id=sp_fyp1.scheme_phase_id, milestone_type_id=milestones_defs["FYP1_TECHNICAL"].milestone_type_id, component_name="Technical Evaluation", raw_max=Decimal("25.00"), weight_pct=Decimal("50.00"), sequence=2)
    comp_poster = SchemeComponent(scheme_phase_id=sp_fyp1.scheme_phase_id, milestone_type_id=milestones_defs["FYP1_POSTER"].milestone_type_id, component_name="Poster Evaluation", raw_max=Decimal("75.00"), weight_pct=Decimal("10.00"), sequence=3)
    comp_rep1 = SchemeComponent(scheme_phase_id=sp_fyp1.scheme_phase_id, milestone_type_id=milestones_defs["FYP1_REPORT"].milestone_type_id, component_name="FYP-I Report (Demo Raw 100)", raw_max=Decimal("100.00"), weight_pct=Decimal("25.00"), sequence=4)
    comp_prog2 = SchemeComponent(scheme_phase_id=sp_fyp2.scheme_phase_id, milestone_type_id=milestones_defs["FYP2_PROGRESS"].milestone_type_id, component_name="Progress Evaluation (Demo Raw 100)", raw_max=Decimal("100.00"), weight_pct=Decimal("20.00"), sequence=1)
    comp_ind2 = SchemeComponent(scheme_phase_id=sp_fyp2.scheme_phase_id, milestone_type_id=milestones_defs["FYP2_INDUSTRIAL"].milestone_type_id, component_name="Industrial Panel Evaluation", raw_max=Decimal("50.00"), weight_pct=Decimal("50.00"), sequence=2)
    comp_rep2 = SchemeComponent(scheme_phase_id=sp_fyp2.scheme_phase_id, milestone_type_id=milestones_defs["FYP2_FINAL_REPORT"].milestone_type_id, component_name="Final Report (Demo Raw 100)", raw_max=Decimal("100.00"), weight_pct=Decimal("30.00"), sequence=3)
    # TBC scheme leaves FYP-I report raw_max = NULL
    comp_tbc_rep = SchemeComponent(scheme_phase_id=sp_tbc_fyp1.scheme_phase_id, milestone_type_id=milestones_defs["FYP1_REPORT"].milestone_type_id, component_name="FYP-I Report (Raw Max TBC)", raw_max=None, weight_pct=Decimal("100.00"), sequence=1)
    db.add_all([comp_prop, comp_tech, comp_poster, comp_rep1, comp_prog2, comp_ind2, comp_rep2, comp_tbc_rep])

    # Synthetic demo grade bands (clearly labeled demo only — official bands await DEC-06)
    for sp in (sp_fyp1, sp_fyp2):
        for lg, ms, ip in [
            ("A", Decimal("85.00"), True),
            ("A-", Decimal("80.00"), True),
            ("B+", Decimal("75.00"), True),
            ("B", Decimal("70.00"), True),
            ("C+", Decimal("65.00"), True),
            ("C", Decimal("60.00"), True),
            ("D", Decimal("50.00"), True),
            ("F", Decimal("0.00"), False),
        ]:
            db.add(GradeBand(scheme_phase_id=sp.scheme_phase_id, letter_grade=lg, minimum_score=ms, is_pass=ip))
    await db.flush()

    # 7. Official Confirmed Rubrics (Scope /15, Technical /25, Industry /50) + Demo Proposal/Poster
    rubric_scope = Rubric(
        milestone_type_id=milestones_defs["FYP0_SCOPE"].milestone_type_id,
        component_id=None,
        rubric_name="Official Scope Presentation Rubric",
        version="v2.1-official",
        is_credit_bearing=False,
        min_acceptance_total=Decimal("9.00"),
        status="active",
        approved_at=now,
    )
    rubric_tech = Rubric(
        milestone_type_id=milestones_defs["FYP1_TECHNICAL"].milestone_type_id,
        component_id=comp_tech.component_id,
        rubric_name="Official FYP-I Technical Evaluation Rubric",
        version="v2.0-official",
        is_credit_bearing=True,
        status="active",
        approved_at=now,
    )
    rubric_ind = Rubric(
        milestone_type_id=milestones_defs["FYP2_INDUSTRIAL"].milestone_type_id,
        component_id=comp_ind2.component_id,
        rubric_name="Official FYP-II Industry Expert Evaluation Rubric",
        version="v2.0-official",
        is_credit_bearing=True,
        status="active",
        approved_at=now,
    )
    rubric_prop_demo = Rubric(
        milestone_type_id=milestones_defs["FYP1_PROPOSAL"].milestone_type_id,
        component_id=comp_prop.component_id,
        rubric_name="Proposal Defense Rubric (Synthetic Demo)",
        version="v1.0-demo",
        is_credit_bearing=True,
        status="active",
        approved_at=now,
    )
    rubric_poster_demo = Rubric(
        milestone_type_id=milestones_defs["FYP1_POSTER"].milestone_type_id,
        component_id=comp_poster.component_id,
        rubric_name="Poster Evaluation Rubric (Synthetic Demo)",
        version="v1.0-demo",
        is_credit_bearing=True,
        status="active",
        approved_at=now,
    )
    db.add_all([rubric_scope, rubric_tech, rubric_ind, rubric_prop_demo, rubric_poster_demo])
    await db.flush()

    # Official Scope /15 criteria
    scope_crits = [
        ("Relevance to Business Data Analytics", "Real business problem requiring data analytics as core approach", Decimal("3.00"), Decimal("2.00"), 1),
        ("Clarity and scope", "Specific, well-bounded problem & objectives suited for two semesters", Decimal("3.00"), Decimal("1.00"), 2),
        ("Feasibility (data, tools, resources)", "Accessible data source and realistic tools/methods", Decimal("3.00"), Decimal("2.00"), 3),
        ("Originality", "Distinct idea or clear new angle; not duplicated from previous projects", Decimal("3.00"), Decimal("1.00"), 4),
        ("Team and supervisor readiness", "Group of 2-4 finalized, supervisor signed, clear member roles", Decimal("3.00"), Decimal("1.00"), 5),
    ]
    for cname, cdesc, cmax, cmin, seq in scope_crits:
        db.add(RubricCriterion(rubric_id=rubric_scope.rubric_id, criterion_name=cname, description=cdesc, max_marks=cmax, min_acceptance_marks=cmin, sequence=seq))

    # Official FYP-I Technical /25 criteria & % bands
    tech_crit_objs: list[RubricCriterion] = []
    for cname, cdesc, cmax, seq in [
        ("Technology Selection & Justification", "Suitability of chosen tools/frameworks vs existing solutions (UI/UX out of scope)", Decimal("5.00"), 1),
        ("Depth of Technical Understanding", "Understanding of internals, behavior, and limitations", Decimal("6.00"), 2),
        ("Alternatives Considered & Trade-off Analysis", "Comparison of competing technologies and why alternatives were rejected", Decimal("4.00"), 3),
        ("Technical Implementation & Problem-Solving", "Correctness, robustness, and roadblock resolution", Decimal("5.00"), 4),
        ("Response to Technical Questions", "Quality and depth of answers during Q&A", Decimal("5.00"), 5),
    ]:
        c = RubricCriterion(rubric_id=rubric_tech.rubric_id, criterion_name=cname, description=cdesc, max_marks=cmax, sequence=seq)
        db.add(c)
        tech_crit_objs.append(c)
    await db.flush()
    for c in tech_crit_objs:
        for bname, lo, hi, desc, seq in [
            ("Excellent", Decimal("90.00"), Decimal("100.00"), "Well-justified, deep internal mastery, sound trade-offs", 1),
            ("Good", Decimal("75.00"), Decimal("89.00"), "Solid understanding, reasonable alternative comparison", 2),
            ("Average", Decimal("60.00"), Decimal("74.00"), "Surface-level justification, limited depth", 3),
            ("Poor", Decimal("0.00"), Decimal("59.00"), "No clear justification or awareness of alternatives", 4),
        ]:
            db.add(RubricPerformanceBand(criterion_id=c.criterion_id, band_name=bname, score_scale="PERCENT", min_score=lo, max_score=hi, descriptor=desc, sequence=seq))

    # Official FYP-II Industry /50 criteria
    for cname, cdesc, cmax, seq, clos in [
        ("Problem Definition & Business Relevance", "Precise real business problem with evidence of need", Decimal("5.00"), 1, ["CLO-2"]),
        ("Solution Design & Methodology", "Clear link from problem to data pipeline and analytics", Decimal("7.00"), 2, ["CLO-2"]),
        ("Implementation & Integration", "All planned modules built and integrated end-to-end", Decimal("8.00"), 3, ["CLO-2"]),
        ("Live Demonstration, Functionality & Interface", "Runs reliably on realistic data with clear client UI", Decimal("8.00"), 4, ["CLO-2", "CLO-5"]),
        ("Testing, Validation & Reliability", "Honest model metrics, validation, and edge-case handling", Decimal("5.00"), 5, ["CLO-3"]),
        ("Business Impact & Industry Readiness", "Quantified value, secure deployment, realistic adoption path", Decimal("5.00"), 6, ["CLO-2", "CLO-1"]),
        ("Presentation & Communication", "Logical business story, clear visuals, team participation", Decimal("6.00"), 7, ["CLO-5", "CLO-1"]),
        ("Question & Answer (Team Understanding)", "Accurate, direct answers and honest scope limits", Decimal("4.00"), 8, ["CLO-1", "CLO-5"]),
        ("Professionalism, Ethics & Data Responsibility", "Lawful data use, privacy/bias awareness, proper credits", Decimal("2.00"), 9, ["CLO-1"]),
    ]:
        db.add(RubricCriterion(rubric_id=rubric_ind.rubric_id, criterion_name=cname, description=cdesc, max_marks=cmax, sequence=seq, clo_codes=clos))

    # Synthetic Demo Proposal (/15) & Poster (/75) criteria
    for cname, cmax, seq in [("Problem & Scope", Decimal("5.00"), 1), ("Data & ML Approach", Decimal("5.00"), 2), ("Business Case & Plan", Decimal("5.00"), 3)]:
        db.add(RubricCriterion(rubric_id=rubric_prop_demo.rubric_id, criterion_name=cname, description="Synthetic demo criterion", max_marks=cmax, sequence=seq))
    for cname, cmax, seq in [("Visual Clarity & Structure", Decimal("25.00"), 1), ("Analytical Rigor", Decimal("25.00"), 2), ("Presentation & Q&A", Decimal("25.00"), 3)]:
        db.add(RubricCriterion(rubric_id=rubric_poster_demo.rubric_id, criterion_name=cname, description="Synthetic demo criterion", max_marks=cmax, sequence=seq))
    await db.flush()

    # 8. Batch, Students, Windows, Transcripts, Course Results, Eligibility, Registrations
    batch = Batch(
        batch_code="DEMO-FA23",
        batch_name="Fall 23 BS-BDA (Synthetic Demo Cohort)",
        scheme_id=scheme_demo.scheme_id,
        policy_id=policy_demo.policy_id,
        start_date=date(2026, 2, 1),
        status="active",
    )
    db.add(batch)
    await db.flush()

    students: list[Student] = []
    for idx in range(1, 7):
        u = users_by_email[f"student{idx}@demo.comsats.local"]
        s = Student(
            user_id=u.user_id,
            registration_no=f"DEMO-FA23-BBD-{idx:03d}",
            batch_id=batch.batch_id,
            specialization="Business Data Analytics",
            status="active",
        )
        db.add(s)
        students.append(s)
    await db.flush()

    win_fyp0 = RegistrationWindow(batch_id=batch.batch_id, term_id=term_sp26.term_id, phase="FYP0", opens_at=now - timedelta(days=90), closes_at=now - timedelta(days=60), created_by=coord.user_id)
    win_fyp1 = RegistrationWindow(batch_id=batch.batch_id, term_id=term_fa26.term_id, phase="FYP1", opens_at=now - timedelta(days=30), closes_at=now + timedelta(days=30), created_by=coord.user_id)
    db.add_all([win_fyp0, win_fyp1])
    await db.flush()

    # 9. Groups, Members, Supervisors
    g1 = FypGroup(batch_id=batch.batch_id, group_code="DEMO-FA23-01", group_title="Retail Demand Forecasting & Waste Optimization Platform", status="draft")
    g2 = FypGroup(batch_id=batch.batch_id, group_code="DEMO-FA23-02", group_title="SME Credit Default Risk Scoring Engine", status="draft")
    db.add_all([g1, g2])
    await db.flush()

    members_g1 = [
        GroupMember(group_id=g1.group_id, student_id=students[0].student_id, status="approved", invited_at=now - timedelta(days=80), joined_at=now - timedelta(days=79), approved_by=coord.user_id),
        GroupMember(group_id=g1.group_id, student_id=students[1].student_id, status="approved", invited_at=now - timedelta(days=80), joined_at=now - timedelta(days=79), approved_by=coord.user_id),
        GroupMember(group_id=g1.group_id, student_id=students[2].student_id, status="approved", invited_at=now - timedelta(days=80), joined_at=now - timedelta(days=79), approved_by=coord.user_id),
    ]
    members_g2 = [
        GroupMember(group_id=g2.group_id, student_id=students[3].student_id, status="approved", invited_at=now - timedelta(days=80), joined_at=now - timedelta(days=79), approved_by=coord.user_id),
        GroupMember(group_id=g2.group_id, student_id=students[4].student_id, status="approved", invited_at=now - timedelta(days=80), joined_at=now - timedelta(days=79), approved_by=coord.user_id),
    ]
    db.add_all(members_g1 + members_g2)
    await db.flush()

    g1.status = "active"
    g1.finalized_at = now - timedelta(days=45)
    g2.status = "active"
    g2.finalized_at = now - timedelta(days=45)

    sup_assign_g1 = SupervisorAssignment(group_id=g1.group_id, faculty_id=sup1_profile.faculty_id, assignment_role="primary", status="active", assigned_by=coord.user_id, assigned_at=now - timedelta(days=75))
    sup_assign_g2 = SupervisorAssignment(group_id=g2.group_id, faculty_id=sup2_profile.faculty_id, assignment_role="primary", status="active", assigned_by=coord.user_id, assigned_at=now - timedelta(days=75))
    db.add_all([sup_assign_g1, sup_assign_g2])
    await db.flush()

    # Synthetic transcript file & registrations for Students 1..5
    sample_file = StoredFile(
        storage_key=f"clean/demo-seed-{uuid.uuid4().hex}.pdf",
        original_name="synthetic_demo_artifact.pdf",
        media_type="application/pdf",
        size_bytes=4096,
        sha256=sha256_hex("synthetic_demo_artifact_v1"),
        uploaded_by=coord.user_id,
        scan_status="clean",
        storage_provider="neon_s3",
        storage_bucket="comsats-fyp-dev-private",
        scanner_engine="synthetic_seed",
        scanned_at=now,
    )
    db.add(sample_file)
    await db.flush()

    regs_g1: list[FypRegistration] = []
    for idx, stu in enumerate(students[:5]):
        grp = g1 if idx < 3 else g2
        up = AcademicResultUpload(student_id=stu.student_id, file_id=sample_file.file_id, verification_status="approved", verified_by=coord.user_id, verified_at=now - timedelta(days=70))
        db.add(up)
        await db.flush()
        for c in courses:
            db.add(StudentCourseResult(student_id=stu.student_id, course_id=c.course_id, source_upload_id=up.upload_id, semester_code="FA25", attempt_no=1, credit_hours=c.default_credit_hours, grade="A-", outcome="passed", verification_status="approved", verified_by=coord.user_id, verified_at=now - timedelta(days=70)))
        reg = FypRegistration(student_id=stu.student_id, window_id=win_fyp1.window_id, phase="FYP1", group_id=grp.group_id, attempt_no=1, status="approved", comsis_confirmed_at=now - timedelta(days=25), submitted_at=now - timedelta(days=26), decided_by=coord.user_id, decided_at=now - timedelta(days=24))
        db.add(reg)
        await db.flush()
        db.add(EligibilityCheck(registration_id=reg.registration_id, policy_id=policy_demo.policy_id, earned_credits=Decimal("96.00"), required_credits=Decimal("90.00"), failed_or_missing=[], result_evidence={"verified_courses": 4, "synthetic_prior_credits": 83}, status="eligible", calculated_at=now - timedelta(days=25), reviewed_by=coord.user_id, reviewed_at=now - timedelta(days=24)))
        if idx < 3:
            regs_g1.append(reg)

    # 10. Industry Project Ideas, Deliverables, Skills, Resources, Allocation & Private Message
    idea1 = ProjectIdea(
        submitted_by=users_by_email["industry1@demo.comsats.local"].user_id,
        representative_id=rep1.representative_id,
        title="Retail Demand Forecasting & Perishable Waste Reduction",
        problem_statement="Multi-branch retail inventory suffers 18% spoilage due to static reorder heuristics. Build an ML forecasting and replenishment dashboard.",
        difficulty_level="advanced",
        data_available="Anonymized 24-month SKU POS dataset (synthetic demo schema)",
        duration="2 Semesters",
        confidentiality_notes="Synthetic NDA demonstration terms",
        submission_cutoff=now + timedelta(days=45),
        status="taken",
    )
    idea2 = ProjectIdea(
        submitted_by=users_by_email["industry.eval@demo.comsats.local"].user_id,
        representative_id=rep2.representative_id,
        title="Explainable SME Invoice Fraud & Credit Risk Scoring",
        problem_statement="Develop an interpretable gradient-boosted credit scoring and anomaly alert pipeline for SME working-capital loans.",
        difficulty_level="intermediate",
        data_available="Public benchmark + synthetic invoice transactions",
        duration="2 Semesters",
        status="approved",
    )
    db.add_all([idea1, idea2])
    await db.flush()

    db.add(IdeaReview(idea_id=idea1.idea_id, reviewer_id=coord.user_id, decision="approved", reason="Strong BDA alignment and clear dataset"))
    db.add(IdeaReview(idea_id=idea2.idea_id, reviewer_id=coord.user_id, decision="approved", reason="Approved for student discovery"))
    db.add_all([
        ProjectIdeaDeliverable(idea_id=idea1.idea_id, deliverable_description="Time-series demand forecasting model & backtest report", sequence=1),
        ProjectIdeaDeliverable(idea_id=idea1.idea_id, deliverable_description="Store-manager replenishment web dashboard", sequence=2),
        ProjectIdeaSkill(idea_id=idea1.idea_id, skill_name="Python"),
        ProjectIdeaSkill(idea_id=idea1.idea_id, skill_name="Time-Series Forecasting"),
        ProjectIdeaSkill(idea_id=idea2.idea_id, skill_name="Scikit-Learn"),
        ProjectIdeaSkill(idea_id=idea2.idea_id, skill_name="SHAP Explainability"),
        ProjectIdeaResource(idea_id=idea1.idea_id, resource_name="Forecasting Reference Paper", resource_url="https://example.org/demo-forecasting", visibility="public_students", approved_by=coord.user_id),
        ProjectIdeaResource(idea_id=idea1.idea_id, resource_name="Confidential POS Schema", file_id=sample_file.file_id, visibility="private_coordinator"),
        IdeaAllocation(idea_id=idea1.idea_id, group_id=g1.group_id, allocated_by=coord.user_id, allocated_at=now - timedelta(days=65)),
        IndustryMessage(representative_id=rep1.representative_id, sender_id=rep1.user_id, recipient_id=coord.user_id, idea_id=idea1.idea_id, message_text="Confirming synthetic dataset schema is ready for the assigned student group."),
    ])

    # 11. Scopes, Declarations, Consents & Proposals (Live + Historical Archive + Similarity)
    sc1 = Scope(group_id=g1.group_id)
    db.add(sc1)
    await db.flush()
    sv1 = ScopeVersion(
        scope_id=sc1.scope_id,
        version_no=1,
        title=g1.group_title,
        problem_statement="Retailers face high stockouts and spoilage due to manual ordering.",
        data_description="24 months of anonymized daily POS and promotion records.",
        methods="LightGBM + Prophet ensemble with inventory optimization dashboard.",
        expected_deliverables="Forecasting API, manager dashboard, and evaluation report.",
        organization_id=org1.organization_id,
        created_by=users_by_email["student1@demo.comsats.local"].user_id,
        submitted_at=now - timedelta(days=55),
    )
    db.add(sv1)
    await db.flush()
    db.add_all([
        ScopeObjective(scope_version_id=sv1.scope_version_id, objective_text="Reduce SKU forecast MAPE below 12% across perishable categories", sequence=1),
        ScopeObjective(scope_version_id=sv1.scope_version_id, objective_text="Deliver an interactive reorder decision dashboard for branch managers", sequence=2),
        SupervisorConsent(supervisor_assignment_id=sup_assign_g1.supervisor_assignment_id, scope_version_id=sv1.scope_version_id, consent_status="consented", signed_at=now - timedelta(days=56)),
    ])
    for m in members_g1:
        db.add(ScopeDeclaration(scope_version_id=sv1.scope_version_id, membership_id=m.membership_id, declared_at=now - timedelta(days=56)))

    prop_live = Proposal(group_id=g1.group_id, idea_id=idea1.idea_id, origin="live", original_proposal_date=date(2026, 9, 20), outcome="accepted")
    prop_arch1 = Proposal(group_id=None, origin="imported", historical_batch="Fall 2024 (Synthetic Archive)", original_proposal_date=date(2024, 10, 15), source_reference="SYNTH-ARC-2024-01", outcome="archived", archived_at=now - timedelta(days=365))
    prop_arch2 = Proposal(group_id=None, origin="imported", historical_batch="Fall 2021 (Synthetic Expired Lock)", original_proposal_date=date(2021, 10, 10), source_reference="SYNTH-ARC-2021-09", outcome="archived", archived_at=now - timedelta(days=1400))
    db.add_all([prop_live, prop_arch1, prop_arch2])
    await db.flush()

    pv_live = ProposalVersion(proposal_id=prop_live.proposal_id, version_no=1, title=g1.group_title, summary="Ensemble retail demand forecasting and waste minimization dashboard for BDA capstone.", scope_version_id=sv1.scope_version_id, created_by=users_by_email["student1@demo.comsats.local"].user_id, submitted_at=now - timedelta(days=20))
    pv_arch1 = ProposalVersion(proposal_id=prop_arch1.proposal_id, version_no=1, title="Supermarket Inventory Demand Prediction Using XGBoost", summary="Historical synthetic archive proposal forecasting daily supermarket SKU demand and shelf spoilage.", created_by=coord.user_id, submitted_at=now - timedelta(days=365))
    pv_arch2 = ProposalVersion(proposal_id=prop_arch2.proposal_id, version_no=1, title="Customer Churn Analytics for Telecom Subscriptions", summary="Historical synthetic archive proposal predicting subscriber churn using survival analysis.", created_by=coord.user_id, submitted_at=now - timedelta(days=1400))
    db.add_all([pv_live, pv_arch1, pv_arch2])
    await db.flush()

    sim_rule = SimilarityRule(version="v1.0-official", flag_threshold_pct=Decimal("75.00"), reuse_lock_years=3, algorithm_version="cosine-l2-v1", approved_by=coord.user_id, approved_at=now, status="active")
    db.add(sim_rule)
    await db.flush()
    for pv in (pv_live, pv_arch1, pv_arch2):
        txt = f"{pv.title} {pv.summary}"
        db.add(ProposalEmbedding(proposal_version_id=pv.proposal_version_id, model_id="gemini-embedding-001", model_version="2025-01", dimensions=1536, content_hash=sha256_hex(txt), embedding=deterministic_demo_embedding(txt)))
    sim_run = SimilarityCheckRun(similarity_rule_id=sim_rule.similarity_rule_id, requested_by=coord.user_id, proposal_version_id=pv_live.proposal_version_id, search_kind="formal_proposal", query_digest=sha256_hex(pv_live.title), status="completed", completed_at=now - timedelta(days=19))
    db.add(sim_run)
    await db.flush()
    db.add(SimilarityMatch(run_id=sim_run.run_id, matched_proposal_version_id=pv_arch1.proposal_version_id, similarity_pct=Decimal("64.25"), match_rank=1, matched_original_date=date(2024, 10, 15), flagged=False, lock_until=date(2027, 10, 15), evidence={"method": "synthetic_demo_seed"}))

    # 12. Milestones, Documents, Panels, Evaluation Sessions, Marks & Comments
    bm_tech = BatchMilestone(batch_id=batch.batch_id, term_id=term_fa26.term_id, milestone_type_id=milestones_defs["FYP1_TECHNICAL"].milestone_type_id, title="FYP-I Technical Evaluation (Week 11)", opens_at=now - timedelta(days=15), due_at=now + timedelta(days=14), late_policy="allow_tagged", required_evaluators=2, created_by=coord.user_id)
    bm_jf = BatchMilestone(batch_id=batch.batch_id, term_id=term_sp27.term_id, milestone_type_id=milestones_defs["FYP2_INDUSTRIAL"].milestone_type_id, title="FYP-II Job Fair & Industrial Panel", opens_at=now + timedelta(days=60), due_at=now + timedelta(days=120), late_policy="block", required_evaluators=2, created_by=coord.user_id)
    db.add_all([bm_tech, bm_jf])
    await db.flush()

    gm_g1_tech = GroupMilestone(group_id=g1.group_id, batch_milestone_id=bm_tech.batch_milestone_id, status="evaluated")
    gm_g2_tech = GroupMilestone(group_id=g2.group_id, batch_milestone_id=bm_tech.batch_milestone_id, status="in_progress")
    gm_g1_jf = GroupMilestone(group_id=g1.group_id, batch_milestone_id=bm_jf.batch_milestone_id, status="pending")
    db.add_all([gm_g1_tech, gm_g2_tech, gm_g1_jf])
    await db.flush()

    db.add(JobFairParticipation(group_milestone_id=gm_g1_jf.group_milestone_id, implementation_pct=Decimal("48.00"), eligibility_status="pending", participation_status="pending"))

    doc_req = DocumentRequirement(batch_milestone_id=bm_tech.batch_milestone_id, document_type="technical_report", title="Technical Progress Report & Slides", required=True, allowed_media_types=["application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"], max_bytes=15 * 1024 * 1024, requires_supervisor_approval=True, requires_turnitin=True)
    db.add(doc_req)
    await db.flush()
    chk = GroupDocumentChecklist(group_milestone_id=gm_g1_tech.group_milestone_id, document_requirement_id=doc_req.document_requirement_id, status="accepted", received_at=now - timedelta(days=5), verified_by=coord.user_id, verified_at=now - timedelta(days=4))
    db.add(chk)
    await db.flush()
    dsub = DocumentSubmission(checklist_id=chk.checklist_id)
    db.add(dsub)
    await db.flush()
    sver = SubmissionVersion(submission_id=dsub.submission_id, file_id=sample_file.file_id, version_no=1, submitted_by=users_by_email["student1@demo.comsats.local"].user_id, submitted_at=now - timedelta(days=5), effective_due_at=bm_tech.due_at, is_late=False, status="accepted")
    db.add(sver)
    await db.flush()
    drev = DocumentReview(submission_version_id=sver.submission_version_id, reviewer_id=users_by_email["supervisor1@demo.comsats.local"].user_id, review_capacity="supervisor", review_status="approved", comments="Architecture and data pipeline verified.", reviewed_at=now - timedelta(days=4))
    db.add(drev)
    db.add(DocumentComplianceCheck(submission_version_id=sver.submission_version_id, check_type="turnitin", check_code="TURNITIN_OFFICIAL", result_status="pass", similarity_pct=Decimal("11.50"), limit_pct=Decimal("17.00"), evidence_file_id=sample_file.file_id, checked_by=coord.user_id, checked_at=now - timedelta(days=4), notes="Official library Turnitin report within 17% threshold."))

    panel_tech = Panel(batch_id=batch.batch_id, panel_name="Panel A — Technical Evaluation", panel_type="technical", status="active")
    panel_ind = Panel(batch_id=batch.batch_id, panel_name="Panel B — Industrial Experts", panel_type="industrial", status="active")
    db.add_all([panel_tech, panel_ind])
    await db.flush()
    db.add_all([
        PanelMember(panel_id=panel_tech.panel_id, user_id=users_by_email["evaluator1@demo.comsats.local"].user_id, member_role="convener"),
        PanelMember(panel_id=panel_tech.panel_id, user_id=users_by_email["supervisor1@demo.comsats.local"].user_id, member_role="member"),
        PanelMember(panel_id=panel_ind.panel_id, user_id=users_by_email["industry.eval@demo.comsats.local"].user_id, member_role="industry_expert"),
    ])
    gpa_g1 = GroupPanelAssignment(group_milestone_id=gm_g1_tech.group_milestone_id, panel_id=panel_tech.panel_id, assigned_by=coord.user_id)
    gpa_g2 = GroupPanelAssignment(group_milestone_id=gm_g2_tech.group_milestone_id, panel_id=panel_tech.panel_id, assigned_by=coord.user_id)
    db.add_all([gpa_g1, gpa_g2])
    await db.flush()

    sess_g1 = EvaluationSession(group_milestone_id=gm_g1_tech.group_milestone_id, panel_assignment_id=gpa_g1.panel_assignment_id, rubric_id=rubric_tech.rubric_id, proposal_version_id=pv_live.proposal_version_id, attempt_no=1, scheduled_at=now - timedelta(days=3), room="DMS-Lab-2", attendance_status="present", status="completed")
    sess_g2 = EvaluationSession(group_milestone_id=gm_g2_tech.group_milestone_id, panel_assignment_id=gpa_g2.panel_assignment_id, rubric_id=rubric_tech.rubric_id, attempt_no=1, scheduled_at=now + timedelta(days=5), room="DMS-Lab-2", status="scheduled")
    db.add_all([sess_g1, sess_g2])
    await db.flush()

    ev_g1 = Evaluation(session_id=sess_g1.session_id, evaluator_id=users_by_email["evaluator1@demo.comsats.local"].user_id, membership_id=None, status="submitted", overall_comment="Strong forecasting pipeline; expand sensitivity tests on promotions.", submitted_at=now - timedelta(days=3))
    db.add(ev_g1)
    await db.flush()
    for crit, val in zip(tech_crit_objs, [Decimal("4.50"), Decimal("5.00"), Decimal("3.50"), Decimal("4.50"), Decimal("4.00")], strict=True):
        db.add(EvaluationScore(evaluation_id=ev_g1.evaluation_id, criterion_id=crit.criterion_id, obtained_marks=val))
    rc_pub = ReviewComment(evaluation_id=ev_g1.evaluation_id, comment_type="action_item", comment_text="Add feature-importance comparison against naive seasonal baseline.", share_with_students=True, requires_response=True)
    rc_int = ReviewComment(evaluation_id=ev_g1.evaluation_id, comment_type="internal_remark", comment_text="Internal committee note: verify individual code commits at final evaluation.", share_with_students=False, requires_response=False)
    db.add_all([rc_pub, rc_int])
    await db.flush()
    db.add(RevisionResponse(comment_id=rc_pub.comment_id, submission_version_id=sver.submission_version_id, responded_by=users_by_email["student1@demo.comsats.local"].user_id, response_text="Added seasonal naive baseline comparison table and MAPE metrics.", document_reference="Section 4.2, Page 14", verification_status="verified", verified_by=users_by_email["supervisor1@demo.comsats.local"].user_id, verified_at=now - timedelta(days=1)))
    db.add(StageDecision(session_id=sess_g1.session_id, decision="approved", reason="Technical progress exceeds 45% FYP-I benchmark.", decided_by=coord.user_id, decided_at=now - timedelta(days=2)))

    # 13. Progress Reports, Meetings, Supervisor Marks, Templates, Notifications & Approved Synthetic RAG Corpus
    prog_rep = SupervisorProgressReport(group_id=g1.group_id, supervisor_assignment_id=sup_assign_g1.supervisor_assignment_id, period_start=date(2026, 10, 1), period_end=date(2026, 10, 31), work_done="Completed ETL ingestion, baseline LightGBM model, and initial dashboard.", implementation_pct=Decimal("48.00"), iterations_completed=2, issues="Promo calendar missing 2 holidays", next_steps="Integrate SHAP explainability")
    db.add(prog_rep)
    await db.flush()
    for reg in regs_g1:
        db.add(SupervisorMark(registration_id=reg.registration_id, supervisor_assignment_id=sup_assign_g1.supervisor_assignment_id, scheme_phase_id=sp_fyp1.scheme_phase_id, progress_report_id=prog_rep.report_id, marks=Decimal("34.00"), notes="Consistent weekly meetings and 2 completed iterations.", status="submitted"))

    mtg = SupervisorMeeting(group_id=g1.group_id, supervisor_assignment_id=sup_assign_g1.supervisor_assignment_id, group_milestone_id=gm_g1_tech.group_milestone_id, scheduled_at=now - timedelta(days=10), held_at=now - timedelta(days=10), status="held", discussion_notes="Reviewed feature engineering and API schema.", verified_at=now - timedelta(days=9))
    db.add(mtg)
    await db.flush()
    for m in members_g1:
        db.add(MeetingAttendee(meeting_id=mtg.meeting_id, membership_id=m.membership_id, attendance_status="present", acknowledged_at=now - timedelta(days=9)))
    db.add(StudentProgressReview(membership_id=members_g1[0].membership_id, meeting_id=mtg.meeting_id, supervisor_assignment_id=sup_assign_g1.supervisor_assignment_id, period_start=date(2026, 10, 1), period_end=date(2026, 10, 31), student_progress="Implemented data pipeline and LightGBM cross-validation.", next_month_plan="Build REST endpoints and error diagnostics.", supervisor_comments="Satisfactory progress.", student_ack_at=now - timedelta(days=8), supervisor_verified_at=now - timedelta(days=7), submitted_at=now - timedelta(days=7)))
    db.add(StudentTaskAllocation(membership_id=members_g1[0].membership_id, report_id=prog_rep.report_id, assigned_by=users_by_email["supervisor1@demo.comsats.local"].user_id, task_description="Build SKU forecasting pipeline", due_at=now + timedelta(days=7), status="in_progress"))

    db.add_all([
        FeedbackTemplate(template_name="Standard Group Stage Feedback", template_kind="feedback_doc", version="v1.0", status="active"),
        FeedbackTemplate(template_name="Stage Feedback Email Notice", template_kind="email", version="v1.0", subject_template="COMSATS BDA FYP Feedback — {{group_code}}", body_template="Dear {{group_code}} members, please review the attached anonymized feedback document.", status="active"),
        Notification(recipient_id=users_by_email["student1@demo.comsats.local"].user_id, group_id=g1.group_id, notification_type="submission_receipt", message="Your Technical Progress Report (v1) has been received and verified.", status="unread"),
        Notification(recipient_id=coord.user_id, group_id=g2.group_id, notification_type="evaluation_upcoming", message="DEMO-FA23-02 Technical Evaluation is scheduled in 5 days.", status="unread"),
    ])

    # Approved synthetic RAG handbook/policy knowledge corpus (non-confidential official procedure summaries)
    kd = KnowledgeDocument(
        file_id=sample_file.file_id,
        title="COMSATS BS-BDA Capstone Handbook V2.1 — Approved Procedure Summary",
        source_type="handbook",
        source_reference="FYP Handbook V2.1 - Capstone (March 2026)",
        visibility="role_scoped",
        approved_by=coord.user_id,
        approved_at=now,
    )
    db.add(kd)
    await db.flush()
    for rc in (ROLE_STUDENT, ROLE_SUPERVISOR, ROLE_FACULTY_EVALUATOR, ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        db.add(KnowledgeAccessRule(knowledge_document_id=kd.knowledge_document_id, role_id=roles_by_code[rc].role_id, granted_by=coord.user_id))

    rag_chunks = [
        ("Handbook §Scope Presentation", "FYP-0 Pre-Capstone Scope Presentation is held in weeks 13-14 of the 6th semester. It is non-credit and carries no grade. Groups must have 2 to 4 members (4 preferred) and a confirmed full-time DMS faculty supervisor (max 4 groups per supervisor). Scope rubric is 5 criteria x 3 = 15 marks; Accepted requires total >= 9, no criterion = 0, and Relevance >= 2 and Feasibility >= 2. Rejected groups may re-present within 10 days (max 2 presentations per semester)."),
        ("Handbook §FYP-I Evaluation & Progress", "FYP-I grading is 60% Evaluation Committee and 40% Supervisor (/40). Evaluation component weights are Proposal Defense 15% (/15), Technical Evaluation 50% (/25, UI/UX out of scope), Poster 10% (/75, size 22.5x34.5 inches), and FYP-I Report 25%. Students should complete at least 2 iterations and ~45% implementation in FYP-I, plus minimum 2 signed supervisor meeting logs before each milestone."),
        ("Handbook §Turnitin & Similarity Rules", "Official Turnitin similarity limit is 17% (results above 17% block acceptance unless overridden by coordinator with reason). Proposal semantic similarity checks flag at >= 75% inclusive with a 3-year reuse lock measured from the original proposal date. Semantic similarity is distinct from official Turnitin plagiarism checking."),
        ("Handbook §FYP-II & Job Fair", "FYP-I and FYP-II must be registered consecutively without a frozen semester unless exempted. Pre-Job Fair evaluation occurs in Week 7 (SRS + demo, re-evaluation Week 9); 80% project readiness is required for Job Fair participation (Weeks 12-13). Unexcused Job Fair absence may incur a discretionary penalty up to 35% via authorized grade adjustment."),
    ]
    for idx, (loc, txt) in enumerate(rag_chunks, start=1):
        db.add(DocumentChunk(knowledge_document_id=kd.knowledge_document_id, chunk_no=idx, source_location=loc, content_text=txt, content_hash=sha256_hex(txt), model_id="gemini-embedding-001", model_version="2025-01", dimensions=1536, embedding=deterministic_demo_embedding(txt)))

    db.add(AuditLog(actor_id=coord.user_id, action="seed.dev_synthetic_initialized", entity_type="batches", entity_key=str(batch.batch_id), new_value={"batch_code": "DEMO-FA23", "synthetic": True}, reason="Initial synthetic development dataset"))
    await db.commit()
    return {"roles": len(roles_by_code), "permissions": len(perms_by_code), "users": len(users_by_email), "groups": 2, "rubrics": 5}


async def _main() -> None:
    ensure_windows_selector_event_loop()
    settings = get_settings()
    assert_non_production_target(
        settings.get_runtime_database_url(),
        app_env=settings.app_env,
        expected_branch_marker=settings.expected_db_branch_marker,
    )
    engine = create_runtime_async_engine(settings)
    factory = create_session_factory(engine)
    try:
        async with factory() as db:
            summary = await seed_all(db)
            print("DEV SYNTHETIC SEED COMPLETE:", summary)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    import sys

    if sys.platform == "win32":
        asyncio.run(_main(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(_main())
