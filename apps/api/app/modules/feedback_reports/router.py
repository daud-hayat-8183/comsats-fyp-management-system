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
from app.core.rbac import ROLE_COORDINATOR, ROLE_HOD_COMMITTEE
from app.db.models.m01_identity import FacultyProfile, User
from app.db.models.m02_academic import Batch, FypRegistration, Student
from app.db.models.m03_groups import FypGroup, GroupMember, SupervisorAssignment
from app.db.models.m04_proposals import ProjectIdea, Proposal
from app.db.models.m05_milestones import (
    EvaluationSession,
    GroupMilestone,
    StageDecision,
)
from app.db.models.m06_documents import ReviewComment, StoredFile
from app.db.models.m07_grading import Evaluation, ResultPublication, StudentResult
from app.db.models.m08_progress import StudentWarning
from app.db.models.m09_similarity import SimilarityCheckRun, SimilarityMatch
from app.db.models.m10_feedback_audit import (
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
    return [
        {
            "notification_id": str(n.notification_id),
            "notification_type": n.notification_type,
            "message": n.message,
            "status": n.status,
            "group_id": str(n.group_id) if n.group_id else None,
            "created_at": n.created_at.isoformat(),
            "read_at": n.read_at.isoformat() if n.read_at else None,
        }
        for n in rows
    ]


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
    """Compute live role-scoped PostgreSQL dashboard analytics (zero hardcoded stats)."""
    unread_notifs = (
        await db.execute(
            select(func.count(Notification.notification_id)).where(
                Notification.recipient_id == actor.user_id,
                Notification.status == "unread",
            )
        )
    ).scalar_one()

    if actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        groups_total = (await db.execute(select(func.count(FypGroup.group_id)))).scalar_one()
        regs_approved = (
            await db.execute(
                select(func.count(FypRegistration.registration_id)).where(
                    FypRegistration.status == "approved"
                )
            )
        ).scalar_one()
        regs_pending = (
            await db.execute(
                select(func.count(FypRegistration.registration_id)).where(
                    FypRegistration.status.in_(("submitted", "under_review"))
                )
            )
        ).scalar_one()
        ideas_approved = (
            await db.execute(
                select(func.count(ProjectIdea.idea_id)).where(ProjectIdea.status == "approved")
            )
        ).scalar_one()
        proposals_live = (
            await db.execute(
                select(func.count(Proposal.proposal_id)).where(Proposal.origin == "live")
            )
        ).scalar_one()
        proposals_archived = (
            await db.execute(
                select(func.count(Proposal.proposal_id)).where(Proposal.origin == "imported")
            )
        ).scalar_one()
        evals_locked = (
            await db.execute(
                select(func.count(Evaluation.evaluation_id)).where(Evaluation.locked_at.is_not(None))
            )
        ).scalar_one()
        evals_total = (await db.execute(select(func.count(Evaluation.evaluation_id)))).scalar_one()
        sim_flagged = (
            await db.execute(
                select(func.count(SimilarityMatch.match_id)).where(SimilarityMatch.flagged.is_(True))
            )
        ).scalar_one()
        warnings_total = (
            await db.execute(select(func.count(StudentWarning.warning_id)))
        ).scalar_one()
        return {
            "scope": "institutional",
            "unread_notifications": int(unread_notifs),
            "metrics": {
                "groups_total": int(groups_total),
                "registrations_approved": int(regs_approved),
                "registrations_pending": int(regs_pending),
                "ideas_approved": int(ideas_approved),
                "proposals_live": int(proposals_live),
                "proposals_archived": int(proposals_archived),
                "evaluations_locked": int(evals_locked),
                "evaluations_total": int(evals_total),
                "similarity_flagged_matches": int(sim_flagged),
                "progress_warnings": int(warnings_total),
            },
        }

    # Scoped metrics for student / supervisor / evaluator / industry / tech admin
    my_groups = 0
    if actor.student_id is not None:
        my_groups = (
            await db.execute(
                select(func.count(GroupMember.membership_id)).where(
                    GroupMember.student_id == actor.student_id,
                    GroupMember.status == "approved",
                )
            )
        ).scalar_one()
    elif actor.faculty_id is not None:
        my_groups = (
            await db.execute(
                select(func.count(SupervisorAssignment.supervisor_assignment_id)).where(
                    SupervisorAssignment.faculty_id == actor.faculty_id,
                    SupervisorAssignment.status == "active",
                )
            )
        ).scalar_one()

    my_ideas = (
        await db.execute(
            select(func.count(ProjectIdea.idea_id)).where(ProjectIdea.submitted_by == actor.user_id)
        )
    ).scalar_one()
    my_evals = (
        await db.execute(
            select(func.count(Evaluation.evaluation_id)).where(
                Evaluation.evaluator_id == actor.user_id
            )
        )
    ).scalar_one()
    return {
        "scope": "personal",
        "unread_notifications": int(unread_notifs),
        "metrics": {
            "assigned_or_member_groups": int(my_groups),
            "submitted_ideas": int(my_ideas),
            "assigned_evaluations": int(my_evals),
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
