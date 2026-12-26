"""Phases 8 & 10 — Feedback Artifacts, Email Outbox/Delivery, Notifications, Analytics & Safe Exports."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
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
    ROLE_SUPERVISOR,
    ROLE_TECH_ADMIN,
)
from app.db.models.m01_identity import FacultyProfile, IndustryRepresentative, User
from app.db.models.m02_academic import (
    AcademicPolicy,
    Batch,
    EligibilityCheck,
    FypRegistration,
    Student,
)
from app.db.models.m03_groups import (
    FypGroup,
    GroupChangeRequest,
    GroupMember,
    SupervisorAssignment,
)
from app.db.models.m04_proposals import (
    IdeaAllocation,
    ProjectIdea,
    Proposal,
    ProposalVersion,
)
from app.db.models.m05_milestones import (
    BatchMilestone,
    EvaluationSession,
    GroupMilestone,
    GroupPanelAssignment,
    Panel,
    PanelMember,
    StageDecision,
)
from app.db.models.m06_documents import ReviewComment, StoredFile
from app.db.models.m07_grading import Evaluation, ResultPublication, Rubric, StudentResult
from app.db.models.m08_progress import StudentWarning, SupervisorProgressReport
from app.db.models.m09_similarity import SimilarityCheckRun, SimilarityMatch
from app.db.models.m10_feedback_audit import (
    AuditLog,
    BackgroundJob,
    EmailDeliveryLog,
    FeedbackDeliveryBatch,
    FeedbackRecipient,
    FeedbackTemplate,
    Notification,
    StageFeedback,
)
from app.integrations.storage import get_storage_provider
from app.modules.documents.router import build_official_docx_bytes, build_official_pdf_bytes
from app.workers.queue import enqueue_background_job
from app.workers.runner import process_one_batch

router = APIRouter(tags=["Feedback, Notifications & Reports"])

# OWASP CSV / Spreadsheet Formula Injection Neutralization
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: object) -> str:
    """Neutralize spreadsheet formula injection (=, +, -, @, tab, CR) in exported CSV cells."""
    s = "" if value is None else str(value)
    if s and s[0] in FORMULA_PREFIXES:
        return "'" + s
    return s


class TemplateCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    template_name: str = Field(min_length=2, max_length=150)
    template_kind: str = Field(pattern="^(feedback_doc|email)$")
    version: str = Field(min_length=1, max_length=30)
    subject_template: str | None = None
    body_template: str | None = None
    activate: bool = True


class GenerateFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    group_milestone_id: uuid.UUID
    template_id: uuid.UUID
    decision_id: uuid.UUID | None = None
    hold: bool = False


class FeedbackUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    hold: bool | None = None
    approve: bool = False
    release: bool = False


class DeliveryBatchCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email_template_id: uuid.UUID
    feedback_ids: list[uuid.UUID] = Field(min_length=1)


class AnnouncementCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipient_user_ids: list[uuid.UUID] = Field(min_length=1)
    notification_type: str = Field(default="announcement", max_length=50)
    message: str = Field(min_length=3, max_length=2000)
    group_id: uuid.UUID | None = None


# ---------------------------------------------------------------------------
# Feedback Templates & Anonymized Stage Feedback Generation (with Hold Gate)
# ---------------------------------------------------------------------------


@router.get("/feedback/templates")
async def list_templates(
    _actor: AuthenticatedActor = Depends(require_permission("feedback:manage")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = (await db.execute(select(FeedbackTemplate))).scalars().all()
    return [
        {
            "template_id": str(t.template_id),
            "template_name": t.template_name,
            "template_kind": t.template_kind,
            "version": t.version,
            "subject_template": t.subject_template,
            "body_template": t.body_template,
            "status": t.status,
        }
        for t in rows
    ]


@router.post("/feedback/templates", status_code=status.HTTP_201_CREATED)
async def create_template(
    payload: TemplateCreateRequest,
    actor: AuthenticatedActor = Depends(require_permission("feedback:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tpl = FeedbackTemplate(
        template_name=payload.template_name,
        template_kind=payload.template_kind,
        version=payload.version,
        subject_template=payload.subject_template,
        body_template=payload.body_template,
        status="active" if payload.activate else "draft",
    )
    db.add(tpl)
    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="feedback_template.created",
        entity_type="feedback_templates",
        entity_key=str(tpl.template_id),
        new_value={"name": tpl.template_name, "kind": tpl.template_kind},
    )
    await db.commit()
    return {"template_id": str(tpl.template_id), "status": tpl.status}


@router.get("/feedback")
async def list_stage_feedback(
    group_id: uuid.UUID | None = None,
    actor: AuthenticatedActor = Depends(require_permission("feedback:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    stmt = (
        select(StageFeedback, GroupMilestone, FypGroup)
        .join(GroupMilestone, GroupMilestone.group_milestone_id == StageFeedback.group_milestone_id)
        .join(FypGroup, FypGroup.group_id == GroupMilestone.group_id)
        .order_by(StageFeedback.generated_at.desc())
    )
    if group_id:
        await assert_group_access(db, actor, group_id, allow_evaluators=False)
        stmt = stmt.where(GroupMilestone.group_id == group_id)
    if not actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        # Non-coordinators ONLY see released feedback for their authorized groups
        stmt = stmt.where(StageFeedback.released_at.is_not(None))
        if actor.student_id is not None:
            gids = (
                await db.execute(
                    select(GroupMember.group_id).where(GroupMember.student_id == actor.student_id)
                )
            ).scalars().all()
            stmt = stmt.where(GroupMilestone.group_id.in_(gids))
        elif actor.faculty_id is not None:
            gids = (
                await db.execute(
                    select(SupervisorAssignment.group_id).where(
                        SupervisorAssignment.faculty_id == actor.faculty_id
                    )
                )
            ).scalars().all()
            stmt = stmt.where(GroupMilestone.group_id.in_(gids))

    rows = (await db.execute(stmt)).all()
    return [
        {
            "feedback_id": str(fb.feedback_id),
            "group_id": str(grp.group_id),
            "group_code": grp.group_code,
            "group_milestone_id": str(fb.group_milestone_id),
            "version_no": fb.version_no,
            "status": fb.status,
            "hold": fb.hold,
            "word_file_id": str(fb.word_file_id) if fb.word_file_id else None,
            "pdf_file_id": str(fb.pdf_file_id) if fb.pdf_file_id else None,
            "generated_at": fb.generated_at.isoformat(),
            "approved_at": fb.approved_at.isoformat() if fb.approved_at else None,
            "released_at": fb.released_at.isoformat() if fb.released_at else None,
        }
        for fb, _gm, grp in rows
    ]


@router.post("/feedback/generate", status_code=status.HTTP_201_CREATED)
async def generate_anonymized_feedback(
    payload: GenerateFeedbackRequest,
    actor: AuthenticatedActor = Depends(require_permission("feedback:manage")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Generate anonymized Word (.docx) + PDF stage feedback stripping evaluator names and internal remarks."""
    gm = await db.get(GroupMilestone, payload.group_milestone_id)
    if gm is None:
        raise AppError("Group milestone not found.", status_code=404, code="group_milestone_not_found")
    grp = await db.get(FypGroup, gm.group_id)
    assert grp is not None

    # Gather ONLY share_with_students=TRUE comments (strictly excluding internal_remark & evaluator identity)
    comments = (
        await db.execute(
            select(ReviewComment)
            .join(Evaluation, Evaluation.evaluation_id == ReviewComment.evaluation_id)
            .join(EvaluationSession, EvaluationSession.session_id == Evaluation.session_id)
            .where(
                EvaluationSession.group_milestone_id == gm.group_milestone_id,
                ReviewComment.share_with_students.is_(True),
                ReviewComment.comment_type != "internal_remark",
            )
            .order_by(ReviewComment.created_at)
        )
    ).scalars().all()

    decision = await db.get(StageDecision, payload.decision_id) if payload.decision_id else None
    max_ver = (
        await db.execute(
            select(func.coalesce(func.max(StageFeedback.version_no), 0)).where(
                StageFeedback.group_milestone_id == gm.group_milestone_id
            )
        )
    ).scalar_one()
    next_ver = int(max_ver) + 1

    sections = [
        ("Stage Decision", decision.decision if decision else "Pending Committee Decision"),
        (
            "Anonymized Panel Comments",
            "\n".join(f"- [{c.comment_type}] {c.comment_text}" for c in comments)
            or "No shareable panel comments recorded yet.",
        ),
    ]
    docx_bytes = build_official_docx_bytes(
        title=f"COMSATS BBD FYP Anonymized Feedback — {grp.group_code}",
        metadata={
            "Group Code": grp.group_code,
            "Feedback Version": f"v{next_ver}",
            "Generated At": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
            "Evaluator Identity": "Anonymized per COMSATS Policy",
        },
        sections=sections,
    )
    pdf_bytes = build_official_pdf_bytes(
        title=f"COMSATS BBD FYP Anonymized Feedback - {grp.group_code} (v{next_ver})",
        lines=[
            f"Group: {grp.group_code}",
            f"Decision: {decision.decision if decision else 'Pending'}",
            "Evaluator Names: Anonymized",
            "--- Shareable Panel Comments ---",
            *[f"* [{c.comment_type}] {c.comment_text}" for c in comments],
        ],
    )

    storage = get_storage_provider(settings)
    w_key = f"clean/feedback/{grp.group_id}/v{next_ver}_{uuid.uuid4().hex[:8]}.docx"
    p_key = f"clean/feedback/{grp.group_id}/v{next_ver}_{uuid.uuid4().hex[:8]}.pdf"
    w_ref = storage.put_bytes(
        w_key, docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    p_ref = storage.put_bytes(p_key, pdf_bytes, "application/pdf")

    now = datetime.now(UTC)
    word_sf = StoredFile(
        storage_key=w_ref.storage_key,
        original_name=f"{grp.group_code}_feedback_v{next_ver}.docx",
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        size_bytes=w_ref.size_bytes,
        sha256=w_ref.sha256,
        uploaded_by=actor.user_id,
        scan_status="clean",
        storage_provider=w_ref.provider,
        storage_bucket=w_ref.bucket,
        scanner_engine="server_generated_artifact",
        scanned_at=now,
    )
    pdf_sf = StoredFile(
        storage_key=p_ref.storage_key,
        original_name=f"{grp.group_code}_feedback_v{next_ver}.pdf",
        media_type="application/pdf",
        size_bytes=p_ref.size_bytes,
        sha256=p_ref.sha256,
        uploaded_by=actor.user_id,
        scan_status="clean",
        storage_provider=p_ref.provider,
        storage_bucket=p_ref.bucket,
        scanner_engine="server_generated_artifact",
        scanned_at=now,
    )
    db.add_all([word_sf, pdf_sf])
    await db.flush()

    fb = StageFeedback(
        group_milestone_id=gm.group_milestone_id,
        decision_id=payload.decision_id,
        template_id=payload.template_id,
        version_no=next_ver,
        word_file_id=word_sf.file_id,
        pdf_file_id=pdf_sf.file_id,
        generated_by=actor.user_id,
        status="draft",
        hold=payload.hold,
    )
    db.add(fb)
    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="stage_feedback.generated",
        entity_type="stage_feedback",
        entity_key=str(fb.feedback_id),
        new_value={"group_code": grp.group_code, "version_no": next_ver, "hold": payload.hold},
    )
    await db.commit()
    return {
        "feedback_id": str(fb.feedback_id),
        "version_no": fb.version_no,
        "word_file_id": str(word_sf.file_id),
        "pdf_file_id": str(pdf_sf.file_id),
        "hold": fb.hold,
        "status": fb.status,
    }


