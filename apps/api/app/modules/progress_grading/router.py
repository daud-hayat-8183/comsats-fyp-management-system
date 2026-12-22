"""Progress monitoring, meetings, warnings, Job Fair, supervisor marks & deterministic grading engine."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.deps import (
    AuthenticatedActor,
    assert_group_access,
    get_db,
    require_permission,
)
from app.core.errors import AppError
from app.core.rbac import ROLE_COORDINATOR, ROLE_HOD_COMMITTEE
from app.db.models.m01_identity import User
from app.db.models.m02_academic import Batch, FypRegistration, Student
from app.db.models.m03_groups import GroupMember, SupervisorAssignment
from app.db.models.m05_milestones import (
    BatchMilestone,
    EvaluationSession,
    GroupMilestone,
)
from app.db.models.m07_grading import (
    Evaluation,
    EvaluationScore,
    GradeAdjustment,
    GradeBand,
    ResultPublication,
    SchemeComponent,
    SchemePhase,
    StudentResult,
    SupervisorMark,
)
from app.db.models.m08_progress import (
    MeetingAttendee,
    StudentProgressReview,
    StudentTaskAllocation,
    StudentWarning,
    SupervisorMeeting,
    SupervisorProgressReport,
)

router = APIRouter(tags=["Progress Monitoring & Grading"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateMeetingRequest(StrictModel):
    supervisor_assignment_id: uuid.UUID
    group_milestone_id: uuid.UUID | None = None
    scheduled_at: datetime
    discussion_notes: str | None = None
    attendee_statuses: dict[str, str] = Field(default_factory=dict)


class CreateProgressReportRequest(StrictModel):
    supervisor_assignment_id: uuid.UUID
    period_start: date
    period_end: date
    work_done: str = Field(min_length=5, max_length=4000)
    implementation_pct: Decimal = Field(ge=0, le=100)
    iterations_completed: int = Field(ge=0, le=50)
    issues: str | None = None
    next_steps: str | None = None


class CreateStudentReviewRequest(StrictModel):
    membership_id: uuid.UUID
    supervisor_assignment_id: uuid.UUID
    period_start: date
    period_end: date
    student_progress: str = Field(min_length=5, max_length=4000)
    problems: str | None = None
    next_month_plan: str | None = None


class IssueWarningRequest(StrictModel):
    membership_id: uuid.UUID
    warning_reason: str = Field(min_length=5, max_length=2000)


class UpsertSupervisorMarkRequest(StrictModel):
    registration_id: uuid.UUID
    supervisor_assignment_id: uuid.UUID
    scheme_phase_id: uuid.UUID
    progress_report_id: uuid.UUID | None = None
    marks: Decimal = Field(ge=0)
    notes: str | None = None


class CreateGradeAdjustmentRequest(StrictModel):
    registration_id: uuid.UUID
    adjustment_type: str = Field(
        pattern="^(job_fair_penalty|late_penalty|debarment_f|committee_override)$"
    )
    job_fair_participation_id: uuid.UUID | None = None
    adjustment_value: Decimal | None = None
    override_grade: str | None = Field(default=None, max_length=10)
    reason: str = Field(min_length=5, max_length=1000)


class PublishResultsRequest(StrictModel):
    batch_id: uuid.UUID
    scheme_phase_id: uuid.UUID
    close_missing_as_zero: bool = False
    release_immediately: bool = False


@router.get("/groups/{group_id}/progress")
async def get_group_progress_overview(
    group_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("progress:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await assert_group_access(db, actor, group_id)
    meetings = (
        await db.execute(
            select(SupervisorMeeting)
            .where(SupervisorMeeting.group_id == group_id)
            .order_by(SupervisorMeeting.scheduled_at.desc())
        )
    ).scalars().all()
    reports = (
        await db.execute(
            select(SupervisorProgressReport)
            .where(SupervisorProgressReport.group_id == group_id)
            .order_by(SupervisorProgressReport.period_end.desc())
        )
    ).scalars().all()
    m_ids = list(
        (
            await db.execute(
                select(GroupMember.membership_id).where(GroupMember.group_id == group_id)
            )
        )
        .scalars()
        .all()
    )
    warnings = (
        await db.execute(
            select(StudentWarning)
            .where(StudentWarning.membership_id.in_(m_ids))
            .order_by(StudentWarning.issued_at.desc())
        )
    ).scalars().all() if m_ids else []
    tasks = (
        await db.execute(
            select(StudentTaskAllocation)
            .where(StudentTaskAllocation.membership_id.in_(m_ids))
            .order_by(StudentTaskAllocation.assigned_at.desc())
        )
    ).scalars().all() if m_ids else []

    latest_impl = float(reports[0].implementation_pct) if reports else 0.0
    latest_iters = int(reports[0].iterations_completed) if reports else 0
    return {
        "group_id": str(group_id),
        "held_meetings_count": sum(1 for m in meetings if m.status == "held"),
        "latest_implementation_pct": latest_impl,
        "latest_iterations_completed": latest_iters,
        "alerts": {
            "below_two_meetings": sum(1 for m in meetings if m.status == "held") < 2,
            "below_fyp1_45_pct_expectation": latest_impl < 45.0,
            "below_2_iterations_recommendation": latest_iters < 2,
        },
        "meetings": [
            {
                "meeting_id": str(m.meeting_id),
                "scheduled_at": m.scheduled_at.isoformat(),
                "status": m.status,
                "discussion_notes": m.discussion_notes,
            }
            for m in meetings
        ],
        "progress_reports": [
            {
                "report_id": str(r.report_id),
                "period_start": r.period_start.isoformat(),
                "period_end": r.period_end.isoformat(),
                "work_done": r.work_done,
                "implementation_pct": float(r.implementation_pct),
                "iterations_completed": r.iterations_completed,
                "issues": r.issues,
                "next_steps": r.next_steps,
            }
            for r in reports
        ],
        "tasks": [
            {
                "task_id": str(t.task_id),
                "membership_id": str(t.membership_id),
                "task_description": t.task_description,
                "status": t.status,
            }
            for t in tasks
        ],
        "warnings": [
            {
                "warning_id": str(w.warning_id),
                "membership_id": str(w.membership_id),
                "warning_reason": w.warning_reason,
                "issued_at": w.issued_at.isoformat(),
                "escalated": w.escalated_at is not None,
            }
            for w in warnings
        ],
    }


@router.post("/groups/{group_id}/meetings", status_code=status.HTTP_201_CREATED)
async def log_supervisor_meeting(
    group_id: uuid.UUID,
    payload: CreateMeetingRequest,
    actor: AuthenticatedActor = Depends(require_permission("progress:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await assert_group_access(db, actor, group_id, allow_evaluators=False)
    now = datetime.now(UTC)
    mtg = SupervisorMeeting(
        group_id=group_id,
        supervisor_assignment_id=payload.supervisor_assignment_id,
        group_milestone_id=payload.group_milestone_id,
        scheduled_at=payload.scheduled_at,
        held_at=now,
        status="held",
        discussion_notes=payload.discussion_notes,
        verified_at=now,
    )
    db.add(mtg)
    await db.flush()
    for mid_str, att_status in payload.attendee_statuses.items():
        db.add(
            MeetingAttendee(
                meeting_id=mtg.meeting_id,
                membership_id=uuid.UUID(mid_str),
                attendance_status=att_status,
            )
        )
    await db.commit()
    return {"meeting_id": str(mtg.meeting_id), "status": mtg.status}


@router.post("/groups/{group_id}/progress-reports", status_code=status.HTTP_201_CREATED)
async def create_progress_report(
    group_id: uuid.UUID,
    payload: CreateProgressReportRequest,
    actor: AuthenticatedActor = Depends(require_permission("progress:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await assert_group_access(db, actor, group_id, allow_evaluators=False)
    rep = SupervisorProgressReport(group_id=group_id, **payload.model_dump())
    db.add(rep)
    await db.commit()
    return {"report_id": str(rep.report_id), "implementation_pct": float(rep.implementation_pct)}


@router.post("/student-progress-reviews", status_code=status.HTTP_201_CREATED)
async def submit_student_monthly_review(
    payload: CreateStudentReviewRequest,
    actor: AuthenticatedActor = Depends(require_permission("progress:student_review")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    mem = await db.get(GroupMember, payload.membership_id)
    if mem is None or (actor.student_id != mem.student_id and not actor.has_role(ROLE_COORDINATOR)):
        raise AppError("Students may submit monthly reviews only for themselves.", status_code=403, code="forbidden")
    now = datetime.now(UTC)
    rev = StudentProgressReview(
        **payload.model_dump(),
        student_ack_at=now,
        submitted_at=now,
    )
    db.add(rev)
    await db.commit()
    return {"student_review_id": str(rev.student_review_id)}


@router.post("/warnings", status_code=status.HTTP_201_CREATED)
async def issue_student_warning(
    payload: IssueWarningRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("progress:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Handbook Misc: Formal warning recorded prior to escalation (never auto-fails student)."""
    mem = await db.get(GroupMember, payload.membership_id)
    if mem is None:
        raise AppError("Membership not found.", status_code=404, code="not_found")
    await assert_group_access(db, actor, mem.group_id, allow_evaluators=False)
    w = StudentWarning(
        membership_id=payload.membership_id,
        issued_by=actor.user_id,
        warning_reason=payload.warning_reason,
    )
    db.add(w)
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="progress.warning_issued",
        entity_type="student_warnings",
        entity_key=str(payload.membership_id),
        reason=payload.warning_reason,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"warning_id": str(w.warning_id)}


