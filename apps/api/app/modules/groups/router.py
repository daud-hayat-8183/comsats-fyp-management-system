"""FYP Groups, Temporal Memberships, DMS Supervision (cap <=4), Change & Resource Requests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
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
from app.db.models.m01_identity import FacultyProfile, User
from app.db.models.m02_academic import Student
from app.db.models.m03_groups import (
    ChangeRequestApproval,
    FypGroup,
    GroupChangeRequest,
    GroupMember,
    GroupResourceRequest,
    SupervisorAssignment,
    SupervisorConsent,
)
from app.db.models.m05_milestones import GroupMilestone, GroupPanelAssignment, PanelMember

router = APIRouter(prefix="/groups", tags=["Groups & Supervision"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateGroupRequest(StrictModel):
    batch_id: uuid.UUID
    group_code: str = Field(min_length=2, max_length=40)
    group_title: str = Field(min_length=4, max_length=250)


class AddGroupMemberRequest(StrictModel):
    student_id: uuid.UUID
    approve_immediately: bool = False


class RejectGroupRequest(StrictModel):
    reason: str = Field(min_length=3, max_length=500)


class AssignSupervisorRequest(StrictModel):
    faculty_id: uuid.UUID
    assignment_role: str = Field(default="primary", pattern="^(primary|co_supervisor)$")


class SupervisorConsentRequest(StrictModel):
    scope_version_id: uuid.UUID
    consent_status: str = Field(pattern="^(consented|declined)$")


class CreateChangeRequest(StrictModel):
    request_type: str = Field(
        pattern="^(title_change|idea_change|member_add|member_remove|supervisor_change|consecutive_term_exemption|other)$"
    )
    proposed_change: dict
    reason: str = Field(min_length=5, max_length=1000)


class DecideChangeRequest(StrictModel):
    approval_capacity: str = Field(
        pattern="^(supervisor|new_supervisor|coordinator|committee|incharge_bbd|hod)$"
    )
    decision: str = Field(pattern="^(approved|rejected|deferred)$")
    reason: str | None = Field(default=None, max_length=1000)
    finalize_request: bool = False


class CreateResourceRequest(StrictModel):
    description: str = Field(min_length=5, max_length=1000)
    availability: str | None = None
    estimated_cost: Decimal | None = Field(default=None, ge=0)
    currency_code: str | None = Field(default="PKR", min_length=3, max_length=3)


@router.get("")
async def list_groups(
    batch_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    search: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    actor: AuthenticatedActor = Depends(require_permission("groups:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """FR-A6: Strictly role-scoped group listing (students see own group; supervisors/evaluators assigned only)."""
    stmt = select(FypGroup).order_by(FypGroup.group_code)
    if batch_id:
        stmt = stmt.where(FypGroup.batch_id == batch_id)
    if status_filter:
        stmt = stmt.where(FypGroup.status == status_filter)
    if search:
        pat = f"%{search.strip()}%"
        stmt = stmt.where(FypGroup.group_code.ilike(pat) | FypGroup.group_title.ilike(pat))

    if not actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        allowed_group_ids: set[uuid.UUID] = set()
        if actor.student_id is not None:
            gids = (
                await db.execute(
                    select(GroupMember.group_id).where(
                        GroupMember.student_id == actor.student_id,
                        GroupMember.status.in_(("invited", "pending", "approved")),
                    )
                )
            ).scalars().all()
            allowed_group_ids.update(gids)
        if actor.faculty_id is not None:
            gids = (
                await db.execute(
                    select(SupervisorAssignment.group_id).where(
                        SupervisorAssignment.faculty_id == actor.faculty_id,
                        SupervisorAssignment.status.in_(("proposed", "active")),
                    )
                )
            ).scalars().all()
            allowed_group_ids.update(gids)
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
        allowed_group_ids.update(eval_gids)

        if not allowed_group_ids:
            return {"items": []}
        stmt = stmt.where(FypGroup.group_id.in_(allowed_group_ids))

    groups = (await db.execute(stmt.limit(limit))).scalars().all()
    gids = [g.group_id for g in groups]

    members_by_gid: dict[uuid.UUID, list] = {gid: [] for gid in gids}
    sups_by_gid: dict[uuid.UUID, list] = {gid: [] for gid in gids}
    if gids:
        all_m_rows = (
            await db.execute(
                select(GroupMember, Student, User)
                .join(Student, Student.student_id == GroupMember.student_id)
                .join(User, User.user_id == Student.user_id)
                .where(GroupMember.group_id.in_(gids), GroupMember.left_at.is_(None))
                .order_by(Student.registration_no.asc())
            )
        ).all()
        for gm, st, u in all_m_rows:
            members_by_gid.setdefault(gm.group_id, []).append((gm, st, u))

        all_s_rows = (
            await db.execute(
                select(SupervisorAssignment, FacultyProfile, User)
                .join(FacultyProfile, FacultyProfile.faculty_id == SupervisorAssignment.faculty_id)
                .join(User, User.user_id == FacultyProfile.user_id)
                .where(
                    SupervisorAssignment.group_id.in_(gids),
                    SupervisorAssignment.ended_at.is_(None),
                )
            )
        ).all()
        for sa, fp, u in all_s_rows:
            sups_by_gid.setdefault(sa.group_id, []).append((sa, fp, u))

    items = [
        {
            "group_id": str(g.group_id),
            "batch_id": str(g.batch_id),
            "group_code": g.group_code,
            "group_title": g.group_title,
            "status": g.status,
            "row_version": g.row_version,
            "finalized_at": g.finalized_at.isoformat() if g.finalized_at else None,
            "members": [
                {
                    "membership_id": str(gm.membership_id),
                    "student_id": str(st.student_id),
                    "registration_no": st.registration_no,
                    "full_name": u.full_name,
                    "email": u.email,
                    "status": gm.status,
                }
                for gm, st, u in members_by_gid.get(g.group_id, [])
            ],
            "supervisors": [
                {
                    "supervisor_assignment_id": str(sa.supervisor_assignment_id),
                    "faculty_id": str(fp.faculty_id),
                    "full_name": u.full_name,
                    "assignment_role": sa.assignment_role,
                    "status": sa.status,
                }
                for sa, fp, u in sups_by_gid.get(g.group_id, [])
            ],
        }
        for g in groups
    ]
    return {"items": items}


@router.get("/eligible-students")
async def search_eligible_students(
    q: str | None = None,
    limit: int = Query(default=20, ge=1, le=50),
    actor: AuthenticatedActor = Depends(require_permission("groups:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Privacy-safe search of registered students by reg no, name, or mobile for teammate invitations.

    Never leaks private email addresses or phone numbers to peer students.
    """
    active_member_student_ids = set(
        (
            await db.execute(
                select(GroupMember.student_id)
                .join(FypGroup, FypGroup.group_id == GroupMember.group_id)
                .where(
                    GroupMember.status.in_(("approved", "invited", "pending")),
                    GroupMember.left_at.is_(None),
                    FypGroup.status != "dissolved",
                )
            )
        )
        .scalars()
        .all()
    )

    stmt = (
        select(Student, User)
        .join(User, User.user_id == Student.user_id)
        .where(
            Student.status == "active",
            User.account_status.in_(("active", "pending_verification")),
        )
        .order_by(Student.registration_no.asc())
    )
    if actor.student_id is not None:
        stmt = stmt.where(Student.student_id != actor.student_id)

    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Student.registration_no.ilike(pat),
                User.full_name.ilike(pat),
                User.mobile.ilike(pat),
            )
        )

    rows = (await db.execute(stmt.limit(limit))).all()
    items = [
        {
            "student_id": str(st.student_id),
            "full_name": u.full_name,
            "registration_no": st.registration_no,
            "batch_id": str(st.batch_id),
            "already_in_group": st.student_id in active_member_student_ids,
        }
        for st, u in rows
    ]
    items.sort(key=lambda item: (item["already_in_group"], item["registration_no"]))
    return {"items": items}


