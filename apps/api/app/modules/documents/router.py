"""Phase 6 — Private Document Management, Malware Quarantine, Submissions, Reviews & Turnitin Compliance."""

from __future__ import annotations

import hashlib
import io
import re
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import filetype
from docx import Document as DocxDocument
from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.config import Settings, get_settings
from app.core.deps import (
    AuthenticatedActor,
    assert_group_access,
    get_current_actor,
    get_db,
    require_permission,
)
from app.core.errors import AppError
from app.core.rbac import ROLE_COORDINATOR, ROLE_HOD_COMMITTEE, ROLE_TECH_ADMIN
from app.db.models.m02_academic import AcademicPolicy, Batch
from app.db.models.m03_groups import FypGroup
from app.db.models.m05_milestones import BatchMilestone, GroupMilestone, MilestoneOverride
from app.db.models.m06_documents import (
    ComplianceOverride,
    DocumentComplianceCheck,
    DocumentRequirement,
    DocumentReview,
    DocumentSubmission,
    GroupDocumentChecklist,
    StoredFile,
    SubmissionVersion,
)
from app.integrations.storage import LocalPrivateVaultProvider, get_storage_provider
from app.workers.queue import enqueue_background_job
from app.workers.runner import process_one_batch

router = APIRouter(tags=["Documents & Compliance"])

# Strictly allowed extensions and verified magic-byte MIME types
ALLOWED_EXTENSION_MIMES: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
    },
    ".pptx": {
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/zip",
    },
    ".xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/zip",
    },
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".txt": {"text/plain"},
    ".csv": {"text/plain", "text/csv"},
}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB hard cap
SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _sanitize_filename(name: str) -> str:
    base = Path(name or "document.bin").name
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip("._")
    return (cleaned or "document.bin")[:180]


def _detect_verified_mime(data: bytes, ext: str) -> str:
    """Verify actual binary file signature (magic bytes), never trusting client Content-Type alone."""
    kind = filetype.guess(data)
    if kind is not None:
        return kind.mime
    # Fallback strictly for plain-text / CSV files (which have no binary magic header)
    if ext in {".txt", ".csv"}:
        if b"\x00" in data[:4096]:
            raise AppError(
                "Binary payload rejected for text/CSV extension.",
                status_code=400,
                code="invalid_file_signature",
            )
        return "text/csv" if ext == ".csv" else "text/plain"
    raise AppError(
        "Unable to verify file signature. Unsupported or corrupted file format.",
        status_code=400,
        code="invalid_file_signature",
    )


class RequirementCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    batch_milestone_id: uuid.UUID
    document_type: str = Field(min_length=2, max_length=60)
    title: str = Field(min_length=3, max_length=150)
    required: bool = True
    allowed_media_types: list[str] = Field(min_length=1)
    max_bytes: int = Field(default=15 * 1024 * 1024, gt=0, le=MAX_UPLOAD_BYTES)
    requires_supervisor_approval: bool = False
    requires_turnitin: bool = False


class SubmissionVersionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    group_milestone_id: uuid.UUID
    document_requirement_id: uuid.UUID
    file_id: uuid.UUID


class DocumentReviewCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    review_capacity: str = Field(pattern="^(supervisor|coordinator|committee)$")
    review_status: str = Field(pattern="^(pending|approved|changes_requested|rejected)$")
    comments: str | None = Field(default=None, max_length=4000)


class ComplianceCheckCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    check_type: str = Field(pattern="^(turnitin|handbook)$")
    check_code: str = Field(min_length=2, max_length=60)
    result_status: str | None = Field(default=None, pattern="^(pass|fail|overridden)$")
    similarity_pct: Decimal | None = Field(default=None, ge=0, le=100)
    limit_pct: Decimal | None = Field(default=None, ge=0, le=100)
    evidence_file_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=2000)


class ComplianceOverrideRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=5, max_length=2000)