@router.post("/supervisor-marks")
async def upsert_supervisor_mark(
    payload: UpsertSupervisorMarkRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("supervisor_marks:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """FR-C8: Supervisor enters individual mark (/40) for assigned group student."""
    sa = await db.get(SupervisorAssignment, payload.supervisor_assignment_id)
    if sa is None:
        raise AppError("Supervisor assignment not found.", status_code=404, code="not_found")
    if not actor.has_role(ROLE_COORDINATOR) and actor.faculty_id != sa.faculty_id:
        raise AppError("Only the assigned supervisor may enter supervisor marks.", status_code=403, code="forbidden")

    existing = (
        await db.execute(
            select(SupervisorMark).where(
                SupervisorMark.registration_id == payload.registration_id,
                SupervisorMark.supervisor_assignment_id == payload.supervisor_assignment_id,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        sm = SupervisorMark(**payload.model_dump(), status="submitted")
        db.add(sm)
    else:
        if existing.status == "locked":
            raise AppError("Supervisor mark is locked.", status_code=409, code="locked")
        existing.marks = payload.marks
        existing.notes = payload.notes
        existing.progress_report_id = payload.progress_report_id
        existing.status = "submitted"
        sm = existing

    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="grades.supervisor_mark_saved",
        entity_type="supervisor_marks",
        entity_key=str(sm.supervisor_mark_id),
        new_value={"marks": float(sm.marks), "registration_id": str(sm.registration_id)},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"supervisor_mark_id": str(sm.supervisor_mark_id), "marks": float(sm.marks)}


@router.post("/grade-adjustments", status_code=status.HTTP_201_CREATED)
async def create_grade_adjustment(
    payload: CreateGradeAdjustmentRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("grade_adjustments:approve")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    adj = GradeAdjustment(**payload.model_dump(), approved_by=actor.user_id)
    db.add(adj)
    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="grades.adjustment_approved",
        entity_type="grade_adjustments",
        entity_key=str(adj.adjustment_id),
        new_value={"type": adj.adjustment_type, "value": str(adj.adjustment_value), "override_grade": adj.override_grade},
        reason=payload.reason,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"adjustment_id": str(adj.adjustment_id)}


@router.post("/results/publications", status_code=status.HTTP_201_CREATED)
async def calculate_and_publish_results(
    payload: PublishResultsRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("results:publish")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """FR-D1..D4: Deterministic numeric(12,6) calculation creating immutable versioned snapshot."""
    batch = await db.get(Batch, payload.batch_id)
    sp = await db.get(SchemePhase, payload.scheme_phase_id)
    if batch is None or sp is None or sp.scheme_id != batch.scheme_id:
        raise AppError("Invalid batch or scheme phase pairing.", status_code=400, code="invalid_scheme")

    components = (
        await db.execute(
            select(SchemeComponent)
            .where(SchemeComponent.scheme_phase_id == sp.scheme_phase_id)
            .order_by(SchemeComponent.sequence)
        )
    ).scalars().all()
    bands = (
        await db.execute(
            select(GradeBand)
            .where(GradeBand.scheme_phase_id == sp.scheme_phase_id)
            .order_by(GradeBand.minimum_score.desc())
        )
    ).scalars().all()

    # Block release if unconfirmed policy values exist (also enforced by PostgreSQL trigger!)
    if payload.release_immediately:
        if any(c.raw_max is None for c in components):
            raise AppError(
                "Cannot release results: one or more scheme components have unconfirmed NULL raw_max (DEC-04).",
                status_code=409,
                code="policy_unconfigured",
            )
        if not bands:
            raise AppError(
                "Cannot release results: official letter-grade bands are not configured (DEC-06).",
                status_code=409,
                code="policy_unconfigured",
            )

    last_rev = (
        await db.execute(
            select(ResultPublication.revision_no)
            .where(
                ResultPublication.batch_id == batch.batch_id,
                ResultPublication.scheme_phase_id == sp.scheme_phase_id,
            )
            .order_by(ResultPublication.revision_no.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    now = datetime.now(UTC)
    if payload.release_immediately:
        # Supersede any previously released publication for this batch/phase
        prev_rels = (
            await db.execute(
                select(ResultPublication).where(
                    ResultPublication.batch_id == batch.batch_id,
                    ResultPublication.scheme_phase_id == sp.scheme_phase_id,
                    ResultPublication.status == "released",
                )
            )
        ).scalars().all()
        for pr in prev_rels:
            pr.status = "superseded"

    pub = ResultPublication(
        batch_id=batch.batch_id,
        scheme_phase_id=sp.scheme_phase_id,
        revision_no=(last_rev or 0) + 1,
        status="released" if payload.release_immediately else ("closed" if payload.close_missing_as_zero else "draft"),
        closed_at=now if payload.close_missing_as_zero else None,
        released_at=now if payload.release_immediately else None,
        released_by=actor.user_id if payload.release_immediately else None,
    )
    db.add(pub)
    await db.flush()

    regs = (
        await db.execute(
            select(FypRegistration)
            .join(Student, Student.student_id == FypRegistration.student_id)
            .where(
                Student.batch_id == batch.batch_id,
                FypRegistration.phase == sp.phase,
                FypRegistration.status == "approved",
            )
        )
    ).scalars().all()

    calculated_count = 0
    for reg in regs:
        comp_breakdown: list[dict] = []
        weighted_sum = Decimal("0")
        any_component_scored = False

        # Find student's membership in their registered group
        mem = (
            await db.execute(
                select(GroupMember).where(
                    GroupMember.group_id == reg.group_id,
                    GroupMember.student_id == reg.student_id,
                )
            )
        ).scalar_one_or_none() if reg.group_id else None

        for comp in components:
            comp_raw: Decimal | None = None
            if reg.group_id is not None and comp.raw_max is not None:
                # Fetch latest evaluation session for this group & milestone_type
                sess = (
                    await db.execute(
                        select(EvaluationSession)
                        .join(GroupMilestone, GroupMilestone.group_milestone_id == EvaluationSession.group_milestone_id)
                        .join(BatchMilestone, BatchMilestone.batch_milestone_id == GroupMilestone.batch_milestone_id)
                        .where(
                            GroupMilestone.group_id == reg.group_id,
                            BatchMilestone.milestone_type_id == comp.milestone_type_id,
                        )
                        .order_by(EvaluationSession.attempt_no.desc())
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if sess is not None:
                    evals = (
                        await db.execute(
                            select(Evaluation).where(
                                Evaluation.session_id == sess.session_id,
                                Evaluation.status.in_(("submitted", "locked")),
                            )
                        )
                    ).scalars().all()
                    # Individual override per evaluator takes precedence over group sheet
                    indiv_totals: list[Decimal] = []
                    group_totals: list[Decimal] = []
                    for ev in evals:
                        scores = (
                            await db.execute(
                                select(EvaluationScore.obtained_marks).where(
                                    EvaluationScore.evaluation_id == ev.evaluation_id
                                )
                            )
                        ).scalars().all()
                        t = sum(scores, Decimal("0"))
                        if mem and ev.membership_id == mem.membership_id:
                            indiv_totals.append(t)
                        elif ev.membership_id is None:
                            group_totals.append(t)
                    chosen = indiv_totals if indiv_totals else group_totals
                    if chosen:
                        comp_raw = sum(chosen, Decimal("0")) / Decimal(len(chosen))

            if comp_raw is not None and comp.raw_max:
                any_component_scored = True
                w_score = (comp_raw / comp.raw_max) * comp.weight_pct
                weighted_sum += w_score
                comp_breakdown.append(
                    {
                        "component": comp.component_name,
                        "raw": float(comp_raw),
                        "raw_max": float(comp.raw_max),
                        "weight_pct": float(comp.weight_pct),
                        "weighted": float(w_score),
                        "state": "scored",
                    }
                )
            elif payload.close_missing_as_zero:
                comp_breakdown.append({"component": comp.component_name, "weighted": 0.0, "state": "closed_zero"})
            else:
                comp_breakdown.append({"component": comp.component_name, "weighted": None, "state": "pending"})

        eval_score: Decimal | None = (
            weighted_sum.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
            if (any_component_scored or payload.close_missing_as_zero)
            else None
        )

        # Supervisor score (raw /40 scaled by supervisor_share_pct / supervisor_raw_max)
        sup_row = (
            await db.execute(
                select(SupervisorMark)
                .where(
                    SupervisorMark.registration_id == reg.registration_id,
                    SupervisorMark.scheme_phase_id == sp.scheme_phase_id,
                    SupervisorMark.status.in_(("submitted", "locked")),
                )
                .order_by(SupervisorMark.entered_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        sup_score: Decimal | None = (
            ((sup_row.marks / sp.supervisor_raw_max) * sp.supervisor_share_pct).quantize(
                Decimal("0.000001"), rounding=ROUND_HALF_UP
            )
            if sup_row
            else (Decimal("0.000000") if payload.close_missing_as_zero else None)
        )

        # Apply active grade adjustments (e.g., discretionary Job Fair penalty up to 35%)
        adjs = (
            await db.execute(
                select(GradeAdjustment).where(
                    GradeAdjustment.registration_id == reg.registration_id,
                    GradeAdjustment.revoked_at.is_(None),
                )
            )
        ).scalars().all()

        final_score: Decimal | None = None
        if eval_score is not None and sup_score is not None:
            raw_final = (eval_score * (sp.evaluation_share_pct / Decimal("100"))) + sup_score
            for a in adjs:
                if a.adjustment_value is not None:
                    raw_final = max(Decimal("0"), raw_final - abs(a.adjustment_value))
            final_score = raw_final.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)

        letter: str | None = None
        is_pass: bool | None = None
        override_grade = next((a.override_grade for a in adjs if a.override_grade), None)
        if override_grade:
            letter = override_grade
            is_pass = override_grade.upper() != "F"
        elif final_score is not None and bands:
            for b in bands:
                if final_score >= b.minimum_score:
                    letter = b.letter_grade
                    is_pass = b.is_pass
                    break

        db.add(
            StudentResult(
                publication_id=pub.publication_id,
                registration_id=reg.registration_id,
                evaluation_score=eval_score,
                supervisor_score=sup_score,
                final_score=final_score,
                letter_grade=letter,
                is_pass=is_pass,
                calculation_details={
                    "components": comp_breakdown,
                    "evaluation_share_pct": float(sp.evaluation_share_pct),
                    "supervisor_share_pct": float(sp.supervisor_share_pct),
                    "closed_missing_as_zero": payload.close_missing_as_zero,
                    "adjustments_applied": [str(a.adjustment_id) for a in adjs],
                },
            )
        )
        calculated_count += 1

    await record_audit(
        db,
        actor_id=actor.user_id,
        action="results.publication_created",
        entity_type="result_publications",
        entity_key=str(pub.publication_id),
        new_value={"revision_no": pub.revision_no, "status": pub.status, "students": calculated_count},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {
        "publication_id": str(pub.publication_id),
        "revision_no": pub.revision_no,
        "status": pub.status,
        "students_calculated": calculated_count,
    }


@router.get("/results")
async def list_student_results(
    batch_id: uuid.UUID | None = None,
    actor: AuthenticatedActor = Depends(require_permission("results:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """FR-D2: Students see ONLY own released results; zero peer individual mark leakage."""
    stmt = (
        select(StudentResult, ResultPublication, FypRegistration, Student, User)
        .join(ResultPublication, ResultPublication.publication_id == StudentResult.publication_id)
        .join(FypRegistration, FypRegistration.registration_id == StudentResult.registration_id)
        .join(Student, Student.student_id == FypRegistration.student_id)
        .join(User, User.user_id == Student.user_id)
        .order_by(ResultPublication.revision_no.desc(), Student.registration_no)
    )
    if batch_id:
        stmt = stmt.where(ResultPublication.batch_id == batch_id)

    is_priv = actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE)
    if not is_priv:
        stmt = stmt.where(ResultPublication.status == "released")
        if actor.student_id is not None:
            stmt = stmt.where(Student.student_id == actor.student_id)
        elif actor.faculty_id is not None:
            sup_gids = (
                await db.execute(
                    select(SupervisorAssignment.group_id).where(
                        SupervisorAssignment.faculty_id == actor.faculty_id,
                        SupervisorAssignment.status == "active",
                    )
                )
            ).scalars().all()
            if not sup_gids:
                return {"items": []}
            stmt = stmt.where(FypRegistration.group_id.in_(sup_gids))
        else:
            return {"items": []}

    rows = (await db.execute(stmt.limit(200))).all()
    return {
        "items": [
            {
                "result_id": str(sr.result_id),
                "publication_id": str(pub.publication_id),
                "revision_no": pub.revision_no,
                "publication_status": pub.status,
                "phase": reg.phase,
                "registration_no": stu.registration_no,
                "student_name": u.full_name,
                # Stored at 6 decimals; display rounded to 2 decimals per Website Req §5
                "evaluation_score": round(float(sr.evaluation_score), 2)
                if sr.evaluation_score is not None
                else None,
                "supervisor_score": round(float(sr.supervisor_score), 2)
                if sr.supervisor_score is not None
                else None,
                "final_score": round(float(sr.final_score), 2)
                if sr.final_score is not None
                else None,
                "letter_grade": sr.letter_grade,
                "is_pass": sr.is_pass,
                "calculation_details": sr.calculation_details,
            }
            for sr, pub, reg, stu, u in rows
        ]
    }