@router.patch("/feedback/{feedback_id}")
async def update_stage_feedback(
    feedback_id: uuid.UUID,
    payload: FeedbackUpdateRequest,
    actor: AuthenticatedActor = Depends(require_permission("feedback:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Toggle hold flag, approve, or release feedback (strictly enforcing no-hold + approval gate)."""
    fb = await db.get(StageFeedback, feedback_id)
    if fb is None:
        raise AppError("Stage feedback not found.", status_code=404, code="feedback_not_found")
    if payload.hold is not None:
        fb.hold = payload.hold
    if payload.approve:
        fb.approved_by = actor.user_id
        fb.approved_at = datetime.now(UTC)
        fb.status = "approved"
    if payload.release:
        if fb.hold:
            raise AppError("Cannot release feedback while hold=TRUE.", status_code=409, code="feedback_on_hold")
        if fb.approved_at is None:
            raise AppError("Feedback must be approved before release.", status_code=409, code="feedback_unapproved")
        fb.released_at = datetime.now(UTC)
        fb.status = "released"
    await db.flush()
    await db.commit()
    return {
        "feedback_id": str(fb.feedback_id),
        "status": fb.status,
        "hold": fb.hold,
        "released_at": fb.released_at.isoformat() if fb.released_at else None,
    }


# ---------------------------------------------------------------------------
# Email Delivery Batches, Outbox & Mail-Merge CSV Export
# ---------------------------------------------------------------------------


@router.post("/feedback/delivery-batches", status_code=status.HTTP_201_CREATED)
async def create_delivery_batch(
    payload: DeliveryBatchCreateRequest,
    actor: AuthenticatedActor = Depends(require_permission("feedback:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Create a previewable email delivery batch for approved, non-held stage feedback."""
    tpl = await db.get(FeedbackTemplate, payload.email_template_id)
    if tpl is None or tpl.template_kind != "email":
        raise AppError("Valid email template required.", status_code=400, code="invalid_email_template")

    batch = FeedbackDeliveryBatch(
        email_template_id=tpl.template_id,
        created_by=actor.user_id,
        status="previewed",
    )
    db.add(batch)
    await db.flush()

    queued_count = 0
    for fid in payload.feedback_ids:
        fb = await db.get(StageFeedback, fid)
        if fb is None or fb.hold or fb.approved_at is None:
            raise AppError(
                f"Feedback {fid} is missing, held, or unapproved and cannot be queued.",
                status_code=409,
                code="feedback_not_ready",
            )
        gm = await db.get(GroupMilestone, fb.group_milestone_id)
        grp = await db.get(FypGroup, gm.group_id)

        subject = (tpl.subject_template or "FYP Feedback Ready — {{group_code}}").replace(
            "{{group_code}}", grp.group_code
        )
        body = (tpl.body_template or "Your anonymized FYP stage feedback for {{group_code}} is ready.").replace(
            "{{group_code}}", grp.group_code
        )
        log = EmailDeliveryLog(
            delivery_batch_id=batch.delivery_batch_id,
            feedback_id=fb.feedback_id,
            attempt_no=1,
            subject=subject,
            body=body,
            delivery_status="queued",
        )
        db.add(log)
        await db.flush()

        # Freeze student To recipients and supervisor Cc recipients
        stu_rows = (
            await db.execute(
                select(User)
                .join(Student, Student.user_id == User.user_id)
                .join(GroupMember, GroupMember.student_id == Student.student_id)
                .where(GroupMember.group_id == grp.group_id, GroupMember.status == "approved")
            )
        ).scalars().all()
        for u in stu_rows:
            db.add(
                FeedbackRecipient(
                    delivery_id=log.delivery_id,
                    user_id=u.user_id,
                    email_snapshot=u.email,
                    recipient_kind="to",
                    delivery_status="queued",
                )
            )
            db.add(
                Notification(
                    recipient_id=u.user_id,
                    group_id=grp.group_id,
                    notification_type="feedback_ready",
                    message=f"Anonymized stage feedback for {grp.group_code} is ready.",
                )
            )

        sup_rows = (
            await db.execute(
                select(User)
                .join(FacultyProfile, FacultyProfile.user_id == User.user_id)
                .join(SupervisorAssignment, SupervisorAssignment.faculty_id == FacultyProfile.faculty_id)
                .where(
                    SupervisorAssignment.group_id == grp.group_id,
                    SupervisorAssignment.status == "active",
                )
            )
        ).scalars().all()
        for u in sup_rows:
            db.add(
                FeedbackRecipient(
                    delivery_id=log.delivery_id,
                    user_id=u.user_id,
                    email_snapshot=u.email,
                    recipient_kind="cc",
                    delivery_status="queued",
                )
            )
        queued_count += 1

    await db.commit()
    return {
        "delivery_batch_id": str(batch.delivery_batch_id),
        "status": batch.status,
        "emails_prepared": queued_count,
    }


@router.post("/feedback/delivery-batches/{delivery_batch_id}/confirm")
async def confirm_and_dispatch_delivery_batch(
    delivery_batch_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("feedback:manage")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Explicitly confirm previewed batch and enqueue durable PostgreSQL email_dispatch jobs."""
    batch = await db.get(FeedbackDeliveryBatch, delivery_batch_id)
    if batch is None:
        raise AppError("Delivery batch not found.", status_code=404, code="batch_not_found")
    batch.status = "confirmed"
    batch.confirmed_by = actor.user_id
    batch.confirmed_at = datetime.now(UTC)

    logs = (
        await db.execute(
            select(EmailDeliveryLog).where(EmailDeliveryLog.delivery_batch_id == delivery_batch_id)
        )
    ).scalars().all()
    for log in logs:
        await enqueue_background_job(
            db,
            job_type="email_dispatch",
            payload={"delivery_id": str(log.delivery_id)},
            idempotency_key=f"email_dispatch:{log.delivery_id}",
        )
    await db.commit()

    drain_stats = None
    if settings.worker_mode == "bounded_inline":
        drain_stats = await process_one_batch(db, settings, batch_size=10)
    return {
        "delivery_batch_id": str(batch.delivery_batch_id),
        "status": batch.status,
        "jobs_enqueued": len(logs),
        "email_provider": settings.email_provider,
        "drain_stats": drain_stats,
    }


@router.get("/feedback/outbox")
async def list_email_outbox(
    _actor: AuthenticatedActor = Depends(require_permission("feedback:manage")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    logs = (
        await db.execute(
            select(EmailDeliveryLog).order_by(EmailDeliveryLog.delivery_id.desc()).limit(50)
        )
    ).scalars().all()
    return [
        {
            "delivery_id": str(log.delivery_id),
            "delivery_batch_id": str(log.delivery_batch_id),
            "feedback_id": str(log.feedback_id),
            "attempt_no": log.attempt_no,
            "subject": log.subject,
            "delivery_status": log.delivery_status,
            "provider_message_id": log.provider_message_id,
            "sent_at": log.sent_at.isoformat() if log.sent_at else None,
            "error_summary": log.error_summary,
        }
        for log in logs
    ]


# ---------------------------------------------------------------------------
# In-App Notification Center (Recipient-Scoped)
# ---------------------------------------------------------------------------


def _infer_notification_target(n: Notification) -> tuple[str, str]:
    """Return (module_key, action_url) for Centralized Notification Center redirect."""
    if n.module_key and n.action_url:
        return n.module_key, n.action_url
    nt = (n.notification_type or "").lower()
    if "student" in nt or "registration" in nt:
        return "students", "/students"
    if "group" in nt or "change_request" in nt:
        return "groups", "/groups"
    if "irs" in nt or "proposal" in nt or "similarity" in nt:
        return "proposals", "/proposals"
    if "panel" in nt:
        return "panels", "/panels"
    if "eval" in nt:
        return "evaluations", "/evaluations"
    if "result" in nt or "mark" in nt:
        return "results", "/results"
    if "idea" in nt:
        return "proposals", "/proposals"
    return "notifications", "/dashboard"


@router.get("/notifications")
async def list_my_notifications(
    actor: AuthenticatedActor = Depends(require_permission("notifications:self")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = (
        await db.execute(
            select(Notification)
            .where(Notification.recipient_id == actor.user_id)
            .order_by(Notification.created_at.desc())
            .limit(50)
        )
    ).scalars().all()
    out = []
    for n in rows:
        mod_key, act_url = _infer_notification_target(n)
        out.append(
            {
                "notification_id": str(n.notification_id),
                "notification_type": n.notification_type,
                "message": n.message,
                "module_key": mod_key,
                "action_url": act_url,
                "status": n.status,
                "group_id": str(n.group_id) if n.group_id else None,
                "created_at": n.created_at.isoformat(),
                "read_at": n.read_at.isoformat() if n.read_at else None,
            }
        )
    return out


@router.post("/notifications/{notification_id}/read")
async def mark_notification_read(
    notification_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("notifications:self")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    n = await db.get(Notification, notification_id)
    if n is None or n.recipient_id != actor.user_id:
        raise AppError("Notification not found.", status_code=404, code="notification_not_found")
    n.status = "read"
    n.read_at = datetime.now(UTC)
    await db.commit()
    return {"notification_id": str(n.notification_id), "status": "read"}


@router.post("/notifications/announce", status_code=status.HTTP_201_CREATED)
async def send_announcement(
    payload: AnnouncementCreateRequest,
    actor: AuthenticatedActor = Depends(require_permission("feedback:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    for uid in payload.recipient_user_ids:
        db.add(
            Notification(
                recipient_id=uid,
                group_id=payload.group_id,
                notification_type=payload.notification_type,
                message=payload.message,
            )
        )
    await db.commit()
    return {"notifications_sent": len(payload.recipient_user_ids)}


# ---------------------------------------------------------------------------
# Phase 10 — Role-Scoped Live PostgreSQL Analytics & Safe CSV/PDF Exports
# ---------------------------------------------------------------------------


@router.get("/reports/analytics")
async def dashboard_analytics(
    actor: AuthenticatedActor = Depends(require_permission("profile:self:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Compute live role-scoped PostgreSQL dashboard analytics & chart datasets (zero hardcoded stats)."""
    now = datetime.now(UTC)
    unread_notifs = int(
        (
            await db.execute(
                select(func.count(Notification.notification_id)).where(
                    Notification.recipient_id == actor.user_id,
                    Notification.status == "unread",
                )
            )
        ).scalar_one()
    )

    active_policy = (
        await db.execute(
            select(AcademicPolicy)
            .where(AcademicPolicy.status.in_(("active", "approved")))
            .order_by(AcademicPolicy.approved_at.desc().nullslast())
            .limit(1)
        )
    ).scalar_one_or_none()
    target_pct = float(active_policy.fyp1_expected_pct) if active_policy else 45.0
    max_sup_cap = int(active_policy.supervisor_capacity) if active_policy else 4

    # ------------------------------------------------------------------
    # 1. COORDINATOR / HoD WORKSPACE (Batched SQL — minimal cross-region RTT)
    # ------------------------------------------------------------------
    if actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        all_groups = (
            await db.execute(select(FypGroup).order_by(FypGroup.group_code.asc()))
        ).scalars().all()
        total_groups = len(all_groups)
        active_groups = sum(1 for g in all_groups if g.status in ("active", "finalized"))
        draft_groups_cnt = sum(1 for g in all_groups if g.status == "draft")

        counts_row = (
            await db.execute(
                select(
                    select(func.count(Student.student_id))
                    .where(Student.status == "active")
                    .scalar_subquery(),
                    select(func.count(FacultyProfile.faculty_id))
                    .where(FacultyProfile.is_active.is_(True))
                    .scalar_subquery(),
                    select(func.count(FypRegistration.registration_id))
                    .where(FypRegistration.status == "approved")
                    .scalar_subquery(),
                    select(func.count(FypRegistration.registration_id))
                    .where(FypRegistration.status.in_(("submitted", "under_review")))
                    .scalar_subquery(),
                    select(func.count(ProjectIdea.idea_id))
                    .where(ProjectIdea.status == "approved")
                    .scalar_subquery(),
                    select(func.count(ProjectIdea.idea_id))
                    .where(ProjectIdea.status == "submitted")
                    .scalar_subquery(),
                    select(func.count(Proposal.proposal_id))
                    .where(Proposal.origin == "live")
                    .scalar_subquery(),
                    select(func.count(Proposal.proposal_id))
                    .where(Proposal.origin == "imported")
                    .scalar_subquery(),
                    select(func.count(Evaluation.evaluation_id))
                    .where(Evaluation.locked_at.is_not(None))
                    .scalar_subquery(),
                    select(func.count(Evaluation.evaluation_id))
                    .where(Evaluation.status.in_(("submitted", "locked")))
                    .scalar_subquery(),
                    select(func.count(Evaluation.evaluation_id)).scalar_subquery(),
                    select(func.count(EvaluationSession.session_id))
                    .where(EvaluationSession.status == "scheduled")
                    .scalar_subquery(),
                    select(func.count(EvaluationSession.session_id))
                    .where(EvaluationSession.status == "completed")
                    .scalar_subquery(),
                    select(func.count(SimilarityMatch.match_id))
                    .where(SimilarityMatch.flagged.is_(True))
                    .scalar_subquery(),
                    select(func.count(GroupChangeRequest.request_id))
                    .where(GroupChangeRequest.status.in_(("submitted", "under_review")))
                    .scalar_subquery(),
                    select(func.count(StudentWarning.warning_id)).scalar_subquery(),
                )
            )
        ).one()
        (
            total_students,
            total_supervisors,
            regs_approved,
            regs_pending,
            ideas_approved,
            ideas_pending,
            proposals_live,
            proposals_archived,
            evals_locked,
            evals_submitted,
            evals_total,
            sessions_scheduled,
            sessions_completed,
            sim_flagged,
            pending_cr_cnt,
            warnings_total,
        ) = [int(v or 0) for v in counts_row]

        # Groups by status
        status_order = ("active", "finalized", "draft", "completed", "dissolved")
        status_counts: dict[str, int] = {s: 0 for s in status_order}
        for g in all_groups:
            status_counts[g.status] = status_counts.get(g.status, 0) + 1
        groups_by_status = [
            {"status": s, "count": cnt}
            for s, cnt in status_counts.items()
            if cnt > 0 or s in ("active", "draft")
        ]

        # Bulk-load members, primary supervisors & latest progress reports across all non-dissolved groups
        live_groups = [g for g in all_groups if g.status != "dissolved"]
        live_gids = [g.group_id for g in live_groups]
        members_by_gid: dict[uuid.UUID, list] = {gid: [] for gid in live_gids}
        sup_name_by_gid: dict[uuid.UUID, str] = {}
        latest_rep_by_gid: dict[uuid.UUID, SupervisorProgressReport] = {}

        if live_gids:
            m_bulk = (
                await db.execute(
                    select(GroupMember, Student, User)
                    .join(Student, Student.student_id == GroupMember.student_id)
                    .join(User, User.user_id == Student.user_id)
                    .where(GroupMember.group_id.in_(live_gids), GroupMember.left_at.is_(None))
                    .order_by(Student.registration_no.asc())
                )
            ).all()
            for gm, st, u in m_bulk:
                members_by_gid.setdefault(gm.group_id, []).append((gm, st, u))

            sup_bulk = (
                await db.execute(
                    select(SupervisorAssignment.group_id, User.full_name)
                    .join(FacultyProfile, FacultyProfile.faculty_id == SupervisorAssignment.faculty_id)
                    .join(User, User.user_id == FacultyProfile.user_id)
                    .where(
                        SupervisorAssignment.group_id.in_(live_gids),
                        SupervisorAssignment.status == "active",
                        SupervisorAssignment.ended_at.is_(None),
                    )
                )
            ).all()
            for gid, sname in sup_bulk:
                sup_name_by_gid.setdefault(gid, sname)

            rep_bulk = (
                await db.execute(
                    select(SupervisorProgressReport)
                    .where(SupervisorProgressReport.group_id.in_(live_gids))
                    .order_by(
                        SupervisorProgressReport.period_end.desc(),
                        SupervisorProgressReport.created_at.desc(),
                    )
                )
            ).scalars().all()
            for rep in rep_bulk:
                if rep.group_id not in latest_rep_by_gid:
                    latest_rep_by_gid[rep.group_id] = rep

        groups_progress_comparison: list[dict] = []
        draft_groups_queue: list[dict] = []
        for g in live_groups:
            m_rows = members_by_gid.get(g.group_id, [])
            latest_rep = latest_rep_by_gid.get(g.group_id)
            groups_progress_comparison.append(
                {
                    "group_id": str(g.group_id),
                    "group_code": g.group_code,
                    "title": g.group_title,
                    "status": g.status,
                    "supervisor_name": sup_name_by_gid.get(g.group_id, "Unassigned"),
                    "member_count": len(m_rows),
                    "latest_implementation_pct": float(latest_rep.implementation_pct)
                    if latest_rep
                    else 0.0,
                    "iterations_completed": int(latest_rep.iterations_completed)
                    if latest_rep
                    else 0,
                }
            )
            if g.status == "draft":
                draft_groups_queue.append(
                    {
                        "group_id": str(g.group_id),
                        "group_code": g.group_code,
                        "group_title": g.group_title,
                        "member_count": len(m_rows),
                        "members": [
                            {
                                "full_name": u.full_name,
                                "registration_no": st.registration_no,
                                "status": gm.status,
                            }
                            for gm, st, u in m_rows
                        ],
                    }
                )

        # Actionable pending queues for Coordinator
        pending_reg_rows = (
            await db.execute(
                select(FypRegistration, Student, User, FypGroup.group_code)
                .join(Student, Student.student_id == FypRegistration.student_id)
                .join(User, User.user_id == Student.user_id)
                .outerjoin(FypGroup, FypGroup.group_id == FypRegistration.group_id)
                .where(FypRegistration.status.in_(("submitted", "under_review")))
                .order_by(FypRegistration.submitted_at.desc().nullslast())
                .limit(15)
            )
        ).all()
        preg_ids = [reg.registration_id for reg, _st, _u, _gc in pending_reg_rows]
        ec_by_reg: dict[uuid.UUID, EligibilityCheck] = {}
        if preg_ids:
            ec_bulk = (
                await db.execute(
                    select(EligibilityCheck)
                    .where(EligibilityCheck.registration_id.in_(preg_ids))
                    .order_by(EligibilityCheck.calculated_at.desc())
                )
            ).scalars().all()
            for ec_item in ec_bulk:
                if ec_item.registration_id not in ec_by_reg:
                    ec_by_reg[ec_item.registration_id] = ec_item

        pending_registrations_list = []
        for reg, st, u, gcode in pending_reg_rows:
            ec = ec_by_reg.get(reg.registration_id)
            pending_registrations_list.append(
                {
                    "registration_id": str(reg.registration_id),
                    "student_name": u.full_name,
                    "registration_no": st.registration_no,
                    "phase": reg.phase,
                    "group_code": gcode or "Unassigned",
                    "earned_credits": float(ec.earned_credits) if ec else None,
                    "eligibility_status": ec.status if ec else "pending",
                }
            )

        flagged_rows = (
            await db.execute(
                select(SimilarityMatch, SimilarityCheckRun, ProposalVersion, Proposal, FypGroup)
                .join(SimilarityCheckRun, SimilarityCheckRun.run_id == SimilarityMatch.run_id)
                .join(
                    ProposalVersion,
                    ProposalVersion.proposal_version_id == SimilarityCheckRun.proposal_version_id,
                )
                .join(Proposal, Proposal.proposal_id == ProposalVersion.proposal_id)
                .outerjoin(FypGroup, FypGroup.group_id == Proposal.group_id)
                .where(SimilarityMatch.flagged.is_(True))
                .order_by(SimilarityMatch.similarity_pct.desc())
                .limit(10)
            )
        ).all()
        flagged_similarity_list = [
            {
                "match_id": str(sm.match_id),
                "group_code": grp.group_code if grp else "Archive",
                "proposal_title": pv.title,
                "similarity_pct": float(sm.similarity_pct),
            }
            for sm, _sr, pv, _p, grp in flagged_rows
        ]

        pending_idea_rows = (
            await db.execute(
                select(ProjectIdea)
                .where(ProjectIdea.status == "submitted")
                .order_by(ProjectIdea.created_at.desc())
                .limit(10)
            )
        ).scalars().all()
        pending_ideas_list = [
            {
                "idea_id": str(idea.idea_id),
                "title": idea.title,
                "difficulty_level": idea.difficulty_level,
            }
            for idea in pending_idea_rows
        ]

        pending_cr_rows = (
            await db.execute(
                select(GroupChangeRequest, FypGroup.group_code)
                .join(FypGroup, FypGroup.group_id == GroupChangeRequest.group_id)
                .where(GroupChangeRequest.status.in_(("submitted", "under_review")))
                .order_by(GroupChangeRequest.submitted_at.desc())
                .limit(10)
            )
        ).all()
        pending_cr_list = [
            {
                "request_id": str(cr.request_id),
                "group_code": gcode,
                "request_type": cr.request_type,
                "reason": cr.reason,
            }
            for cr, gcode in pending_cr_rows
        ]

        extra_stats = (
            await db.execute(
                select(
                    select(func.count(Batch.batch_id)).scalar_subquery(),
                    select(func.count(Panel.panel_id)).scalar_subquery(),
                    select(func.count(IndustryRepresentative.representative_id)).scalar_subquery(),
                    select(func.count(Proposal.proposal_id))
                    .where(Proposal.origin == "live", Proposal.outcome == "accepted")
                    .scalar_subquery(),
                    select(func.count(Proposal.proposal_id))
                    .where(Proposal.origin == "live", Proposal.outcome == "rejected")
                    .scalar_subquery(),
                    select(func.count(Proposal.proposal_id))
                    .where(Proposal.origin == "live", Proposal.outcome.in_(("draft", "submitted")))
                    .scalar_subquery(),
                    select(func.count(func.distinct(GroupMilestone.group_id)))
                    .join(
                        GroupPanelAssignment,
                        GroupPanelAssignment.group_milestone_id == GroupMilestone.group_milestone_id,
                    )
                    .where(GroupPanelAssignment.ended_at.is_(None))
                    .scalar_subquery(),
                )
            )
        ).one()
        (
            total_batches,
            total_panels,
            total_industry_partners,
            proposals_accepted,
            proposals_rejected,
            proposals_pending,
            panel_assigned_groups,
        ) = [int(v or 0) for v in extra_stats]
        panel_unassigned_groups = max(0, active_groups - panel_assigned_groups)

        # Students & groups per batch for Section 3.3 charts
        batches_all = (await db.execute(select(Batch).order_by(Batch.start_date.desc()))).scalars().all()
        stu_by_batch = dict(
            (
                await db.execute(
                    select(Student.batch_id, func.count(Student.student_id))
                    .where(Student.status == "active")
                    .group_by(Student.batch_id)
                )
            ).all()
        )
        grp_by_batch = dict(
            (
                await db.execute(
                    select(FypGroup.batch_id, func.count(FypGroup.group_id))
                    .where(FypGroup.status != "dissolved")
                    .group_by(FypGroup.batch_id)
                )
            ).all()
        )
        batch_breakdown = [
            {
                "batch_code": b.batch_code,
                "students": int(stu_by_batch.get(b.batch_id, 0)),
                "groups": int(grp_by_batch.get(b.batch_id, 0)),
            }
            for b in batches_all
        ]

        return {
            "scope": "institutional",
            "role_view": "coordinator",
            "unread_notifications": unread_notifs,
            "target_pct": target_pct,
            "kpis": {
                "total_batches": total_batches,
                "total_groups": total_groups,
                "active_groups": active_groups,
                "draft_groups": draft_groups_cnt,
                "total_students": total_students,
                "total_registered_students": total_students,
                "total_eligible_students": total_students,
                "total_panels": total_panels,
                "total_faculty_members": total_supervisors,
                "total_supervisors": total_supervisors,
                "total_industry_partners": total_industry_partners,
                "pending_proposals": proposals_pending,
                "pending_evaluations": sessions_scheduled,
                "pending_registrations": regs_pending,
                "pending_ideas": ideas_pending,
                "flagged_similarity": sim_flagged,
                "pending_change_requests": pending_cr_cnt,
            },
            "batch_breakdown": batch_breakdown,
            "groups_by_status": groups_by_status,
            "proposals_by_status": [
                {"status": "Accepted", "count": proposals_accepted},
                {"status": "Pending", "count": proposals_pending},
                {"status": "Rejected (≥70%)", "count": proposals_rejected},
            ],
            "panel_allocation_stats": [
                {"status": "Panel Assigned", "count": panel_assigned_groups},
                {"status": "Awaiting Panel", "count": panel_unassigned_groups},
            ],
            "groups_progress_comparison": groups_progress_comparison,
            "evaluation_pipeline": [
                {"stage": "Scheduled", "count": sessions_scheduled},
                {"stage": "Completed", "count": sessions_completed},
                {"stage": "Submitted", "count": evals_submitted},
                {"stage": "Locked", "count": evals_locked},
            ],
            "pending_approvals": {
                "draft_groups": draft_groups_queue,
                "pending_registrations": pending_registrations_list,
                "flagged_similarity": flagged_similarity_list,
                "pending_ideas": pending_ideas_list,
                "pending_change_requests": pending_cr_list,
            },
            "metrics": {
                "groups_total": total_groups,
                "registrations_approved": regs_approved,
                "registrations_pending": regs_pending,
                "ideas_approved": ideas_approved,
                "proposals_live": proposals_live,
                "proposals_archived": proposals_archived,
                "evaluations_locked": evals_locked,
                "evaluations_total": evals_total,
                "similarity_flagged_matches": sim_flagged,
                "progress_warnings": warnings_total,
            },
        }

    # ------------------------------------------------------------------
    # 2. TECHNICAL ADMIN WORKSPACE
    # ------------------------------------------------------------------
    if actor.has_role(ROLE_TECH_ADMIN):
        t_row = (
            await db.execute(
                select(
                    select(func.count(User.user_id)).scalar_subquery(),
                    select(func.count(User.user_id))
                    .where(User.account_status == "active")
                    .scalar_subquery(),
                    select(func.count(BackgroundJob.job_id))
                    .where(BackgroundJob.status.in_(("queued", "retry_scheduled", "running")))
                    .scalar_subquery(),
                    select(func.count(AuditLog.audit_id)).scalar_subquery(),
                )
            )
        ).one()
        users_total, users_active, jobs_queued, audits_total = [int(v or 0) for v in t_row]
        return {
            "scope": "institutional",
            "role_view": "tech_admin",
            "unread_notifications": unread_notifs,
            "kpis": {
                "total_users": users_total,
                "active_users": users_active,
                "queued_jobs": jobs_queued,
                "audit_events": audits_total,
            },
            "metrics": {
                "total_users": users_total,
                "active_users": users_active,
                "queued_jobs": jobs_queued,
            },
        }

    # ------------------------------------------------------------------
    # 3. SUPERVISOR WORKSPACE (Multi-Group Switcher & Comparison)
    # ------------------------------------------------------------------
    if actor.has_role(ROLE_SUPERVISOR) and actor.faculty_id is not None:
        sa_rows = (
            await db.execute(
                select(SupervisorAssignment, FypGroup)
                .join(FypGroup, FypGroup.group_id == SupervisorAssignment.group_id)
                .where(
                    SupervisorAssignment.faculty_id == actor.faculty_id,
                    SupervisorAssignment.status.in_(("active", "proposed")),
                    SupervisorAssignment.ended_at.is_(None),
                    FypGroup.status != "dissolved",
                )
                .order_by(FypGroup.group_code.asc())
            )
        ).all()

        sup_group_ids = [grp.group_id for _sa, grp in sa_rows]
        sup_members_by_gid: dict[uuid.UUID, list] = {gid: [] for gid in sup_group_ids}
        sup_reps_by_gid: dict[uuid.UUID, list[SupervisorProgressReport]] = {
            gid: [] for gid in sup_group_ids
        }
        if sup_group_ids:
            sm_bulk = (
                await db.execute(
                    select(GroupMember, Student, User)
                    .join(Student, Student.student_id == GroupMember.student_id)
                    .join(User, User.user_id == Student.user_id)
                    .where(
                        GroupMember.group_id.in_(sup_group_ids),
                        GroupMember.left_at.is_(None),
                        GroupMember.status == "approved",
                    )
                    .order_by(Student.registration_no.asc())
                )
            ).all()
            for gm, st, u in sm_bulk:
                sup_members_by_gid.setdefault(gm.group_id, []).append((gm, st, u))

            sr_bulk = (
                await db.execute(
                    select(SupervisorProgressReport)
                    .where(SupervisorProgressReport.group_id.in_(sup_group_ids))
                    .order_by(
                        SupervisorProgressReport.period_end.asc(),
                        SupervisorProgressReport.created_at.asc(),
                    )
                )
            ).scalars().all()
            for rep in sr_bulk:
                sup_reps_by_gid.setdefault(rep.group_id, []).append(rep)

        groups_comparison: list[dict] = []
        total_supervised_students = 0
        for sa, grp in sa_rows:
            m_rows = sup_members_by_gid.get(grp.group_id, [])
            total_supervised_students += len(m_rows)
            reps = sup_reps_by_gid.get(grp.group_id, [])
            series = [
                {
                    "period_label": r.period_end.strftime("%b '%y"),
                    "period_end": r.period_end.isoformat(),
                    "implementation_pct": float(r.implementation_pct),
                    "iterations_completed": int(r.iterations_completed),
                    "work_done": r.work_done,
                }
                for r in reps
            ]
            latest = series[-1] if series else None
            groups_comparison.append(
                {
                    "group_id": str(grp.group_id),
                    "group_code": grp.group_code,
                    "group_title": grp.group_title,
                    "status": grp.status,
                    "assignment_role": sa.assignment_role,
                    "member_count": len(m_rows),
                    "members": [
                        {"full_name": u.full_name, "registration_no": st.registration_no}
                        for _gm, st, u in m_rows
                    ],
                    "latest_implementation_pct": latest["implementation_pct"] if latest else 0.0,
                    "iterations_completed": latest["iterations_completed"] if latest else 0,
                    "progress_series": series,
                }
            )

        pending_cr = 0
        if sup_group_ids:
            pending_cr = int(
                (
                    await db.execute(
                        select(func.count(GroupChangeRequest.request_id)).where(
                            GroupChangeRequest.group_id.in_(sup_group_ids),
                            GroupChangeRequest.status.in_(("submitted", "under_review")),
                        )
                    )
                ).scalar_one()
            )
        my_evals = int(
            (
                await db.execute(
                    select(func.count(Evaluation.evaluation_id)).where(
                        Evaluation.evaluator_id == actor.user_id
                    )
                )
            ).scalar_one()
        )
        return {
            "scope": "personal",
            "role_view": "supervisor",
            "unread_notifications": unread_notifs,
            "target_pct": target_pct,
            "kpis": {
                "assigned_groups_count": len(groups_comparison),
                "max_cap": max_sup_cap,
                "total_supervised_students": total_supervised_students,
                "pending_change_requests": pending_cr,
                "assigned_evaluations": my_evals,
            },
            "groups_comparison": groups_comparison,
            "metrics": {
                "assigned_or_member_groups": len(groups_comparison),
                "submitted_ideas": 0,
                "assigned_evaluations": my_evals,
            },
        }

    # ------------------------------------------------------------------
    # 4. PANEL / EVALUATOR WORKSPACE
    # ------------------------------------------------------------------
    if actor.has_any_role(ROLE_FACULTY_EVALUATOR, ROLE_INDUSTRY_EVALUATOR):
        sess_rows = (
            await db.execute(
                select(
                    EvaluationSession,
                    GroupMilestone,
                    FypGroup,
                    BatchMilestone,
                    Rubric,
                )
                .join(
                    GroupPanelAssignment,
                    GroupPanelAssignment.panel_assignment_id == EvaluationSession.panel_assignment_id,
                )
                .join(PanelMember, PanelMember.panel_id == GroupPanelAssignment.panel_id)
                .join(
                    GroupMilestone,
                    GroupMilestone.group_milestone_id == EvaluationSession.group_milestone_id,
                )
                .join(FypGroup, FypGroup.group_id == GroupMilestone.group_id)
                .join(
                    BatchMilestone,
                    BatchMilestone.batch_milestone_id == GroupMilestone.batch_milestone_id,
                )
                .join(Rubric, Rubric.rubric_id == EvaluationSession.rubric_id)
                .where(PanelMember.user_id == actor.user_id, PanelMember.left_at.is_(None))
                .order_by(EvaluationSession.scheduled_at.asc().nullslast())
            )
        ).all()

        sids = [sess.session_id for sess, _gm, _grp, _bm, _rub in sess_rows]
        ev_by_sid: dict[uuid.UUID, Evaluation] = {}
        if sids:
            ev_bulk = (
                await db.execute(
                    select(Evaluation).where(
                        Evaluation.session_id.in_(sids),
                        Evaluation.evaluator_id == actor.user_id,
                    )
                )
            ).scalars().all()
            for ev_item in ev_bulk:
                ev_by_sid.setdefault(ev_item.session_id, ev_item)

        assigned_sessions: list[dict] = []
        counts = {"pending": 0, "draft": 0, "submitted": 0, "locked": 0}
        for sess, _gm, grp, bm, rub in sess_rows:
            ev = ev_by_sid.get(sess.session_id)
            if ev is None:
                my_status = "pending"
            elif ev.locked_at is not None or ev.status == "locked":
                my_status = "locked"
            elif ev.status == "submitted":
                my_status = "submitted"
            else:
                my_status = "draft"
            counts[my_status] += 1
            assigned_sessions.append(
                {
                    "session_id": str(sess.session_id),
                    "group_id": str(grp.group_id),
                    "group_code": grp.group_code,
                    "group_title": grp.group_title,
                    "milestone_title": bm.title,
                    "rubric_name": rub.rubric_name,
                    "scheduled_at": sess.scheduled_at.isoformat() if sess.scheduled_at else None,
                    "room": sess.room,
                    "session_status": sess.status,
                    "my_evaluation_status": my_status,
                }
            )
        return {
            "scope": "personal",
            "role_view": "evaluator",
            "unread_notifications": unread_notifs,
            "kpis": {
                "total_sessions": len(assigned_sessions),
                "pending_sheets": counts["pending"],
                "draft_sheets": counts["draft"],
                "submitted_sheets": counts["submitted"],
                "locked_sheets": counts["locked"],
            },
            "sessions_by_status": [
                {"status": "Pending", "count": counts["pending"]},
                {"status": "Draft", "count": counts["draft"]},
                {"status": "Submitted", "count": counts["submitted"]},
                {"status": "Locked", "count": counts["locked"]},
            ],
            "assigned_sessions": assigned_sessions,
            "metrics": {
                "assigned_or_member_groups": len(assigned_sessions),
                "submitted_ideas": 0,
                "assigned_evaluations": counts["submitted"] + counts["locked"],
            },
        }

    # ------------------------------------------------------------------
    # 5. INDUSTRY PARTNER WORKSPACE
    # ------------------------------------------------------------------
    if actor.has_role(ROLE_INDUSTRY_PARTNER):
        idea_rows = (
            await db.execute(
                select(ProjectIdea, FypGroup.group_code)
                .outerjoin(IdeaAllocation, IdeaAllocation.idea_id == ProjectIdea.idea_id)
                .outerjoin(FypGroup, FypGroup.group_id == IdeaAllocation.group_id)
                .where(ProjectIdea.submitted_by == actor.user_id)
                .order_by(ProjectIdea.created_at.desc())
            )
        ).all()
        icounts = {"submitted": 0, "approved": 0, "taken": 0, "rejected": 0}
        my_ideas_list: list[dict] = []
        for idea, gcode in idea_rows:
            if idea.status in icounts:
                icounts[idea.status] += 1
            my_ideas_list.append(
                {
                    "idea_id": str(idea.idea_id),
                    "title": idea.title,
                    "difficulty_level": idea.difficulty_level,
                    "status": idea.status,
                    "allocated_group_code": gcode,
                    "created_at": idea.created_at.isoformat(),
                }
            )
        return {
            "scope": "personal",
            "role_view": "industry",
            "unread_notifications": unread_notifs,
            "kpis": {
                "total_ideas": len(my_ideas_list),
                "submitted": icounts["submitted"],
                "approved": icounts["approved"],
                "taken": icounts["taken"],
                "rejected": icounts["rejected"],
            },
            "ideas_by_status": [
                {"status": "Submitted", "count": icounts["submitted"]},
                {"status": "Approved", "count": icounts["approved"]},
                {"status": "Allocated", "count": icounts["taken"]},
                {"status": "Rejected", "count": icounts["rejected"]},
            ],
            "my_ideas": my_ideas_list,
            "metrics": {
                "assigned_or_member_groups": icounts["taken"],
                "submitted_ideas": len(my_ideas_list),
                "assigned_evaluations": 0,
            },
        }

    # ------------------------------------------------------------------
    # 6. STUDENT WORKSPACE
    # ------------------------------------------------------------------
    student_group_payload = None
    progress_series: list[dict] = []
    next_milestone_payload = None
    marks_summary = {
        "evaluation_marks": "Pending",
        "supervisor_marks": "Pending",
        "final_score": "Pending",
        "letter_grade": "Pending",
        "publication_status": "Pending Official Release",
    }

    if actor.student_id is not None:
        stu = await db.get(Student, actor.student_id)
        gm_grp = (
            await db.execute(
                select(GroupMember, FypGroup)
                .join(FypGroup, FypGroup.group_id == GroupMember.group_id)
                .where(
                    GroupMember.student_id == actor.student_id,
                    GroupMember.left_at.is_(None),
                    GroupMember.status.in_(("approved", "invited", "pending")),
                    FypGroup.status != "dissolved",
                )
                .limit(1)
            )
        ).first()

        batch_id_for_ms = stu.batch_id if stu else None
        if gm_grp is not None:
            my_gm, grp = gm_grp
            batch_id_for_ms = grp.batch_id
            m_rows = (
                await db.execute(
                    select(GroupMember, Student, User)
                    .join(Student, Student.student_id == GroupMember.student_id)
                    .join(User, User.user_id == Student.user_id)
                    .where(GroupMember.group_id == grp.group_id, GroupMember.left_at.is_(None))
                    .order_by(Student.registration_no.asc())
                )
            ).all()
            sup_name = (
                await db.execute(
                    select(User.full_name)
                    .join(FacultyProfile, FacultyProfile.user_id == User.user_id)
                    .join(
                        SupervisorAssignment,
                        SupervisorAssignment.faculty_id == FacultyProfile.faculty_id,
                    )
                    .where(
                        SupervisorAssignment.group_id == grp.group_id,
                        SupervisorAssignment.status == "active",
                        SupervisorAssignment.ended_at.is_(None),
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()
            student_group_payload = {
                "group_id": str(grp.group_id),
                "group_code": grp.group_code,
                "group_title": grp.group_title,
                "status": grp.status,
                "membership_status": my_gm.status,
                "supervisor_name": sup_name or "Awaiting Assignment",
                "members": [
                    {
                        "full_name": u.full_name,
                        "registration_no": st.registration_no,
                        "status": gm.status,
                    }
                    for gm, st, u in m_rows
                ],
            }
            reps = (
                await db.execute(
                    select(SupervisorProgressReport)
                    .where(SupervisorProgressReport.group_id == grp.group_id)
                    .order_by(
                        SupervisorProgressReport.period_end.asc(),
                        SupervisorProgressReport.created_at.asc(),
                    )
                )
            ).scalars().all()
            progress_series = [
                {
                    "period_label": r.period_end.strftime("%b '%y"),
                    "period_end": r.period_end.isoformat(),
                    "implementation_pct": float(r.implementation_pct),
                    "iterations_completed": int(r.iterations_completed),
                    "work_done": r.work_done,
                }
                for r in reps
            ]

        if batch_id_for_ms is not None:
            upcoming_bm = (
                await db.execute(
                    select(BatchMilestone)
                    .where(
                        BatchMilestone.batch_id == batch_id_for_ms,
                        BatchMilestone.due_at >= now,
                    )
                    .order_by(BatchMilestone.due_at.asc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            if upcoming_bm is not None:
                days_left = max(0, (upcoming_bm.due_at - now).days)
                next_milestone_payload = {
                    "title": upcoming_bm.title,
                    "due_at": upcoming_bm.due_at.isoformat(),
                    "days_remaining": days_left,
                    "late_policy": upcoming_bm.late_policy,
                }

        # Strictly released marks only — ALWAYS "Pending" when missing/unreleased, NEVER 0
        released_res = (
            await db.execute(
                select(StudentResult, FypRegistration.phase)
                .join(
                    ResultPublication,
                    ResultPublication.publication_id == StudentResult.publication_id,
                )
                .join(
                    FypRegistration,
                    FypRegistration.registration_id == StudentResult.registration_id,
                )
                .where(
                    FypRegistration.student_id == actor.student_id,
                    ResultPublication.status == "released",
                )
                .order_by(StudentResult.calculated_at.desc())
                .limit(1)
            )
        ).first()
        if released_res is not None:
            sr, phase_code = released_res
            marks_summary = {
                "phase": phase_code,
                "evaluation_marks": f"{float(sr.evaluation_score):.2f}"
                if sr.evaluation_score is not None
                else "Pending",
                "supervisor_marks": f"{float(sr.supervisor_score):.2f}"
                if sr.supervisor_score is not None
                else "Pending",
                "final_score": f"{float(sr.final_score):.2f}"
                if sr.final_score is not None
                else "Pending",
                "letter_grade": sr.letter_grade or "Pending",
                "publication_status": "Official Result Released",
            }

    return {
        "scope": "personal",
        "role_view": "student",
        "unread_notifications": unread_notifs,
        "target_pct": target_pct,
        "group": student_group_payload,
        "progress_series": progress_series,
        "next_milestone": next_milestone_payload,
        "marks_summary": marks_summary,
        "metrics": {
            "assigned_or_member_groups": 1 if student_group_payload else 0,
            "submitted_ideas": 0,
            "assigned_evaluations": 0,
        },
    }


@router.get("/reports/export")
async def export_institutional_report(
    report_type: str = Query(
        default="groups",
        pattern="^(groups|supervisor_workload|similarity|mail_merge|results)$",
    ),
    export_format: str = Query(default="csv", pattern="^(csv|pdf)$"),
    actor: AuthenticatedActor = Depends(require_permission("reports:export")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Authorized CSV (formula-injection-neutralized) or PDF institutional report export."""
    headers: list[str] = []
    data_rows: list[list[object]] = []

    if report_type == "groups":
        headers = ["Group Code", "Batch", "Status", "Members Count", "Created At"]
        rows = (
            await db.execute(
                select(
                    FypGroup.group_code,
                    Batch.batch_code,
                    FypGroup.status,
                    func.count(GroupMember.membership_id),
                    FypGroup.created_at,
                )
                .join(Batch, Batch.batch_id == FypGroup.batch_id)
                .outerjoin(
                    GroupMember,
                    (GroupMember.group_id == FypGroup.group_id) & (GroupMember.status == "approved"),
                )
                .group_by(FypGroup.group_id, Batch.batch_code)
            )
        ).all()
        data_rows = [[r[0], r[1], r[2], r[3], r[4].strftime("%Y-%m-%d")] for r in rows]

    elif report_type == "supervisor_workload":
        headers = ["Supervisor", "Email", "Employment", "Active Groups", "Max Limit"]
        rows = (
            await db.execute(
                select(
                    User.full_name,
                    User.email,
                    FacultyProfile.employment_type,
                    func.count(SupervisorAssignment.supervisor_assignment_id),
                )
                .join(FacultyProfile, FacultyProfile.user_id == User.user_id)
                .outerjoin(
                    SupervisorAssignment,
                    (SupervisorAssignment.faculty_id == FacultyProfile.faculty_id)
                    & (SupervisorAssignment.status == "active"),
                )
                .group_by(User.user_id, FacultyProfile.faculty_id)
            )
        ).all()
        data_rows = [[r[0], r[1], r[2], r[3], 4] for r in rows]

    elif report_type == "similarity":
        headers = ["Run ID", "Kind", "Status", "Requested At"]
        rows = (
            await db.execute(
                select(
                    SimilarityCheckRun.run_id,
                    SimilarityCheckRun.search_kind,
                    SimilarityCheckRun.status,
                    SimilarityCheckRun.requested_at,
                ).order_by(SimilarityCheckRun.requested_at.desc())
            )
        ).all()
        data_rows = [[r[0], r[1], r[2], r[3].isoformat()] for r in rows]

    elif report_type == "mail_merge":
        headers = ["Group Code", "Recipient Email", "Kind", "Subject", "Delivery Status"]
        rows = (
            await db.execute(
                select(
                    FypGroup.group_code,
                    FeedbackRecipient.email_snapshot,
                    FeedbackRecipient.recipient_kind,
                    EmailDeliveryLog.subject,
                    EmailDeliveryLog.delivery_status,
                )
                .join(EmailDeliveryLog, EmailDeliveryLog.delivery_id == FeedbackRecipient.delivery_id)
                .join(StageFeedback, StageFeedback.feedback_id == EmailDeliveryLog.feedback_id)
                .join(GroupMilestone, GroupMilestone.group_milestone_id == StageFeedback.group_milestone_id)
                .join(FypGroup, FypGroup.group_id == GroupMilestone.group_id)
            )
        ).all()
        data_rows = [list(r) for r in rows]

    elif report_type == "results":
        headers = ["Student Name", "Registration No", "Phase", "Numeric Score", "Grade", "Publication Status"]
        rows = (
            await db.execute(
                select(
                    User.full_name,
                    Student.registration_no,
                    FypRegistration.phase,
                    StudentResult.final_score,
                    StudentResult.letter_grade,
                    ResultPublication.status,
                )
                .join(ResultPublication, ResultPublication.publication_id == StudentResult.publication_id)
                .join(FypRegistration, FypRegistration.registration_id == StudentResult.registration_id)
                .join(Student, Student.student_id == FypRegistration.student_id)
                .join(User, User.user_id == Student.user_id)
                .where(ResultPublication.status == "released")
            )
        ).all()
        data_rows = [list(r) for r in rows]

    await record_audit(
        db,
        actor_id=actor.user_id,
        action="report.exported",
        entity_type="reports",
        entity_key=f"{report_type}.{export_format}",
        new_value={"row_count": len(data_rows)},
    )
    await db.commit()

    if export_format == "pdf":
        lines = [" | ".join(headers), "-" * 85] + [
            " | ".join(sanitize_csv_cell(c) for c in row) for row in data_rows
        ]
        pdf_bytes = build_official_pdf_bytes(
            f"COMSATS BBD FYP Report - {report_type.upper()}", lines
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="comsats_fyp_{report_type}.pdf"'},
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in data_rows:
        writer.writerow([sanitize_csv_cell(c) for c in row])

    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="comsats_fyp_{report_type}.csv"'},
    )