async def _assert_file_download_authorized(
    db: AsyncSession, actor: AuthenticatedActor, sf: StoredFile
) -> None:
    """Resource-level ABAC check before permitting download or issuing a signed URL."""
    if actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        return
    if actor.has_role(ROLE_TECH_ADMIN) and sf.uploaded_by != actor.user_id:
        raise AppError(
            "Technical Administrator cannot access private academic document contents.",
            status_code=403,
            code="file_access_denied",
        )
    if sf.uploaded_by == actor.user_id:
        return

    # Check if file belongs to a submission version of a group the actor can access
    gm_rows = (
        await db.execute(
            select(GroupMilestone.group_id)
            .join(
                GroupDocumentChecklist,
                GroupDocumentChecklist.group_milestone_id == GroupMilestone.group_milestone_id,
            )
            .join(
                DocumentSubmission,
                DocumentSubmission.checklist_id == GroupDocumentChecklist.checklist_id,
            )
            .join(
                SubmissionVersion,
                SubmissionVersion.submission_id == DocumentSubmission.submission_id,
            )
            .where(SubmissionVersion.file_id == sf.file_id)
        )
    ).scalars().all()
    for gid in gm_rows:
        try:
            await assert_group_access(db, actor, gid, allow_evaluators=True)
            return
        except AppError:
            continue

    # Check released stage feedback artifacts
    from app.db.models.m10_feedback_audit import StageFeedback

    fb_groups = (
        await db.execute(
            select(GroupMilestone.group_id, StageFeedback.released_at)
            .join(StageFeedback, StageFeedback.group_milestone_id == GroupMilestone.group_milestone_id)
            .where(
                (StageFeedback.word_file_id == sf.file_id)
                | (StageFeedback.pdf_file_id == sf.file_id)
            )
        )
    ).all()
    for gid, released_at in fb_groups:
        if released_at is not None:
            try:
                await assert_group_access(db, actor, gid, allow_evaluators=False)
                return
            except AppError:
                continue

    raise AppError(
        "You are not authorized to access this private file.",
        status_code=403,
        code="file_access_denied",
    )


# ---------------------------------------------------------------------------
# Private File Upload, Quarantine, Malware Scan & Short-Lived Download
# ---------------------------------------------------------------------------


