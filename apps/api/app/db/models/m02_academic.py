"""Domain M02 — Academic Eligibility & Registration (11 ERD V4 entities)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.common import (
    BATCH_STATUSES,
    COURSE_OUTCOMES,
    ELIGIBILITY_STATUSES,
    PHASES_ALL,
    POLICY_STATUSES,
    REGISTRATION_STATUSES,
    STUDENT_STATUSES,
    VERIFICATION_STATUSES,
    CreatedAtCol,
    OptimisticConcurrencyMixin,
    TimestampNullable,
    UUIDPk,
    in_list_sql,
)


class AcademicTerm(Base):
    """Chronological university semesters, independent of cohort (M02)."""

    __tablename__ = "academic_terms"
    __table_args__ = (
        CheckConstraint("ends_on >= starts_on", name="term_dates_ordered"),
        CheckConstraint("sequence_no >= 1", name="term_sequence_positive"),
        Index("uq_academic_terms_code_ci", text("lower(btrim(term_code))"), unique=True),
        ExcludeConstraint(
            (text("daterange(starts_on, ends_on, '[]')"), "&&"),
            name="excl_academic_terms_no_overlap",
            using="gist",
        ),
    )

    term_id: Mapped[UUIDPk]
    term_code: Mapped[str] = mapped_column(String(24), nullable=False, unique=True)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False, unique=True)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)


class AcademicPolicy(OptimisticConcurrencyMixin, Base):
    """Versioned confirmed and unresolved academic parameters (M02)."""

    __tablename__ = "academic_policies"
    __table_args__ = (
        CheckConstraint(in_list_sql("status", POLICY_STATUSES), name="policy_status_valid"),
        CheckConstraint(
            "min_earned_credits IS NULL OR min_earned_credits >= 0", name="min_credits_nonneg"
        ),
        CheckConstraint(
            "turnitin_limit_pct >= 0 AND turnitin_limit_pct <= 100", name="turnitin_pct_bounds"
        ),
        CheckConstraint("scope_word_limit IS NULL OR scope_word_limit > 0", name="scope_words_pos"),
        CheckConstraint(
            "progress_report_interval_days IS NULL OR progress_report_interval_days > 0",
            name="progress_interval_pos",
        ),
        CheckConstraint("min_group_size >= 1 AND max_group_size >= min_group_size", name="group_size_valid"),
        CheckConstraint("supervisor_capacity >= 1", name="supervisor_capacity_pos"),
        CheckConstraint("scope_max_attempts >= 1", name="scope_attempts_pos"),
        CheckConstraint("resubmission_days >= 1", name="resubmission_days_pos"),
        CheckConstraint("meeting_logs_min >= 0", name="meeting_logs_nonneg"),
        CheckConstraint("fyp1_expected_pct >= 0 AND fyp1_expected_pct <= 100", name="fyp1_pct_bounds"),
        CheckConstraint("fyp1_recommended_iterations >= 0", name="fyp1_iters_nonneg"),
        CheckConstraint(
            "job_fair_expected_pct >= 0 AND job_fair_expected_pct <= 100", name="job_fair_pct_bounds"
        ),
        CheckConstraint(
            "job_fair_penalty_cap_pct >= 0 AND job_fair_penalty_cap_pct <= 100",
            name="job_fair_cap_bounds",
        ),
        Index("uq_academic_policies_version_ci", text("lower(btrim(version))"), unique=True),
    )

    policy_id: Mapped[UUIDPk]
    version: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    min_earned_credits: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    turnitin_limit_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    scope_word_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    progress_report_interval_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_group_size: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    max_group_size: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    supervisor_capacity: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    scope_max_attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    resubmission_days: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    meeting_logs_min: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    fyp1_expected_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    fyp1_recommended_iterations: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    job_fair_expected_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    job_fair_penalty_cap_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    approved_at: Mapped[TimestampNullable]


class Batch(Base):
    """Cohort bound to versioned grading scheme and academic policy (M02)."""

    __tablename__ = "batches"
    __table_args__ = (
        CheckConstraint(in_list_sql("status", BATCH_STATUSES), name="batch_status_valid"),
        CheckConstraint("end_date IS NULL OR end_date >= start_date", name="batch_dates_ordered"),
        Index("uq_batches_code_ci", text("lower(btrim(batch_code))"), unique=True),
        Index("ix_batches_scheme_id", "scheme_id"),
        Index("ix_batches_policy_id", "policy_id"),
    )

    batch_id: Mapped[UUIDPk]
    batch_code: Mapped[str] = mapped_column(String(24), nullable=False, unique=True)
    batch_name: Mapped[str] = mapped_column(String(100), nullable=False)
    scheme_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("grading_schemes.scheme_id", ondelete="RESTRICT"),
        nullable=False,
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("academic_policies.policy_id", ondelete="RESTRICT"),
        nullable=False,
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")


class Student(Base):
    """Student academic identity distinct from user login credentials (M02)."""

    __tablename__ = "students"
    __table_args__ = (
        CheckConstraint(in_list_sql("status", STUDENT_STATUSES), name="student_status_valid"),
        Index("uq_students_reg_no_ci", text("lower(btrim(registration_no))"), unique=True),
        Index("ix_students_batch_id", "batch_id"),
    )

    student_id: Mapped[UUIDPk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    registration_no: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("batches.batch_id", ondelete="RESTRICT"), nullable=False
    )
    specialization: Mapped[str | None] = mapped_column(String(100), nullable=True)
    completed_credit_hours: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")


class StudentSelfRegistration(Base):
    """Supervisor-initiated student self-registration & 19-credit eligibility gate (Section 2.1)."""

    __tablename__ = "student_self_registrations"
    __table_args__ = (
        CheckConstraint("completed_credit_hours >= 0", name="self_reg_credits_nonneg"),
        CheckConstraint(
            "status IN ('ineligible', 'eligible_pending_password', 'completed')",
            name="self_reg_status_valid",
        ),
        Index("ix_student_self_reg_status", "status", "created_at"),
    )

    intake_id: Mapped[UUIDPk]
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    registration_no: Mapped[str] = mapped_column(String(40), nullable=False)
    completed_credit_hours: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("batches.batch_id", ondelete="RESTRICT"), nullable=False
    )
    invited_by_supervisor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    is_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    setup_token_hash: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    token_expires_at: Mapped[TimestampNullable]
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    created_at: Mapped[CreatedAtCol]
    completed_at: Mapped[TimestampNullable]


class Course(Base):
    """Catalog of unique program course codes (M02)."""

    __tablename__ = "courses"
    __table_args__ = (
        CheckConstraint("default_credit_hours > 0", name="course_credits_positive"),
        Index("uq_courses_code_ci", text("lower(btrim(course_code))"), unique=True),
    )

    course_id: Mapped[UUIDPk]
    course_code: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    course_title: Mapped[str] = mapped_column(String(200), nullable=False)
    default_credit_hours: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)


class PolicyPrerequisite(Base):
    """Course prerequisites required by an academic policy version (M02)."""

    __tablename__ = "policy_prerequisites"
    __table_args__ = (
        UniqueConstraint("policy_id", "course_id", name="uq_policy_prerequisites_pair"),
    )

    prerequisite_id: Mapped[UUIDPk]
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("academic_policies.policy_id", ondelete="RESTRICT"),
        nullable=False,
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("courses.course_id", ondelete="RESTRICT"), nullable=False
    )


class AcademicResultUpload(Base):
    """Uploaded student transcript or result card and coordinator verification (M02)."""

    __tablename__ = "academic_result_uploads"
    __table_args__ = (
        CheckConstraint(
            in_list_sql("verification_status", VERIFICATION_STATUSES), name="upload_verif_valid"
        ),
        Index("ix_academic_result_uploads_student", "student_id", "submitted_at"),
    )

    upload_id: Mapped[UUIDPk]
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.student_id", ondelete="RESTRICT"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stored_files.file_id", ondelete="RESTRICT"), nullable=False
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    verification_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    verified_at: Mapped[TimestampNullable]
    verification_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class StudentCourseResult(Base):
    """Per-course attempt ledger used to derive earned credits and eligibility (M02)."""

    __tablename__ = "student_course_results"
    __table_args__ = (
        UniqueConstraint("student_id", "course_id", "attempt_no", name="uq_student_course_attempt"),
        CheckConstraint("attempt_no >= 1", name="attempt_no_positive"),
        CheckConstraint("credit_hours > 0", name="result_credits_positive"),
        CheckConstraint(in_list_sql("outcome", COURSE_OUTCOMES), name="course_outcome_valid"),
        CheckConstraint(
            in_list_sql("verification_status", VERIFICATION_STATUSES), name="result_verif_valid"
        ),
        Index("ix_student_course_results_student_course", "student_id", "course_id"),
    )

    course_result_id: Mapped[UUIDPk]
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.student_id", ondelete="RESTRICT"), nullable=False
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("courses.course_id", ondelete="RESTRICT"), nullable=False
    )
    source_upload_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("academic_result_uploads.upload_id", ondelete="RESTRICT"),
        nullable=True,
    )
    semester_code: Mapped[str] = mapped_column(String(24), nullable=False)
    attempt_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    credit_hours: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    grade: Mapped[str] = mapped_column(String(12), nullable=False)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    verified_at: Mapped[TimestampNullable]


class RegistrationWindow(Base):
    """Registration access windows per batch, term, and phase (M02)."""

    __tablename__ = "registration_windows"
    __table_args__ = (
        CheckConstraint(in_list_sql("phase", PHASES_ALL), name="reg_window_phase_valid"),
        CheckConstraint("closes_at > opens_at", name="reg_window_dates_ordered"),
        # Composite unique supporting composite FK from fyp_registrations (SCR-04)
        UniqueConstraint("window_id", "phase", name="uq_registration_windows_id_phase"),
        ExcludeConstraint(
            ("batch_id", "="),
            ("phase", "="),
            (text("tstzrange(opens_at, closes_at, '[)')"), "&&"),
            name="excl_registration_windows_no_overlap",
            using="gist",
        ),
        Index("ix_registration_windows_batch_phase", "batch_id", "phase"),
    )

    window_id: Mapped[UUIDPk]
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("batches.batch_id", ondelete="RESTRICT"), nullable=False
    )
    term_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("academic_terms.term_id", ondelete="RESTRICT"), nullable=False
    )
    phase: Mapped[str] = mapped_column(String(12), nullable=False)
    opens_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    closes_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )


class FypRegistration(OptimisticConcurrencyMixin, Base):
    """Individual registration attempt and final decision across FYP stages (M02)."""

    __tablename__ = "fyp_registrations"
    __table_args__ = (
        UniqueConstraint("student_id", "window_id", "attempt_no", name="uq_fyp_reg_attempt"),
        CheckConstraint("attempt_no >= 1", name="reg_attempt_positive"),
        CheckConstraint(in_list_sql("phase", PHASES_ALL), name="reg_phase_valid"),
        CheckConstraint(in_list_sql("status", REGISTRATION_STATUSES), name="reg_status_valid"),
        # Composite FK guarantees phase always matches registration_windows.phase (SCR-04)
        ForeignKeyConstraint(
            ["window_id", "phase"],
            ["registration_windows.window_id", "registration_windows.phase"],
            name="fk_fyp_registrations_window_phase",
            ondelete="RESTRICT",
        ),
        # Enforces at most one active approved registration per student and academic phase (SCR-04)
        Index(
            "uq_fyp_reg_active_phase",
            "student_id",
            "phase",
            unique=True,
            postgresql_where=text("status = 'approved'"),
        ),
        Index("ix_fyp_registrations_group_id", "group_id"),
        Index("ix_fyp_registrations_window_status", "window_id", "status"),
    )

    registration_id: Mapped[UUIDPk]
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.student_id", ondelete="RESTRICT"), nullable=False
    )
    window_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("registration_windows.window_id", ondelete="RESTRICT"),
        nullable=False,
    )
    # Physical column mirroring window.phase for DB-level partial unique enforcement (SCR-04)
    phase: Mapped[str] = mapped_column(String(12), nullable=False)
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fyp_groups.group_id", ondelete="RESTRICT"), nullable=True
    )
    attempt_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    comsis_confirmed_at: Mapped[TimestampNullable]
    submitted_at: Mapped[TimestampNullable]
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    decided_at: Mapped[TimestampNullable]
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class EligibilityCheck(Base):
    """Historical credit/prerequisite recalculation snapshot per registration (M02)."""

    __tablename__ = "eligibility_checks"
    __table_args__ = (
        CheckConstraint("earned_credits >= 0", name="earned_credits_nonneg"),
        CheckConstraint(
            "required_credits IS NULL OR required_credits >= 0", name="required_credits_nonneg"
        ),
        CheckConstraint(in_list_sql("status", ELIGIBILITY_STATUSES), name="elig_status_valid"),
        # Blocks automated eligible status if required_credits policy is unconfigured
        CheckConstraint(
            "status <> 'eligible' OR required_credits IS NOT NULL",
            name="elig_requires_configured_policy",
        ),
        Index("ix_eligibility_checks_reg_time", "registration_id", "calculated_at"),
    )

    eligibility_id: Mapped[UUIDPk]
    registration_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fyp_registrations.registration_id", ondelete="RESTRICT"),
        nullable=False,
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("academic_policies.policy_id", ondelete="RESTRICT"),
        nullable=False,
    )
    earned_credits: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    required_credits: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    failed_or_missing: Mapped[dict] = mapped_column(JSONB, nullable=False)
    result_evidence: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    reviewed_at: Mapped[TimestampNullable]
    review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
