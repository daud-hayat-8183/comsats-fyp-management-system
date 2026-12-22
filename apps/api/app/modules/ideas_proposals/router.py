"""Industry Ideas, Private Messaging, FYP-0 Scopes & Unified Live/Archive Proposals router."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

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
from app.core.rbac import (
    ROLE_COORDINATOR,
    ROLE_HOD_COMMITTEE,
    ROLE_INDUSTRY_PARTNER,
    ROLE_STUDENT,
)
from app.db.models.m01_identity import IndustryOrganization, IndustryRepresentative
from app.db.models.m02_academic import AcademicPolicy, Batch
from app.db.models.m03_groups import FypGroup, GroupMember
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
from app.db.models.m10_feedback_audit import IndustryMessage, Notification
from app.workers.queue import enqueue_background_job

router = APIRouter(tags=["Ideas, Scopes & Proposals"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateIdeaRequest(StrictModel):
    title: str = Field(min_length=5, max_length=250)
    problem_statement: str = Field(min_length=10, max_length=5000)
    difficulty_level: str = Field(pattern="^(beginner|intermediate|advanced)$")
    data_available: str | None = None
    duration: str | None = Field(default="2 Semesters", max_length=100)
    confidentiality_notes: str | None = None
    submission_cutoff: datetime | None = None
    deliverables: list[str] = Field(default_factory=list, max_length=10)
    skills: list[str] = Field(default_factory=list, max_length=15)
    reference_urls: list[str] = Field(default_factory=list, max_length=5)


class ReviewIdeaRequest(StrictModel):
    decision: str = Field(pattern="^(approved|changes_requested|rejected)$")
    reason: str = Field(min_length=3, max_length=1000)


class ClaimIdeaRequest(StrictModel):
    group_id: uuid.UUID


class SendIndustryMessageRequest(StrictModel):
    representative_id: uuid.UUID
    recipient_id: uuid.UUID | None = None
    idea_id: uuid.UUID | None = None
    message_text: str = Field(min_length=1, max_length=4000)


class SubmitScopeVersionRequest(StrictModel):
    title: str = Field(min_length=5, max_length=250)
    problem_statement: str = Field(min_length=10, max_length=4000)
    data_description: str = Field(min_length=5, max_length=2500)
    methods: str = Field(min_length=5, max_length=2500)
    expected_deliverables: str = Field(min_length=5, max_length=2500)
    objectives: list[str] = Field(min_length=2, max_length=4)
    organization_id: uuid.UUID | None = None
    submit_now: bool = False


class CreateProposalVersionRequest(StrictModel):
    group_id: uuid.UUID
    idea_id: uuid.UUID | None = None
    scope_version_id: uuid.UUID | None = None
    title: str = Field(min_length=5, max_length=250)
    summary: str = Field(min_length=20, max_length=8000)
    submit_now: bool = True


class ArchiveProposalImportRequest(StrictModel):
    title: str = Field(min_length=5, max_length=250)
    summary: str = Field(min_length=15, max_length=8000)
    historical_batch: str = Field(min_length=2, max_length=100)
    original_proposal_date: date | None = None
    source_reference: str = Field(min_length=2, max_length=250)


@router.get("/ideas")
async def list_project_ideas(
    skill: str | None = None,
    status_filter: str | None = None,
    actor: AuthenticatedActor = Depends(require_permission("ideas:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """FR-I2/I4: Industry partners see ONLY own org's ideas; students see ONLY approved/taken public metadata."""
    stmt = select(ProjectIdea).order_by(ProjectIdea.created_at.desc())
    if actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        if status_filter:
            stmt = stmt.where(ProjectIdea.status == status_filter)
    elif actor.has_role(ROLE_INDUSTRY_PARTNER) and not actor.has_role(ROLE_STUDENT):
        if not actor.representative_ids:
            return {"items": []}
        stmt = stmt.where(ProjectIdea.representative_id.in_(actor.representative_ids))
    else:
        stmt = stmt.where(
            (ProjectIdea.status.in_(("approved", "taken")))
            | (ProjectIdea.submitted_by == actor.user_id)
        )

    ideas = (await db.execute(stmt.limit(100))).scalars().all()
    items = []
    for idea in ideas:
        skills_list = list(
            (
                await db.execute(
                    select(ProjectIdeaSkill.skill_name).where(ProjectIdeaSkill.idea_id == idea.idea_id)
                )
            )
            .scalars()
            .all()
        )
        if skill and not any(skill.lower() in s.lower() for s in skills_list):
            continue
        delivs = list(
            (
                await db.execute(
                    select(ProjectIdeaDeliverable.deliverable_description)
                    .where(ProjectIdeaDeliverable.idea_id == idea.idea_id)
                    .order_by(ProjectIdeaDeliverable.sequence)
                )
            )
            .scalars()
            .all()
        )
        res_rows = (
            await db.execute(
                select(ProjectIdeaResource).where(ProjectIdeaResource.idea_id == idea.idea_id)
            )
        ).scalars().all()

        # FR-I4: Never expose private_coordinator company-supplied resources to students
        can_see_private = actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE) or (
            idea.submitted_by == actor.user_id
        )
        visible_resources = [
            {
                "resource_id": str(r.resource_id),
                "resource_name": r.resource_name,
                "resource_url": r.resource_url,
                "visibility": r.visibility,
            }
            for r in res_rows
            if can_see_private or r.visibility == "public_students"
        ]

        org_name = None
        if idea.representative_id:
            org_name = (
                await db.execute(
                    select(IndustryOrganization.company_name)
                    .join(
                        IndustryRepresentative,
                        IndustryRepresentative.organization_id == IndustryOrganization.organization_id,
                    )
                    .where(IndustryRepresentative.representative_id == idea.representative_id)
                )
            ).scalar_one_or_none()

        alloc = (
            await db.execute(
                select(IdeaAllocation.group_id).where(
                    IdeaAllocation.idea_id == idea.idea_id, IdeaAllocation.released_at.is_(None)
                )
            )
        ).scalar_one_or_none()

        items.append(
            {
                "idea_id": str(idea.idea_id),
                "title": idea.title,
                "problem_statement": idea.problem_statement,
                "difficulty_level": idea.difficulty_level,
                "data_available": idea.data_available,
                "duration": idea.duration,
                "confidentiality_notes": idea.confidentiality_notes if can_see_private else None,
                "status": idea.status,
                "company_name": org_name,
                "allocated_group_id": str(alloc) if alloc else None,
                "skills": skills_list,
                "deliverables": delivs,
                "resources": visible_resources,
                "created_at": idea.created_at.isoformat(),
            }
        )
    return {"items": items}


