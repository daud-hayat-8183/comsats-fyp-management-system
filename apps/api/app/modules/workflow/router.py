"""Streamlined FYP Workflow API Router covering Updated Requirements Sections 2–17.

Implements:
- Section 2.1: Supervisor-shared student self-registration with 19-credit eligibility gate
- Section 2.2: Coordinator invitations for Faculty/Supervisor/Panel/Industry with temp credentials
- Section 3.5: Dynamic role-scoped sidebar notification counters
- Section 4: Coordinator Enrolled Student Management (eligible + completed accounts only)
- Section 7: Student IRS/Proposal submission with live similarity check (70% configurable threshold)
- Section 8: Stage-based Panel Allocation
- Section 9: Room List & Gate Management (Coordinator CRUD, read-only for all other roles)
- Section 10: Rubric Management (Coordinator CRUD with versioned history, read-only for others)
- Section 11: Grading Scheme Management (Coordinator CRUD with versioned history, read-only for others)
- Section 12–13: Complete Student Marksheet & Evaluation Results
"""

from __future__ import annotations

import math
import re
import secrets
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.config import Settings, get_settings
from app.core.deps import (
    AuthenticatedActor,
    assert_group_access,
    get_db,
    require_permission,
)
from app.core.errors import AppError
from app.core.rbac import (
    ROLE_COORDINATOR,
    ROLE_FACULTY_EVALUATOR,
    ROLE_HOD_COMMITTEE,
    ROLE_INDUSTRY_EVALUATOR,
    ROLE_INDUSTRY_PARTNER,
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
)
from app.core.security import (
    generate_opaque_token,
    hash_password,
    normalize_email,
    sha256_hex,
    validate_password_strength,
)
from app.db.models.m01_identity import (
    AuthCredential,
    FacultyProfile,
    IndustryOrganization,
    IndustryRepresentative,
    Role,
    User,
    UserRole,
)
from app.db.models.m02_academic import (
    AcademicTerm,
    Batch,
    FypRegistration,
    Student,
    StudentSelfRegistration,
)
from app.db.models.m03_groups import FypGroup, GroupMember, SupervisorAssignment
from app.db.models.m04_proposals import Proposal, ProposalVersion
from app.db.models.m05_milestones import (
    BatchMilestone,
    EvaluationSession,
    GroupMilestone,
    GroupPanelAssignment,
    MilestoneDefinition,
    Panel,
    PanelMember,
    RoomGate,
)
from app.db.models.m06_documents import ReviewComment
from app.db.models.m07_grading import (
    Evaluation,
    EvaluationScore,
    GradeBand,
    GradingScheme,
    ResultPublication,
    Rubric,
    RubricCriterion,
    SchemeComponent,
    SchemePhase,
    StudentResult,
    SupervisorMark,
)
from app.db.models.m09_similarity import (
    ProposalEmbedding,
    SimilarityCheckRun,
    SimilarityMatch,
    SimilarityRule,
)
from app.db.models.m10_feedback_audit import Notification
from app.integrations.ai_gemini import generate_embedding
from app.modules.auth.schemas import EmailAddress

router = APIRouter(tags=["FYP Workflow Modules"])

STUDENT_MIN_CREDITS_REQUIRED = Decimal("19.00")


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Helpers: Role Notifications & Deterministic Hybrid Text+Vector Similarity
# ---------------------------------------------------------------------------


async def _notify_coordinators(
    db: AsyncSession,
    *,
    notification_type: str,
    message: str,
    module_key: str,
    action_url: str,
    group_id: uuid.UUID | None = None,
) -> None:
    coord_ids = (
        await db.execute(
            select(UserRole.user_id)
            .join(Role, Role.role_id == UserRole.role_id)
            .where(Role.role_code == ROLE_COORDINATOR, UserRole.revoked_at.is_(None))
        )
    ).scalars().all()
    for cid in set(coord_ids):
        db.add(
            Notification(
                recipient_id=cid,
                group_id=group_id,
                notification_type=notification_type,
                message=message,
                module_key=module_key,
                action_url=action_url,
                status="unread",
            )
        )


def _tokenize(text_val: str) -> list[str]:
    return re.findall(r"[a-z0-9]{2,}", (text_val or "").lower())


def _hybrid_similarity_pct(
    query_text: str,
    candidate_text: str,
    query_vec: list[float] | None,
    cand_vec: list[float] | None,
) -> float:
    """Compute realistic 0-100% similarity combining token Jaccard, bigram overlap, and cosine."""
    q_tokens = _tokenize(query_text)
    c_tokens = _tokenize(candidate_text)
    if not q_tokens or not c_tokens:
        return 0.0
    q_set, c_set = set(q_tokens), set(c_tokens)
    unigram_jaccard = len(q_set & c_set) / max(len(q_set | c_set), 1)
    q_bigrams = set(zip(q_tokens, q_tokens[1:], strict=False))
    c_bigrams = set(zip(c_tokens, c_tokens[1:], strict=False))
    bigram_jaccard = (
        len(q_bigrams & c_bigrams) / max(len(q_bigrams | c_bigrams), 1)
        if q_bigrams and c_bigrams
        else unigram_jaccard
    )
    # Containment ratio catches copy-paste subsets inside longer text
    containment = len(q_set & c_set) / max(min(len(q_set), len(c_set)), 1)
    lexical_score = 0.45 * unigram_jaccard + 0.30 * bigram_jaccard + 0.25 * containment

    cosine_score = 0.0
    if query_vec and cand_vec and len(query_vec) == len(cand_vec):
        dot = sum(float(a) * float(b) for a, b in zip(query_vec, cand_vec, strict=True))
        na = math.sqrt(sum(float(a) * float(a) for a in query_vec)) or 1.0
        nb = math.sqrt(sum(float(b) * float(b) for b in cand_vec)) or 1.0
        cosine_score = max(0.0, min(1.0, dot / (na * nb)))

    # Exact or near-exact lexical match dominates; otherwise blend semantic cosine
    combined = max(lexical_score, 0.55 * lexical_score + 0.45 * cosine_score)
    return round(min(100.0, max(0.0, combined * 100.0)), 2)


# ---------------------------------------------------------------------------
# 1. SECTION 2.1 — Supervisor-Shared Student Registration (19-Credit Gate)
# ---------------------------------------------------------------------------


