"""Academic configuration, versioned policies/schemes/rubrics, eligibility & registration."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.deps import AuthenticatedActor, get_db, require_permission
from app.core.errors import AppError
from app.core.rbac import ROLE_COORDINATOR, ROLE_HOD_COMMITTEE
from app.db.models.m01_identity import User
from app.db.models.m02_academic import (
    AcademicPolicy,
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
from app.db.models.m05_milestones import MilestoneDefinition
from app.db.models.m07_grading import (
    GradeBand,
    GradingScheme,
    Rubric,
    RubricCriterion,
    SchemeComponent,
    SchemePhase,
)

router = APIRouter(prefix="/academic", tags=["Academic Configuration & Eligibility"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreatePolicyRequest(StrictModel):
    version: str = Field(min_length=2, max_length=30)
    min_earned_credits: Decimal | None = None
    turnitin_limit_pct: Decimal = Decimal("17.00")
    scope_word_limit: int | None = 500
    progress_report_interval_days: int | None = 30
    min_group_size: int = 2
    max_group_size: int = 4
    supervisor_capacity: int = 4
    scope_max_attempts: int = 2
    resubmission_days: int = 10
    meeting_logs_min: int = 2
    fyp1_expected_pct: Decimal = Decimal("45.00")
    fyp1_recommended_iterations: int = 2
    job_fair_expected_pct: Decimal = Decimal("80.00")
    job_fair_penalty_cap_pct: Decimal = Decimal("35.00")


class CreateBatchRequest(StrictModel):
    batch_code: str = Field(min_length=2, max_length=24)
    batch_name: str = Field(min_length=2, max_length=100)
    scheme_id: uuid.UUID
    policy_id: uuid.UUID
    start_date: date
    end_date: date | None = None


class CreateRegistrationWindowRequest(StrictModel):
    batch_id: uuid.UUID
    term_id: uuid.UUID
    phase: str = Field(pattern="^(FYP0|FYP1|FYP2)$")
    opens_at: datetime
    closes_at: datetime


class SubmitCourseResultRequest(StrictModel):
    course_id: uuid.UUID
    source_upload_id: uuid.UUID | None = None
    semester_code: str = Field(min_length=2, max_length=24)
    attempt_no: int = Field(ge=1, le=10)
    credit_hours: Decimal = Field(gt=0, le=12)
    grade: str = Field(min_length=1, max_length=12)
    outcome: str = Field(pattern="^(passed|failed|incomplete|withdrawn)$")


class CreateRegistrationRequest(StrictModel):
    window_id: uuid.UUID
    group_id: uuid.UUID | None = None


class DecideRegistrationRequest(StrictModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    comsis_confirmed: bool = False
    reason: str = Field(min_length=3, max_length=500)


@router.get("/overview")
async def get_academic_configuration(
    actor: AuthenticatedActor = Depends(require_permission("config:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return active batches, terms, policies, schemes, courses, milestones, and rubrics."""
    batches = (await db.execute(select(Batch).order_by(Batch.start_date.desc()))).scalars().all()
    terms = (await db.execute(select(AcademicTerm).order_by(AcademicTerm.sequence_no))).scalars().all()
    policies = (await db.execute(select(AcademicPolicy).order_by(AcademicPolicy.version))).scalars().all()
    schemes = (await db.execute(select(GradingScheme).order_by(GradingScheme.version))).scalars().all()
    courses = (await db.execute(select(Course).order_by(Course.course_code))).scalars().all()
    milestones = (
        await db.execute(select(MilestoneDefinition).order_by(MilestoneDefinition.phase, MilestoneDefinition.default_week))
    ).scalars().all()
    rubrics = (await db.execute(select(Rubric).order_by(Rubric.rubric_name))).scalars().all()

    all_crits = (
        await db.execute(select(RubricCriterion).order_by(RubricCriterion.sequence))
    ).scalars().all()
    crits_by_rubric: dict[uuid.UUID, list[RubricCriterion]] = {}
    for c in all_crits:
        crits_by_rubric.setdefault(c.rubric_id, []).append(c)

    rubric_items = []
    for r in rubrics:
        crits = crits_by_rubric.get(r.rubric_id, [])
        rubric_items.append(
            {
                "rubric_id": str(r.rubric_id),
                "rubric_name": r.rubric_name,
                "version": r.version,
                "milestone_type_id": str(r.milestone_type_id),
                "is_credit_bearing": r.is_credit_bearing,
                "min_acceptance_total": float(r.min_acceptance_total) if r.min_acceptance_total else None,
                "status": r.status,
                "total_max_marks": float(sum(c.max_marks for c in crits)),
                "criteria": [
                    {
                        "criterion_id": str(c.criterion_id),
                        "criterion_name": c.criterion_name,
                        "description": c.description,
                        "max_marks": float(c.max_marks),
                        "min_acceptance_marks": float(c.min_acceptance_marks) if c.min_acceptance_marks else None,
                        "sequence": c.sequence,
                        "clo_codes": c.clo_codes,
                    }
                    for c in crits
                ],
            }
        )

    all_phases = (await db.execute(select(SchemePhase))).scalars().all()
    all_comps = (
        await db.execute(select(SchemeComponent).order_by(SchemeComponent.sequence))
    ).scalars().all()
    all_bands = (
        await db.execute(select(GradeBand).order_by(GradeBand.minimum_score.desc()))
    ).scalars().all()

    phases_by_scheme: dict[uuid.UUID, list[SchemePhase]] = {}
    for p in all_phases:
        phases_by_scheme.setdefault(p.scheme_id, []).append(p)
    comps_by_phase: dict[uuid.UUID, list[SchemeComponent]] = {}
    for comp in all_comps:
        comps_by_phase.setdefault(comp.scheme_phase_id, []).append(comp)
    bands_by_phase: dict[uuid.UUID, list[GradeBand]] = {}
    for band in all_bands:
        bands_by_phase.setdefault(band.scheme_phase_id, []).append(band)

    scheme_items = []
    for s in schemes:
        phases = phases_by_scheme.get(s.scheme_id, [])
        phase_list = []
        for p in phases:
            comps = comps_by_phase.get(p.scheme_phase_id, [])
            bands = bands_by_phase.get(p.scheme_phase_id, [])
            phase_list.append(
                {
                    "scheme_phase_id": str(p.scheme_phase_id),
                    "phase": p.phase,
                    "evaluation_share_pct": float(p.evaluation_share_pct),
                    "supervisor_share_pct": float(p.supervisor_share_pct),
                    "supervisor_raw_max": float(p.supervisor_raw_max),
                    "has_unconfirmed_raw_max": any(c.raw_max is None for c in comps),
                    "components": [
                        {
                            "component_id": str(c.component_id),
                            "component_name": c.component_name,
                            "raw_max": float(c.raw_max) if c.raw_max is not None else None,
                            "weight_pct": float(c.weight_pct),
                            "sequence": c.sequence,
                        }
                        for c in comps
                    ],
                    "grade_bands": [
                        {
                            "letter_grade": b.letter_grade,
                            "minimum_score": float(b.minimum_score),
                            "is_pass": b.is_pass,
                        }
                        for b in bands
                    ],
                }
            )
        scheme_items.append(
            {
                "scheme_id": str(s.scheme_id),
                "scheme_name": s.scheme_name,
                "version": s.version,
                "status": s.status,
                "phases": phase_list,
            }
        )

    return {
        "batches": [
            {
                "batch_id": str(b.batch_id),
                "batch_code": b.batch_code,
                "batch_name": b.batch_name,
                "scheme_id": str(b.scheme_id),
                "policy_id": str(b.policy_id),
                "start_date": b.start_date.isoformat(),
                "status": b.status,
            }
            for b in batches
        ],
        "terms": [
            {
                "term_id": str(t.term_id),
                "term_code": t.term_code,
                "sequence_no": t.sequence_no,
                "starts_on": t.starts_on.isoformat(),
                "ends_on": t.ends_on.isoformat(),
            }
            for t in terms
        ],
        "policies": [
            {
                "policy_id": str(p.policy_id),
                "version": p.version,
                "min_earned_credits": float(p.min_earned_credits) if p.min_earned_credits is not None else None,
                "turnitin_limit_pct": float(p.turnitin_limit_pct),
                "scope_word_limit": p.scope_word_limit,
                "min_group_size": p.min_group_size,
                "max_group_size": p.max_group_size,
                "supervisor_capacity": p.supervisor_capacity,
                "scope_max_attempts": p.scope_max_attempts,
                "resubmission_days": p.resubmission_days,
                "meeting_logs_min": p.meeting_logs_min,
                "fyp1_expected_pct": float(p.fyp1_expected_pct),
                "job_fair_expected_pct": float(p.job_fair_expected_pct),
                "job_fair_penalty_cap_pct": float(p.job_fair_penalty_cap_pct),
                "status": p.status,
            }
            for p in policies
        ],
        "schemes": scheme_items,
        "courses": [
            {
                "course_id": str(c.course_id),
                "course_code": c.course_code,
                "course_title": c.course_title,
                "default_credit_hours": float(c.default_credit_hours),
            }
            for c in courses
        ],
        "milestone_definitions": [
            {
                "milestone_type_id": str(m.milestone_type_id),
                "milestone_code": m.milestone_code,
                "phase": m.phase,
                "title": m.title,
                "is_evaluation": m.is_evaluation,
                "default_week": m.default_week,
            }
            for m in milestones
        ],
        "rubrics": rubric_items,
    }