@router.post("/ideas", status_code=status.HTTP_201_CREATED)
async def submit_project_idea(
    payload: CreateIdeaRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("ideas:submit")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rep_id = actor.representative_ids[0] if actor.representative_ids else None
    idea = ProjectIdea(
        submitted_by=actor.user_id,
        representative_id=rep_id,
        title=payload.title.strip(),
        problem_statement=payload.problem_statement.strip(),
        difficulty_level=payload.difficulty_level,
        data_available=payload.data_available,
        duration=payload.duration,
        confidentiality_notes=payload.confidentiality_notes,
        submission_cutoff=payload.submission_cutoff,
        status="submitted",
    )
    db.add(idea)
    await db.flush()
    for idx, d in enumerate(payload.deliverables, start=1):
        if d.strip():
            db.add(ProjectIdeaDeliverable(idea_id=idea.idea_id, deliverable_description=d.strip(), sequence=idx))
    seen_skills: set[str] = set()
    for s in payload.skills:
        norm = s.strip().lower()
        if norm and norm not in seen_skills:
            seen_skills.add(norm)
            db.add(ProjectIdeaSkill(idea_id=idea.idea_id, skill_name=s.strip()))
    for idx, url in enumerate(payload.reference_urls, start=1):
        if url.strip():
            db.add(
                ProjectIdeaResource(
                    idea_id=idea.idea_id,
                    resource_name=f"Reference {idx}",
                    resource_url=url.strip(),
                    visibility="private_coordinator",
                )
            )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="ideas.submitted",
        entity_type="project_ideas",
        entity_key=str(idea.idea_id),
        new_value={"title": idea.title},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"idea_id": str(idea.idea_id), "status": idea.status}


