"""Domain M08 — Progress & Attendance (6 ERD V4 entities)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.common import (
    ATTENDANCE_STATUSES,
    MEETING_STATUSES,
    TASK_STATUSES,
    CreatedAtCol,
    TimestampNullable,
    UUIDPk,
    in_list_sql,
)


class SupervisorMeeting(Base):
    """Scheduled and completed supervision meetings linked to group milestones (M08)."""

    __tablename__ = "supervisor_meetings"
    __table_args__ = (
        CheckConstraint(in_list_sql("status", MEETING_STATUSES), name="meeting_status_valid"),
        Index("ix_supervisor_meetings_group_sched", "group_id", "scheduled_at"),
    )

    meeting_id: Mapped[UUIDPk]
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fyp_groups.group_id", ondelete="RESTRICT"), nullable=False
    )
    supervisor_assignment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("supervisor_assignments.supervisor_assignment_id", ondelete="RESTRICT"),
        nullable=False,
    )
    group_milestone_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_milestones.group_milestone_id", ondelete="RESTRICT"),
        nullable=True,
    )
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    held_at: Mapped[TimestampNullable]
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="scheduled")
    discussion_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[TimestampNullable]
    evidence_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stored_files.file_id", ondelete="RESTRICT"), nullable=True
    )


class MeetingAttendee(Base):
    """Per-member attendance log and acknowledgement for a supervision meeting (M08)."""

    __tablename__ = "meeting_attendees"
    __table_args__ = (
        UniqueConstraint("meeting_id", "membership_id", name="uq_meeting_attendees_member"),
        CheckConstraint(
            in_list_sql("attendance_status", ATTENDANCE_STATUSES), name="attendee_status_valid"
        ),
    )

    attendee_id: Mapped[UUIDPk]
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("supervisor_meetings.meeting_id", ondelete="RESTRICT"),
        nullable=False,
    )
    membership_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_members.membership_id", ondelete="RESTRICT"),
        nullable=False,
    )
    attendance_status: Mapped[str] = mapped_column(String(24), nullable=False)
    acknowledged_at: Mapped[TimestampNullable]


class SupervisorProgressReport(Base):
    """Dated group progress notes, implementation %, iterations, and next steps (M08)."""

    __tablename__ = "supervisor_progress_reports"
    __table_args__ = (
        CheckConstraint("period_end >= period_start", name="progress_period_ordered"),
        CheckConstraint(
            "implementation_pct >= 0 AND implementation_pct <= 100", name="impl_pct_bounds"
        ),
        CheckConstraint("iterations_completed >= 0", name="iterations_nonneg"),
        Index("ix_sup_progress_reports_group_period", "group_id", "period_end"),
    )

    report_id: Mapped[UUIDPk]
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fyp_groups.group_id", ondelete="RESTRICT"), nullable=False
    )
    supervisor_assignment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("supervisor_assignments.supervisor_assignment_id", ondelete="RESTRICT"),
        nullable=False,
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    work_done: Mapped[str] = mapped_column(Text, nullable=False)
    implementation_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    iterations_completed: Mapped[int] = mapped_column(Integer, nullable=False)
    issues: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_steps: Mapped[str | None] = mapped_column(Text, nullable=True)
    attachment_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stored_files.file_id", ondelete="RESTRICT"), nullable=True
    )
    created_at: Mapped[CreatedAtCol]


class StudentProgressReview(Base):
    """Monthly individual student progress review form (Handbook Sections 1-4) (M08)."""

    __tablename__ = "student_progress_reviews"
    __table_args__ = (
        CheckConstraint("period_end >= period_start", name="student_review_period_ordered"),
        Index("ix_student_progress_reviews_member_period", "membership_id", "period_end"),
    )

    student_review_id: Mapped[UUIDPk]
    membership_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_members.membership_id", ondelete="RESTRICT"),
        nullable=False,
    )
    meeting_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("supervisor_meetings.meeting_id", ondelete="RESTRICT"),
        nullable=True,
    )
    supervisor_assignment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("supervisor_assignments.supervisor_assignment_id", ondelete="RESTRICT"),
        nullable=False,
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    student_progress: Mapped[str] = mapped_column(Text, nullable=False)
    problems: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_month_plan: Mapped[str | None] = mapped_column(Text, nullable=True)
    supervisor_comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    student_ack_at: Mapped[TimestampNullable]
    supervisor_verified_at: Mapped[TimestampNullable]
    submitted_at: Mapped[TimestampNullable]
    evidence_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stored_files.file_id", ondelete="RESTRICT"), nullable=True
    )


class StudentTaskAllocation(Base):
    """Individual module/task allocation and completion evidence (M08)."""

    __tablename__ = "student_task_allocations"
    __table_args__ = (
        CheckConstraint(in_list_sql("status", TASK_STATUSES), name="task_status_valid"),
        CheckConstraint(
            "completed_at IS NULL OR completed_at >= assigned_at", name="task_dates_ordered"
        ),
        Index("ix_student_task_allocations_member", "membership_id", "status"),
    )

    task_id: Mapped[UUIDPk]
    membership_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_members.membership_id", ondelete="RESTRICT"),
        nullable=False,
    )
    report_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("supervisor_progress_reports.report_id", ondelete="RESTRICT"),
        nullable=True,
    )
    assigned_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    task_description: Mapped[str] = mapped_column(Text, nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    due_at: Mapped[TimestampNullable]
    completed_at: Mapped[TimestampNullable]
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="assigned")


class StudentWarning(Base):
    """Formal supervisor warning and escalation prior to HoD debarment/F workflow (M08)."""

    __tablename__ = "student_warnings"
    __table_args__ = (
        CheckConstraint(
            "escalated_at IS NULL OR escalated_at >= issued_at", name="warning_escalation_ordered"
        ),
        Index("ix_student_warnings_member_issued", "membership_id", "issued_at"),
    )

    warning_id: Mapped[UUIDPk]
    membership_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_members.membership_id", ondelete="RESTRICT"),
        nullable=False,
    )
    issued_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    warning_reason: Mapped[str] = mapped_column(Text, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    acknowledged_at: Mapped[TimestampNullable]
    escalated_to: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    escalated_at: Mapped[TimestampNullable]
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
