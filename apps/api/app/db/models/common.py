"""Shared SQLAlchemy 2.0 types, mixins, and canonical status enumerations."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from sqlalchemy import DateTime, Integer, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

UUIDPk = Annotated[
    uuid.UUID,
    mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
        nullable=False,
    ),
]

UUIDCol = Annotated[uuid.UUID, mapped_column(UUID(as_uuid=True), nullable=False)]
UUIDColNullable = Annotated[uuid.UUID | None, mapped_column(UUID(as_uuid=True), nullable=True)]

CreatedAtCol = Annotated[
    datetime,
    mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now()),
]

TimestampNullable = Annotated[
    datetime | None,
    mapped_column(DateTime(timezone=True), nullable=True),
]


class OptimisticConcurrencyMixin:
    """Adds updated_at and row_version for optimistic concurrency on mutable tables (SCR-05)."""

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    row_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )


def in_list_sql(column: str, values: tuple[str, ...]) -> str:
    """Build deterministic PostgreSQL CHECK (col IN (...)) expression."""
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


# Canonical allowed value tuples (strictly enforced via PostgreSQL CHECK constraints)
PHASES_ALL = ("FYP0", "FYP1", "FYP2")
PHASES_GRADED = ("FYP1", "FYP2")
ACCOUNT_STATUSES = ("pending_verification", "active", "suspended", "deactivated")
ORG_STATUSES = ("pending", "active", "suspended", "inactive")
REP_STATUSES = ("invited", "pending_verification", "active", "revoked")
EMPLOYMENT_TYPES = ("full_time", "visiting", "adjunct", "external")
BATCH_STATUSES = ("draft", "active", "closed", "archived")
POLICY_STATUSES = ("draft", "approved", "active", "superseded", "archived")
STUDENT_STATUSES = ("active", "completed", "withdrawn", "suspended")
VERIFICATION_STATUSES = ("pending", "verified", "approved", "rejected")
COURSE_OUTCOMES = ("passed", "failed", "incomplete", "withdrawn")
REGISTRATION_STATUSES = ("draft", "submitted", "under_review", "approved", "rejected", "withdrawn")
ELIGIBILITY_STATUSES = ("pending_policy", "pending_verification", "eligible", "not_eligible")
GROUP_STATUSES = ("draft", "proposed", "finalized", "active", "completed", "dissolved")
GROUP_MEMBER_STATUSES = ("invited", "pending", "approved", "declined", "removed", "left")
SUPERVISOR_ROLES = ("primary", "co_supervisor")
SUPERVISOR_STATUSES = ("proposed", "active", "ended", "revoked")
CONSENT_STATUSES = ("pending", "consented", "declined", "revoked")
CHANGE_REQUEST_TYPES = (
    "title_change",
    "idea_change",
    "member_add",
    "member_remove",
    "supervisor_change",
    "consecutive_term_exemption",
    "other",
)
CHANGE_REQUEST_STATUSES = ("submitted", "under_review", "approved", "rejected", "cancelled")
APPROVAL_CAPACITIES = (
    "supervisor",
    "new_supervisor",
    "coordinator",
    "committee",
    "incharge_bbd",
    "hod",
)
APPROVAL_DECISIONS = ("approved", "rejected", "deferred")
RESOURCE_REQUEST_STATUSES = ("draft", "submitted", "supervisor_approved", "approved", "rejected")
DIFFICULTY_LEVELS = ("beginner", "intermediate", "advanced")
IDEA_STATUSES = ("draft", "submitted", "changes_requested", "approved", "taken", "rejected", "archived")
IDEA_REVIEW_DECISIONS = ("approved", "changes_requested", "rejected")
RESOURCE_VISIBILITIES = ("private_coordinator", "assigned_group", "public_students")
PROPOSAL_ORIGINS = ("live", "imported")
PROPOSAL_OUTCOMES = ("draft", "submitted", "accepted", "revise", "rejected", "archived")
LATE_POLICIES = ("block", "allow_tagged", "grace_period")
GROUP_MILESTONE_STATUSES = ("pending", "in_progress", "submitted", "evaluated", "completed", "missed")
PANEL_TYPES = ("scope", "proposal_defense", "technical", "poster", "pre_job_fair", "industrial", "final")
PANEL_STATUSES = ("draft", "active", "archived")
PANEL_MEMBER_ROLES = ("convener", "member", "industry_expert")
ATTENDANCE_STATUSES = ("present", "absent_excused", "absent_unexcused", "late")
SESSION_STATUSES = ("scheduled", "in_progress", "completed", "cancelled")
STAGE_DECISION_VALUES = (
    "accepted",
    "rejected",
    "approved",
    "re_evaluation",
    "cleared",
    "not_cleared",
)
JOB_FAIR_ELIGIBILITY_STATUSES = ("pending", "eligible", "not_eligible", "exempted")
JOB_FAIR_PARTICIPATION_STATUSES = ("pending", "attended", "absent_excused", "absent_unexcused")
SCAN_STATUSES = ("pending", "clean", "infected", "scan_failed")
STORAGE_PROVIDERS = ("neon_s3", "r2", "s3", "minio")
CHECKLIST_STATUSES = ("missing", "received", "under_review", "accepted", "rejected")
SUBMISSION_VERSION_STATUSES = ("uploaded", "superseded", "under_review", "accepted", "rejected")
REVIEW_CAPACITIES = ("supervisor", "coordinator", "committee")
REVIEW_STATUSES = ("pending", "approved", "changes_requested", "rejected")
COMPLIANCE_CHECK_TYPES = ("turnitin", "handbook")
COMPLIANCE_RESULT_STATUSES = ("pass", "fail", "overridden")
COMMENT_TYPES = ("strength", "improvement", "question", "action_item", "internal_remark")
REVISION_VERIFICATION_STATUSES = ("submitted", "verified", "needs_work")
SCORE_SCALES = ("POINT", "PERCENT")
EVALUATION_STATUSES = ("draft", "submitted", "locked")
SUPERVISOR_MARK_STATUSES = ("draft", "submitted", "locked", "superseded")
ADJUSTMENT_TYPES = ("job_fair_penalty", "late_penalty", "debarment_f", "committee_override")
PUBLICATION_STATUSES = ("draft", "closed", "released", "superseded")
MEETING_STATUSES = ("scheduled", "held", "cancelled", "missed")
TASK_STATUSES = ("assigned", "in_progress", "completed", "blocked", "cancelled")
SIMILARITY_SEARCH_KINDS = ("formal_proposal", "formal_scope", "self_service")
JOB_STATUSES = ("queued", "running", "completed", "retry_scheduled", "failed", "dead_letter")
SIMILARITY_OVERRIDE_DECISIONS = ("allow_reuse", "reject_reuse")
TEMPLATE_KINDS = ("feedback_doc", "email")
FEEDBACK_STATUSES = ("draft", "previewed", "approved", "released", "superseded")
DELIVERY_BATCH_STATUSES = ("draft", "previewed", "confirmed", "sending", "completed", "partial_failure")
EMAIL_DELIVERY_STATUSES = ("queued", "sent", "delivered", "failed", "bounced")
RECIPIENT_KINDS = ("to", "cc")
NOTIFICATION_STATUSES = ("queued", "unread", "read", "archived")
IMPORT_STATUSES = ("uploaded", "previewed", "validation_failed", "confirmed", "committed", "failed")
KNOWLEDGE_SOURCE_TYPES = ("handbook", "rubric", "template", "policy", "proposal_metadata")
KNOWLEDGE_VISIBILITIES = ("restricted", "role_scoped", "group_scoped")
AUTH_TOKEN_PURPOSES = ("email_verification", "password_reset", "industry_invite", "staff_invite")
AUTH_LOGIN_OUTCOMES = ("success", "invalid_credentials", "locked", "inactive_account", "mfa_failed")