@router.post("/ideas/{idea_id}/review")
async def review_project_idea(
    idea_id: uuid.UUID,
    payload: ReviewIdeaRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("ideas:review")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    idea = await db.get(ProjectIdea, idea_id)
    if idea is None:
        raise AppError("Project idea not found.", status_code=404, code="not_found")
    idea.status = payload.decision
    db.add(IdeaReview(idea_id=idea_id, reviewer_id=actor.user_id, decision=payload.decision, reason=payload.reason))
    db.add(
        Notification(
            recipient_id=idea.submitted_by,
            notification_type="idea_reviewed",
            message=f"Your project idea '{idea.title}' was marked '{payload.decision}': {payload.reason}",
            status="unread",
        )
    )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action=f"ideas.{payload.decision}",
        entity_type="project_ideas",
        entity_key=str(idea_id),
        new_value={"status": idea.status},
        reason=payload.reason,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"idea_id": str(idea_id), "status": idea.status}


@router.post("/ideas/{idea_id}/claim")
async def claim_project_idea(
    idea_id: uuid.UUID,
    payload: ClaimIdeaRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("ideas:claim")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """FR-I3: Transactional exclusive claim with row locks + industry notification."""
    await assert_group_access(db, actor, payload.group_id, allow_evaluators=False)
    idea = (
        await db.execute(select(ProjectIdea).where(ProjectIdea.idea_id == idea_id).with_for_update())
    ).scalar_one_or_none()
    if idea is None:
        raise AppError("Project idea not found.", status_code=404, code="not_found")
    if idea.status != "approved":
        raise AppError("Only approved unallocated ideas may be claimed.", status_code=409, code="idea_unavailable")

    alloc = IdeaAllocation(
        idea_id=idea_id,
        group_id=payload.group_id,
        allocated_by=actor.user_id,
        allocated_at=datetime.now(UTC),
    )
    db.add(alloc)
    idea.status = "taken"
    db.add(
        Notification(
            recipient_id=idea.submitted_by,
            group_id=payload.group_id,
            notification_type="idea_claimed",
            message=f"Project idea '{idea.title}' has been exclusively claimed by an FYP group.",
            status="unread",
        )
    )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="ideas.claimed",
        entity_type="idea_allocations",
        entity_key=str(idea_id),
        new_value={"group_id": str(payload.group_id)},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"allocation_id": str(alloc.allocation_id), "idea_status": idea.status}


