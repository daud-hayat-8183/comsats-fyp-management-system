"""Domain M06 — Documents, Compliance & Revision (11 ERD V4 entities)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.common import (
    CHECKLIST_STATUSES,
    COMMENT_TYPES,
    COMPLIANCE_CHECK_TYPES,
    COMPLIANCE_RESULT_STATUSES,
    REVIEW_CAPACITIES,
    REVIEW_STATUSES,
    REVISION_VERIFICATION_STATUSES,
    SCAN_STATUSES,
    STORAGE_PROVIDERS,
    SUBMISSION_VERSION_STATUSES,
    CreatedAtCol,
    TimestampNullable,
    UUIDPk,
    in_list_sql,
)


class StoredFile(Base):
    """Private S3-compatible object storage metadata with malware quarantine (M06; SCR-06)."""

    __tablename__ = "stored_files"
    __table_args__ = (
        CheckConstraint("size_bytes > 0", name="file_size_positive"),
        CheckConstraint(in_list_sql("scan_status", SCAN_STATUSES), name="scan_status_valid"),
        CheckConstraint(
            in_list_sql("storage_provider", STORAGE_PROVIDERS), name="storage_provider_valid"
        ),
        CheckConstraint("char_length(sha256) = 64", name="sha256_hex_length"),
        Index("ix_stored_files_uploaded_by", "uploaded_by"),
        Index("ix_stored_files_scan_status", "scan_status"),
    )

    file_id: Mapped[UUIDPk]
    storage_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    media_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    scan_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    created_at: Mapped[CreatedAtCol]
    # Physical additions for provider-agnostic private storage & malware quarantine (SCR-06)
    storage_provider: Mapped[str] = mapped_column(String(30), nullable=False, default="neon_s3")
    storage_bucket: Mapped[str] = mapped_column(String(120), nullable=False)
    quarantine_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    scanner_engine: Mapped[str | None] = mapped_column(String(60), nullable=True)
    scanned_at: Mapped[TimestampNullable]
    quarantine_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class DocumentRequirement(Base):
    """Required artifact definitions, allowed MIME types, and size limits per batch milestone (M06)."""

    __tablename__ = "document_requirements"
    __table_args__ = (
        UniqueConstraint("batch_milestone_id", "document_type", name="uq_doc_req_milestone_type"),
        CheckConstraint("max_bytes > 0", name="max_bytes_positive"),
    )

    document_requirement_id: Mapped[UUIDPk]
    batch_milestone_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("batch_milestones.batch_milestone_id", ondelete="RESTRICT"),
        nullable=False,
    )
    document_type: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    allowed_media_types: Mapped[list] = mapped_column(JSONB, nullable=False)
    max_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    requires_supervisor_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requires_turnitin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class GroupDocumentChecklist(Base):
    """Explicit expected/received/accepted checklist row per group milestone (M06)."""

    __tablename__ = "group_document_checklist"
    __table_args__ = (
        UniqueConstraint(
            "group_milestone_id", "document_requirement_id", name="uq_group_doc_checklist_pair"
        ),
        CheckConstraint(in_list_sql("status", CHECKLIST_STATUSES), name="checklist_status_valid"),
        Index("ix_group_doc_checklist_status", "group_milestone_id", "status"),
    )

    checklist_id: Mapped[UUIDPk]
    group_milestone_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_milestones.group_milestone_id", ondelete="RESTRICT"),
        nullable=False,
    )
    document_requirement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_requirements.document_requirement_id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="missing")
    received_at: Mapped[TimestampNullable]
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    verified_at: Mapped[TimestampNullable]


class DocumentSubmission(Base):
    """Logical submission container (1:0..1 per checklist item, 1:N immutable versions) (M06)."""

    __tablename__ = "document_submissions"

    submission_id: Mapped[UUIDPk]
    checklist_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_document_checklist.checklist_id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    created_at: Mapped[CreatedAtCol]


class SubmissionVersion(Base):
    """Immutable versioned document upload with effective due-date snapshot (M06)."""

    __tablename__ = "submission_versions"
    __table_args__ = (
        UniqueConstraint("submission_id", "version_no", name="uq_submission_versions_no"),
        CheckConstraint("version_no >= 1", name="sub_version_positive"),
        CheckConstraint(
            in_list_sql("status", SUBMISSION_VERSION_STATUSES), name="sub_version_status_valid"
        ),
        Index("ix_submission_versions_submitted_at", "submission_id", "submitted_at"),
    )

    submission_version_id: Mapped[UUIDPk]
    submission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_submissions.submission_id", ondelete="RESTRICT"),
        nullable=False,
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stored_files.file_id", ondelete="RESTRICT"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    submitted_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    effective_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_late: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="uploaded")


class DocumentReview(Base):
    """Review decision and supervisor approval evidence bound to exact submission version (M06)."""

    __tablename__ = "document_reviews"
    __table_args__ = (
        CheckConstraint(
            in_list_sql("review_capacity", REVIEW_CAPACITIES), name="doc_review_capacity_valid"
        ),
        CheckConstraint(
            in_list_sql("review_status", REVIEW_STATUSES), name="doc_review_status_valid"
        ),
        Index("ix_document_reviews_version", "submission_version_id", "reviewed_at"),
    )

    review_id: Mapped[UUIDPk]
    submission_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("submission_versions.submission_version_id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    review_capacity: Mapped[str] = mapped_column(String(24), nullable=False)
    review_status: Mapped[str] = mapped_column(String(24), nullable=False)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DocumentComplianceCheck(Base):
    """Handbook checklist or official Turnitin result on exact submission version (M06)."""

    __tablename__ = "document_compliance_checks"
    __table_args__ = (
        CheckConstraint(
            in_list_sql("check_type", COMPLIANCE_CHECK_TYPES), name="compliance_type_valid"
        ),
        CheckConstraint(
            in_list_sql("result_status", COMPLIANCE_RESULT_STATUSES), name="compliance_result_valid"
        ),
        CheckConstraint(
            "similarity_pct IS NULL OR (similarity_pct >= 0 AND similarity_pct <= 100)",
            name="turnitin_sim_pct_bounds",
        ),
        CheckConstraint(
            "limit_pct IS NULL OR (limit_pct >= 0 AND limit_pct <= 100)",
            name="turnitin_limit_pct_bounds",
        ),
        # Turnitin entries must supply both similarity_pct and limit_pct snapshot
        CheckConstraint(
            "check_type <> 'turnitin' OR (similarity_pct IS NOT NULL AND limit_pct IS NOT NULL)",
            name="turnitin_requires_scores",
        ),
        Index("ix_doc_compliance_version_type", "submission_version_id", "check_type"),
    )

    compliance_id: Mapped[UUIDPk]
    submission_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("submission_versions.submission_version_id", ondelete="RESTRICT"),
        nullable=False,
    )
    check_type: Mapped[str] = mapped_column(String(30), nullable=False)
    check_code: Mapped[str] = mapped_column(String(60), nullable=False)
    result_status: Mapped[str] = mapped_column(String(24), nullable=False)
    similarity_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    limit_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    evidence_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stored_files.file_id", ondelete="RESTRICT"), nullable=True
    )
    checked_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ComplianceOverride(Base):
    """Authorized coordinator exception to a failed compliance/Turnitin check (M06)."""

    __tablename__ = "compliance_overrides"
    __table_args__ = (
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= approved_at", name="comp_override_dates_ordered"
        ),
        Index(
            "uq_compliance_override_active",
            "compliance_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    override_id: Mapped[UUIDPk]
    compliance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_compliance_checks.compliance_id", ondelete="RESTRICT"),
        nullable=False,
    )
    approved_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    approved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    revoked_at: Mapped[TimestampNullable]


class ReviewComment(Base):
    """Actionable feedback item from either document review or evaluation (XOR source) (M06)."""

    __tablename__ = "review_comments"
    __table_args__ = (
        CheckConstraint("num_nonnulls(review_id, evaluation_id) = 1", name="comment_source_xor"),
        CheckConstraint(in_list_sql("comment_type", COMMENT_TYPES), name="comment_type_valid"),
        # Internal remarks may never be shared directly with students
        CheckConstraint(
            "comment_type <> 'internal_remark' OR share_with_students = FALSE",
            name="internal_remark_never_student_visible",
        ),
        Index("ix_review_comments_review_id", "review_id"),
        Index("ix_review_comments_evaluation_id", "evaluation_id"),
    )

    comment_id: Mapped[UUIDPk]
    review_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_reviews.review_id", ondelete="RESTRICT"),
        nullable=True,
    )
    evaluation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("evaluations.evaluation_id", ondelete="RESTRICT"),
        nullable=True,
    )
    comment_type: Mapped[str] = mapped_column(String(24), nullable=False)
    comment_text: Mapped[str] = mapped_column(Text, nullable=False)
    share_with_students: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    requires_response: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[CreatedAtCol]


class RevisionResponse(Base):
    """Annotated Reply student response linked to exact comment and revised submission (M06)."""

    __tablename__ = "revision_responses"
    __table_args__ = (
        UniqueConstraint(
            "comment_id", "submission_version_id", name="uq_revision_response_comment_ver"
        ),
        CheckConstraint(
            in_list_sql("verification_status", REVISION_VERIFICATION_STATUSES),
            name="rev_verif_status_valid",
        ),
    )

    response_id: Mapped[UUIDPk]
    comment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("review_comments.comment_id", ondelete="RESTRICT"),
        nullable=False,
    )
    submission_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("submission_versions.submission_version_id", ondelete="RESTRICT"),
        nullable=False,
    )
    responded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    response_text: Mapped[str] = mapped_column(Text, nullable=False)
    document_reference: Mapped[str] = mapped_column(Text, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    verified_at: Mapped[TimestampNullable]
    verification_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="submitted"
    )


class EvaluationSessionDocument(Base):
    """Frozen snapshot of exact document submission versions reviewed in an evaluation (M06)."""

    __tablename__ = "evaluation_session_documents"
    __table_args__ = (
        UniqueConstraint("session_id", "submission_version_id", name="uq_eval_session_doc_pair"),
    )

    session_document_id: Mapped[UUIDPk]
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("evaluation_sessions.session_id", ondelete="RESTRICT"),
        nullable=False,
    )
    submission_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("submission_versions.submission_version_id", ondelete="RESTRICT"),
        nullable=False,
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
