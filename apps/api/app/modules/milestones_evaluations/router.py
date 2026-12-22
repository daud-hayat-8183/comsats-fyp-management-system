"""Milestones, Panels, Evaluation Sessions, Rubric Scoring, COI Guards & Annotated Replies."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text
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
from app.db.models.m03_groups import FypGroup, GroupMember, SupervisorAssignment
from app.db.models.m05_milestones import (
    BatchMilestone,
    EvaluationSession,
    EvaluatorException,
    GroupMilestone,
    GroupPanelAssignment,
    MilestoneDefinition,
    MilestoneOverride,
    Panel,
    PanelMember,
    StageDecision,
)
from app.db.models.m06_documents import ReviewComment, RevisionResponse
from app.db.models.m07_grading import Evaluation, EvaluationScore, Rubric, RubricCriterion

router = APIRouter(tags=["Milestones, Panels & Evaluations"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateBatchMilestoneRequest(StrictModel):
    batch_id: uuid.UUID
    term_id: uuid.UUID
    milestone_type_id: uuid.UUID
    title: str = Field(min_length=3, max_length=200)
    description: str | None = None
    opens_at: datetime | None = None
    due_at: datetime
    late_policy: str = Field(default="allow_tagged", pattern="^(block|allow_tagged|grace_period)$")
    required_evaluators: int | None = Field(default=2, ge=1, le=10)


class CreateDeadlineOverrideRequest(StrictModel):
    revised_due_at: datetime
    decision_id: uuid.UUID | None = None
    reason: str = Field(min_length=5, max_length=1000)


class CreatePanelRequest(StrictModel):
    batch_id: uuid.UUID
    panel_name: str = Field(min_length=2, max_length=150)
    panel_type: str = Field(
        pattern="^(scope|proposal_defense|technical|poster|pre_job_fair|industrial|final)$"
    )
    member_user_ids: list[uuid.UUID] = Field(default_factory=list)
    convener_user_id: uuid.UUID | None = None


class CreateEvaluationSessionRequest(StrictModel):
    group_milestone_id: uuid.UUID
    panel_assignment_id: uuid.UUID | None = None
    rubric_id: uuid.UUID
    scope_version_id: uuid.UUID | None = None
    proposal_version_id: uuid.UUID | None = None
    scheduled_at: datetime | None = None
    room: str | None = Field(default=None, max_length=100)


class GrantCoiExceptionRequest(StrictModel):
    evaluator_id: uuid.UUID
    reason: str = Field(min_length=5, max_length=1000)


class CriterionScoreInput(StrictModel):
    criterion_id: uuid.UUID
    obtained_marks: Decimal = Field(ge=0)
    comments: str | None = None


class SubmitEvaluationSheetRequest(StrictModel):
    membership_id: uuid.UUID | None = None
    scores: list[CriterionScoreInput] = Field(min_length=1)
    overall_comment: str | None = None
    submit_now: bool = True
    action_comments: list[dict] = Field(default_factory=list)


class UnlockEvaluationRequest(StrictModel):
    reason: str = Field(min_length=5, max_length=1000)


class RecordStageDecisionRequest(StrictModel):
    decision: str = Field(
        pattern="^(accepted|rejected|approved|re_evaluation|cleared|not_cleared)$"
    )
    reason: str | None = None
    adjustments_requested: str | None = None
    next_deadline: datetime | None = None


class SubmitRevisionResponseRequest(StrictModel):
    comment_id: uuid.UUID
    submission_version_id: uuid.UUID
    response_text: str = Field(min_length=5, max_length=4000)
    document_reference: str = Field(min_length=2, max_length=250)


def evaluate_scope_rubric_rule(
    criteria: list[RubricCriterion], scores_by_crit: dict[uuid.UUID, Decimal]
) -> dict:
    """Official COMSATS Scope Presentation Rubric (/15) decision rule (AR-06).

    Accepted: total >= 9, no criterion == 0, and Relevance & Feasibility each >= 2 (min_acceptance_marks).
    """
    total = sum(scores_by_crit.values(), Decimal("0.00"))
    violations: list[str] = []
    if total < Decimal("9.00"):
        violations.append(f"Total {total} < minimum acceptance total 9.00")
    for c in criteria:
        val = scores_by_crit.get(c.criterion_id)
        if val is None:
            violations.append(f"Missing score for '{c.criterion_name}'")
        elif val <= Decimal("0.00"):
            violations.append(f"Zero score on '{c.criterion_name}' triggers rejection")
        elif c.min_acceptance_marks is not None and val < c.min_acceptance_marks:
            violations.append(
                f"'{c.criterion_name}' score {val} < required minimum {c.min_acceptance_marks}"
            )
    return {
        "total": float(total),
        "recommended_decision": "accepted" if not violations else "rejected",
        "violations": violations,
    }


@router.get("/milestones")
async def list_group_milestones(
    group_id: uuid.UUID | None = None,
    actor: AuthenticatedActor = Depends(require_permission("milestones:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """FR-G2: Return role-scoped milestones with effective due dates derived from latest overrides."""
    stmt = (
        select(GroupMilestone, BatchMilestone, MilestoneDefinition, FypGroup)
        .join(BatchMilestone, BatchMilestone.batch_milestone_id == GroupMilestone.batch_milestone_id)
        .join(
            MilestoneDefinition,
            MilestoneDefinition.milestone_type_id == BatchMilestone.milestone_type_id,
        )
        .join(FypGroup, FypGroup.group_id == GroupMilestone.group_id)
        .order_by(BatchMilestone.due_at)
    )
    if group_id:
        await assert_group_access(db, actor, group_id)
        stmt = stmt.where(GroupMilestone.group_id == group_id)
    elif not actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        allowed: set[uuid.UUID] = set()
        if actor.student_id:
            allowed.update(
                (
                    await db.execute(
                        select(GroupMember.group_id).where(
                            GroupMember.student_id == actor.student_id,
                            GroupMember.status == "approved",
                        )
                    )
                )
                .scalars()
                .all()
            )
        if actor.faculty_id:
            allowed.update(
                (
                    await db.execute(
                        select(SupervisorAssignment.group_id).where(
                            SupervisorAssignment.faculty_id == actor.faculty_id,
                            SupervisorAssignment.status == "active",
                        )
                    )
                )
                .scalars()
                .all()
            )
        if not allowed:
            return {"items": []}
        stmt = stmt.where(GroupMilestone.group_id.in_(allowed))

    rows = (await db.execute(stmt.limit(100))).all()
    items = []
    for gm, bm, md, grp in rows:
        latest_ov = (
            await db.execute(
                select(MilestoneOverride)
                .where(MilestoneOverride.group_milestone_id == gm.group_milestone_id)
                .order_by(MilestoneOverride.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        effective_due = latest_ov.revised_due_at if latest_ov else bm.due_at
        items.append(
            {
                "group_milestone_id": str(gm.group_milestone_id),
                "group_id": str(grp.group_id),
                "group_code": grp.group_code,
                "phase": md.phase,
                "milestone_code": md.milestone_code,
                "title": bm.title,
                "status": gm.status,
                "base_due_at": bm.due_at.isoformat(),
                "effective_due_at": effective_due.isoformat(),
                "has_override": latest_ov is not None,
                "late_policy": bm.late_policy,
            }
        )
    return {"items": items}


@router.post("/batch-milestones", status_code=status.HTTP_201_CREATED)
async def create_batch_milestone(
    payload: CreateBatchMilestoneRequest,
    actor: AuthenticatedActor = Depends(require_permission("milestones:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    bm = BatchMilestone(**payload.model_dump(), created_by=actor.user_id)
    db.add(bm)
    await db.flush()
    # Instantiate group_milestones for all active/finalized groups in this batch
    groups = (
        await db.execute(select(FypGroup).where(FypGroup.batch_id == payload.batch_id))
    ).scalars().all()
    for g in groups:
        db.add(GroupMilestone(group_id=g.group_id, batch_milestone_id=bm.batch_milestone_id, status="pending"))
    await db.commit()
    return {"batch_milestone_id": str(bm.batch_milestone_id), "instantiated_groups": len(groups)}


@router.post("/group-milestones/{group_milestone_id}/overrides", status_code=status.HTTP_201_CREATED)
async def add_milestone_override(
    group_milestone_id: uuid.UUID,
    payload: CreateDeadlineOverrideRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("milestones:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    gm = await db.get(GroupMilestone, group_milestone_id)
    if gm is None:
        raise AppError("Group milestone not found.", status_code=404, code="not_found")
    bm = await db.get(BatchMilestone, gm.batch_milestone_id)
    assert bm is not None
    ov = MilestoneOverride(
        group_milestone_id=group_milestone_id,
        previous_due_at=bm.due_at,
        revised_due_at=payload.revised_due_at,
        decision_id=payload.decision_id,
        reason=payload.reason,
        approved_by=actor.user_id,
    )
    db.add(ov)
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="milestones.deadline_overridden",
        entity_type="group_milestones",
        entity_key=str(group_milestone_id),
        old_value={"due_at": bm.due_at.isoformat()},
        new_value={"revised_due_at": payload.revised_due_at.isoformat()},
        reason=payload.reason,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"override_id": str(ov.override_id), "revised_due_at": ov.revised_due_at.isoformat()}


@router.get("/panels")
async def list_panels(
    actor: AuthenticatedActor = Depends(require_permission("milestones:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    panels = (await db.execute(select(Panel).order_by(Panel.panel_name))).scalars().all()
    items = []
    for p in panels:
        members = (
            await db.execute(
                select(PanelMember, User)
                .join(User, User.user_id == PanelMember.user_id)
                .where(PanelMember.panel_id == p.panel_id, PanelMember.left_at.is_(None))
            )
        ).all()
        items.append(
            {
                "panel_id": str(p.panel_id),
                "batch_id": str(p.batch_id),
                "panel_name": p.panel_name,
                "panel_type": p.panel_type,
                "status": p.status,
                "members": [
                    {
                        "panel_member_id": str(pm.panel_member_id),
                        "user_id": str(u.user_id),
                        "full_name": u.full_name,
                        "member_role": pm.member_role,
                    }
                    for pm, u in members
                ],
            }
        )
    return {"items": items}


@router.post("/panels", status_code=status.HTTP_201_CREATED)
async def create_panel(
    payload: CreatePanelRequest,
    actor: AuthenticatedActor = Depends(require_permission("panels:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    p = Panel(
        batch_id=payload.batch_id,
        panel_name=payload.panel_name.strip(),
        panel_type=payload.panel_type,
        status="active",
    )
    db.add(p)
    await db.flush()
    for uid in set(payload.member_user_ids):
        role = "convener" if uid == payload.convener_user_id else (
            "industry_expert" if payload.panel_type == "industrial" else "member"
        )
        db.add(PanelMember(panel_id=p.panel_id, user_id=uid, member_role=role))
    await db.commit()
    return {"panel_id": str(p.panel_id), "panel_name": p.panel_name}


@router.get("/evaluation-sessions")
async def list_evaluation_sessions(
    actor: AuthenticatedActor = Depends(require_permission("milestones:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List evaluation sessions scoped strictly by role (evaluators see assigned panels only)."""
    stmt = (
        select(EvaluationSession, GroupMilestone, FypGroup, Rubric)
        .join(GroupMilestone, GroupMilestone.group_milestone_id == EvaluationSession.group_milestone_id)
        .join(FypGroup, FypGroup.group_id == GroupMilestone.group_id)
        .join(Rubric, Rubric.rubric_id == EvaluationSession.rubric_id)
        .order_by(EvaluationSession.scheduled_at.desc().nullslast())
    )
    if not actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        allowed_sessions: set[uuid.UUID] = set()
        # Assigned panel seats
        panel_sess = (
            await db.execute(
                select(EvaluationSession.session_id)
                .join(
                    GroupPanelAssignment,
                    GroupPanelAssignment.panel_assignment_id == EvaluationSession.panel_assignment_id,
                )
                .join(PanelMember, PanelMember.panel_id == GroupPanelAssignment.panel_id)
                .where(PanelMember.user_id == actor.user_id, PanelMember.left_at.is_(None))
            )
        ).scalars().all()
        allowed_sessions.update(panel_sess)
        # Student own group or supervisor assigned group
        gids: set[uuid.UUID] = set()
        if actor.student_id:
            gids.update(
                (
                    await db.execute(
                        select(GroupMember.group_id).where(
                            GroupMember.student_id == actor.student_id,
                            GroupMember.status == "approved",
                        )
                    )
                )
                .scalars()
                .all()
            )
        if actor.faculty_id:
            gids.update(
                (
                    await db.execute(
                        select(SupervisorAssignment.group_id).where(
                            SupervisorAssignment.faculty_id == actor.faculty_id,
                            SupervisorAssignment.status == "active",
                        )
                    )
                )
                .scalars()
                .all()
            )
        if gids:
            grp_sess = (
                await db.execute(
                    select(EvaluationSession.session_id)
                    .join(
                        GroupMilestone,
                        GroupMilestone.group_milestone_id == EvaluationSession.group_milestone_id,
                    )
                    .where(GroupMilestone.group_id.in_(gids))
                )
            ).scalars().all()
            allowed_sessions.update(grp_sess)
        if not allowed_sessions:
            return {"items": []}
        stmt = stmt.where(EvaluationSession.session_id.in_(allowed_sessions))

    rows = (await db.execute(stmt.limit(100))).all()
    is_priv = actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE)
    items = []
    for sess, _gm, grp, rub in rows:
        evals = (
            await db.execute(select(Evaluation).where(Evaluation.session_id == sess.session_id))
        ).scalars().all()
        # Sibling evaluator sheets hidden pre-release; students see released sheets anonymized only
        visible_evals = []
        for ev in evals:
            if not is_priv:
                if actor.student_id is not None:
                    if ev.released_at is None:
                        continue
                    # Student cannot see peer member's private individual override sheet
                    if ev.membership_id is not None:
                        mem = await db.get(GroupMember, ev.membership_id)
                        if mem is None or mem.student_id != actor.student_id:
                            continue
                elif ev.evaluator_id != actor.user_id and ev.released_at is None:
                    continue
            sc_rows = (
                await db.execute(
                    select(EvaluationScore).where(EvaluationScore.evaluation_id == ev.evaluation_id)
                )
            ).scalars().all()
            total_marks = float(sum(s.obtained_marks for s in sc_rows))
            visible_evals.append(
                {
                    "evaluation_id": str(ev.evaluation_id),
                    # Evaluator identity withheld from students per Handbook confidentiality
                    "evaluator_id": str(ev.evaluator_id) if is_priv or ev.evaluator_id == actor.user_id else None,
                    "membership_id": str(ev.membership_id) if ev.membership_id else None,
                    "status": ev.status,
                    "total_marks": total_marks,
                    "overall_comment": ev.overall_comment,
                    "released_at": ev.released_at.isoformat() if ev.released_at else None,
                    "scores": [
                        {
                            "criterion_id": str(s.criterion_id),
                            "obtained_marks": float(s.obtained_marks),
                            "comments": s.comments,
                        }
                        for s in sc_rows
                    ],
                }
            )
        dec = (
            await db.execute(
                select(StageDecision)
                .where(StageDecision.session_id == sess.session_id)
                .order_by(StageDecision.decided_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        items.append(
            {
                "session_id": str(sess.session_id),
                "group_id": str(grp.group_id),
                "group_code": grp.group_code,
                "group_title": grp.group_title,
                "rubric_id": str(rub.rubric_id),
                "rubric_name": rub.rubric_name,
                "attempt_no": sess.attempt_no,
                "scheduled_at": sess.scheduled_at.isoformat() if sess.scheduled_at else None,
                "room": sess.room,
                "status": sess.status,
                "evaluations": visible_evals,
                "latest_decision": (
                    {
                        "decision_id": str(dec.decision_id),
                        "decision": dec.decision,
                        "reason": dec.reason,
                        "adjustments_requested": dec.adjustments_requested,
                    }
                    if dec
                    else None
                ),
            }
        )
    return {"items": items}


@router.post("/evaluation-sessions", status_code=status.HTTP_201_CREATED)
async def create_evaluation_session(
    payload: CreateEvaluationSessionRequest,
    actor: AuthenticatedActor = Depends(require_permission("panels:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    last_att = (
        await db.execute(
            select(EvaluationSession.attempt_no)
            .where(EvaluationSession.group_milestone_id == payload.group_milestone_id)
            .order_by(EvaluationSession.attempt_no.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    sess = EvaluationSession(
        **payload.model_dump(),
        attempt_no=(last_att or 0) + 1,
        status="scheduled",
    )
    db.add(sess)
    await db.commit()
    return {"session_id": str(sess.session_id), "attempt_no": sess.attempt_no}


@router.post("/evaluation-sessions/{session_id}/conflict-exceptions", status_code=status.HTTP_201_CREATED)
async def grant_conflict_exception(
    session_id: uuid.UUID,
    payload: GrantCoiExceptionRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("evaluations:lock")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """FR-F1: Coordinator grants conflict-of-interest exception (self-approval blocked by DB CHECK)."""
    if payload.evaluator_id == actor.user_id:
        raise AppError(
            "Self-approval of a conflict-of-interest exception is strictly prohibited.",
            status_code=403,
            code="self_approval_forbidden",
        )
    ex = EvaluatorException(
        session_id=session_id,
        evaluator_id=payload.evaluator_id,
        approved_by=actor.user_id,
        reason=payload.reason,
    )
    db.add(ex)
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="evaluations.coi_exception_granted",
        entity_type="evaluator_exceptions",
        entity_key=f"{session_id}:{payload.evaluator_id}",
        reason=payload.reason,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"exception_id": str(ex.exception_id)}


@router.post("/evaluation-sessions/{session_id}/evaluate")
async def submit_evaluation_sheet(
    session_id: uuid.UUID,
    payload: SubmitEvaluationSheetRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("evaluations:score")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """FR-C3..C7/C11: Panel/Coordinator enters rubric marks with COI block & criterion validation."""
    sess = await db.get(EvaluationSession, session_id)
    if sess is None:
        raise AppError("Evaluation session not found.", status_code=404, code="not_found")
    gm = await db.get(GroupMilestone, sess.group_milestone_id)
    assert gm is not None

    is_coord = actor.has_role(ROLE_COORDINATOR)
    if not is_coord:
        # Must sit on assigned panel
        if sess.panel_assignment_id is None:
            raise AppError("No panel assigned to this evaluation session.", status_code=403, code="forbidden")
        gpa = await db.get(GroupPanelAssignment, sess.panel_assignment_id)
        assert gpa is not None
        pm = (
            await db.execute(
                select(PanelMember).where(
                    PanelMember.panel_id == gpa.panel_id,
                    PanelMember.user_id == actor.user_id,
                    PanelMember.left_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if pm is None:
            raise AppError("You are not assigned to this group's evaluation panel.", status_code=403, code="forbidden")

        # Hard Conflict-of-Interest Check: block active supervisor of this group absent active exception
        if actor.faculty_id is not None:
            is_sup = (
                await db.execute(
                    select(SupervisorAssignment.supervisor_assignment_id).where(
                        SupervisorAssignment.group_id == gm.group_id,
                        SupervisorAssignment.faculty_id == actor.faculty_id,
                        SupervisorAssignment.status == "active",
                        SupervisorAssignment.ended_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
            if is_sup is not None:
                coi = (
                    await db.execute(
                        select(EvaluatorException.exception_id).where(
                            EvaluatorException.session_id == session_id,
                            EvaluatorException.evaluator_id == actor.user_id,
                            EvaluatorException.revoked_at.is_(None),
                        )
                    )
                ).scalar_one_or_none()
                if coi is None:
                    raise AppError(
                        "Conflict of interest: you cannot evaluate your own supervised group without an active coordinator exception.",
                        status_code=403,
                        code="conflict_of_interest",
                    )

    criteria = (
        await db.execute(
            select(RubricCriterion)
            .where(RubricCriterion.rubric_id == sess.rubric_id)
            .order_by(RubricCriterion.sequence)
        )
    ).scalars().all()
    crit_ids = {c.criterion_id for c in criteria}
    submitted_map = {s.criterion_id: s.obtained_marks for s in payload.scores}
    if payload.submit_now and set(submitted_map.keys()) != crit_ids:
        raise AppError(
            "All rubric criteria must be scored before submitting an evaluation sheet.",
            status_code=422,
            code="incomplete_rubric_scores",
        )

    # Upsert draft evaluation sheet
    ev_stmt = select(Evaluation).where(
        Evaluation.session_id == session_id,
        Evaluation.evaluator_id == actor.user_id,
        Evaluation.membership_id.is_(None)
        if payload.membership_id is None
        else Evaluation.membership_id == payload.membership_id,
    )
    ev = (await db.execute(ev_stmt)).scalar_one_or_none()
    now = datetime.now(UTC)
    if ev is None:
        ev = Evaluation(
            session_id=session_id,
            evaluator_id=actor.user_id,
            membership_id=payload.membership_id,
            status="submitted" if payload.submit_now else "draft",
            overall_comment=payload.overall_comment,
            submitted_at=now if payload.submit_now else None,
        )
        db.add(ev)
        await db.flush()
    else:
        if ev.status == "locked":
            raise AppError("Evaluation is locked; coordinator unlock required.", status_code=409, code="locked")
        ev.overall_comment = payload.overall_comment
        if payload.submit_now:
            ev.status = "submitted"
            ev.submitted_at = now

    for sc in payload.scores:
        existing_sc = (
            await db.execute(
                select(EvaluationScore).where(
                    EvaluationScore.evaluation_id == ev.evaluation_id,
                    EvaluationScore.criterion_id == sc.criterion_id,
                )
            )
        ).scalar_one_or_none()
        if existing_sc is None:
            db.add(
                EvaluationScore(
                    evaluation_id=ev.evaluation_id,
                    criterion_id=sc.criterion_id,
                    obtained_marks=sc.obtained_marks,
                    comments=sc.comments,
                )
            )
        else:
            existing_sc.obtained_marks = sc.obtained_marks
            existing_sc.comments = sc.comments

    for cm in payload.action_comments:
        ctype = cm.get("comment_type", "action_item")
        share = False if ctype == "internal_remark" else bool(cm.get("share_with_students", True))
        db.add(
            ReviewComment(
                evaluation_id=ev.evaluation_id,
                comment_type=ctype,
                comment_text=str(cm.get("comment_text", "")).strip(),
                share_with_students=share,
                requires_response=bool(cm.get("requires_response", ctype == "action_item")),
            )
        )

    await db.flush()
    rubric = await db.get(Rubric, sess.rubric_id)
    scope_eval = (
        evaluate_scope_rubric_rule(criteria, submitted_map)
        if rubric and not rubric.is_credit_bearing and rubric.min_acceptance_total is not None
        else None
    )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="evaluations.saved",
        entity_type="evaluations",
        entity_key=str(ev.evaluation_id),
        new_value={"status": ev.status, "total": float(sum(submitted_map.values()))},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {
        "evaluation_id": str(ev.evaluation_id),
        "status": ev.status,
        "total_marks": float(sum(submitted_map.values())),
        "scope_rule_assessment": scope_eval,
    }


@router.post("/evaluations/{evaluation_id}/lock")
async def lock_evaluation(
    evaluation_id: uuid.UUID,
    release: bool = False,
    request: Request = None,
    actor: AuthenticatedActor = Depends(require_permission("evaluations:lock")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ev = await db.get(Evaluation, evaluation_id)
    if ev is None:
        raise AppError("Evaluation not found.", status_code=404, code="not_found")
    now = datetime.now(UTC)
    ev.status = "locked"
    ev.locked_at = now
    if release:
        ev.released_at = now
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="evaluations.locked",
        entity_type="evaluations",
        entity_key=str(evaluation_id),
        new_value={"status": "locked", "released": release},
        correlation_id=getattr(request.state, "correlation_id", None) if request else None,
    )
    await db.commit()
    return {"evaluation_id": str(ev.evaluation_id), "status": ev.status, "released_at": ev.released_at}


@router.post("/evaluations/{evaluation_id}/unlock")
async def unlock_evaluation(
    evaluation_id: uuid.UUID,
    payload: UnlockEvaluationRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("evaluations:lock")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """FR-C6: Audited coordinator unlock using PostgreSQL session-local `app.unlock_audit_id`."""
    ev = await db.get(Evaluation, evaluation_id)
    if ev is None:
        raise AppError("Evaluation not found.", status_code=404, code="not_found")
    audit = await record_audit(
        db,
        actor_id=actor.user_id,
        action="evaluations.unlocked",
        entity_type="evaluations",
        entity_key=str(evaluation_id),
        old_value={"status": ev.status},
        new_value={"status": "submitted"},
        reason=payload.reason,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.execute(
        text("SELECT set_config('app.unlock_audit_id', :aid, true)"),
        {"aid": str(audit.audit_id)},
    )
    ev.status = "submitted"
    ev.locked_at = None
    await db.commit()
    return {"evaluation_id": str(ev.evaluation_id), "status": ev.status, "audit_id": str(audit.audit_id)}


@router.post("/evaluation-sessions/{session_id}/decision", status_code=status.HTTP_201_CREATED)
async def record_stage_decision(
    session_id: uuid.UUID,
    payload: RecordStageDecisionRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("stage_decisions:decide")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    prev = (
        await db.execute(
            select(StageDecision)
            .where(StageDecision.session_id == session_id)
            .order_by(StageDecision.decided_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    dec = StageDecision(
        session_id=session_id,
        decision=payload.decision,
        reason=payload.reason,
        adjustments_requested=payload.adjustments_requested,
        next_deadline=payload.next_deadline,
        decided_by=actor.user_id,
        supersedes_decision_id=prev.decision_id if prev else None,
    )
    db.add(dec)
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="stage_decision.recorded",
        entity_type="evaluation_sessions",
        entity_key=str(session_id),
        new_value={"decision": payload.decision},
        reason=payload.reason,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"decision_id": str(dec.decision_id), "decision": dec.decision}


@router.get("/groups/{group_id}/revisions")
async def list_annotated_reply_items(
    group_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("groups:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Annotated Reply tracker: suppresses internal remarks and evaluator identities for students."""
    await assert_group_access(db, actor, group_id)
    is_student = actor.student_id is not None and not actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE)

    stmt = (
        select(ReviewComment, Evaluation)
        .join(Evaluation, Evaluation.evaluation_id == ReviewComment.evaluation_id)
        .join(EvaluationSession, EvaluationSession.session_id == Evaluation.session_id)
        .join(GroupMilestone, GroupMilestone.group_milestone_id == EvaluationSession.group_milestone_id)
        .where(GroupMilestone.group_id == group_id)
        .order_by(ReviewComment.created_at)
    )
    if is_student:
        stmt = stmt.where(ReviewComment.share_with_students.is_(True))

    rows = (await db.execute(stmt)).all()
    items = []
    for rc, _ev in rows:
        resps = (
            await db.execute(
                select(RevisionResponse)
                .where(RevisionResponse.comment_id == rc.comment_id)
                .order_by(RevisionResponse.submitted_at.desc())
            )
        ).scalars().all()
        items.append(
            {
                "comment_id": str(rc.comment_id),
                "comment_type": rc.comment_type,
                "comment_text": rc.comment_text,
                "share_with_students": rc.share_with_students,
                "requires_response": rc.requires_response,
                "responses": [
                    {
                        "response_id": str(r.response_id),
                        "response_text": r.response_text,
                        "document_reference": r.document_reference,
                        "verification_status": r.verification_status,
                        "submitted_at": r.submitted_at.isoformat(),
                    }
                    for r in resps
                ],
            }
        )
    return {"items": items}


@router.post("/revisions/respond", status_code=status.HTTP_201_CREATED)
async def submit_revision_response(
    payload: SubmitRevisionResponseRequest,
    actor: AuthenticatedActor = Depends(require_permission("revisions:respond")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rc = await db.get(ReviewComment, payload.comment_id)
    if rc is None or not rc.share_with_students:
        raise AppError("Comment not available for student response.", status_code=403, code="forbidden")
    resp = RevisionResponse(
        comment_id=payload.comment_id,
        submission_version_id=payload.submission_version_id,
        responded_by=actor.user_id,
        response_text=payload.response_text.strip(),
        document_reference=payload.document_reference.strip(),
        verification_status="submitted",
    )
    db.add(resp)
    await db.commit()
    return {"response_id": str(resp.response_id), "verification_status": resp.verification_status}