@router.get("/industry/messages")
async def list_industry_messages(
    actor: AuthenticatedActor = Depends(require_permission("industry_messages:access")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Strictly private coordinator <-> industry representative correspondence."""
    stmt = select(IndustryMessage).order_by(IndustryMessage.sent_at.desc())
    if not actor.has_role(ROLE_COORDINATOR):
        if not actor.representative_ids:
            return {"items": []}
        stmt = stmt.where(IndustryMessage.representative_id.in_(actor.representative_ids))
    rows = (await db.execute(stmt.limit(100))).scalars().all()
    return {
        "items": [
            {
                "message_id": str(m.message_id),
                "representative_id": str(m.representative_id),
                "sender_id": str(m.sender_id),
                "recipient_id": str(m.recipient_id),
                "idea_id": str(m.idea_id) if m.idea_id else None,
                "message_text": m.message_text,
                "sent_at": m.sent_at.isoformat(),
            }
            for m in rows
        ]
    }


@router.post("/industry/messages", status_code=status.HTTP_201_CREATED)
async def send_industry_message(
    payload: SendIndustryMessageRequest,
    actor: AuthenticatedActor = Depends(require_permission("industry_messages:access")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rep = await db.get(IndustryRepresentative, payload.representative_id)
    if rep is None:
        raise AppError("Industry representative not found.", status_code=404, code="not_found")
    if not actor.has_role(ROLE_COORDINATOR) and rep.user_id != actor.user_id:
        raise AppError("Cross-company messaging is prohibited.", status_code=403, code="forbidden")

    recipient_id = payload.recipient_id
    if recipient_id is None:
        if actor.has_role(ROLE_COORDINATOR):
            recipient_id = rep.user_id
        else:
            # Route to first active FYP Coordinator
            from app.db.models.m01_identity import Role, UserRole

            recipient_id = (
                await db.execute(
                    select(UserRole.user_id)
                    .join(Role, Role.role_id == UserRole.role_id)
                    .where(Role.role_code == ROLE_COORDINATOR, UserRole.revoked_at.is_(None))
                    .limit(1)
                )
            ).scalar_one_or_none()
            if recipient_id is None:
                raise AppError("No active FYP Coordinator found.", status_code=400, code="no_coordinator")

    msg = IndustryMessage(
        representative_id=rep.representative_id,
        sender_id=actor.user_id,
        recipient_id=recipient_id,
        idea_id=payload.idea_id,
        message_text=payload.message_text.strip(),
    )
    db.add(msg)
    await db.commit()
    return {"message_id": str(msg.message_id), "sent_at": msg.sent_at.isoformat()}


@router.post("/groups/{group_id}/scopes", status_code=status.HTTP_201_CREATED)
async def create_or_submit_scope_version(
    group_id: uuid.UUID,
    payload: SubmitScopeVersionRequest,
    actor: AuthenticatedActor = Depends(require_permission("scopes:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """FR-K1/L5: Versioned ~500-word structured scope with 2-4 objectives & immutable submission."""
    await assert_group_access(db, actor, group_id, allow_evaluators=False)
    grp = await db.get(FypGroup, group_id)
    assert grp is not None
    batch = await db.get(Batch, grp.batch_id)
    assert batch is not None
    policy = await db.get(AcademicPolicy, batch.policy_id)
    assert policy is not None

    combined_text = " ".join(
        [payload.problem_statement, payload.data_description, payload.methods, payload.expected_deliverables]
        + payload.objectives
    )
    word_count = len(combined_text.split())
    if policy.scope_word_limit and word_count > int(policy.scope_word_limit * 1.15):
        raise AppError(
            f"Scope summary is {word_count} words (configured policy limit ~{policy.scope_word_limit} words).",
            status_code=422,
            code="scope_word_limit_exceeded",
        )

    scope = (await db.execute(select(Scope).where(Scope.group_id == group_id))).scalar_one_or_none()
    if scope is None:
        scope = Scope(group_id=group_id)
        db.add(scope)
        await db.flush()

    last_ver = (
        await db.execute(
            select(ScopeVersion.version_no)
            .where(ScopeVersion.scope_id == scope.scope_id)
            .order_by(ScopeVersion.version_no.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    sv = ScopeVersion(
        scope_id=scope.scope_id,
        version_no=(last_ver or 0) + 1,
        title=payload.title.strip(),
        problem_statement=payload.problem_statement.strip(),
        data_description=payload.data_description.strip(),
        methods=payload.methods.strip(),
        expected_deliverables=payload.expected_deliverables.strip(),
        organization_id=payload.organization_id,
        created_by=actor.user_id,
        submitted_at=datetime.now(UTC) if payload.submit_now else None,
    )
    db.add(sv)
    await db.flush()
    for idx, obj in enumerate(payload.objectives, start=1):
        db.add(ScopeObjective(scope_version_id=sv.scope_version_id, objective_text=obj.strip(), sequence=idx))
    await db.commit()
    return {
        "scope_id": str(scope.scope_id),
        "scope_version_id": str(sv.scope_version_id),
        "version_no": sv.version_no,
        "word_count": word_count,
        "submitted": sv.submitted_at is not None,
    }


@router.post("/scopes/{scope_version_id}/declare", status_code=status.HTTP_201_CREATED)
async def declare_scope_originality(
    scope_version_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("scopes:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Scope Form Section D: Individual group member originality & finalization declaration."""
    if actor.student_id is None:
        raise AppError("Student profile required.", status_code=403, code="forbidden")
    sv = await db.get(ScopeVersion, scope_version_id)
    if sv is None:
        raise AppError("Scope version not found.", status_code=404, code="not_found")
    scope = await db.get(Scope, sv.scope_id)
    assert scope is not None
    mem = (
        await db.execute(
            select(GroupMember).where(
                GroupMember.group_id == scope.group_id,
                GroupMember.student_id == actor.student_id,
                GroupMember.status == "approved",
                GroupMember.left_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        raise AppError("Active membership in this scope's group required.", status_code=403, code="forbidden")
    decl = ScopeDeclaration(
        scope_version_id=scope_version_id,
        membership_id=mem.membership_id,
        declared_at=datetime.now(UTC),
    )
    db.add(decl)
    await db.commit()
    return {"declaration_id": str(decl.declaration_id), "declared_at": decl.declared_at.isoformat()}


@router.get("/proposals")
async def list_proposals(
    origin: str | None = None,
    actor: AuthenticatedActor = Depends(require_permission("groups:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List live & historical proposals respecting privacy (students see own group live only)."""
    stmt = select(Proposal).order_by(Proposal.created_at.desc())
    if origin:
        stmt = stmt.where(Proposal.origin == origin)
    if not actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        if actor.student_id is not None:
            my_gids = (
                await db.execute(
                    select(GroupMember.group_id).where(
                        GroupMember.student_id == actor.student_id,
                        GroupMember.status == "approved",
                    )
                )
            ).scalars().all()
            if not my_gids:
                return {"items": []}
            stmt = stmt.where(Proposal.group_id.in_(my_gids))

    props = (await db.execute(stmt.limit(100))).scalars().all()
    items = []
    for p in props:
        latest_ver = (
            await db.execute(
                select(ProposalVersion)
                .where(ProposalVersion.proposal_id == p.proposal_id)
                .order_by(ProposalVersion.version_no.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        items.append(
            {
                "proposal_id": str(p.proposal_id),
                "group_id": str(p.group_id) if p.group_id else None,
                "origin": p.origin,
                "historical_batch": p.historical_batch,
                "original_proposal_date": p.original_proposal_date.isoformat()
                if p.original_proposal_date
                else None,
                "outcome": p.outcome,
                "latest_version": (
                    {
                        "proposal_version_id": str(latest_ver.proposal_version_id),
                        "version_no": latest_ver.version_no,
                        "title": latest_ver.title,
                        "summary": latest_ver.summary,
                        "submitted_at": latest_ver.submitted_at.isoformat()
                        if latest_ver.submitted_at
                        else None,
                    }
                    if latest_ver
                    else None
                ),
            }
        )
    return {"items": items}


@router.post("/proposals", status_code=status.HTTP_201_CREATED)
async def create_proposal_version(
    payload: CreateProposalVersionRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("proposals:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """FR-B1: Create immutable submitted proposal version and enqueue embedding job."""
    await assert_group_access(db, actor, payload.group_id, allow_evaluators=False)
    prop = (
        await db.execute(
            select(Proposal).where(
                Proposal.group_id == payload.group_id, Proposal.origin == "live"
            )
        )
    ).scalar_one_or_none()
    if prop is None:
        prop = Proposal(
            group_id=payload.group_id,
            idea_id=payload.idea_id,
            origin="live",
            original_proposal_date=date.today(),
            outcome="submitted" if payload.submit_now else "draft",
        )
        db.add(prop)
        await db.flush()

    last_v = (
        await db.execute(
            select(ProposalVersion.version_no)
            .where(ProposalVersion.proposal_id == prop.proposal_id)
            .order_by(ProposalVersion.version_no.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    pv = ProposalVersion(
        proposal_id=prop.proposal_id,
        version_no=(last_v or 0) + 1,
        title=payload.title.strip(),
        summary=payload.summary.strip(),
        scope_version_id=payload.scope_version_id,
        created_by=actor.user_id,
        submitted_at=datetime.now(UTC) if payload.submit_now else None,
    )
    db.add(pv)
    await db.flush()

    if payload.submit_now:
        await enqueue_background_job(
            db,
            job_type="proposal_embedding",
            payload={"proposal_version_id": str(pv.proposal_version_id)},
            idempotency_key=f"embed:pv:{pv.proposal_version_id}",
        )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="proposals.version_created",
        entity_type="proposal_versions",
        entity_key=str(pv.proposal_version_id),
        new_value={"proposal_id": str(prop.proposal_id), "version_no": pv.version_no},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {
        "proposal_id": str(prop.proposal_id),
        "proposal_version_id": str(pv.proposal_version_id),
        "version_no": pv.version_no,
    }


@router.post("/proposals/archive", status_code=status.HTTP_201_CREATED)
async def import_archived_proposal(
    payload: ArchiveProposalImportRequest,
    actor: AuthenticatedActor = Depends(require_permission("proposals:archive_manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """FR-B2: Add historical archive proposal into unified proposals registry & enqueue embedding."""
    now = datetime.now(UTC)
    prop = Proposal(
        group_id=None,
        origin="imported",
        historical_batch=payload.historical_batch.strip(),
        original_proposal_date=payload.original_proposal_date,
        source_reference=payload.source_reference.strip(),
        outcome="archived",
        archived_at=now,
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
    await enqueue_background_job(
        db,
        job_type="proposal_embedding",
        payload={"proposal_version_id": str(pv.proposal_version_id)},
        idempotency_key=f"embed:pv:{pv.proposal_version_id}",
    )
    await db.commit()
    return {
        "proposal_id": str(prop.proposal_id),
        "proposal_version_id": str(pv.proposal_version_id),
        "requires_human_date_review": payload.original_proposal_date is None,
    }