class StudentRegCheckRequest(StrictModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailAddress
    registration_no: str = Field(min_length=3, max_length=40)
    completed_credit_hours: Decimal = Field(ge=0, le=200)
    batch_id: uuid.UUID
    supervisor_ref: uuid.UUID | None = None


class StudentRegCompleteRequest(StrictModel):
    intake_id: uuid.UUID
    setup_token: str = Field(min_length=16, max_length=200)
    password: str = Field(min_length=12, max_length=128)


@router.get("/auth/student-registration/meta")
async def student_registration_meta(
    ref: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Public metadata for the Supervisor-shared student registration link."""
    batches = (
        await db.execute(
            select(Batch).where(Batch.status == "active").order_by(Batch.start_date.desc())
        )
    ).scalars().all()
    supervisor_name = None
    if ref is not None:
        sup = await db.get(User, ref)
        if sup is not None:
            supervisor_name = sup.full_name
    return {
        "required_credit_hours": float(STUDENT_MIN_CREDITS_REQUIRED),
        "supervisor_name": supervisor_name,
        "batches": [
            {"batch_id": str(b.batch_id), "batch_code": b.batch_code, "batch_name": b.batch_name}
            for b in batches
        ],
    }


@router.post("/auth/student-registration/check")
async def check_student_self_registration(
    payload: StudentRegCheckRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Step 1 of Student Self-Registration: validate >= 19 credit hours before account creation."""
    email_norm = normalize_email(str(payload.email))
    reg_norm = payload.registration_no.strip().upper()

    existing_user = (
        await db.execute(select(User).where(func.lower(User.email) == email_norm))
    ).scalar_one_or_none()
    if existing_user is not None:
        raise AppError(
            "An account with this university email already exists. Please sign in.",
            status_code=409,
            code="email_already_registered",
        )
    existing_stu = (
        await db.execute(
            select(Student).where(func.lower(Student.registration_no) == reg_norm.lower())
        )
    ).scalar_one_or_none()
    if existing_stu is not None:
        raise AppError(
            "A student with this registration number is already enrolled.",
            status_code=409,
            code="reg_no_already_registered",
        )

    batch = await db.get(Batch, payload.batch_id)
    if batch is None:
        raise AppError("Selected batch was not found.", status_code=404, code="batch_not_found")

    now = datetime.now(UTC)
    is_eligible = payload.completed_credit_hours >= STUDENT_MIN_CREDITS_REQUIRED

    if not is_eligible:
        intake = StudentSelfRegistration(
            full_name=payload.full_name.strip(),
            email=email_norm,
            registration_no=reg_norm,
            completed_credit_hours=payload.completed_credit_hours,
            batch_id=batch.batch_id,
            invited_by_supervisor_id=payload.supervisor_ref,
            is_eligible=False,
            status="ineligible",
        )
        db.add(intake)
        await db.flush()
        await _notify_coordinators(
            db,
            notification_type="student_ineligible",
            message=(
                f"Ineligible student registration blocked: {payload.full_name.strip()} ({reg_norm}) "
                f"submitted {payload.completed_credit_hours} credits (minimum 19 required)."
            ),
            module_key="students",
            action_url="/students",
        )
        await db.commit()
        return {
            "eligible": False,
            "status": "ineligible",
            "required_credit_hours": float(STUDENT_MIN_CREDITS_REQUIRED),
            "completed_credit_hours": float(payload.completed_credit_hours),
            "message": (
                f"Ineligible for FYP Registration: You entered {payload.completed_credit_hours} "
                f"completed credit hours, which is below the minimum 19 credit hours required. "
                "Account creation cannot proceed."
            ),
        }

    raw_token = generate_opaque_token(32)
    intake = StudentSelfRegistration(
        full_name=payload.full_name.strip(),
        email=email_norm,
        registration_no=reg_norm,
        completed_credit_hours=payload.completed_credit_hours,
        batch_id=batch.batch_id,
        invited_by_supervisor_id=payload.supervisor_ref,
        is_eligible=True,
        status="eligible_pending_password",
        setup_token_hash=sha256_hex(raw_token),
        token_expires_at=now + timedelta(hours=2),
    )
    db.add(intake)
    await db.commit()
    return {
        "eligible": True,
        "status": "eligible_pending_password",
        "intake_id": str(intake.intake_id),
        "setup_token": raw_token,
        "required_credit_hours": float(STUDENT_MIN_CREDITS_REQUIRED),
        "completed_credit_hours": float(payload.completed_credit_hours),
        "message": (
            f"Eligibility approved ({payload.completed_credit_hours} ≥ 19 credit hours). "
            "Please create your account password to finish registration."
        ),
    }


@router.post("/auth/student-registration/complete", status_code=status.HTTP_201_CREATED)
async def complete_student_self_registration(
    payload: StudentRegCompleteRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Step 2 of Student Self-Registration: set password & store eligible student account."""
    try:
        validate_password_strength(payload.password)
    except ValueError as exc:
        raise AppError(str(exc), status_code=422, code="weak_password") from exc

    intake = await db.get(StudentSelfRegistration, payload.intake_id)
    now = datetime.now(UTC)
    if (
        intake is None
        or not intake.is_eligible
        or intake.status != "eligible_pending_password"
        or intake.setup_token_hash != sha256_hex(payload.setup_token)
        or (intake.token_expires_at is not None and intake.token_expires_at <= now)
    ):
        raise AppError(
            "Invalid, ineligible, or expired registration verification token.",
            status_code=400,
            code="invalid_registration_token",
        )

    student_role = (
        await db.execute(select(Role).where(Role.role_code == ROLE_STUDENT))
    ).scalar_one()

    user = User(
        full_name=intake.full_name,
        email=intake.email,
        account_status="active",
        email_verified_at=now,
    )
    db.add(user)
    await db.flush()

    db.add(
        AuthCredential(
            user_id=user.user_id,
            password_hash=hash_password(payload.password),
            hash_algorithm="argon2id",
            password_changed_at=now,
        )
    )
    db.add(
        UserRole(
            user_id=user.user_id,
            role_id=student_role.role_id,
            granted_by=intake.invited_by_supervisor_id or user.user_id,
            granted_at=now,
        )
    )
    stu = Student(
        user_id=user.user_id,
        registration_no=intake.registration_no,
        batch_id=intake.batch_id,
        specialization="Business Data Analytics",
        completed_credit_hours=intake.completed_credit_hours,
        status="active",
    )
    db.add(stu)
    await db.flush()

    intake.status = "completed"
    intake.user_id = user.user_id
    intake.completed_at = now
    intake.setup_token_hash = None

    await _notify_coordinators(
        db,
        notification_type="student_registered",
        message=(
            f"New eligible student registered: {user.full_name} ({stu.registration_no}, "
            f"{intake.completed_credit_hours} credits)."
        ),
        module_key="students",
        action_url="/students",
    )
    if intake.invited_by_supervisor_id:
        db.add(
            Notification(
                recipient_id=intake.invited_by_supervisor_id,
                notification_type="student_registered",
                message=f"Student {user.full_name} ({stu.registration_no}) completed registration via your link.",
                module_key="students",
                action_url="/dashboard",
                status="unread",
            )
        )
    db.add(
        Notification(
            recipient_id=user.user_id,
            notification_type="account_created",
            message="Welcome to the COMSATS FYP Portal! Your account is active — create your FYP group next.",
            module_key="groups",
            action_url="/groups",
            status="unread",
        )
    )
    await record_audit(
        db,
        actor_id=user.user_id,
        action="student.self_registered",
        entity_type="students",
        entity_key=str(stu.student_id),
        new_value={
            "registration_no": stu.registration_no,
            "completed_credit_hours": float(intake.completed_credit_hours),
        },
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {
        "status": "account_created",
        "student_id": str(stu.student_id),
        "email": user.email,
        "registration_no": stu.registration_no,
        "message": "Student account created successfully! You may now log in with your email and password.",
    }


# ---------------------------------------------------------------------------
# 2. SECTION 4 — Coordinator Student Management (Eligible Completed Only)
# ---------------------------------------------------------------------------


@router.get("/students")
async def list_enrolled_students(
    search: str | None = None,
    batch_id: uuid.UUID | None = None,
    group_status: str | None = Query(default=None, pattern="^(grouped|unassigned)$"),
    actor: AuthenticatedActor = Depends(require_permission("users:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Section 4: Enrolled eligible students with active completed accounts ONLY."""
    stmt = (
        select(Student, User, Batch)
        .join(User, User.user_id == Student.user_id)
        .join(Batch, Batch.batch_id == Student.batch_id)
        .where(User.account_status == "active", Student.status == "active")
        .order_by(Student.registration_no.asc())
    )
    if batch_id:
        stmt = stmt.where(Student.batch_id == batch_id)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                User.full_name.ilike(pat),
                User.email.ilike(pat),
                Student.registration_no.ilike(pat),
                User.mobile.ilike(pat),
            )
        )
    rows = (await db.execute(stmt.limit(200))).all()
    stu_ids = [st.student_id for st, _u, _b in rows]

    grp_by_stu: dict[uuid.UUID, tuple[FypGroup, str]] = {}
    if stu_ids:
        gm_rows = (
            await db.execute(
                select(GroupMember, FypGroup)
                .join(FypGroup, FypGroup.group_id == GroupMember.group_id)
                .where(
                    GroupMember.student_id.in_(stu_ids),
                    GroupMember.left_at.is_(None),
                    GroupMember.status.in_(("approved", "invited", "pending")),
                    FypGroup.status != "dissolved",
                )
            )
        ).all()
        for gm, grp in gm_rows:
            grp_by_stu[gm.student_id] = (grp, gm.status)

    ineligible_count = int(
        (
            await db.execute(
                select(func.count(StudentSelfRegistration.intake_id)).where(
                    StudentSelfRegistration.status == "ineligible"
                )
            )
        ).scalar_one()
    )

    items = []
    for st, u, b in rows:
        grp_info = grp_by_stu.get(st.student_id)
        is_grouped = grp_info is not None
        if group_status == "grouped" and not is_grouped:
            continue
        if group_status == "unassigned" and is_grouped:
            continue
        items.append(
            {
                "student_id": str(st.student_id),
                "user_id": str(u.user_id),
                "full_name": u.full_name,
                "email": u.email,
                "mobile": u.mobile,
                "registration_no": st.registration_no,
                "completed_credit_hours": float(st.completed_credit_hours)
                if st.completed_credit_hours is not None
                else 96.0,
                "batch_id": str(b.batch_id),
                "batch_code": b.batch_code,
                "batch_name": b.batch_name,
                "group_id": str(grp_info[0].group_id) if grp_info else None,
                "group_code": grp_info[0].group_code if grp_info else None,
                "group_title": grp_info[0].group_title if grp_info else None,
                "group_status": grp_info[0].status if grp_info else "unassigned",
                "account_status": u.account_status,
                "created_at": u.created_at.isoformat(),
            }
        )
    return {
        "total": len(items),
        "ineligible_blocked_count": ineligible_count,
        "items": items,
    }


# ---------------------------------------------------------------------------
# 3. SECTION 2.2 — Coordinator Staff / Partner Invitations (Temp Password)
# ---------------------------------------------------------------------------


class CreateStaffInvitationRequest(StrictModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailAddress
    mobile: str | None = Field(default=None, max_length=30)
    role_code: str = Field(
        pattern="^(supervisor|faculty_evaluator|industry_partner|industry_evaluator)$"
    )
    department: str | None = Field(
        default="Department of Management Sciences (DMS)", max_length=120
    )
    company_name: str | None = Field(default=None, max_length=150)
    designation: str | None = Field(default="Industry Representative", max_length=120)


@router.post("/invitations", status_code=status.HTTP_201_CREATED)
async def send_staff_or_partner_invitation(
    payload: CreateStaffInvitationRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("users:academic_manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Section 2.2: Coordinator creates Faculty/Supervisor/Panel/Industry account with temp password & email dispatch."""
    email_norm = normalize_email(str(payload.email))
    existing = (
        await db.execute(select(User).where(func.lower(User.email) == email_norm))
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError("An account with this email already exists.", status_code=409, code="duplicate_email")

    role = (
        await db.execute(select(Role).where(Role.role_code == payload.role_code))
    ).scalar_one_or_none()
    if role is None:
        raise AppError("Invalid role.", status_code=400, code="invalid_role")

    now = datetime.now(UTC)
    temp_password = f"CuiFyp#{secrets.token_hex(4).upper()}9!"

    user = User(
        full_name=payload.full_name.strip(),
        email=email_norm,
        mobile=payload.mobile.strip() if payload.mobile else None,
        account_status="active",
        email_verified_at=now,
    )
    db.add(user)
    await db.flush()

    db.add(
        AuthCredential(
            user_id=user.user_id,
            password_hash=hash_password(temp_password),
            hash_algorithm="argon2id",
            password_changed_at=now,
        )
    )
    db.add(
        UserRole(
            user_id=user.user_id,
            role_id=role.role_id,
            granted_by=actor.user_id,
            granted_at=now,
        )
    )

    if payload.role_code in (ROLE_SUPERVISOR, ROLE_FACULTY_EVALUATOR):
        db.add(
            FacultyProfile(
                user_id=user.user_id,
                department=(payload.department or "Department of Management Sciences (DMS)").strip(),
                employment_type="full_time",
                is_active=True,
                verified_by=actor.user_id,
                verified_at=now,
            )
        )
    elif payload.role_code in (ROLE_INDUSTRY_PARTNER, ROLE_INDUSTRY_EVALUATOR):
        cname = (payload.company_name or "Partner Industry Organization").strip()
        org = (
            await db.execute(
                select(IndustryOrganization).where(
                    func.lower(IndustryOrganization.company_name) == cname.lower()
                )
            )
        ).scalar_one_or_none()
        if org is None:
            org = IndustryOrganization(
                company_name=cname,
                sector="Technology & Analytics",
                contact_email=email_norm,
                status="active",
            )
            db.add(org)
            await db.flush()
        db.add(
            IndustryRepresentative(
                user_id=user.user_id,
                organization_id=org.organization_id,
                designation=(payload.designation or "Industry Partner").strip(),
                status="active",
                verified_at=now,
            )
        )

    db.add(
        Notification(
            recipient_id=user.user_id,
            notification_type="invitation_welcome",
            message="Welcome! Please update your initial temporary password under Profile & Security.",
            module_key="profile",
            action_url="/profile",
            status="unread",
        )
    )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="coordinator.invitation_created",
        entity_type="users",
        entity_key=str(user.user_id),
        new_value={"email": email_norm, "role_code": payload.role_code},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {
        "user_id": str(user.user_id),
        "full_name": user.full_name,
        "username": user.email,
        "role_code": payload.role_code,
        "temporary_password": temp_password,
        "login_path": "/login",
        "change_password_path": "/profile",
        "email_delivery_mode": "sandbox_outbox",
        "instructions": (
            "Share these credentials with the invited user. They can sign in at /login and "
            "immediately change their initial password under Profile & Security."
        ),
    }


# ---------------------------------------------------------------------------
# 4. SECTION 7 — IRS / Proposal Submission & Live 70% Similarity Check
# ---------------------------------------------------------------------------


class SubmitIrsRequest(StrictModel):
    group_id: uuid.UUID
    title: str = Field(min_length=5, max_length=250)
    summary: str = Field(min_length=20, max_length=8000)


class UpdateSimilarityThresholdRequest(StrictModel):
    threshold_pct: Decimal = Field(ge=10, le=99)
    reason: str = Field(default="Departmental similarity policy update", min_length=3, max_length=300)


@router.get("/proposals/overview")
async def proposals_workflow_overview(
    actor: AuthenticatedActor = Depends(require_permission("groups:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Section 7.4: Structured IRS/Proposal view with Group ID, Members, Batch, Similarity %, Status."""
    active_rule = (
        await db.execute(
            select(SimilarityRule)
            .where(SimilarityRule.status == "active")
            .order_by(SimilarityRule.approved_at.desc().nullslast())
            .limit(1)
        )
    ).scalar_one_or_none()
    threshold_pct = float(active_rule.flag_threshold_pct) if active_rule else 70.0

    stmt = (
        select(Proposal, FypGroup, Batch)
        .join(FypGroup, FypGroup.group_id == Proposal.group_id)
        .join(Batch, Batch.batch_id == FypGroup.batch_id)
        .where(Proposal.origin == "live")
        .order_by(Proposal.created_at.desc())
    )
    if not actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        allowed_gids: set[uuid.UUID] = set()
        if actor.student_id:
            allowed_gids.update(
                (
                    await db.execute(
                        select(GroupMember.group_id).where(
                            GroupMember.student_id == actor.student_id,
                            GroupMember.left_at.is_(None),
                        )
                    )
                ).scalars().all()
            )
        if actor.faculty_id:
            allowed_gids.update(
                (
                    await db.execute(
                        select(SupervisorAssignment.group_id).where(
                            SupervisorAssignment.faculty_id == actor.faculty_id,
                            SupervisorAssignment.ended_at.is_(None),
                        )
                    )
                ).scalars().all()
            )
        eval_gids = (
            await db.execute(
                select(GroupMilestone.group_id)
                .join(
                    GroupPanelAssignment,
                    GroupPanelAssignment.group_milestone_id == GroupMilestone.group_milestone_id,
                )
                .join(PanelMember, PanelMember.panel_id == GroupPanelAssignment.panel_id)
                .where(PanelMember.user_id == actor.user_id, PanelMember.left_at.is_(None))
            )
        ).scalars().all()
        allowed_gids.update(eval_gids)
        if not allowed_gids:
            return {"threshold_pct": threshold_pct, "items": []}
        stmt = stmt.where(Proposal.group_id.in_(allowed_gids))

    rows = (await db.execute(stmt.limit(100))).all()
    prop_ids = [p.proposal_id for p, _g, _b in rows]
    gids = list({g.group_id for _p, g, _b in rows})

    latest_pv: dict[uuid.UUID, ProposalVersion] = {}
    if prop_ids:
        pvs = (
            await db.execute(
                select(ProposalVersion)
                .where(ProposalVersion.proposal_id.in_(prop_ids))
                .order_by(ProposalVersion.version_no.desc())
            )
        ).scalars().all()
        for pv in pvs:
            latest_pv.setdefault(pv.proposal_id, pv)

    members_by_gid: dict[uuid.UUID, list[str]] = {gid: [] for gid in gids}
    if gids:
        m_rows = (
            await db.execute(
                select(GroupMember.group_id, User.full_name, Student.registration_no)
                .join(Student, Student.student_id == GroupMember.student_id)
                .join(User, User.user_id == Student.user_id)
                .where(GroupMember.group_id.in_(gids), GroupMember.left_at.is_(None))
            )
        ).all()
        for gid, fname, regno in m_rows:
            members_by_gid.setdefault(gid, []).append(f"{fname} ({regno})")

    pv_ids = [pv.proposal_version_id for pv in latest_pv.values()]
    max_sim_by_pv: dict[uuid.UUID, float] = {}
    if pv_ids:
        sim_rows = (
            await db.execute(
                select(
                    SimilarityCheckRun.proposal_version_id,
                    func.max(SimilarityMatch.similarity_pct),
                )
                .join(SimilarityMatch, SimilarityMatch.run_id == SimilarityCheckRun.run_id)
                .where(SimilarityCheckRun.proposal_version_id.in_(pv_ids))
                .group_by(SimilarityCheckRun.proposal_version_id)
            )
        ).all()
        for pvid, msim in sim_rows:
            if pvid and msim is not None:
                max_sim_by_pv[pvid] = float(msim)

    items = []
    for p, g, b in rows:
        pv = latest_pv.get(p.proposal_id)
        sim_pct = max_sim_by_pv.get(pv.proposal_version_id, 0.0) if pv else 0.0
        items.append(
            {
                "proposal_id": str(p.proposal_id),
                "group_id": str(g.group_id),
                "group_code": g.group_code,
                "group_name": g.group_title,
                "group_members": members_by_gid.get(g.group_id, []),
                "batch_code": b.batch_code,
                "project_title": pv.title if pv else g.group_title,
                "summary": pv.summary if pv else "",
                "submitted_at": (
                    pv.submitted_at.isoformat()
                    if pv and pv.submitted_at
                    else p.created_at.isoformat()
                ),
                "similarity_pct": round(sim_pct, 2),
                "status": p.outcome,
            }
        )
    return {"threshold_pct": threshold_pct, "items": items}


@router.post("/proposals/submit-irs", status_code=status.HTTP_201_CREATED)
async def submit_irs_with_similarity_check(
    payload: SubmitIrsRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("proposals:write")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Section 7.1-7.3: Student IRS submission with automated similarity check (70% threshold)."""
    await assert_group_access(db, actor, payload.group_id, allow_evaluators=False)
    grp = await db.get(FypGroup, payload.group_id)
    if grp is None:
        raise AppError("FYP group not found.", status_code=404, code="group_not_found")

    active_rule = (
        await db.execute(
            select(SimilarityRule)
            .where(SimilarityRule.status == "active")
            .order_by(SimilarityRule.approved_at.desc().nullslast())
            .limit(1)
        )
    ).scalar_one_or_none()
    if active_rule is None:
        active_rule = SimilarityRule(
            version="v2.0-70pct-auto",
            flag_threshold_pct=Decimal("70.00"),
            reuse_lock_years=3,
            algorithm_version="hybrid-cosine-ngram-v2",
            status="active",
            approved_at=datetime.now(UTC),
        )
        db.add(active_rule)
        await db.flush()

    threshold = float(active_rule.flag_threshold_pct)
    query_text = f"{payload.title.strip()}\n\n{payload.summary.strip()}"
    emb_res = generate_embedding(query_text, settings, allow_local_fallback=True)
    query_vec = [float(x) for x in emb_res.vector]

    # Compare against all stored proposal versions (excluding this group's own prior drafts)
    prior_rows = (
        await db.execute(
            select(ProposalVersion, Proposal, ProposalEmbedding)
            .join(Proposal, Proposal.proposal_id == ProposalVersion.proposal_id)
            .outerjoin(
                ProposalEmbedding,
                ProposalEmbedding.proposal_version_id == ProposalVersion.proposal_version_id,
            )
            .where(or_(Proposal.group_id.is_(None), Proposal.group_id != grp.group_id))
            .limit(200)
        )
    ).all()

    scored: list[tuple[float, ProposalVersion, Proposal]] = []
    seen_pv: set[uuid.UUID] = set()
    for pv_cand, prop_cand, emb_cand in prior_rows:
        if pv_cand.proposal_version_id in seen_pv:
            continue
        seen_pv.add(pv_cand.proposal_version_id)
        cand_text = f"{pv_cand.title}\n\n{pv_cand.summary}"
        cand_vec = list(emb_cand.embedding) if emb_cand is not None else None
        pct = _hybrid_similarity_pct(query_text, cand_text, query_vec, cand_vec)
        scored.append((pct, pv_cand, prop_cand))

    scored.sort(key=lambda x: x[0], reverse=True)
    top_scored = scored[:5]
    max_sim = top_scored[0][0] if top_scored else 0.0
    passed = max_sim < threshold
    outcome = "accepted" if passed else "rejected"
    now = datetime.now(UTC)

    prop = Proposal(
        group_id=grp.group_id,
        origin="live",
        original_proposal_date=date.today(),
        outcome=outcome,
    )
    db.add(prop)
    await db.flush()

    pv = ProposalVersion(
        proposal_id=prop.proposal_id,
        version_no=1,
        title=payload.title.strip(),
        summary=payload.summary.strip(),
        created_by=actor.user_id,
        submitted_at=now,
    )
    db.add(pv)
    await db.flush()

    if passed:
        db.add(
            ProposalEmbedding(
                proposal_version_id=pv.proposal_version_id,
                model_id=emb_res.model_id,
                model_version=emb_res.model_version,
                dimensions=emb_res.dimensions,
                content_hash=sha256_hex(query_text),
                embedding=query_vec,
            )
        )
        grp.group_title = payload.title.strip()

    sim_run = SimilarityCheckRun(
        similarity_rule_id=active_rule.similarity_rule_id,
        requested_by=actor.user_id,
        proposal_version_id=pv.proposal_version_id,
        search_kind="formal_proposal",
        query_digest=sha256_hex(query_text),
        status="completed",
        completed_at=now,
    )
    db.add(sim_run)
    await db.flush()

    top_matches_out: list[dict] = []
    for rank_idx, (pct, cand_pv, cand_prop) in enumerate(top_scored[:3], start=1):
        flagged = pct >= threshold
        db.add(
            SimilarityMatch(
                run_id=sim_run.run_id,
                matched_proposal_version_id=cand_pv.proposal_version_id,
                similarity_pct=Decimal(f"{pct:.2f}"),
                match_rank=rank_idx,
                matched_original_date=cand_prop.original_proposal_date,
                flagged=flagged,
                evidence={"method": "hybrid-cosine-ngram-v2"},
            )
        )
        top_matches_out.append(
            {
                "rank": rank_idx,
                "matched_title": cand_pv.title,
                "historical_batch": cand_prop.historical_batch or "Cohort Proposal",
                "similarity_pct": pct,
                "flagged": flagged,
            }
        )

    await _notify_coordinators(
        db,
        notification_type="irs_accepted" if passed else "irs_rejected",
        message=(
            f"IRS {outcome.upper()} for {grp.group_code}: '{payload.title.strip()}' "
            f"(Similarity: {max_sim:.1f}%, Policy Limit: {threshold:.0f}%)."
        ),
        module_key="proposals",
        action_url="/proposals",
        group_id=grp.group_id,
    )
    db.add(
        Notification(
            recipient_id=actor.user_id,
            group_id=grp.group_id,
            notification_type="irs_accepted" if passed else "irs_rejected",
            message=(
                f"Your IRS '{payload.title.strip()}' was {outcome.upper()} "
                f"(Similarity: {max_sim:.1f}% vs {threshold:.0f}% limit)."
            ),
            module_key="proposals",
            action_url="/proposals",
            status="unread",
        )
    )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action=f"irs.{outcome}",
        entity_type="proposals",
        entity_key=str(prop.proposal_id),
        new_value={"similarity_pct": max_sim, "threshold_pct": threshold, "outcome": outcome},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {
        "proposal_id": str(prop.proposal_id),
        "decision": outcome,
        "passed": passed,
        "similarity_pct": max_sim,
        "threshold_pct": threshold,
        "top_matches": top_matches_out,
        "message": (
            f"IRS Accepted! Similarity score ({max_sim:.1f}%) is below the {threshold:.0f}% limit. "
            "Your proposal is stored and visible to the Coordinator for panel allocation."
            if passed
            else f"IRS Rejected: Similarity score ({max_sim:.1f}%) is at or above the {threshold:.0f}% policy limit. "
            "Please revise your topic and resubmit."
        ),
    }


@router.patch("/proposals/threshold")
async def update_similarity_threshold(
    payload: UpdateSimilarityThresholdRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("similarity:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Coordinator updates configurable similarity threshold via versioned rule activation."""
    now = datetime.now(UTC)
    active_rules = (
        await db.execute(select(SimilarityRule).where(SimilarityRule.status == "active"))
    ).scalars().all()
    for r in active_rules:
        r.status = "superseded"
    await db.flush()

    ver_code = f"v2.{int(now.timestamp()) % 100000}-{int(payload.threshold_pct)}pct"
    new_rule = SimilarityRule(
        version=ver_code,
        flag_threshold_pct=payload.threshold_pct,
        reuse_lock_years=3,
        algorithm_version="hybrid-cosine-ngram-v2",
        status="active",
        approved_by=actor.user_id,
        approved_at=now,
    )
    db.add(new_rule)
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="similarity.threshold_updated",
        entity_type="similarity_rules",
        entity_key=ver_code,
        new_value={"threshold_pct": float(payload.threshold_pct)},
        reason=payload.reason,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {
        "similarity_rule_id": str(new_rule.similarity_rule_id),
        "version": ver_code,
        "threshold_pct": float(new_rule.flag_threshold_pct),
    }


# ---------------------------------------------------------------------------
# 5. SECTION 8 — Stage-Based Panel Allocation
# ---------------------------------------------------------------------------


class AssignPanelStageRequest(StrictModel):
    group_id: uuid.UUID
    panel_id: uuid.UUID
    milestone_type_id: uuid.UUID
    rubric_id: uuid.UUID | None = None
    room: str | None = Field(default=None, max_length=100)
    scheduled_at: datetime | None = None


@router.get("/panels/assignments")
async def list_panel_assignments(
    actor: AuthenticatedActor = Depends(require_permission("milestones:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Section 8: Stage-based panel assignments (role-scoped)."""
    stmt = (
        select(
            GroupPanelAssignment,
            GroupMilestone,
            BatchMilestone,
            MilestoneDefinition,
            FypGroup,
            Panel,
        )
        .join(GroupMilestone, GroupMilestone.group_milestone_id == GroupPanelAssignment.group_milestone_id)
        .join(BatchMilestone, BatchMilestone.batch_milestone_id == GroupMilestone.batch_milestone_id)
        .join(MilestoneDefinition, MilestoneDefinition.milestone_type_id == BatchMilestone.milestone_type_id)
        .join(FypGroup, FypGroup.group_id == GroupMilestone.group_id)
        .join(Panel, Panel.panel_id == GroupPanelAssignment.panel_id)
        .where(GroupPanelAssignment.ended_at.is_(None))
        .order_by(GroupPanelAssignment.assigned_at.desc())
    )

    if not actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        allowed_gids: set[uuid.UUID] = set()
        allowed_pids: set[uuid.UUID] = set()
        if actor.student_id:
            allowed_gids.update(
                (
                    await db.execute(
                        select(GroupMember.group_id).where(
                            GroupMember.student_id == actor.student_id,
                            GroupMember.left_at.is_(None),
                        )
                    )
                ).scalars().all()
            )
        if actor.faculty_id:
            allowed_gids.update(
                (
                    await db.execute(
                        select(SupervisorAssignment.group_id).where(
                            SupervisorAssignment.faculty_id == actor.faculty_id,
                            SupervisorAssignment.ended_at.is_(None),
                        )
                    )
                ).scalars().all()
            )
        allowed_pids.update(
            (
                await db.execute(
                    select(PanelMember.panel_id).where(
                        PanelMember.user_id == actor.user_id, PanelMember.left_at.is_(None)
                    )
                )
            ).scalars().all()
        )
        if not allowed_gids and not allowed_pids:
            return {"items": [], "stages": []}
        conds = []
        if allowed_gids:
            conds.append(FypGroup.group_id.in_(allowed_gids))
        if allowed_pids:
            conds.append(Panel.panel_id.in_(allowed_pids))
        stmt = stmt.where(or_(*conds))

    rows = (await db.execute(stmt.limit(120))).all()
    pids = list({p.panel_id for *_rest, p in rows})
    gpa_ids = [gpa.panel_assignment_id for gpa, *_rest in rows]

    pm_by_pid: dict[uuid.UUID, list[dict]] = {}
    if pids:
        pms = (
            await db.execute(
                select(PanelMember, User)
                .join(User, User.user_id == PanelMember.user_id)
                .where(PanelMember.panel_id.in_(pids), PanelMember.left_at.is_(None))
            )
        ).all()
        for pm, u in pms:
            pm_by_pid.setdefault(pm.panel_id, []).append(
                {"user_id": str(u.user_id), "full_name": u.full_name, "member_role": pm.member_role}
            )

    sess_by_gpa: dict[uuid.UUID, EvaluationSession] = {}
    if gpa_ids:
        srows = (
            await db.execute(
                select(EvaluationSession)
                .where(EvaluationSession.panel_assignment_id.in_(gpa_ids))
                .order_by(EvaluationSession.attempt_no.desc())
            )
        ).scalars().all()
        for s in srows:
            if s.panel_assignment_id:
                sess_by_gpa.setdefault(s.panel_assignment_id, s)

    stages = (
        await db.execute(
            select(MilestoneDefinition).order_by(
                MilestoneDefinition.phase, MilestoneDefinition.default_week
            )
        )
    ).scalars().all()

    items = []
    for gpa, _gm, _bm, md, grp, pan in rows:
        sess = sess_by_gpa.get(gpa.panel_assignment_id)
        items.append(
            {
                "panel_assignment_id": str(gpa.panel_assignment_id),
                "group_id": str(grp.group_id),
                "group_code": grp.group_code,
                "group_title": grp.group_title,
                "panel_id": str(pan.panel_id),
                "panel_name": pan.panel_name,
                "panel_type": pan.panel_type,
                "panel_members": pm_by_pid.get(pan.panel_id, []),
                "milestone_type_id": str(md.milestone_type_id),
                "stage_code": md.milestone_code,
                "stage_title": md.title,
                "phase": md.phase,
                "room": sess.room if sess else None,
                "scheduled_at": sess.scheduled_at.isoformat() if sess and sess.scheduled_at else None,
                "assigned_at": gpa.assigned_at.isoformat(),
                "status": sess.status if sess else "assigned",
            }
        )
    return {
        "items": items,
        "stages": [
            {
                "milestone_type_id": str(s.milestone_type_id),
                "milestone_code": s.milestone_code,
                "phase": s.phase,
                "title": s.title,
            }
            for s in stages
        ],
    }


@router.post("/panels/assign", status_code=status.HTTP_201_CREATED)
async def assign_panel_to_group_stage(
    payload: AssignPanelStageRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("panels:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Section 8.2-8.3: Coordinator assigns a Panel to a Group for a specific evaluation stage."""
    grp = await db.get(FypGroup, payload.group_id)
    if grp is None:
        raise AppError("Group not found.", status_code=404, code="group_not_found")
    pan = await db.get(Panel, payload.panel_id)
    if pan is None:
        raise AppError("Panel not found.", status_code=404, code="panel_not_found")
    md = await db.get(MilestoneDefinition, payload.milestone_type_id)
    if md is None:
        raise AppError("Evaluation stage not found.", status_code=404, code="stage_not_found")

    now = datetime.now(UTC)

    # Ensure BatchMilestone exists for (batch_id, milestone_type_id)
    bm = (
        await db.execute(
            select(BatchMilestone)
            .where(
                BatchMilestone.batch_id == grp.batch_id,
                BatchMilestone.milestone_type_id == md.milestone_type_id,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if bm is None:
        term = (
            await db.execute(select(AcademicTerm).order_by(AcademicTerm.sequence_no.asc()).limit(1))
        ).scalar_one()
        bm = BatchMilestone(
            batch_id=grp.batch_id,
            term_id=term.term_id,
            milestone_type_id=md.milestone_type_id,
            title=md.title,
            opens_at=now - timedelta(days=1),
            due_at=payload.scheduled_at or (now + timedelta(days=14)),
            late_policy="allow_tagged",
            required_evaluators=2,
            created_by=actor.user_id,
        )
        db.add(bm)
        await db.flush()

    gm = (
        await db.execute(
            select(GroupMilestone).where(
                GroupMilestone.group_id == grp.group_id,
                GroupMilestone.batch_milestone_id == bm.batch_milestone_id,
            )
        )
    ).scalar_one_or_none()
    if gm is None:
        gm = GroupMilestone(
            group_id=grp.group_id,
            batch_milestone_id=bm.batch_milestone_id,
            status="in_progress",
        )
        db.add(gm)
        await db.flush()

    # End any previous active assignment for this group+stage cleanly
    prev_gpas = (
        await db.execute(
            select(GroupPanelAssignment).where(
                GroupPanelAssignment.group_milestone_id == gm.group_milestone_id,
                GroupPanelAssignment.ended_at.is_(None),
            )
        )
    ).scalars().all()
    for pg in prev_gpas:
        pg.ended_at = now
    await db.flush()

    gpa = GroupPanelAssignment(
        group_milestone_id=gm.group_milestone_id,
        panel_id=pan.panel_id,
        assigned_by=actor.user_id,
        assigned_at=now,
    )
    db.add(gpa)
    await db.flush()

    # Pick stage rubric or fallback active rubric so Evaluation Management is immediately ready
    rubric = await db.get(Rubric, payload.rubric_id) if payload.rubric_id else None
    if rubric is None:
        rubric = (
            await db.execute(
                select(Rubric)
                .where(
                    Rubric.milestone_type_id == md.milestone_type_id,
                    Rubric.status == "active",
                )
                .limit(1)
            )
        ).scalar_one_or_none()
    if rubric is None:
        rubric = (
            await db.execute(select(Rubric).where(Rubric.status == "active").limit(1))
        ).scalar_one_or_none()

    session_id = None
    if rubric is not None:
        max_att = int(
            (
                await db.execute(
                    select(func.coalesce(func.max(EvaluationSession.attempt_no), 0)).where(
                        EvaluationSession.group_milestone_id == gm.group_milestone_id
                    )
                )
            ).scalar_one()
        )
        sess = EvaluationSession(
            group_milestone_id=gm.group_milestone_id,
            panel_assignment_id=gpa.panel_assignment_id,
            rubric_id=rubric.rubric_id,
            attempt_no=max_att + 1,
            scheduled_at=payload.scheduled_at or (now + timedelta(days=7)),
            room=payload.room or "DMS-Lab-2",
            status="scheduled",
        )
        db.add(sess)
        await db.flush()
        session_id = str(sess.session_id)

    # Notify Group Students + Panel Members
    stu_uids = (
        await db.execute(
            select(Student.user_id)
            .join(GroupMember, GroupMember.student_id == Student.student_id)
            .where(GroupMember.group_id == grp.group_id, GroupMember.left_at.is_(None))
        )
    ).scalars().all()
    panel_uids = (
        await db.execute(
            select(PanelMember.user_id).where(
                PanelMember.panel_id == pan.panel_id, PanelMember.left_at.is_(None)
            )
        )
    ).scalars().all()

    for suid in set(stu_uids):
        db.add(
            Notification(
                recipient_id=suid,
                group_id=grp.group_id,
                notification_type="panel_assigned",
                message=f"Panel '{pan.panel_name}' has been assigned to {grp.group_code} for {md.title}.",
                module_key="panels",
                action_url="/panels",
                status="unread",
            )
        )
    for puid in set(panel_uids):
        db.add(
            Notification(
                recipient_id=puid,
                group_id=grp.group_id,
                notification_type="evaluation_assigned",
                message=f"Group {grp.group_code} assigned to {pan.panel_name} for {md.title} (Room: {payload.room or 'DMS-Lab-2'}).",
                module_key="evaluations",
                action_url="/evaluations",
                status="unread",
            )
        )

    await record_audit(
        db,
        actor_id=actor.user_id,
        action="panels.assigned_stage",
        entity_type="group_panel_assignments",
        entity_key=str(gpa.panel_assignment_id),
        new_value={"group_code": grp.group_code, "panel_name": pan.panel_name, "stage": md.milestone_code},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {
        "panel_assignment_id": str(gpa.panel_assignment_id),
        "session_id": session_id,
        "group_code": grp.group_code,
        "panel_name": pan.panel_name,
        "stage_title": md.title,
    }


# ---------------------------------------------------------------------------
# 6. SECTION 9 — Room List & Gate Management (Coordinator CRUD, View-Only Others)
# ---------------------------------------------------------------------------


class RoomCreateRequest(StrictModel):
    room_code: str = Field(min_length=2, max_length=60)
    room_name: str = Field(min_length=2, max_length=150)
    building_location: str = Field(min_length=2, max_length=150)
    gate_info: str = Field(min_length=2, max_length=150)
    availability_status: str = Field(
        default="available", pattern="^(available|occupied|maintenance)$"
    )
    assigned_notes: str | None = Field(default=None, max_length=500)


class RoomUpdateRequest(StrictModel):
    room_name: str | None = Field(default=None, min_length=2, max_length=150)
    building_location: str | None = Field(default=None, min_length=2, max_length=150)
    gate_info: str | None = Field(default=None, min_length=2, max_length=150)
    availability_status: str | None = Field(
        default=None, pattern="^(available|occupied|maintenance)$"
    )
    assigned_notes: str | None = Field(default=None, max_length=500)


@router.get("/rooms")
async def list_rooms_and_gates(
    _actor: AuthenticatedActor = Depends(require_permission("profile:self:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Section 9: View-only room & gate list for all authenticated roles; CRUD restricted to Coordinator."""
    rows = (await db.execute(select(RoomGate).order_by(RoomGate.room_code.asc()))).scalars().all()
    return {
        "items": [
            {
                "room_id": str(r.room_id),
                "room_code": r.room_code,
                "room_name": r.room_name,
                "building_location": r.building_location,
                "gate_info": r.gate_info,
                "availability_status": r.availability_status,
                "assigned_notes": r.assigned_notes,
            }
            for r in rows
        ]
    }


@router.post("/rooms", status_code=status.HTTP_201_CREATED)
async def create_room_gate(
    payload: RoomCreateRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("config:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    room = RoomGate(
        room_code=payload.room_code.strip(),
        room_name=payload.room_name.strip(),
        building_location=payload.building_location.strip(),
        gate_info=payload.gate_info.strip(),
        availability_status=payload.availability_status,
        assigned_notes=payload.assigned_notes.strip() if payload.assigned_notes else None,
        created_by=actor.user_id,
    )
    db.add(room)
    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="rooms.created",
        entity_type="rooms_and_gates",
        entity_key=str(room.room_id),
        new_value={"room_code": room.room_code, "gate_info": room.gate_info},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"room_id": str(room.room_id), "room_code": room.room_code}


@router.patch("/rooms/{room_id}")
async def update_room_gate(
    room_id: uuid.UUID,
    payload: RoomUpdateRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("config:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    room = await db.get(RoomGate, room_id)
    if room is None:
        raise AppError("Room record not found.", status_code=404, code="room_not_found")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(room, field, val.strip() if isinstance(val, str) else val)
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="rooms.updated",
        entity_type="rooms_and_gates",
        entity_key=str(room_id),
        new_value=payload.model_dump(exclude_unset=True),
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"room_id": str(room.room_id), "room_code": room.room_code}


@router.delete("/rooms/{room_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_room_gate(
    room_id: uuid.UUID,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("config:write")),
    db: AsyncSession = Depends(get_db),
) -> None:
    room = await db.get(RoomGate, room_id)
    if room is None:
        raise AppError("Room record not found.", status_code=404, code="room_not_found")
    code = room.room_code
    await db.delete(room)
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="rooms.deleted",
        entity_type="rooms_and_gates",
        entity_key=str(room_id),
        old_value={"room_code": code},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()


# ---------------------------------------------------------------------------
# 7. SECTION 10 — Rubric Management (Coordinator CRUD, Read-Only for Others)
# ---------------------------------------------------------------------------


class RubricCriterionInput(StrictModel):
    criterion_name: str = Field(min_length=2, max_length=200)
    description: str = Field(default="Standard criterion evaluation guidelines", min_length=2, max_length=2000)
    max_marks: Decimal = Field(gt=0, le=200)
    min_acceptance_marks: Decimal | None = Field(default=None, ge=0)


class UpsertRubricRequest(StrictModel):
    rubric_name: str = Field(min_length=3, max_length=150)
    milestone_type_id: uuid.UUID
    version: str | None = Field(default=None, max_length=30)
    is_credit_bearing: bool = False
    min_acceptance_total: Decimal | None = Field(default=None, ge=0)
    criteria: list[RubricCriterionInput] = Field(min_length=1, max_length=20)


@router.get("/rubrics")
async def list_rubrics(
    _actor: AuthenticatedActor = Depends(require_permission("profile:self:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Section 10: Read-only rubrics with stages & criteria for all roles; CRUD for Coordinator."""
    rubrics = (
        await db.execute(
            select(Rubric, MilestoneDefinition)
            .join(MilestoneDefinition, MilestoneDefinition.milestone_type_id == Rubric.milestone_type_id)
            .where(Rubric.status.in_(("active", "draft", "approved")))
            .order_by(MilestoneDefinition.phase, Rubric.rubric_name)
        )
    ).all()
    all_crits = (
        await db.execute(select(RubricCriterion).order_by(RubricCriterion.sequence.asc()))
    ).scalars().all()
    crits_by_rid: dict[uuid.UUID, list[RubricCriterion]] = {}
    for c in all_crits:
        crits_by_rid.setdefault(c.rubric_id, []).append(c)

    stages = (
        await db.execute(
            select(MilestoneDefinition).order_by(
                MilestoneDefinition.phase, MilestoneDefinition.default_week
            )
        )
    ).scalars().all()

    return {
        "items": [
            {
                "rubric_id": str(r.rubric_id),
                "rubric_name": r.rubric_name,
                "version": r.version,
                "milestone_type_id": str(md.milestone_type_id),
                "stage_code": md.milestone_code,
                "stage_title": md.title,
                "phase": md.phase,
                "is_credit_bearing": r.is_credit_bearing,
                "min_acceptance_total": float(r.min_acceptance_total)
                if r.min_acceptance_total is not None
                else None,
                "status": r.status,
                "total_max_marks": float(sum(c.max_marks for c in crits_by_rid.get(r.rubric_id, []))),
                "criteria": [
                    {
                        "criterion_id": str(c.criterion_id),
                        "criterion_name": c.criterion_name,
                        "description": c.description,
                        "max_marks": float(c.max_marks),
                        "min_acceptance_marks": float(c.min_acceptance_marks)
                        if c.min_acceptance_marks is not None
                        else None,
                        "sequence": c.sequence,
                    }
                    for c in crits_by_rid.get(r.rubric_id, [])
                ],
            }
            for r, md in rubrics
        ],
        "stages": [
            {
                "milestone_type_id": str(s.milestone_type_id),
                "milestone_code": s.milestone_code,
                "phase": s.phase,
                "title": s.title,
            }
            for s in stages
        ],
    }


@router.post("/rubrics", status_code=status.HTTP_201_CREATED)
async def create_rubric(
    payload: UpsertRubricRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("config:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Section 10.1: Coordinator creates rubric, criteria, and stage binding."""
    now = datetime.now(UTC)
    comp_id = None
    if payload.is_credit_bearing:
        comp = (
            await db.execute(
                select(SchemeComponent)
                .where(SchemeComponent.milestone_type_id == payload.milestone_type_id)
                .limit(1)
            )
        ).scalar_one_or_none()
        comp_id = comp.component_id if comp else None

    is_credit = payload.is_credit_bearing and comp_id is not None
    ver = (payload.version or f"v1.{int(now.timestamp()) % 10000}").strip()
    rub = Rubric(
        milestone_type_id=payload.milestone_type_id,
        component_id=comp_id if is_credit else None,
        rubric_name=payload.rubric_name.strip(),
        version=ver,
        is_credit_bearing=is_credit,
        min_acceptance_total=payload.min_acceptance_total,
        status="active",
        approved_at=now,
    )
    db.add(rub)
    await db.flush()

    for idx, c in enumerate(payload.criteria, start=1):
        db.add(
            RubricCriterion(
                rubric_id=rub.rubric_id,
                criterion_name=c.criterion_name.strip(),
                description=c.description.strip(),
                max_marks=c.max_marks,
                min_acceptance_marks=c.min_acceptance_marks,
                sequence=idx,
            )
        )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="rubrics.created",
        entity_type="rubrics",
        entity_key=str(rub.rubric_id),
        new_value={"rubric_name": rub.rubric_name, "version": rub.version, "criteria": len(payload.criteria)},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"rubric_id": str(rub.rubric_id), "rubric_name": rub.rubric_name, "version": rub.version}


@router.put("/rubrics/{rubric_id}")
async def update_rubric(
    rubric_id: uuid.UUID,
    payload: UpsertRubricRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("config:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Section 10.1: Coordinator updates rubric (preserves version history if active)."""
    existing = await db.get(Rubric, rubric_id)
    if existing is None:
        raise AppError("Rubric not found.", status_code=404, code="rubric_not_found")
    now = datetime.now(UTC)

    if existing.status == "draft":
        existing.rubric_name = payload.rubric_name.strip()
        existing.milestone_type_id = payload.milestone_type_id
        existing.min_acceptance_total = payload.min_acceptance_total
        await db.execute(delete(RubricCriterion).where(RubricCriterion.rubric_id == rubric_id))
        for idx, c in enumerate(payload.criteria, start=1):
            db.add(
                RubricCriterion(
                    rubric_id=existing.rubric_id,
                    criterion_name=c.criterion_name.strip(),
                    description=c.description.strip(),
                    max_marks=c.max_marks,
                    min_acceptance_marks=c.min_acceptance_marks,
                    sequence=idx,
                )
            )
        target = existing
    else:
        # Active/approved rubrics are immutable in DB; supersede old & create updated version cleanly
        existing.status = "superseded"
        await db.flush()
        new_ver = f"{existing.version[:18]}-r{int(now.timestamp()) % 10000}"
        target = Rubric(
            milestone_type_id=payload.milestone_type_id,
            component_id=existing.component_id if payload.is_credit_bearing else None,
            rubric_name=payload.rubric_name.strip(),
            version=new_ver,
            is_credit_bearing=bool(existing.component_id) if payload.is_credit_bearing else False,
            min_acceptance_total=payload.min_acceptance_total,
            status="active",
            approved_at=now,
        )
        db.add(target)
        await db.flush()
        for idx, c in enumerate(payload.criteria, start=1):
            db.add(
                RubricCriterion(
                    rubric_id=target.rubric_id,
                    criterion_name=c.criterion_name.strip(),
                    description=c.description.strip(),
                    max_marks=c.max_marks,
                    min_acceptance_marks=c.min_acceptance_marks,
                    sequence=idx,
                )
            )

    await record_audit(
        db,
        actor_id=actor.user_id,
        action="rubrics.updated",
        entity_type="rubrics",
        entity_key=str(target.rubric_id),
        new_value={"rubric_name": target.rubric_name, "version": target.version},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"rubric_id": str(target.rubric_id), "rubric_name": target.rubric_name, "version": target.version}


@router.delete("/rubrics/{rubric_id}")
async def delete_or_archive_rubric(
    rubric_id: uuid.UUID,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("config:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Section 10.1: Delete draft rubric or archive unreferenced active rubric safely."""
    rub = await db.get(Rubric, rubric_id)
    if rub is None:
        raise AppError("Rubric not found.", status_code=404, code="rubric_not_found")
    used_sessions = int(
        (
            await db.execute(
                select(func.count(EvaluationSession.session_id)).where(
                    EvaluationSession.rubric_id == rubric_id
                )
            )
        ).scalar_one()
    )
    if used_sessions > 0:
        raise AppError(
            "Cannot delete this rubric because it is linked to active evaluation sessions.",
            status_code=409,
            code="rubric_in_use",
        )
    if rub.status == "draft":
        await db.execute(delete(RubricCriterion).where(RubricCriterion.rubric_id == rubric_id))
        await db.delete(rub)
        action_taken = "deleted"
    else:
        rub.status = "archived"
        action_taken = "archived"

    await record_audit(
        db,
        actor_id=actor.user_id,
        action=f"rubrics.{action_taken}",
        entity_type="rubrics",
        entity_key=str(rubric_id),
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"rubric_id": str(rubric_id), "status": action_taken}


# ---------------------------------------------------------------------------
# 8. SECTION 11 — Grading Scheme Management (Coordinator CRUD, Read-Only Others)
# ---------------------------------------------------------------------------


class SchemeComponentInput(StrictModel):
    milestone_type_id: uuid.UUID
    component_name: str = Field(min_length=2, max_length=150)
    raw_max: Decimal = Field(gt=0, le=500)
    weight_pct: Decimal = Field(gt=0, le=100)


class UpsertSchemeRequest(StrictModel):
    scheme_name: str = Field(min_length=3, max_length=100)
    version: str | None = Field(default=None, max_length=30)
    phase: str = Field(default="FYP1", pattern="^(FYP1|FYP2)$")
    evaluation_share_pct: Decimal = Field(default=Decimal("60.00"), ge=0, le=100)
    supervisor_share_pct: Decimal = Field(default=Decimal("40.00"), ge=0, le=100)
    supervisor_raw_max: Decimal = Field(default=Decimal("40.00"), gt=0, le=100)
    components: list[SchemeComponentInput] = Field(min_length=1, max_length=10)
    assign_batch_id: uuid.UUID | None = None


@router.get("/schemes")
async def list_grading_schemes(
    _actor: AuthenticatedActor = Depends(require_permission("profile:self:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Section 11: Read-only grading schemes for all roles; CRUD for Coordinator."""
    schemes = (
        await db.execute(
            select(GradingScheme)
            .where(GradingScheme.status.in_(("active", "draft", "approved")))
            .order_by(GradingScheme.version.desc())
        )
    ).scalars().all()
    all_phases = (await db.execute(select(SchemePhase))).scalars().all()
    all_comps = (
        await db.execute(select(SchemeComponent).order_by(SchemeComponent.sequence.asc()))
    ).scalars().all()
    all_bands = (
        await db.execute(select(GradeBand).order_by(GradeBand.minimum_score.desc()))
    ).scalars().all()
    all_batches = (await db.execute(select(Batch).order_by(Batch.start_date.desc()))).scalars().all()
    stages = (
        await db.execute(
            select(MilestoneDefinition).order_by(
                MilestoneDefinition.phase, MilestoneDefinition.default_week
            )
        )
    ).scalars().all()

    phases_by_s: dict[uuid.UUID, list[SchemePhase]] = {}
    for p in all_phases:
        phases_by_s.setdefault(p.scheme_id, []).append(p)
    comps_by_p: dict[uuid.UUID, list[SchemeComponent]] = {}
    for c in all_comps:
        comps_by_p.setdefault(c.scheme_phase_id, []).append(c)
    bands_by_p: dict[uuid.UUID, list[GradeBand]] = {}
    for b in all_bands:
        bands_by_p.setdefault(b.scheme_phase_id, []).append(b)
    batches_by_s: dict[uuid.UUID, list[str]] = {}
    for bat in all_batches:
        batches_by_s.setdefault(bat.scheme_id, []).append(bat.batch_code)

    items = []
    for s in schemes:
        phase_items = []
        for p in phases_by_s.get(s.scheme_id, []):
            comps = comps_by_p.get(p.scheme_phase_id, [])
            phase_items.append(
                {
                    "scheme_phase_id": str(p.scheme_phase_id),
                    "phase": p.phase,
                    "evaluation_share_pct": float(p.evaluation_share_pct),
                    "supervisor_share_pct": float(p.supervisor_share_pct),
                    "supervisor_raw_max": float(p.supervisor_raw_max),
                    "total_weight_pct": float(sum(c.weight_pct for c in comps)),
                    "total_raw_marks": float(
                        sum((c.raw_max or Decimal("0")) for c in comps) + p.supervisor_raw_max
                    ),
                    "components": [
                        {
                            "component_id": str(c.component_id),
                            "milestone_type_id": str(c.milestone_type_id),
                            "component_name": c.component_name,
                            "raw_max": float(c.raw_max) if c.raw_max is not None else None,
                            "weight_pct": float(c.weight_pct),
                            "sequence": c.sequence,
                        }
                        for c in comps
                    ],
                    "grade_bands": [
                        {
                            "letter_grade": gb.letter_grade,
                            "minimum_score": float(gb.minimum_score),
                            "is_pass": gb.is_pass,
                        }
                        for gb in bands_by_p.get(p.scheme_phase_id, [])
                    ],
                }
            )
        items.append(
            {
                "scheme_id": str(s.scheme_id),
                "scheme_name": s.scheme_name,
                "version": s.version,
                "status": s.status,
                "assigned_batches": batches_by_s.get(s.scheme_id, []),
                "phases": phase_items,
            }
        )
    return {
        "items": items,
        "batches": [{"batch_id": str(b.batch_id), "batch_code": b.batch_code} for b in all_batches],
        "stages": [
            {
                "milestone_type_id": str(st.milestone_type_id),
                "milestone_code": st.milestone_code,
                "phase": st.phase,
                "title": st.title,
            }
            for st in stages
        ],
    }


@router.post("/schemes", status_code=status.HTTP_201_CREATED)
async def create_grading_scheme(
    payload: UpsertSchemeRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("config:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Section 11.1: Coordinator creates a versioned Grading Scheme with components & batch link."""
    if payload.evaluation_share_pct + payload.supervisor_share_pct != Decimal("100.00"):
        raise AppError(
            "Evaluation share % + Supervisor share % must equal exactly 100%.",
            status_code=422,
            code="invalid_share_sum",
        )
    now = datetime.now(UTC)
    ver = (payload.version or f"v{now.strftime('%y.%m')}-{int(now.timestamp()) % 1000}").strip()
    scheme = GradingScheme(
        scheme_name=payload.scheme_name.strip(),
        version=ver,
        status="active",
        approved_by=actor.user_id,
        approved_at=now,
    )
    db.add(scheme)
    await db.flush()

    sp = SchemePhase(
        scheme_id=scheme.scheme_id,
        phase=payload.phase,
        evaluation_share_pct=payload.evaluation_share_pct,
        supervisor_share_pct=payload.supervisor_share_pct,
        supervisor_raw_max=payload.supervisor_raw_max,
    )
    db.add(sp)
    await db.flush()

    seen_ms: set[uuid.UUID] = set()
    for idx, c in enumerate(payload.components, start=1):
        if c.milestone_type_id in seen_ms:
            raise AppError(
                "Each evaluation stage can appear only once per scheme phase.",
                status_code=422,
                code="duplicate_stage_component",
            )
        seen_ms.add(c.milestone_type_id)
        db.add(
            SchemeComponent(
                scheme_phase_id=sp.scheme_phase_id,
                milestone_type_id=c.milestone_type_id,
                component_name=c.component_name.strip(),
                raw_max=c.raw_max,
                weight_pct=c.weight_pct,
                sequence=idx,
            )
        )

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

    if payload.assign_batch_id:
        batch = await db.get(Batch, payload.assign_batch_id)
        if batch is not None:
            batch.scheme_id = scheme.scheme_id

    await record_audit(
        db,
        actor_id=actor.user_id,
        action="schemes.created",
        entity_type="grading_schemes",
        entity_key=str(scheme.scheme_id),
        new_value={"scheme_name": scheme.scheme_name, "version": scheme.version},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"scheme_id": str(scheme.scheme_id), "scheme_name": scheme.scheme_name, "version": scheme.version}


# ---------------------------------------------------------------------------
# 9. SECTION 12 & 13 — Complete Student Marksheet & Evaluation Results
# ---------------------------------------------------------------------------


@router.get("/marksheet")
async def get_student_marksheet(
    student_id: uuid.UUID | None = None,
    actor: AuthenticatedActor = Depends(require_permission("profile:self:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Section 13: Complete Student Marksheet & Released Evaluation Results (strictly role-scoped)."""
    # Resolve which students this caller is authorized to inspect
    stu_stmt = (
        select(Student, User, Batch)
        .join(User, User.user_id == Student.user_id)
        .join(Batch, Batch.batch_id == Student.batch_id)
        .where(Student.status == "active")
        .order_by(Student.registration_no.asc())
    )
    is_student_only = actor.has_role(ROLE_STUDENT) and not actor.has_any_role(
        ROLE_COORDINATOR, ROLE_HOD_COMMITTEE, ROLE_SUPERVISOR
    )
    if is_student_only:
        if actor.student_id is None:
            return {"items": []}
        stu_stmt = stu_stmt.where(Student.student_id == actor.student_id)
    elif student_id is not None:
        stu_stmt = stu_stmt.where(Student.student_id == student_id)
    elif not actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        if actor.faculty_id is not None:
            gids = (
                await db.execute(
                    select(SupervisorAssignment.group_id).where(
                        SupervisorAssignment.faculty_id == actor.faculty_id,
                        SupervisorAssignment.ended_at.is_(None),
                    )
                )
            ).scalars().all()
            if not gids:
                return {"items": []}
            sids = (
                await db.execute(
                    select(GroupMember.student_id).where(
                        GroupMember.group_id.in_(gids), GroupMember.left_at.is_(None)
                    )
                )
            ).scalars().all()
            stu_stmt = stu_stmt.where(Student.student_id.in_(sids))
        else:
            return {"items": []}

    stu_rows = (await db.execute(stu_stmt.limit(40))).all()
    if not stu_rows:
        return {"items": []}

    sids = [st.student_id for st, _u, _b in stu_rows]
    # Bulk fetch memberships + groups
    gm_rows = (
        await db.execute(
            select(GroupMember, FypGroup)
            .join(FypGroup, FypGroup.group_id == GroupMember.group_id)
            .where(
                GroupMember.student_id.in_(sids),
                GroupMember.left_at.is_(None),
                FypGroup.status != "dissolved",
            )
        )
    ).all()
    grp_by_stu: dict[uuid.UUID, FypGroup] = {gm.student_id: grp for gm, grp in gm_rows}
    gids = list({g.group_id for g in grp_by_stu.values()})

    # Bulk fetch released StudentResult rows
    res_rows = (
        await db.execute(
            select(StudentResult, ResultPublication, FypRegistration)
            .join(ResultPublication, ResultPublication.publication_id == StudentResult.publication_id)
            .join(FypRegistration, FypRegistration.registration_id == StudentResult.registration_id)
            .where(FypRegistration.student_id.in_(sids))
            .order_by(StudentResult.calculated_at.desc())
        )
    ).all()
    res_by_stu: dict[uuid.UUID, tuple[StudentResult, ResultPublication, FypRegistration]] = {}
    for sr, pub, reg in res_rows:
        if is_student_only and pub.status != "released":
            continue
        res_by_stu.setdefault(reg.student_id, (sr, pub, reg))

    # Bulk fetch SupervisorMarks (visible to students only if locked/released, or to staff)
    sm_rows = (
        await db.execute(
            select(SupervisorMark, FypRegistration)
            .join(FypRegistration, FypRegistration.registration_id == SupervisorMark.registration_id)
            .where(FypRegistration.student_id.in_(sids))
        )
    ).all()
    sm_by_stu: dict[uuid.UUID, SupervisorMark] = {reg.student_id: sm for sm, reg in sm_rows}

    # Bulk fetch rubric criterion-level EvaluationScores per group
    stages_by_gid: dict[uuid.UUID, list[dict]] = {gid: [] for gid in gids}
    if gids:
        ev_rows = (
            await db.execute(
                select(
                    Evaluation,
                    EvaluationSession,
                    GroupMilestone,
                    BatchMilestone,
                    MilestoneDefinition,
                    Rubric,
                )
                .join(EvaluationSession, EvaluationSession.session_id == Evaluation.session_id)
                .join(GroupMilestone, GroupMilestone.group_milestone_id == EvaluationSession.group_milestone_id)
                .join(BatchMilestone, BatchMilestone.batch_milestone_id == GroupMilestone.batch_milestone_id)
                .join(MilestoneDefinition, MilestoneDefinition.milestone_type_id == BatchMilestone.milestone_type_id)
                .join(Rubric, Rubric.rubric_id == EvaluationSession.rubric_id)
                .where(
                    GroupMilestone.group_id.in_(gids),
                    Evaluation.status.in_(("submitted", "locked")),
                )
            )
        ).all()
        eids = [ev.evaluation_id for ev, *_rest in ev_rows]
        scores_by_eid: dict[uuid.UUID, list[dict]] = {}
        comments_by_eid: dict[uuid.UUID, list[str]] = {}
        if eids:
            sc_rows = (
                await db.execute(
                    select(EvaluationScore, RubricCriterion)
                    .join(RubricCriterion, RubricCriterion.criterion_id == EvaluationScore.criterion_id)
                    .where(EvaluationScore.evaluation_id.in_(eids))
                    .order_by(RubricCriterion.sequence.asc())
                )
            ).all()
            for sc, crit in sc_rows:
                scores_by_eid.setdefault(sc.evaluation_id, []).append(
                    {
                        "criterion_name": crit.criterion_name,
                        "max_marks": float(crit.max_marks),
                        "marks_awarded": float(sc.obtained_marks),
                    }
                )
            cm_rows = (
                await db.execute(
                    select(ReviewComment).where(
                        ReviewComment.evaluation_id.in_(eids),
                        ReviewComment.share_with_students.is_(True),
                        ReviewComment.comment_type != "internal_remark",
                    )
                )
            ).scalars().all()
            for cm in cm_rows:
                comments_by_eid.setdefault(cm.evaluation_id, []).append(cm.comment_text)

        for ev, _sess, gm, _bm, md, rub in ev_rows:
            crits = scores_by_eid.get(ev.evaluation_id, [])
            obtained = round(sum(c["marks_awarded"] for c in crits), 2)
            max_tot = round(sum(c["max_marks"] for c in crits), 2)
            stages_by_gid.setdefault(gm.group_id, []).append(
                {
                    "stage_title": md.title,
                    "phase": md.phase,
                    "rubric_name": rub.rubric_name,
                    "marks_obtained": obtained,
                    "max_marks": max_tot,
                    "criteria": crits,
                    "feedback": comments_by_eid.get(ev.evaluation_id, [])
                    + ([ev.overall_comment] if ev.overall_comment else []),
                    "status": ev.status,
                }
            )

    items = []
    for st, u, b in stu_rows:
        grp = grp_by_stu.get(st.student_id)
        res_tuple = res_by_stu.get(st.student_id)
        sm = sm_by_stu.get(st.student_id)
        stage_list = stages_by_gid.get(grp.group_id, []) if grp else []
        is_released = bool(res_tuple and res_tuple[1].status == "released")
        sr = res_tuple[0] if res_tuple else None

        items.append(
            {
                "student_id": str(st.student_id),
                "student_name": u.full_name,
                "registration_no": st.registration_no,
                "batch_code": b.batch_code,
                "group_code": grp.group_code if grp else "Unassigned",
                "project_title": grp.group_title if grp else "Not Assigned",
                "is_released": is_released,
                "evaluation_stages": stage_list if (not is_student_only or is_released or stage_list) else [],
                "supervisor_marks": float(sm.marks)
                if sm and (not is_student_only or is_released)
                else None,
                "supervisor_max": 40.0,
                "evaluation_weighted_marks": float(sr.evaluation_score)
                if sr and sr.evaluation_score is not None
                else None,
                "supervisor_weighted_marks": float(sr.supervisor_score)
                if sr and sr.supervisor_score is not None
                else None,
                "total_marks": float(sr.final_score)
                if sr and sr.final_score is not None
                else None,
                "letter_grade": sr.letter_grade if sr else "Pending",
                "final_result": (
                    ("Pass" if sr.is_pass else "Fail")
                    if sr and sr.is_pass is not None
                    else "Pending Official Release"
                ),
            }
        )
    return {"items": items}


# ---------------------------------------------------------------------------
# 10. SECTION 3.5 — Dynamic Role-Scoped Sidebar Notification Counters
# ---------------------------------------------------------------------------


@router.get("/sidebar-counts")
async def get_sidebar_notification_counts(
    actor: AuthenticatedActor = Depends(require_permission("profile:self:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Section 3.5: Live dynamic sidebar badge counters per module."""
    unread_total = int(
        (
            await db.execute(
                select(func.count(Notification.notification_id)).where(
                    Notification.recipient_id == actor.user_id,
                    Notification.status == "unread",
                )
            )
        ).scalar_one()
    )

    if actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        row = (
            await db.execute(
                select(
                    select(func.count(FypRegistration.registration_id))
                    .where(FypRegistration.status.in_(("submitted", "under_review")))
                    .scalar_subquery(),
                    select(func.count(FypGroup.group_id))
                    .where(FypGroup.status == "draft")
                    .scalar_subquery(),
                    select(func.count(Proposal.proposal_id))
                    .where(Proposal.origin == "live", Proposal.outcome.in_(("submitted", "rejected")))
                    .scalar_subquery(),
                    select(func.count(EvaluationSession.session_id))
                    .where(EvaluationSession.status == "scheduled")
                    .scalar_subquery(),
                )
            )
        ).one()
        # Count accepted/active groups still awaiting any panel allocation
        total_active_grps = int(
            (
                await db.execute(
                    select(func.count(FypGroup.group_id)).where(
                        FypGroup.status.in_(("active", "finalized"))
                    )
                )
            ).scalar_one()
        )
        assigned_grps = int(
            (
                await db.execute(
                    select(func.count(func.distinct(GroupMilestone.group_id)))
                    .join(
                        GroupPanelAssignment,
                        GroupPanelAssignment.group_milestone_id == GroupMilestone.group_milestone_id,
                    )
                    .where(GroupPanelAssignment.ended_at.is_(None))
                )
            ).scalar_one()
        )
        return {
            "students": int(row[0] or 0),
            "groups": int(row[1] or 0),
            "proposals": int(row[2] or 0),
            "panels": max(0, total_active_grps - assigned_grps),
            "evaluations": int(row[3] or 0),
            "notifications": unread_total,
        }

    # For Student / Supervisor / Panel Member / Industry Partner: count unread by module_key
    mod_rows = (
        await db.execute(
            select(Notification.module_key, func.count(Notification.notification_id))
            .where(
                Notification.recipient_id == actor.user_id,
                Notification.status == "unread",
                Notification.module_key.is_not(None),
            )
            .group_by(Notification.module_key)
        )
    ).all()
    counts = {
        "students": 0,
        "groups": 0,
        "proposals": 0,
        "panels": 0,
        "evaluations": 0,
        "notifications": unread_total,
    }
    for mk, cnt in mod_rows:
        if mk in counts:
            counts[mk] = int(cnt)
    return counts