@router.post("/files/upload", status_code=status.HTTP_201_CREATED)
async def upload_private_file(
    request: Request,
    file: UploadFile = File(...),
    auto_scan: bool = Form(default=True),
    actor: AuthenticatedActor = Depends(require_permission("files:upload")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Upload a private file into quarantine, verify magic bytes/SHA-256, and queue malware scan."""
    raw_name = file.filename or "upload.bin"
    ext = Path(raw_name).suffix.lower()
    if ext not in ALLOWED_EXTENSION_MIMES:
        raise AppError(
            f"File extension '{ext}' is not permitted.",
            status_code=400,
            code="disallowed_extension",
        )

    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if not data:
        raise AppError("Uploaded file is empty.", status_code=400, code="empty_file")
    if len(data) > MAX_UPLOAD_BYTES:
        raise AppError(
            f"File exceeds maximum size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
            status_code=413,
            code="file_too_large",
        )

    verified_mime = _detect_verified_mime(data, ext)
    if verified_mime not in ALLOWED_EXTENSION_MIMES[ext]:
        raise AppError(
            f"File signature '{verified_mime}' does not match extension '{ext}'.",
            status_code=400,
            code="mime_extension_mismatch",
        )

    safe_name = _sanitize_filename(raw_name)
    file_id = uuid.uuid4()
    quarantine_key = f"quarantine/{actor.user_id}/{file_id}{ext}"
    clean_key = f"clean/{actor.user_id}/{file_id}{ext}"

    storage = get_storage_provider(settings)
    ref = storage.put_bytes(quarantine_key, data, verified_mime)

    sf = StoredFile(
        file_id=file_id,
        storage_key=clean_key,
        quarantine_key=quarantine_key,
        original_name=safe_name,
        media_type=verified_mime,
        size_bytes=ref.size_bytes,
        sha256=ref.sha256,
        uploaded_by=actor.user_id,
        scan_status="pending",
        storage_provider=ref.provider,
        storage_bucket=ref.bucket,
    )
    db.add(sf)
    await db.flush()

    job = await enqueue_background_job(
        db,
        job_type="malware_scan",
        payload={"file_id": str(sf.file_id)},
        idempotency_key=f"malware_scan:{sf.file_id}",
        max_attempts=3,
    )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="file.uploaded_quarantined",
        entity_type="stored_files",
        entity_key=str(sf.file_id),
        new_value={
            "original_name": safe_name,
            "media_type": verified_mime,
            "size_bytes": ref.size_bytes,
            "sha256": ref.sha256,
            "scan_status": "pending",
        },
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()

    # In bounded_inline demo/test mode, optionally drain this scan immediately (never bypassing ClamAV!)
    if auto_scan and settings.worker_mode == "bounded_inline":
        await process_one_batch(db, settings, batch_size=3)
        await db.refresh(sf)

    return {
        "file_id": str(sf.file_id),
        "original_name": sf.original_name,
        "media_type": sf.media_type,
        "size_bytes": sf.size_bytes,
        "sha256": sf.sha256,
        "scan_status": sf.scan_status,
        "scanner_engine": sf.scanner_engine,
        "quarantine_reason": sf.quarantine_reason,
        "scan_job_id": str(job.job_id),
    }


@router.get("/files")
async def list_files(
    actor: AuthenticatedActor = Depends(require_permission("files:download")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    stmt = select(StoredFile).order_by(StoredFile.created_at.desc()).limit(100)
    if not actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        stmt = stmt.where(StoredFile.uploaded_by == actor.user_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "file_id": str(sf.file_id),
            "original_name": sf.original_name,
            "media_type": sf.media_type,
            "size_bytes": sf.size_bytes,
            "sha256": sf.sha256,
            "scan_status": sf.scan_status,
            "scanner_engine": sf.scanner_engine,
            "quarantine_reason": sf.quarantine_reason,
            "storage_provider": sf.storage_provider,
            "created_at": sf.created_at.isoformat(),
        }
        for sf in rows
    ]


@router.post("/files/{file_id}/download-link")
async def issue_download_link(
    file_id: uuid.UUID,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("files:download")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Issue short-lived authorized download URL; STRICTLY blocks unscanned/infected/failed files."""
    sf = await db.get(StoredFile, file_id)
    if sf is None:
        raise AppError("File not found.", status_code=404, code="file_not_found")
    await _assert_file_download_authorized(db, actor, sf)

    if sf.scan_status != "clean":
        raise AppError(
            f"Download blocked: file is quarantined (scan_status='{sf.scan_status}'). "
            f"{sf.quarantine_reason or 'Malware scan has not verified this file as clean.'}",
            status_code=409,
            code="file_quarantined",
        )

    storage = get_storage_provider(settings)
    ttl = settings.storage_presigned_ttl_seconds
    presigned = storage.generate_presigned_download_url(
        sf.storage_key, filename=sf.original_name, ttl_seconds=ttl
    )
    if presigned:
        download_url = presigned
    elif isinstance(storage, LocalPrivateVaultProvider):
        sig, exp = storage.sign_download_token(str(sf.file_id), ttl)
        download_url = f"/api/v1/files/{sf.file_id}/content?exp={exp}&sig={sig}"
    else:
        raise AppError("Storage download URL generation failed.", status_code=500, code="storage_error")

    await record_audit(
        db,
        actor_id=actor.user_id,
        action="file.download_authorized",
        entity_type="stored_files",
        entity_key=str(sf.file_id),
        new_value={"ttl_seconds": ttl, "original_name": sf.original_name},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {
        "file_id": str(sf.file_id),
        "original_name": sf.original_name,
        "media_type": sf.media_type,
        "download_url": download_url,
        "expires_in_seconds": ttl,
    }


@router.get("/files/{file_id}/content")
async def download_local_vault_content(
    file_id: uuid.UUID,
    exp: int = Query(...),
    sig: str = Query(...),
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Serve verified clean file from local private vault using HMAC-signed short-lived token + ABAC."""
    sf = await db.get(StoredFile, file_id)
    if sf is None:
        raise AppError("File not found.", status_code=404, code="file_not_found")
    await _assert_file_download_authorized(db, actor, sf)
    if sf.scan_status != "clean":
        raise AppError("File is quarantined and cannot be downloaded.", status_code=409, code="file_quarantined")

    storage = get_storage_provider(settings)
    if not isinstance(storage, LocalPrivateVaultProvider) or not storage.verify_download_token(
        str(sf.file_id), exp, sig
    ):
        raise AppError("Download token is invalid or expired.", status_code=403, code="invalid_download_token")

    data = storage.get_bytes(sf.storage_key)
    return Response(
        content=data,
        media_type=sf.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{sf.original_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


# ---------------------------------------------------------------------------
# Document Requirements, Checklists, Immutable Submissions & Reviews
# ---------------------------------------------------------------------------


@router.get("/document-requirements")
async def list_document_requirements(
    batch_milestone_id: uuid.UUID | None = None,
    _actor: AuthenticatedActor = Depends(require_permission("milestones:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    stmt = select(DocumentRequirement)
    if batch_milestone_id:
        stmt = stmt.where(DocumentRequirement.batch_milestone_id == batch_milestone_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "document_requirement_id": str(r.document_requirement_id),
            "batch_milestone_id": str(r.batch_milestone_id),
            "document_type": r.document_type,
            "title": r.title,
            "required": r.required,
            "allowed_media_types": r.allowed_media_types,
            "max_bytes": r.max_bytes,
            "requires_supervisor_approval": r.requires_supervisor_approval,
            "requires_turnitin": r.requires_turnitin,
        }
        for r in rows
    ]


@router.post("/document-requirements", status_code=status.HTTP_201_CREATED)
async def create_document_requirement(
    payload: RequirementCreateRequest,
    actor: AuthenticatedActor = Depends(require_permission("milestones:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    req = DocumentRequirement(**payload.model_dump())
    db.add(req)
    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="document_requirement.created",
        entity_type="document_requirements",
        entity_key=str(req.document_requirement_id),
        new_value={"document_type": req.document_type, "title": req.title},
    )
    await db.commit()
    return {"document_requirement_id": str(req.document_requirement_id), "title": req.title}


@router.get("/groups/{group_id}/submissions")
async def list_group_submissions(
    group_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("milestones:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    await assert_group_access(db, actor, group_id, allow_evaluators=True)
    rows = (
        await db.execute(
            select(
                SubmissionVersion,
                DocumentSubmission,
                GroupDocumentChecklist,
                DocumentRequirement,
                StoredFile,
                GroupMilestone,
            )
            .join(DocumentSubmission, DocumentSubmission.submission_id == SubmissionVersion.submission_id)
            .join(
                GroupDocumentChecklist,
                GroupDocumentChecklist.checklist_id == DocumentSubmission.checklist_id,
            )
            .join(
                DocumentRequirement,
                DocumentRequirement.document_requirement_id == GroupDocumentChecklist.document_requirement_id,
            )
            .join(StoredFile, StoredFile.file_id == SubmissionVersion.file_id)
            .join(
                GroupMilestone,
                GroupMilestone.group_milestone_id == GroupDocumentChecklist.group_milestone_id,
            )
            .where(GroupMilestone.group_id == group_id)
            .order_by(SubmissionVersion.submitted_at.desc())
        )
    ).all()

    out = []
    for sv, _ds, chk, req, sf, gm in rows:
        checks = (
            await db.execute(
                select(DocumentComplianceCheck).where(
                    DocumentComplianceCheck.submission_version_id == sv.submission_version_id
                )
            )
        ).scalars().all()
        reviews = (
            await db.execute(
                select(DocumentReview).where(
                    DocumentReview.submission_version_id == sv.submission_version_id
                )
            )
        ).scalars().all()
        out.append(
            {
                "submission_version_id": str(sv.submission_version_id),
                "group_milestone_id": str(gm.group_milestone_id),
                "document_type": req.document_type,
                "requirement_title": req.title,
                "version_no": sv.version_no,
                "status": sv.status,
                "checklist_status": chk.status,
                "is_late": sv.is_late,
                "effective_due_at": sv.effective_due_at.isoformat(),
                "submitted_at": sv.submitted_at.isoformat(),
                "file": {
                    "file_id": str(sf.file_id),
                    "original_name": sf.original_name,
                    "media_type": sf.media_type,
                    "size_bytes": sf.size_bytes,
                    "scan_status": sf.scan_status,
                },
                "compliance_checks": [
                    {
                        "compliance_id": str(c.compliance_id),
                        "check_type": c.check_type,
                        "check_code": c.check_code,
                        "result_status": c.result_status,
                        "similarity_pct": float(c.similarity_pct) if c.similarity_pct is not None else None,
                        "limit_pct": float(c.limit_pct) if c.limit_pct is not None else None,
                    }
                    for c in checks
                ],
                "reviews": [
                    {
                        "review_id": str(rv.review_id),
                        "review_capacity": rv.review_capacity,
                        "review_status": rv.review_status,
                        "comments": rv.comments,
                        "reviewed_at": rv.reviewed_at.isoformat(),
                    }
                    for rv in reviews
                ],
            }
        )
    return out


@router.post("/submissions", status_code=status.HTTP_201_CREATED)
async def create_submission_version(
    payload: SubmissionVersionCreateRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("documents:submit")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Create an immutable versioned document submission with effective due-date snapshot & late tag."""
    gm = await db.get(GroupMilestone, payload.group_milestone_id)
    if gm is None:
        raise AppError("Group milestone not found.", status_code=404, code="group_milestone_not_found")
    await assert_group_access(db, actor, gm.group_id, allow_evaluators=False)

    req = await db.get(DocumentRequirement, payload.document_requirement_id)
    if req is None or req.batch_milestone_id != gm.batch_milestone_id:
        raise AppError("Document requirement does not belong to this milestone.", status_code=400, code="requirement_mismatch")

    sf = await db.get(StoredFile, payload.file_id)
    if sf is None:
        raise AppError("Stored file not found.", status_code=404, code="file_not_found")
    if sf.size_bytes > req.max_bytes:
        raise AppError("File exceeds requirement size limit.", status_code=400, code="file_exceeds_limit")
    if req.allowed_media_types and sf.media_type not in req.allowed_media_types:
        raise AppError(
            f"Media type '{sf.media_type}' is not allowed for this requirement.",
            status_code=400,
            code="disallowed_media_type",
        )
    if sf.scan_status == "infected":
        raise AppError("Infected file cannot be submitted.", status_code=409, code="infected_file_blocked")

    # Resolve effective due date (active deadline override takes precedence over batch milestone)
    bm = await db.get(BatchMilestone, gm.batch_milestone_id)
    assert bm is not None
    override = (
        await db.execute(
            select(MilestoneOverride)
            .where(MilestoneOverride.group_milestone_id == gm.group_milestone_id)
            .order_by(MilestoneOverride.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    effective_due = override.revised_due_at if override else bm.due_at
    now = datetime.now(UTC)

    # Ensure checklist & container exist
    chk = (
        await db.execute(
            select(GroupDocumentChecklist).where(
                GroupDocumentChecklist.group_milestone_id == gm.group_milestone_id,
                GroupDocumentChecklist.document_requirement_id == req.document_requirement_id,
            )
        )
    ).scalar_one_or_none()
    if chk is None:
        chk = GroupDocumentChecklist(
            group_milestone_id=gm.group_milestone_id,
            document_requirement_id=req.document_requirement_id,
            status="received",
            received_at=now,
        )
        db.add(chk)
        await db.flush()
    else:
        chk.status = "received"
        chk.received_at = now

    ds = (
        await db.execute(
            select(DocumentSubmission).where(DocumentSubmission.checklist_id == chk.checklist_id)
        )
    ).scalar_one_or_none()
    if ds is None:
        ds = DocumentSubmission(checklist_id=chk.checklist_id)
        db.add(ds)
        await db.flush()

    max_ver = (
        await db.execute(
            select(func.coalesce(func.max(SubmissionVersion.version_no), 0)).where(
                SubmissionVersion.submission_id == ds.submission_id
            )
        )
    ).scalar_one()

    sv = SubmissionVersion(
        submission_id=ds.submission_id,
        file_id=sf.file_id,
        version_no=int(max_ver) + 1,
        submitted_by=actor.user_id,
        submitted_at=now,
        effective_due_at=effective_due,
        is_late=now > effective_due,
        status="uploaded",
    )
    db.add(sv)
    await db.flush()

    await record_audit(
        db,
        actor_id=actor.user_id,
        action="submission_version.created",
        entity_type="submission_versions",
        entity_key=str(sv.submission_version_id),
        new_value={
            "group_id": str(gm.group_id),
            "version_no": sv.version_no,
            "is_late": sv.is_late,
            "file_id": str(sf.file_id),
        },
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {
        "submission_version_id": str(sv.submission_version_id),
        "version_no": sv.version_no,
        "effective_due_at": sv.effective_due_at.isoformat(),
        "is_late": sv.is_late,
        "status": sv.status,
    }


@router.post("/submissions/{submission_version_id}/reviews", status_code=status.HTTP_201_CREATED)
async def create_document_review(
    submission_version_id: uuid.UUID,
    payload: DocumentReviewCreateRequest,
    actor: AuthenticatedActor = Depends(require_permission("documents:review")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    sv = await db.get(SubmissionVersion, submission_version_id)
    if sv is None:
        raise AppError("Submission version not found.", status_code=404, code="submission_not_found")

    # Resource-level check on owning group
    ds = await db.get(DocumentSubmission, sv.submission_id)
    chk = await db.get(GroupDocumentChecklist, ds.checklist_id)
    gm = await db.get(GroupMilestone, chk.group_milestone_id)
    await assert_group_access(db, actor, gm.group_id, allow_evaluators=True)

    rev = DocumentReview(
        submission_version_id=submission_version_id,
        reviewer_id=actor.user_id,
        review_capacity=payload.review_capacity,
        review_status=payload.review_status,
        comments=payload.comments,
    )
    db.add(rev)
    if payload.review_status == "approved":
        sv.status = "accepted"
        chk.status = "accepted"
        chk.verified_by = actor.user_id
        chk.verified_at = datetime.now(UTC)
    elif payload.review_status == "changes_requested":
        sv.status = "under_review"
    else:
        sv.status = "rejected"
        chk.status = "rejected"

    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="document_review.created",
        entity_type="document_reviews",
        entity_key=str(rev.review_id),
        new_value={"review_status": payload.review_status, "capacity": payload.review_capacity},
    )
    await db.commit()
    return {"review_id": str(rev.review_id), "review_status": rev.review_status}


# ---------------------------------------------------------------------------
# Official Turnitin Compliance Gate (>17% Failure) & Coordinator Override
# ---------------------------------------------------------------------------


@router.post("/submissions/{submission_version_id}/compliance", status_code=status.HTTP_201_CREATED)
async def record_compliance_check(
    submission_version_id: uuid.UUID,
    payload: ComplianceCheckCreateRequest,
    actor: AuthenticatedActor = Depends(require_permission("compliance:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Record official Turnitin (>17% fails, 17.00% passes per Handbook §5.2) or handbook check."""
    sv = await db.get(SubmissionVersion, submission_version_id)
    if sv is None:
        raise AppError("Submission version not found.", status_code=404, code="submission_not_found")
    ds = await db.get(DocumentSubmission, sv.submission_id)
    chk = await db.get(GroupDocumentChecklist, ds.checklist_id)
    gm = await db.get(GroupMilestone, chk.group_milestone_id)
    await assert_group_access(db, actor, gm.group_id, allow_evaluators=False)

    # Resolve Turnitin limit from batch's pinned academic policy (official handbook: 17.00%)
    grp = await db.get(FypGroup, gm.group_id)
    batch = await db.get(Batch, grp.batch_id)
    policy = await db.get(AcademicPolicy, batch.policy_id)

    limit_pct = payload.limit_pct
    result_status = payload.result_status

    if payload.check_type == "turnitin":
        if payload.similarity_pct is None:
            raise AppError("Turnitin check requires similarity_pct.", status_code=400, code="turnitin_score_required")
        if limit_pct is None:
            limit_pct = policy.turnitin_limit_pct if policy else Decimal("17.00")
        # Strict handbook rule: <= 17.00% pass, > 17.00% fail
        computed_status = "fail" if payload.similarity_pct > limit_pct else "pass"
        result_status = computed_status
    elif result_status is None:
        raise AppError("result_status is required for non-Turnitin compliance checks.", status_code=400, code="result_status_required")

    cc = DocumentComplianceCheck(
        submission_version_id=submission_version_id,
        check_type=payload.check_type,
        check_code=payload.check_code,
        result_status=result_status,
        similarity_pct=payload.similarity_pct,
        limit_pct=limit_pct,
        evidence_file_id=payload.evidence_file_id,
        checked_by=actor.user_id,
        notes=payload.notes,
    )
    db.add(cc)
    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="compliance_check.recorded",
        entity_type="document_compliance_checks",
        entity_key=str(cc.compliance_id),
        new_value={
            "check_type": cc.check_type,
            "result_status": cc.result_status,
            "similarity_pct": float(cc.similarity_pct) if cc.similarity_pct is not None else None,
            "limit_pct": float(cc.limit_pct) if cc.limit_pct is not None else None,
        },
    )
    await db.commit()
    return {
        "compliance_id": str(cc.compliance_id),
        "check_type": cc.check_type,
        "result_status": cc.result_status,
        "similarity_pct": float(cc.similarity_pct) if cc.similarity_pct is not None else None,
        "limit_pct": float(cc.limit_pct) if cc.limit_pct is not None else None,
    }


@router.post("/compliance/{compliance_id}/override", status_code=status.HTTP_201_CREATED)
async def override_compliance_failure(
    compliance_id: uuid.UUID,
    payload: ComplianceOverrideRequest,
    actor: AuthenticatedActor = Depends(require_permission("compliance:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if not actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        raise AppError("Only the FYP Coordinator or HoD may override compliance failures.", status_code=403, code="forbidden")
    cc = await db.get(DocumentComplianceCheck, compliance_id)
    if cc is None:
        raise AppError("Compliance check not found.", status_code=404, code="compliance_not_found")
    ov = ComplianceOverride(
        compliance_id=compliance_id,
        approved_by=actor.user_id,
        reason=payload.reason,
    )
    db.add(ov)
    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="compliance_override.approved",
        entity_type="compliance_overrides",
        entity_key=str(ov.override_id),
        new_value={"compliance_id": str(compliance_id)},
        reason=payload.reason,
    )
    await db.commit()
    return {"override_id": str(ov.override_id), "compliance_id": str(compliance_id)}


# ---------------------------------------------------------------------------
# Official Document Generators (Safe Server-Side DOCX & PDF)
# ---------------------------------------------------------------------------


def build_official_docx_bytes(title: str, metadata: dict[str, str], sections: list[tuple[str, str]]) -> bytes:
    """Generate a clean, macro-free official .docx artifact."""
    doc = DocxDocument()
    doc.add_heading(title, level=1)
    table = doc.add_table(rows=len(metadata), cols=2)
    for idx, (k, v) in enumerate(metadata.items()):
        table.cell(idx, 0).text = str(k)
        table.cell(idx, 1).text = str(v)
    for heading, body in sections:
        doc.add_heading(heading, level=2)
        doc.add_paragraph(body)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_official_pdf_bytes(title: str, lines: list[str]) -> bytes:
    """Generate a safe server-side PDF artifact using ReportLab."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    y = height - 56
    c.setFont("Helvetica-Bold", 14)
    c.drawString(48, y, title[:90])
    y -= 24
    c.setFont("Helvetica", 10)
    for line in lines:
        for chunk_start in range(0, max(1, len(line)), 92):
            if y < 56:
                c.showPage()
                c.setFont("Helvetica", 10)
                y = height - 56
            c.drawString(48, y, line[chunk_start : chunk_start + 92])
            y -= 15
    c.save()
    return buf.getvalue()


def hash_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
