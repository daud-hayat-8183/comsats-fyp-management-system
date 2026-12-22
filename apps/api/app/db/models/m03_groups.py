"""Domain M03 — Groups & Supervision (7 ERD V4 entities)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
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
    APPROVAL_CAPACITIES,
    APPROVAL_DECISIONS,
    CHANGE_REQUEST_STATUSES,
    CHANGE_REQUEST_TYPES,
    CONSENT_STATUSES,
    GROUP_MEMBER_STATUSES,
    GROUP_STATUSES,
    RESOURCE_REQUEST_STATUSES,
    SUPERVISOR_ROLES,
    SUPERVISOR_STATUSES,
    CreatedAtCol,
    OptimisticConcurrencyMixin,
    TimestampNullable,
    UUIDPk,
    in_list_sql,
)


class FypGroup(OptimisticConcurrencyMixin, Base):
    """Stable group identity with permanent public group code (M03)."""

    __tablename__ = "fyp_groups"
    __table_args__ = (
        CheckConstraint(in_list_sql("status", GROUP_STATUSES), name="group_status_valid"),
        Index("uq_fyp_groups_code_ci", text("lower(btrim(group_code))"), unique=True),
        Index("ix_fyp_groups_batch_status", "batch_id", "status"),
    )

    group_id: Mapped[UUIDPk]
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("batches.batch_id", ondelete="RESTRICT"), nullable=False
    )
    group_code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    group_title: Mapped[str] = mapped_column(String(250), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    finalized_at: Mapped[TimestampNullable]
    created_at: Mapped[CreatedAtCol]


class GroupMember(OptimisticConcurrencyMixin, Base):
    """Temporal group membership preserving historical grading targets (M03)."""

    __tablename__ = "group_members"
    __table_args__ = (
        CheckConstraint(in_list_sql("status", GROUP_MEMBER_STATUSES), name="member_status_valid"),
        CheckConstraint(
            "left_at IS NULL OR joined_at IS NULL OR left_at >= joined_at",
            name="member_dates_ordered",
        ),
        # Prevents overlapping active approved membership in multiple groups
        Index(
            "uq_group_members_active_student",
            "student_id",
            unique=True,
            postgresql_where=text("status = 'approved' AND left_at IS NULL"),
        ),
        Index("ix_group_members_group_status", "group_id", "status"),
        Index("ix_group_members_student_id", "student_id"),
    )

    membership_id: Mapped[UUIDPk]
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fyp_groups.group_id", ondelete="RESTRICT"), nullable=False
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.student_id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="invited")
    invited_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    joined_at: Mapped[TimestampNullable]
    left_at: Mapped[TimestampNullable]
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )


class SupervisorAssignment(OptimisticConcurrencyMixin, Base):
    """Time-bound primary or approved co-supervisor assignment (M03)."""

    __tablename__ = "supervisor_assignments"
    __table_args__ = (
        CheckConstraint(
            in_list_sql("assignment_role", SUPERVISOR_ROLES), name="assignment_role_valid"
        ),
        CheckConstraint(in_list_sql("status", SUPERVISOR_STATUSES), name="assignment_status_valid"),
        CheckConstraint(
            "ended_at IS NULL OR ended_at >= assigned_at", name="assignment_dates_ordered"
        ),
        # Exactly one active primary supervisor per group
        Index(
            "uq_supervisor_primary_active",
            "group_id",
            unique=True,
            postgresql_where=text(
                "assignment_role = 'primary' AND ended_at IS NULL AND status = 'active'"
            ),
        ),
        Index("ix_supervisor_assignments_faculty_active", "faculty_id", "status", "ended_at"),
        Index("ix_supervisor_assignments_group_id", "group_id"),
    )

    supervisor_assignment_id: Mapped[UUIDPk]
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fyp_groups.group_id", ondelete="RESTRICT"), nullable=False
    )
    faculty_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("faculty_profiles.faculty_id", ondelete="RESTRICT"),
        nullable=False,
    )
    assignment_role: Mapped[str] = mapped_column(String(20), nullable=False, default="primary")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="proposed")
    assigned_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    ended_at: Mapped[TimestampNullable]


class SupervisorConsent(Base):
    """Written supervisor consent bound to an exact scope version (M03)."""

    __tablename__ = "supervisor_consents"
    __table_args__ = (
        UniqueConstraint(
            "supervisor_assignment_id", "scope_version_id", name="uq_supervisor_consent_pair"
        ),
        CheckConstraint(in_list_sql("consent_status", CONSENT_STATUSES), name="consent_status_valid"),
    )

    consent_id: Mapped[UUIDPk]
    supervisor_assignment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("supervisor_assignments.supervisor_assignment_id", ondelete="RESTRICT"),
        nullable=False,
    )
    scope_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scope_versions.scope_version_id", ondelete="RESTRICT"),
        nullable=False,
    )
    consent_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    signed_at: Mapped[TimestampNullable]
    evidence_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stored_files.file_id", ondelete="RESTRICT"), nullable=True
    )


class GroupChangeRequest(OptimisticConcurrencyMixin, Base):
    """Formal post-finalization requests for title/idea/member/supervisor/exemption changes (M03)."""

    __tablename__ = "group_change_requests"
    __table_args__ = (
        CheckConstraint(in_list_sql("request_type", CHANGE_REQUEST_TYPES), name="change_type_valid"),
        CheckConstraint(in_list_sql("status", CHANGE_REQUEST_STATUSES), name="change_status_valid"),
        CheckConstraint(
            "resolved_at IS NULL OR resolved_at >= submitted_at", name="change_dates_ordered"
        ),
        Index("ix_group_change_requests_group_status", "group_id", "status"),
    )

    request_id: Mapped[UUIDPk]
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fyp_groups.group_id", ondelete="RESTRICT"), nullable=False
    )
    requested_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    request_type: Mapped[str] = mapped_column(String(30), nullable=False)
    proposed_change: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="submitted")
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    resolved_at: Mapped[TimestampNullable]


class ChangeRequestApproval(Base):
    """Multi-party approval records (supervisor, committee, HoD) for group change requests (M03)."""

    __tablename__ = "change_request_approvals"
    __table_args__ = (
        UniqueConstraint(
            "request_id", "approver_id", "approval_capacity", name="uq_change_approval_actor"
        ),
        CheckConstraint(
            in_list_sql("approval_capacity", APPROVAL_CAPACITIES), name="approval_capacity_valid"
        ),
        CheckConstraint(in_list_sql("decision", APPROVAL_DECISIONS), name="approval_decision_valid"),
    )

    approval_id: Mapped[UUIDPk]
    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_change_requests.request_id", ondelete="RESTRICT"),
        nullable=False,
    )
    approver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    approval_capacity: Mapped[str] = mapped_column(String(30), nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class GroupResourceRequest(OptimisticConcurrencyMixin, Base):
    """Optional supplementary hardware/software resource application (Handbook Step 2) (M03)."""

    __tablename__ = "group_resource_requests"
    __table_args__ = (
        CheckConstraint(
            in_list_sql("status", RESOURCE_REQUEST_STATUSES), name="resource_status_valid"
        ),
        CheckConstraint(
            "estimated_cost IS NULL OR estimated_cost >= 0", name="estimated_cost_nonneg"
        ),
        Index("ix_group_resource_requests_group_id", "group_id"),
    )

    resource_request_id: Mapped[UUIDPk]
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fyp_groups.group_id", ondelete="RESTRICT"), nullable=False
    )
    requested_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    availability: Mapped[str | None] = mapped_column(Text, nullable=True)
    estimated_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency_code: Mapped[str | None] = mapped_column(CHAR(3), nullable=True)
    supervisor_approved_at: Mapped[TimestampNullable]
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    decided_at: Mapped[TimestampNullable]
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
