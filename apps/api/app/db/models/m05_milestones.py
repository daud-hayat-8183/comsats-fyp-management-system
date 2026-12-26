"""Domain M05 — Milestones, Panels & Decisions (11 ERD V4 entities)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.common import (
    ATTENDANCE_STATUSES,
    GROUP_MILESTONE_STATUSES,
    JOB_FAIR_ELIGIBILITY_STATUSES,
    JOB_FAIR_PARTICIPATION_STATUSES,
    LATE_POLICIES,
    PANEL_MEMBER_ROLES,
    PANEL_STATUSES,
    PANEL_TYPES,
    PHASES_ALL,
    SESSION_STATUSES,
    STAGE_DECISION_VALUES,
    CreatedAtCol,
    OptimisticConcurrencyMixin,
    TimestampNullable,
    UUIDPk,
    in_list_sql,
)


class MilestoneDefinition(Base):
    """Stable stage and milestone catalog shared with grading components (M05)."""

    __tablename__ = "milestone_definitions"
    __table_args__ = (
        CheckConstraint(in_list_sql("phase", PHASES_ALL), name="milestone_phase_valid"),
        CheckConstraint(
            "default_week IS NULL OR (default_week >= 1 AND default_week <= 20)",
            name="default_week_bounds",
        ),
        Index(
            "uq_milestone_definitions_code_ci", text("lower(btrim(milestone_code))"), unique=True
        ),
    )

    milestone_type_id: Mapped[UUIDPk]
    milestone_code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    phase: Mapped[str] = mapped_column(String(12), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    is_evaluation: Mapped[bool] = mapped_column(Boolean, nullable=False)
    default_week: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)


class BatchMilestone(Base):
    """Batch-level deadline, submission window, late policy, and evaluator requirement (M05)."""

    __tablename__ = "batch_milestones"
    __table_args__ = (
        UniqueConstraint("batch_id", "term_id", "milestone_type_id", name="uq_batch_milestone"),
        CheckConstraint(in_list_sql("late_policy", LATE_POLICIES), name="late_policy_valid"),
        CheckConstraint("opens_at IS NULL OR due_at >= opens_at", name="due_after_opens"),
        CheckConstraint(
            "required_evaluators IS NULL OR required_evaluators >= 1",
            name="required_evals_positive",
        ),
        Index("ix_batch_milestones_batch_due", "batch_id", "due_at"),
    )

    batch_milestone_id: Mapped[UUIDPk]
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("batches.batch_id", ondelete="RESTRICT"), nullable=False
    )
    term_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("academic_terms.term_id", ondelete="RESTRICT"), nullable=False
    )
    milestone_type_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("milestone_definitions.milestone_type_id", ondelete="RESTRICT"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    opens_at: Mapped[TimestampNullable]
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    late_policy: Mapped[str] = mapped_column(String(24), nullable=False, default="allow_tagged")
    upload_link_expires_at: Mapped[TimestampNullable]
    required_evaluators: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )


class GroupMilestone(OptimisticConcurrencyMixin, Base):
    """Concrete batch milestone instance tracked per FYP group (M05)."""

    __tablename__ = "group_milestones"
    __table_args__ = (
        UniqueConstraint("group_id", "batch_milestone_id", name="uq_group_milestone_pair"),
        CheckConstraint(
            in_list_sql("status", GROUP_MILESTONE_STATUSES), name="group_milestone_status_valid"
        ),
        Index("ix_group_milestones_batch_status", "batch_milestone_id", "status"),
    )

    group_milestone_id: Mapped[UUIDPk]
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fyp_groups.group_id", ondelete="RESTRICT"), nullable=False
    )
    batch_milestone_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("batch_milestones.batch_milestone_id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    completed_at: Mapped[TimestampNullable]


class MilestoneOverride(Base):
    """Append-only group-specific deadline extension or re-presentation deadline history (M05)."""

    __tablename__ = "milestone_overrides"
    __table_args__ = (Index("ix_milestone_overrides_gm_created", "group_milestone_id", "created_at"),)

    override_id: Mapped[UUIDPk]
    group_milestone_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_milestones.group_milestone_id", ondelete="RESTRICT"),
        nullable=False,
    )
    previous_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revised_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    decision_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stage_decisions.decision_id", ondelete="RESTRICT"),
        nullable=True,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    approved_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[CreatedAtCol]


class Panel(Base):
    """Evaluation panel definition scoped by batch and purpose (M05)."""

    __tablename__ = "panels"
    __table_args__ = (
        UniqueConstraint("batch_id", "panel_name", name="uq_panels_batch_name"),
        CheckConstraint(in_list_sql("panel_type", PANEL_TYPES), name="panel_type_valid"),
        CheckConstraint(in_list_sql("status", PANEL_STATUSES), name="panel_status_valid"),
    )

    panel_id: Mapped[UUIDPk]
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("batches.batch_id", ondelete="RESTRICT"), nullable=False
    )
    panel_name: Mapped[str] = mapped_column(String(150), nullable=False)
    panel_type: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")


class PanelMember(Base):
    """Authorized panel seats with date history and convener/industry role (M05)."""

    __tablename__ = "panel_members"
    __table_args__ = (
        CheckConstraint(in_list_sql("member_role", PANEL_MEMBER_ROLES), name="panel_role_valid"),
        CheckConstraint("left_at IS NULL OR left_at >= joined_at", name="panel_dates_ordered"),
        Index(
            "uq_panel_members_active",
            "panel_id",
            "user_id",
            unique=True,
            postgresql_where=text("left_at IS NULL"),
        ),
        Index("ix_panel_members_user_id", "user_id"),
    )

    panel_member_id: Mapped[UUIDPk]
    panel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("panels.panel_id", ondelete="RESTRICT"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    member_role: Mapped[str] = mapped_column(String(24), nullable=False, default="member")
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    left_at: Mapped[TimestampNullable]


class GroupPanelAssignment(Base):
    """Panel allocation to a specific group milestone with historical retention (M05)."""

    __tablename__ = "group_panel_assignments"
    __table_args__ = (
        CheckConstraint("ended_at IS NULL OR ended_at >= assigned_at", name="gpa_dates_ordered"),
        Index(
            "uq_group_panel_active",
            "group_milestone_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
        Index("ix_group_panel_assignments_panel", "panel_id"),
    )

    panel_assignment_id: Mapped[UUIDPk]
    group_milestone_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_milestones.group_milestone_id", ondelete="RESTRICT"),
        nullable=False,
    )
    panel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("panels.panel_id", ondelete="RESTRICT"), nullable=False
    )
    assigned_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    ended_at: Mapped[TimestampNullable]


class EvaluationSession(OptimisticConcurrencyMixin, Base):
    """Specific evaluation or re-evaluation attempt with exact rubric and input version (M05)."""

    __tablename__ = "evaluation_sessions"
    __table_args__ = (
        UniqueConstraint("group_milestone_id", "attempt_no", name="uq_eval_session_attempt"),
        CheckConstraint("attempt_no >= 1", name="eval_attempt_positive"),
        CheckConstraint(
            "attendance_status IS NULL OR " + in_list_sql("attendance_status", ATTENDANCE_STATUSES),
            name="eval_attendance_valid",
        ),
        CheckConstraint(in_list_sql("status", SESSION_STATUSES), name="eval_session_status_valid"),
        Index("ix_evaluation_sessions_scheduled", "scheduled_at"),
        Index("ix_evaluation_sessions_panel_assign", "panel_assignment_id"),
    )

    session_id: Mapped[UUIDPk]
    group_milestone_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_milestones.group_milestone_id", ondelete="RESTRICT"),
        nullable=False,
    )
    panel_assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_panel_assignments.panel_assignment_id", ondelete="RESTRICT"),
        nullable=True,
    )
    rubric_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rubrics.rubric_id", ondelete="RESTRICT"), nullable=False
    )
    scope_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scope_versions.scope_version_id", ondelete="RESTRICT"),
        nullable=True,
    )
    proposal_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("proposal_versions.proposal_version_id", ondelete="RESTRICT"),
        nullable=True,
    )
    attempt_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    scheduled_at: Mapped[TimestampNullable]
    room: Mapped[str | None] = mapped_column(String(100), nullable=True)
    attendance_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="scheduled")


class EvaluatorException(Base):
    """Explicit coordinator-approved conflict-of-interest allowance for one session (M05)."""

    __tablename__ = "evaluator_exceptions"
    __table_args__ = (
        CheckConstraint("evaluator_id <> approved_by", name="no_self_approved_conflict_exception"),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= approved_at", name="exception_dates_ordered"
        ),
        Index(
            "uq_evaluator_exception_active",
            "session_id",
            "evaluator_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    exception_id: Mapped[UUIDPk]
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("evaluation_sessions.session_id", ondelete="RESTRICT"),
        nullable=False,
    )
    evaluator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    approved_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    approved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    revoked_at: Mapped[TimestampNullable]


class StageDecision(Base):
    """Committee outcome and progression gate for an evaluation attempt (M05; self-FK history)."""

    __tablename__ = "stage_decisions"
    __table_args__ = (
        CheckConstraint(in_list_sql("decision", STAGE_DECISION_VALUES), name="stage_decision_valid"),
        CheckConstraint(
            "supersedes_decision_id IS NULL OR supersedes_decision_id <> decision_id",
            name="no_self_supersede",
        ),
        # At most one decision can supersede a given prior decision (linear chain)
        Index(
            "uq_stage_decisions_supersedes",
            "supersedes_decision_id",
            unique=True,
            postgresql_where=text("supersedes_decision_id IS NOT NULL"),
        ),
        # At most one initial decision per session (chain root)
        Index(
            "uq_stage_decisions_root",
            "session_id",
            unique=True,
            postgresql_where=text("supersedes_decision_id IS NULL"),
        ),
        Index("ix_stage_decisions_session_time", "session_id", "decided_at"),
    )

    decision_id: Mapped[UUIDPk]
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("evaluation_sessions.session_id", ondelete="RESTRICT"),
        nullable=False,
    )
    decision: Mapped[str] = mapped_column(String(30), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    adjustments_requested: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_deadline: Mapped[TimestampNullable]
    decided_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    supersedes_decision_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stage_decisions.decision_id", ondelete="RESTRICT"),
        nullable=True,
    )


class JobFairParticipation(OptimisticConcurrencyMixin, Base):
    """Pre-Job Fair readiness clearance (80% expectation) and Job Fair attendance (M05)."""

    __tablename__ = "job_fair_participations"
    __table_args__ = (
        CheckConstraint(
            "implementation_pct IS NULL OR (implementation_pct >= 0 AND implementation_pct <= 100)",
            name="jf_impl_pct_bounds",
        ),
        CheckConstraint(
            in_list_sql("eligibility_status", JOB_FAIR_ELIGIBILITY_STATUSES),
            name="jf_elig_valid",
        ),
        CheckConstraint(
            in_list_sql("participation_status", JOB_FAIR_PARTICIPATION_STATUSES),
            name="jf_part_valid",
        ),
    )

    participation_id: Mapped[UUIDPk]
    group_milestone_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_milestones.group_milestone_id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    readiness_decision_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stage_decisions.decision_id", ondelete="RESTRICT"),
        nullable=True,
    )
    implementation_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    eligibility_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    participation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    confirmed_at: Mapped[TimestampNullable]
    absence_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class RoomGate(OptimisticConcurrencyMixin, Base):
    """Coordinator-managed Room List and Gate Management directory (Section 9)."""

    __tablename__ = "rooms_and_gates"
    __table_args__ = (
        CheckConstraint(
            "availability_status IN ('available', 'occupied', 'maintenance')",
            name="room_availability_valid",
        ),
        Index("uq_rooms_and_gates_code_ci", text("lower(btrim(room_code))"), unique=True),
    )

    room_id: Mapped[UUIDPk]
    room_code: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    room_name: Mapped[str] = mapped_column(String(150), nullable=False)
    building_location: Mapped[str] = mapped_column(String(150), nullable=False)
    gate_info: Mapped[str] = mapped_column(String(150), nullable=False)
    availability_status: Mapped[str] = mapped_column(String(24), nullable=False, default="available")
    assigned_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    created_at: Mapped[CreatedAtCol]