@router.get("/{group_id}")
async def get_group_detail(
    group_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("groups:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await assert_group_access(db, actor, group_id)
    g = await db.get(FypGroup, group_id)
    if g is None:
        raise AppError("Group not found.", status_code=404, code="not_found")
    m_rows = (
        await db.execute(
            select(GroupMember, Student, User)
            .join(Student, Student.student_id == GroupMember.student_id)
            .join(User, User.user_id == Student.user_id)
            .where(GroupMember.group_id == group_id)
            .order_by(GroupMember.invited_at)
        )
    ).all()
    return {
        "group_id": str(g.group_id),
        "batch_id": str(g.batch_id),
        "group_code": g.group_code,
        "group_title": g.group_title,
        "status": g.status,
        "row_version": g.row_version,
        "finalized_at": g.finalized_at.isoformat() if g.finalized_at else None,
        "members": [
            {
                "membership_id": str(gm.membership_id),
                "student_id": str(st.student_id),
                "registration_no": st.registration_no,
                "full_name": u.full_name,
                "status": gm.status,
                "left_at": gm.left_at.isoformat() if gm.left_at else None,
            }
            for gm, st, u in m_rows
        ],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_group(
    payload: CreateGroupRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("groups:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    g = FypGroup(
        batch_id=payload.batch_id,
        group_code=payload.group_code.strip(),
        group_title=payload.group_title.strip(),
        status="draft",
    )
    db.add(g)
    await db.flush()
    if actor.student_id is not None and not actor.has_permission("groups:admin"):
        now = datetime.now(UTC)
        db.add(
            GroupMember(
                group_id=g.group_id,
                student_id=actor.student_id,
                status="approved",
                invited_at=now,
                joined_at=now,
            )
        )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="groups.created",
        entity_type="fyp_groups",
        entity_key=str(g.group_id),
        new_value={"group_code": g.group_code},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"group_id": str(g.group_id), "group_code": g.group_code, "status": g.status}


@router.post("/{group_id}/members", status_code=status.HTTP_201_CREATED)
async def add_group_member(
    group_id: uuid.UUID,
    payload: AddGroupMemberRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("groups:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await assert_group_access(db, actor, group_id, allow_evaluators=False)
    g = await db.get(FypGroup, group_id)
    if g is None:
        raise AppError("Group not found.", status_code=404, code="not_found")
    if g.finalized_at is not None and not actor.has_permission("groups:admin"):
        raise AppError(
            "Group is finalized; submit a formal Group Change Request.",
            status_code=409,
            code="group_finalized",
        )
    now = datetime.now(UTC)
    existing_active = (
        await db.execute(
            select(GroupMember)
            .join(FypGroup, FypGroup.group_id == GroupMember.group_id)
            .where(
                GroupMember.student_id == payload.student_id,
                GroupMember.left_at.is_(None),
                GroupMember.status.in_(("approved", "invited", "pending")),
                FypGroup.status != "dissolved",
            )
        )
    ).scalar_one_or_none()
    if existing_active is not None:
        raise AppError(
            "Student is already assigned or invited to an active/draft FYP group.",
            status_code=409,
            code="student_already_grouped",
        )

    # In draft groups, added teammates join the proposed roster cleanly so 2-4 member finalization works seamlessly
    approved = (g.status == "draft") or (
        payload.approve_immediately and actor.has_permission("groups:admin")
    )
    gm = GroupMember(
        group_id=group_id,
        student_id=payload.student_id,
        status="approved" if approved else "invited",
        invited_at=now,
        joined_at=now if approved else None,
        approved_by=actor.user_id if actor.has_permission("groups:admin") and approved else None,
    )
    db.add(gm)
    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="groups.member_added",
        entity_type="group_members",
        entity_key=str(gm.membership_id),
        new_value={"group_id": str(group_id), "student_id": str(payload.student_id), "status": gm.status},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"membership_id": str(gm.membership_id), "status": gm.status}


@router.post("/{group_id}/finalize")
async def finalize_group(
    group_id: uuid.UUID,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("groups:admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Approve/Finalize draft group (PostgreSQL trigger enforces policy min 2..max 4 active members)."""
    g = await db.get(FypGroup, group_id)
    if g is None:
        raise AppError("Group not found.", status_code=404, code="not_found")
    now = datetime.now(UTC)
    pending_members = (
        await db.execute(
            select(GroupMember).where(
                GroupMember.group_id == group_id,
                GroupMember.left_at.is_(None),
                GroupMember.status.in_(("invited", "pending")),
            )
        )
    ).scalars().all()
    for pm in pending_members:
        pm.status = "approved"
        pm.joined_at = pm.joined_at or now
        pm.approved_by = actor.user_id
    await db.flush()

    g.status = "active"
    g.finalized_at = now
    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="groups.finalized",
        entity_type="fyp_groups",
        entity_key=str(group_id),
        new_value={"status": g.status},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"group_id": str(g.group_id), "status": g.status, "finalized_at": g.finalized_at.isoformat()}


@router.post("/{group_id}/reject")
async def reject_draft_group(
    group_id: uuid.UUID,
    payload: RejectGroupRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("groups:admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Coordinator rejection of a draft FYP group (dissolves draft & releases member locks cleanly)."""
    g = await db.get(FypGroup, group_id)
    if g is None:
        raise AppError("Group not found.", status_code=404, code="not_found")
    if g.status != "draft":
        raise AppError(
            "Only draft groups awaiting approval can be rejected directly.",
            status_code=409,
            code="group_not_draft",
        )
    now = datetime.now(UTC)
    active_members = (
        await db.execute(
            select(GroupMember).where(
                GroupMember.group_id == group_id,
                GroupMember.left_at.is_(None),
            )
        )
    ).scalars().all()
    for gm in active_members:
        gm.status = "removed"
        if gm.joined_at is not None:
            gm.left_at = max(now, gm.joined_at)

    g.status = "dissolved"
    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="groups.rejected",
        entity_type="fyp_groups",
        entity_key=str(group_id),
        new_value={"status": "dissolved", "reason": payload.reason.strip()},
        reason=payload.reason.strip(),
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"group_id": str(g.group_id), "status": g.status, "reason": payload.reason.strip()}


@router.post("/{group_id}/supervisors", status_code=status.HTTP_201_CREATED)
async def assign_supervisor(
    group_id: uuid.UUID,
    payload: AssignSupervisorRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("groups:admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Assign verified DMS full-time supervisor (DB row-lock trigger enforces cap <= 4)."""
    sa = SupervisorAssignment(
        group_id=group_id,
        faculty_id=payload.faculty_id,
        assignment_role=payload.assignment_role,
        status="active",
        assigned_by=actor.user_id,
        assigned_at=datetime.now(UTC),
    )
    db.add(sa)
    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="supervision.assigned",
        entity_type="supervisor_assignments",
        entity_key=str(sa.supervisor_assignment_id),
        new_value={"group_id": str(group_id), "faculty_id": str(payload.faculty_id), "role": payload.assignment_role},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"supervisor_assignment_id": str(sa.supervisor_assignment_id), "status": sa.status}


@router.post("/supervisors/{assignment_id}/consent", status_code=status.HTTP_201_CREATED)
async def record_supervisor_consent(
    assignment_id: uuid.UUID,
    payload: SupervisorConsentRequest,
    actor: AuthenticatedActor = Depends(require_permission("supervision:consent")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    sa = await db.get(SupervisorAssignment, assignment_id)
    if sa is None or (actor.faculty_id != sa.faculty_id and not actor.has_role(ROLE_COORDINATOR)):
        raise AppError("Only the assigned supervisor may record consent.", status_code=403, code="forbidden")
    consent = SupervisorConsent(
        supervisor_assignment_id=assignment_id,
        scope_version_id=payload.scope_version_id,
        consent_status=payload.consent_status,
        signed_at=datetime.now(UTC),
    )
    db.add(consent)
    await db.commit()
    return {"consent_id": str(consent.consent_id), "consent_status": consent.consent_status}


@router.get("/faculty/workload")
async def get_faculty_workload(
    actor: AuthenticatedActor = Depends(require_permission("groups:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List verified DMS faculty with active supervised group count against cap (4)."""
    rows = (
        await db.execute(
            select(FacultyProfile, User).join(User, User.user_id == FacultyProfile.user_id)
        )
    ).all()
    items = []
    for fp, u in rows:
        active_cnt = len(
            (
                await db.execute(
                    select(SupervisorAssignment.group_id).where(
                        SupervisorAssignment.faculty_id == fp.faculty_id,
                        SupervisorAssignment.status == "active",
                        SupervisorAssignment.ended_at.is_(None),
                        SupervisorAssignment.assignment_role == "primary",
                    )
                )
            )
            .scalars()
            .all()
        )
        items.append(
            {
                "faculty_id": str(fp.faculty_id),
                "user_id": str(u.user_id),
                "full_name": u.full_name,
                "email": u.email,
                "department": fp.department,
                "employment_type": fp.employment_type,
                "is_active": fp.is_active,
                "verified": fp.verified_at is not None,
                "active_groups": active_cnt,
                "capacity_limit": 4,
            }
        )
    return {"items": items}


@router.post("/{group_id}/change-requests", status_code=status.HTTP_201_CREATED)
async def submit_change_request(
    group_id: uuid.UUID,
    payload: CreateChangeRequest,
    actor: AuthenticatedActor = Depends(require_permission("change_requests:submit")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await assert_group_access(db, actor, group_id, allow_evaluators=False)
    cr = GroupChangeRequest(
        group_id=group_id,
        requested_by=actor.user_id,
        request_type=payload.request_type,
        proposed_change=payload.proposed_change,
        reason=payload.reason,
        status="submitted",
    )
    db.add(cr)
    await db.commit()
    return {"request_id": str(cr.request_id), "status": cr.status}


@router.get("/{group_id}/change-requests")
async def list_change_requests(
    group_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("groups:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await assert_group_access(db, actor, group_id, allow_evaluators=False)
    reqs = (
        await db.execute(
            select(GroupChangeRequest)
            .where(GroupChangeRequest.group_id == group_id)
            .order_by(GroupChangeRequest.submitted_at.desc())
        )
    ).scalars().all()
    return {
        "items": [
            {
                "request_id": str(r.request_id),
                "request_type": r.request_type,
                "proposed_change": r.proposed_change,
                "reason": r.reason,
                "status": r.status,
                "submitted_at": r.submitted_at.isoformat(),
            }
            for r in reqs
        ]
    }


@router.post("/change-requests/{request_id}/approvals", status_code=status.HTTP_201_CREATED)
async def decide_change_request(
    request_id: uuid.UUID,
    payload: DecideChangeRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("change_requests:approve")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cr = await db.get(GroupChangeRequest, request_id)
    if cr is None:
        raise AppError("Change request not found.", status_code=404, code="not_found")
    now = datetime.now(UTC)
    app_row = ChangeRequestApproval(
        request_id=request_id,
        approver_id=actor.user_id,
        approval_capacity=payload.approval_capacity,
        decision=payload.decision,
        reason=payload.reason,
        decided_at=now,
    )
    db.add(app_row)
    if payload.finalize_request and actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        cr.status = "approved" if payload.decision == "approved" else "rejected"
        cr.resolved_at = now
        if cr.status == "approved" and cr.request_type == "title_change":
            new_title = cr.proposed_change.get("group_title")
            if isinstance(new_title, str) and new_title.strip():
                grp = await db.get(FypGroup, cr.group_id)
                if grp:
                    grp.group_title = new_title.strip()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="change_request.decision",
        entity_type="group_change_requests",
        entity_key=str(request_id),
        new_value={"capacity": payload.approval_capacity, "decision": payload.decision, "status": cr.status},
        reason=payload.reason,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"approval_id": str(app_row.approval_id), "request_status": cr.status}


@router.post("/{group_id}/resource-requests", status_code=status.HTTP_201_CREATED)
async def create_resource_request(
    group_id: uuid.UUID,
    payload: CreateResourceRequest,
    actor: AuthenticatedActor = Depends(require_permission("resource_requests:submit")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await assert_group_access(db, actor, group_id, allow_evaluators=False)
    rr = GroupResourceRequest(
        group_id=group_id,
        requested_by=actor.user_id,
        description=payload.description,
        availability=payload.availability,
        estimated_cost=payload.estimated_cost,
        currency_code=payload.currency_code,
        status="submitted",
    )
    db.add(rr)
    await db.commit()
    return {"resource_request_id": str(rr.resource_request_id), "status": rr.status}
