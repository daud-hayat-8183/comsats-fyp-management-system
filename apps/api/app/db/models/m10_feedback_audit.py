"""Domain M10 — Feedback, Delivery & Audit (9 ERD V4 entities + physical background_jobs table)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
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
    DELIVERY_BATCH_STATUSES,
    EMAIL_DELIVERY_STATUSES,
    FEEDBACK_STATUSES,
    IMPORT_STATUSES,
    JOB_STATUSES,
    NOTIFICATION_STATUSES,
    POLICY_STATUSES,
    RECIPIENT_KINDS,
    TEMPLATE_KINDS,
    CreatedAtCol,
    OptimisticConcurrencyMixin,
    TimestampNullable,
    UUIDPk,
    in_list_sql,
)


class FeedbackTemplate(Base):
    """Versioned Word/PDF and email template metadata (no untrusted code execution) (M10)."""

    __tablename__ = "feedback_templates"
    __table_args__ = (
        UniqueConstraint(
            "template_name", "template_kind", "version", name="uq_feedback_template_ver"
        ),
        CheckConstraint(in_list_sql("template_kind", TEMPLATE_KINDS), name="template_kind_valid"),
        CheckConstraint(in_list_sql("status", POLICY_STATUSES), name="template_status_valid"),
    )

    template_id: Mapped[UUIDPk]
    template_name: Mapped[str] = mapped_column(String(150), nullable=False)
    template_kind: Mapped[str] = mapped_column(String(24), nullable=False)
    version: Mapped[str] = mapped_column(String(30), nullable=False)
    template_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stored_files.file_id", ondelete="RESTRICT"), nullable=True
    )
    subject_template: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_template: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")


class StageFeedback(OptimisticConcurrencyMixin, Base):
    """Versioned per-group anonymized feedback artifact with hold and approval gates (M10)."""

    __tablename__ = "stage_feedback"
    __table_args__ = (
        UniqueConstraint("group_milestone_id", "version_no", name="uq_stage_feedback_ver"),
        CheckConstraint("version_no >= 1", name="feedback_version_positive"),
        CheckConstraint(in_list_sql("status", FEEDBACK_STATUSES), name="feedback_status_valid"),
        # Cannot be released while hold=TRUE or without coordinator approval
        CheckConstraint(
            "released_at IS NULL OR (hold = FALSE AND approved_at IS NOT NULL)",
            name="feedback_release_requires_approval_no_hold",
        ),
        Index("ix_stage_feedback_gm_status", "group_milestone_id", "status"),
    )

    feedback_id: Mapped[UUIDPk]
    group_milestone_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_milestones.group_milestone_id", ondelete="RESTRICT"),
        nullable=False,
    )
    decision_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stage_decisions.decision_id", ondelete="RESTRICT"),
        nullable=True,
    )
    template_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("feedback_templates.template_id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    word_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stored_files.file_id", ondelete="RESTRICT"), nullable=True
    )
    pdf_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stored_files.file_id", ondelete="RESTRICT"), nullable=True
    )
    generated_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    hold: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    approved_at: Mapped[TimestampNullable]
    released_at: Mapped[TimestampNullable]


class FeedbackDeliveryBatch(Base):
    """Coordinator-previewed and explicitly confirmed feedback email send batch (M10)."""

    __tablename__ = "feedback_delivery_batches"
    __table_args__ = (
        CheckConstraint(
            in_list_sql("status", DELIVERY_BATCH_STATUSES), name="delivery_batch_status_valid"
        ),
        CheckConstraint(
            "status NOT IN ('confirmed', 'sending', 'completed', 'partial_failure') OR "
            "(confirmed_by IS NOT NULL AND confirmed_at IS NOT NULL)",
            name="delivery_batch_requires_confirmation",
        ),
    )

    delivery_batch_id: Mapped[UUIDPk]
    email_template_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("feedback_templates.template_id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    created_at: Mapped[CreatedAtCol]
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    confirmed_at: Mapped[TimestampNullable]


class EmailDeliveryLog(Base):
    """Per-group email send attempt, retry history, and provider webhook status (M10)."""

    __tablename__ = "email_delivery_logs"
    __table_args__ = (
        UniqueConstraint(
            "delivery_batch_id", "feedback_id", "attempt_no", name="uq_email_delivery_attempt"
        ),
        CheckConstraint("attempt_no >= 1", name="email_attempt_positive"),
        CheckConstraint(
            in_list_sql("delivery_status", EMAIL_DELIVERY_STATUSES),
            name="email_delivery_status_valid",
        ),
        Index("ix_email_delivery_logs_status", "delivery_batch_id", "delivery_status"),
    )

    delivery_id: Mapped[UUIDPk]
    delivery_batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("feedback_delivery_batches.delivery_batch_id", ondelete="RESTRICT"),
        nullable=False,
    )
    feedback_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stage_feedback.feedback_id", ondelete="RESTRICT"),
        nullable=False,
    )
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    provider_message_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    sent_at: Mapped[TimestampNullable]
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)


class FeedbackRecipient(Base):
    """Frozen To/Cc recipient snapshot for each feedback email delivery attempt (M10)."""

    __tablename__ = "feedback_recipients"
    __table_args__ = (
        UniqueConstraint(
            "delivery_id", "email_snapshot", "recipient_kind", name="uq_feedback_recipient_snap"
        ),
        CheckConstraint(in_list_sql("recipient_kind", RECIPIENT_KINDS), name="recipient_kind_valid"),
        CheckConstraint(
            "delivery_status IS NULL OR " + in_list_sql("delivery_status", EMAIL_DELIVERY_STATUSES),
            name="recipient_delivery_status_valid",
        ),
    )

    recipient_id: Mapped[UUIDPk]
    delivery_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("email_delivery_logs.delivery_id", ondelete="RESTRICT"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    email_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    recipient_kind: Mapped[str] = mapped_column(String(12), nullable=False)
    delivery_status: Mapped[str | None] = mapped_column(String(24), nullable=True)


class Notification(Base):
    """Recipient-scoped in-app notifications (receipts, idea claims, reminders) (M10)."""

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(in_list_sql("status", NOTIFICATION_STATUSES), name="notif_status_valid"),
        Index("ix_notifications_recipient_status", "recipient_id", "status", "created_at"),
    )

    notification_id: Mapped[UUIDPk]
    recipient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fyp_groups.group_id", ondelete="RESTRICT"), nullable=True
    )
    notification_type: Mapped[str] = mapped_column(String(50), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    module_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    action_url: Mapped[str | None] = mapped_column(String(250), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="unread")
    created_at: Mapped[CreatedAtCol]
    read_at: Mapped[TimestampNullable]


class IndustryMessage(Base):
    """Strictly private coordinator-to-industry-representative correspondence (M10)."""

    __tablename__ = "industry_messages"
    __table_args__ = (
        CheckConstraint("sender_id <> recipient_id", name="industry_msg_distinct_parties"),
        Index("ix_industry_messages_rep_time", "representative_id", "sent_at"),
    )

    message_id: Mapped[UUIDPk]
    representative_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("industry_representatives.representative_id", ondelete="RESTRICT"),
        nullable=False,
    )
    sender_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    recipient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    idea_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_ideas.idea_id", ondelete="RESTRICT"), nullable=True
    )
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    read_at: Mapped[TimestampNullable]


class ImportBatch(Base):
    """Bulk Excel/CSV workbook import preview, validation errors, and atomic commit (M10)."""

    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint(in_list_sql("status", IMPORT_STATUSES), name="import_status_valid"),
        Index("ix_import_batches_batch_created", "batch_id", "created_at"),
    )

    import_id: Mapped[UUIDPk]
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("batches.batch_id", ondelete="RESTRICT"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stored_files.file_id", ondelete="RESTRICT"), nullable=False
    )
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="uploaded")
    preview_errors: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[CreatedAtCol]
    confirmed_at: Mapped[TimestampNullable]
    committed_at: Mapped[TimestampNullable]


class AuditLog(Base):
    """Append-only privileged activity history (protected by trigger + DB role grants) (M10)."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_entity_time", "entity_type", "entity_key", "created_at"),
        Index("ix_audit_logs_actor_time", "actor_id", "created_at"),
        Index("ix_audit_logs_correlation", "correlation_id"),
    )

    audit_id: Mapped[UUIDPk]
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_key: Mapped[str] = mapped_column(Text, nullable=False)
    old_value: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    new_value: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    correlation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[CreatedAtCol]


# =============================================================================
# Authorized Physical Zero-Cost Job Queue Table (SCR-07)
# =============================================================================


class BackgroundJob(Base):
    """Durable PostgreSQL job queue with SKIP LOCKED leases, retries & dead-letter (SCR-07)."""

    __tablename__ = "background_jobs"
    __table_args__ = (
        CheckConstraint(in_list_sql("status", JOB_STATUSES), name="bg_job_status_valid"),
        CheckConstraint("attempt_count >= 0 AND max_attempts >= 1", name="bg_job_attempts_valid"),
        Index(
            "ix_background_jobs_claimable",
            "next_run_at",
            postgresql_where=text("status IN ('queued', 'retry_scheduled')"),
        ),
        Index(
            "ix_background_jobs_running_lease",
            "lease_expires_at",
            postgresql_where=text("status = 'running'"),
        ),
    )

    job_id: Mapped[UUIDPk]
    job_type: Mapped[str] = mapped_column(String(40), nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    attempt_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=5)
    locked_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    lease_expires_at: Mapped[TimestampNullable]
    next_run_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_at: Mapped[CreatedAtCol]
    started_at: Mapped[TimestampNullable]
    completed_at: Mapped[TimestampNullable]
    last_error_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