@router.post("/policies", status_code=status.HTTP_201_CREATED)
async def create_academic_policy(
    payload: CreatePolicyRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("config:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    pol = AcademicPolicy(**payload.model_dump(), status="draft")
    db.add(pol)
    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="academic.policy_created",
        entity_type="academic_policies",
        entity_key=str(pol.policy_id),
        new_value={"version": pol.version, "min_earned_credits": str(pol.min_earned_credits)},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"policy_id": str(pol.policy_id), "version": pol.version, "status": pol.status}


@router.post("/policies/{policy_id}/approve")
async def approve_academic_policy(
    policy_id: uuid.UUID,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("config:approve")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    pol = await db.get(AcademicPolicy, policy_id)
    if pol is None:
        raise AppError("Academic policy not found.", status_code=404, code="not_found")
    if pol.status != "draft":
        raise AppError("Only draft policies may be approved.", status_code=409, code="invalid_state")
    pol.status = "active"
    pol.approved_by = actor.user_id
    pol.approved_at = datetime.now(UTC)
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="academic.policy_approved",
        entity_type="academic_policies",
        entity_key=str(pol.policy_id),
        new_value={"status": "active", "version": pol.version},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"policy_id": str(pol.policy_id), "status": pol.status}


@router.post("/batches", status_code=status.HTTP_201_CREATED)
async def create_batch(
    payload: CreateBatchRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("config:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    batch = Batch(
        batch_code=payload.batch_code.strip(),
        batch_name=payload.batch_name.strip(),
        scheme_id=payload.scheme_id,
        policy_id=payload.policy_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        status="active",
    )
    db.add(batch)
    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="academic.batch_created",
        entity_type="batches",
        entity_key=str(batch.batch_id),
        new_value={"batch_code": batch.batch_code},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"batch_id": str(batch.batch_id), "batch_code": batch.batch_code, "status": batch.status}


@router.get("/registration-windows")
async def list_registration_windows(
    actor: AuthenticatedActor = Depends(require_permission("config:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (
        await db.execute(select(RegistrationWindow).order_by(RegistrationWindow.opens_at.desc()))
    ).scalars().all()
    return {
        "items": [
            {
                "window_id": str(w.window_id),
                "batch_id": str(w.batch_id),
                "term_id": str(w.term_id),
                "phase": w.phase,
                "opens_at": w.opens_at.isoformat(),
                "closes_at": w.closes_at.isoformat(),
            }
            for w in rows
        ]
    }


@router.post("/registration-windows", status_code=status.HTTP_201_CREATED)
async def create_registration_window(
    payload: CreateRegistrationWindowRequest,
    actor: AuthenticatedActor = Depends(require_permission("config:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    win = RegistrationWindow(
        batch_id=payload.batch_id,
        term_id=payload.term_id,
        phase=payload.phase,
        opens_at=payload.opens_at,
        closes_at=payload.closes_at,
        created_by=actor.user_id,
    )
    db.add(win)
    await db.commit()
    return {"window_id": str(win.window_id), "phase": win.phase}


@router.post("/course-results", status_code=status.HTTP_201_CREATED)
async def submit_own_course_result(
    payload: SubmitCourseResultRequest,
    actor: AuthenticatedActor = Depends(require_permission("eligibility:self:submit")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """FR-L2: Student records a course attempt (verified by coordinator before counting as verified)."""
    if actor.student_id is None:
        raise AppError("Only students may submit own course results.", status_code=403, code="forbidden")
    row = StudentCourseResult(
        student_id=actor.student_id,
        course_id=payload.course_id,
        source_upload_id=payload.source_upload_id,
        semester_code=payload.semester_code.strip(),
        attempt_no=payload.attempt_no,
        credit_hours=payload.credit_hours,
        grade=payload.grade.strip(),
        outcome=payload.outcome,
        verification_status="pending",
    )
    db.add(row)
    await db.commit()
    return {"course_result_id": str(row.course_result_id), "verification_status": row.verification_status}


@router.post("/course-results/{course_result_id}/verify")
async def verify_course_result(
    course_result_id: uuid.UUID,
    approved: bool = True,
    actor: AuthenticatedActor = Depends(require_permission("eligibility:verify")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = await db.get(StudentCourseResult, course_result_id)
    if row is None:
        raise AppError("Course result not found.", status_code=404, code="not_found")
    row.verification_status = "approved" if approved else "rejected"
    row.verified_by = actor.user_id
    row.verified_at = datetime.now(UTC)
    await db.commit()
    return {"course_result_id": str(row.course_result_id), "verification_status": row.verification_status}


async def _compute_eligibility_snapshot(
    db: AsyncSession, registration: FypRegistration
) -> EligibilityCheck:
    """FR-L3/L4: Derive earned credits using LATEST attempt per course, passed once only."""
    student = await db.get(Student, registration.student_id)
    assert student is not None
    batch = await db.get(Batch, student.batch_id)
    assert batch is not None
    policy = await db.get(AcademicPolicy, batch.policy_id)
    assert policy is not None

    attempts = (
        await db.execute(
            select(StudentCourseResult)
            .where(StudentCourseResult.student_id == student.student_id)
            .order_by(StudentCourseResult.course_id, StudentCourseResult.attempt_no.desc())
        )
    ).scalars().all()

    latest_by_course: dict[uuid.UUID, StudentCourseResult] = {}
    for att in attempts:
        if att.course_id not in latest_by_course:
            latest_by_course[att.course_id] = att

    earned = Decimal("0.00")
    failed_or_missing: list[dict] = []
    pending_unverified = 0
    passed_courses: set[uuid.UUID] = set()

    for cid, latest in latest_by_course.items():
        if latest.verification_status not in ("verified", "approved"):
            pending_unverified += 1
            continue
        if latest.outcome == "passed":
            earned += latest.credit_hours
            passed_courses.add(cid)
        else:
            failed_or_missing.append(
                {"course_id": str(cid), "outcome": latest.outcome, "attempt_no": latest.attempt_no}
            )

    prereqs = (
        await db.execute(
            select(PolicyPrerequisite.course_id).where(PolicyPrerequisite.policy_id == policy.policy_id)
        )
    ).scalars().all()
    for pid in prereqs:
        if pid not in passed_courses:
            failed_or_missing.append({"course_id": str(pid), "outcome": "missing_prerequisite"})

    if policy.min_earned_credits is None:
        calc_status = "pending_policy"
    elif pending_unverified > 0:
        calc_status = "pending_verification"
    elif earned >= policy.min_earned_credits and not failed_or_missing:
        calc_status = "eligible"
    else:
        calc_status = "not_eligible"

    check = EligibilityCheck(
        registration_id=registration.registration_id,
        policy_id=policy.policy_id,
        earned_credits=earned,
        required_credits=policy.min_earned_credits,
        failed_or_missing=failed_or_missing,
        result_evidence={
            "latest_attempt_count": len(latest_by_course),
            "pending_unverified": pending_unverified,
            "policy_version": policy.version,
        },
        status=calc_status,
        calculated_at=datetime.now(UTC),
    )
    db.add(check)
    await db.flush()
    return check


@router.get("/registrations")
async def list_registrations(
    actor: AuthenticatedActor = Depends(require_permission("groups:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    stmt = (
        select(FypRegistration, Student.registration_no, User.full_name)
        .join(Student, Student.student_id == FypRegistration.student_id)
        .join(User, User.user_id == Student.user_id)
        .order_by(FypRegistration.updated_at.desc())
    )
    if not actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        if actor.student_id is None:
            return {"items": []}
        stmt = stmt.where(FypRegistration.student_id == actor.student_id)
    rows = (await db.execute(stmt.limit(100))).all()
    reg_ids = [r.registration_id for r, _rn, _fn in rows]
    latest_check_by_reg: dict[uuid.UUID, EligibilityCheck] = {}
    if reg_ids:
        all_checks = (
            await db.execute(
                select(EligibilityCheck)
                .where(EligibilityCheck.registration_id.in_(reg_ids))
                .order_by(EligibilityCheck.calculated_at.desc())
            )
        ).scalars().all()
        for chk in all_checks:
            if chk.registration_id not in latest_check_by_reg:
                latest_check_by_reg[chk.registration_id] = chk

    items = []
    for r, reg_no, full_name in rows:
        latest_check = latest_check_by_reg.get(r.registration_id)
        items.append(
            {
                "registration_id": str(r.registration_id),
                "student_id": str(r.student_id),
                "student_name": full_name,
                "registration_no": reg_no,
                "window_id": str(r.window_id),
                "phase": r.phase,
                "group_id": str(r.group_id) if r.group_id else None,
                "attempt_no": r.attempt_no,
                "status": r.status,
                "submitted_at": r.submitted_at.isoformat() if r.submitted_at else None,
                "comsis_confirmed_at": r.comsis_confirmed_at.isoformat() if r.comsis_confirmed_at else None,
                "comsis_confirmed": r.comsis_confirmed_at is not None,
                "eligibility": (
                    {
                        "status": latest_check.status,
                        "earned_credits": float(latest_check.earned_credits),
                        "required_credits": float(latest_check.required_credits)
                        if latest_check.required_credits is not None
                        else None,
                        "failed_or_missing": latest_check.failed_or_missing,
                    }
                    if latest_check
                    else None
                ),
            }
        )
    return {"items": items}


@router.post("/registrations", status_code=status.HTTP_201_CREATED)
async def create_registration(
    payload: CreateRegistrationRequest,
    actor: AuthenticatedActor = Depends(require_permission("registration:self:submit")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if actor.student_id is None:
        raise AppError("Student profile required.", status_code=403, code="forbidden")
    win = await db.get(RegistrationWindow, payload.window_id)
    if win is None:
        raise AppError("Registration window not found.", status_code=404, code="not_found")
    now = datetime.now(UTC)
    if not (win.opens_at <= now <= win.closes_at):
        raise AppError("Registration window is currently closed.", status_code=409, code="window_closed")

    # Determine next attempt number
    existing = (
        await db.execute(
            select(FypRegistration.attempt_no)
            .where(
                FypRegistration.student_id == actor.student_id,
                FypRegistration.window_id == win.window_id,
            )
            .order_by(FypRegistration.attempt_no.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    next_attempt = (existing or 0) + 1

    reg = FypRegistration(
        student_id=actor.student_id,
        window_id=win.window_id,
        phase=win.phase,
        group_id=payload.group_id,
        attempt_no=next_attempt,
        status="submitted",
        submitted_at=now,
    )
    db.add(reg)
    await db.flush()
    check = await _compute_eligibility_snapshot(db, reg)
    await db.commit()
    return {
        "registration_id": str(reg.registration_id),
        "phase": reg.phase,
        "status": reg.status,
        "eligibility_status": check.status,
        "earned_credits": float(check.earned_credits),
        "required_credits": float(check.required_credits) if check.required_credits is not None else None,
    }


@router.post("/registrations/{registration_id}/decide")
async def decide_registration(
    registration_id: uuid.UUID,
    payload: DecideRegistrationRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("registration:decide")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    reg = await db.get(FypRegistration, registration_id)
    if reg is None:
        raise AppError("Registration not found.", status_code=404, code="not_found")

    check = await _compute_eligibility_snapshot(db, reg)
    if payload.decision == "approved" and check.required_credits is None:
        raise AppError(
            "Cannot approve registration: batch policy min_earned_credits is unconfigured (DEC-03).",
            status_code=409,
            code="policy_unconfigured",
        )

    now = datetime.now(UTC)
    reg.status = payload.decision
    reg.decided_by = actor.user_id
    reg.decided_at = now
    reg.decision_reason = payload.reason
    if payload.comsis_confirmed:
        reg.comsis_confirmed_at = now
    check.reviewed_by = actor.user_id
    check.reviewed_at = now
    check.review_reason = payload.reason

    await record_audit(
        db,
        actor_id=actor.user_id,
        action=f"registration.{payload.decision}",
        entity_type="fyp_registrations",
        entity_key=str(reg.registration_id),
        new_value={"status": reg.status, "comsis_confirmed": payload.comsis_confirmed},
        reason=payload.reason,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"registration_id": str(reg.registration_id), "status": reg.status}
