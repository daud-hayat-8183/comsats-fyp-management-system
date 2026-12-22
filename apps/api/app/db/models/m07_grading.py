"""Domain M07 — Rubrics, Grades & Publication (13 ERD V4 entities)."""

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
    Integer,
    Numeric,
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
    ADJUSTMENT_TYPES,
    EVALUATION_STATUSES,
    PHASES_GRADED,
    POLICY_STATUSES,
    PUBLICATION_STATUSES,
    SCORE_SCALES,
    SUPERVISOR_MARK_STATUSES,
    CreatedAtCol,
    OptimisticConcurrencyMixin,
    TimestampNullable,
    UUIDPk,
    in_list_sql,
)


class GradingScheme(Base):
    """Immutable versioned grading scheme activated per batch (M07)."""

    __tablename__ = "grading_schemes"
    __table_args__ = (
        CheckConstraint(in_list_sql("status", POLICY_STATUSES), name="scheme_status_valid"),
        Index("uq_grading_schemes_version_ci", text("lower(btrim(version))"), unique=True),
    )

    scheme_id: Mapped[UUIDPk]
    scheme_name: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    approved_at: Mapped[TimestampNullable]


class SchemePhase(Base):
    """Evaluation vs supervisor percentage shares per credit-bearing phase (FYP1/FYP2) (M07)."""

    __tablename__ = "scheme_phases"
    __table_args__ = (
        UniqueConstraint("scheme_id", "phase", name="uq_scheme_phases_pair"),
        CheckConstraint(in_list_sql("phase", PHASES_GRADED), name="scheme_phase_graded_only"),
        CheckConstraint(
            "evaluation_share_pct >= 0 AND supervisor_share_pct >= 0 AND "
            "evaluation_share_pct + supervisor_share_pct = 100.00",
            name="scheme_shares_sum_100",
        ),
        CheckConstraint("supervisor_raw_max > 0", name="supervisor_raw_max_positive"),
    )

    scheme_phase_id: Mapped[UUIDPk]
    scheme_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("grading_schemes.scheme_id", ondelete="RESTRICT"),
        nullable=False,
    )
    phase: Mapped[str] = mapped_column(String(12), nullable=False)
    evaluation_share_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    supervisor_share_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    supervisor_raw_max: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)


class SchemeComponent(Base):
    """Component weights, ordering, and configurable raw maxima per scheme phase (M07)."""

    __tablename__ = "scheme_components"
    __table_args__ = (
        UniqueConstraint(
            "scheme_phase_id", "milestone_type_id", name="uq_scheme_comp_milestone"
        ),
        UniqueConstraint("scheme_phase_id", "sequence", name="uq_scheme_comp_sequence"),
        CheckConstraint("raw_max IS NULL OR raw_max > 0", name="comp_raw_max_positive"),
        CheckConstraint("weight_pct > 0 AND weight_pct <= 100", name="comp_weight_bounds"),
        CheckConstraint("sequence >= 1", name="comp_sequence_positive"),
    )

    component_id: Mapped[UUIDPk]
    scheme_phase_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scheme_phases.scheme_phase_id", ondelete="RESTRICT"),
        nullable=False,
    )
    milestone_type_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("milestone_definitions.milestone_type_id", ondelete="RESTRICT"),
        nullable=False,
    )
    component_name: Mapped[str] = mapped_column(String(150), nullable=False)
    raw_max: Mapped[Decimal | None] = mapped_column(Numeric(7, 2), nullable=True)
    weight_pct: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    sequence: Mapped[int] = mapped_column(SmallInteger, nullable=False)


class GradeBand(Base):
    """Official letter-grade cutoff thresholds and pass flags per scheme phase (M07)."""

    __tablename__ = "grade_bands"
    __table_args__ = (
        UniqueConstraint("scheme_phase_id", "letter_grade", name="uq_grade_bands_letter"),
        UniqueConstraint("scheme_phase_id", "minimum_score", name="uq_grade_bands_min_score"),
        CheckConstraint("minimum_score >= 0 AND minimum_score <= 100", name="grade_min_bounds"),
    )

    grade_band_id: Mapped[UUIDPk]
    scheme_phase_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scheme_phases.scheme_phase_id", ondelete="RESTRICT"),
        nullable=False,
    )
    letter_grade: Mapped[str] = mapped_column(String(10), nullable=False)
    minimum_score: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    is_pass: Mapped[bool] = mapped_column(Boolean, nullable=False)


class Rubric(Base):
    """Versioned evaluation rubric bound to milestone and optional graded component (M07)."""

    __tablename__ = "rubrics"
    __table_args__ = (
        UniqueConstraint(
            "milestone_type_id", "rubric_name", "version", name="uq_rubrics_type_name_ver"
        ),
        CheckConstraint(in_list_sql("status", POLICY_STATUSES), name="rubric_status_valid"),
        CheckConstraint(
            "min_acceptance_total IS NULL OR min_acceptance_total >= 0",
            name="rubric_min_total_nonneg",
        ),
        # Credit-bearing rubrics must reference a graded scheme component
        CheckConstraint(
            "is_credit_bearing = FALSE OR component_id IS NOT NULL",
            name="credit_rubric_requires_component",
        ),
    )

    rubric_id: Mapped[UUIDPk]
    milestone_type_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("milestone_definitions.milestone_type_id", ondelete="RESTRICT"),
        nullable=False,
    )
    component_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scheme_components.component_id", ondelete="RESTRICT"),
        nullable=True,
    )
    rubric_name: Mapped[str] = mapped_column(String(150), nullable=False)
    version: Mapped[str] = mapped_column(String(30), nullable=False)
    is_credit_bearing: Mapped[bool] = mapped_column(Boolean, nullable=False)
    min_acceptance_total: Mapped[Decimal | None] = mapped_column(Numeric(7, 2), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    approved_at: Mapped[TimestampNullable]


class RubricCriterion(Base):
    """Individual rubric criterion, maximum marks, CLO mapping, and display order (M07)."""

    __tablename__ = "rubric_criteria"
    __table_args__ = (
        UniqueConstraint("rubric_id", "sequence", name="uq_rubric_criteria_seq"),
        CheckConstraint("max_marks > 0", name="criterion_max_positive"),
        CheckConstraint(
            "min_acceptance_marks IS NULL OR "
            "(min_acceptance_marks >= 0 AND min_acceptance_marks <= max_marks)",
            name="criterion_min_bounds",
        ),
        CheckConstraint("sequence >= 1", name="criterion_seq_positive"),
    )

    criterion_id: Mapped[UUIDPk]
    rubric_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rubrics.rubric_id", ondelete="RESTRICT"), nullable=False
    )
    criterion_name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    max_marks: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    min_acceptance_marks: Mapped[Decimal | None] = mapped_column(Numeric(7, 2), nullable=True)
    sequence: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    clo_codes: Mapped[list | None] = mapped_column(JSONB, nullable=True)


class RubricPerformanceBand(Base):
    """Criterion performance level descriptors (POINT or PERCENT scale) (M07)."""

    __tablename__ = "rubric_performance_bands"
    __table_args__ = (
        UniqueConstraint("criterion_id", "sequence", name="uq_rubric_bands_seq"),
        CheckConstraint(in_list_sql("score_scale", SCORE_SCALES), name="band_scale_valid"),
        CheckConstraint(
            "min_score IS NULL OR max_score IS NULL OR max_score >= min_score",
            name="band_scores_ordered",
        ),
        CheckConstraint("sequence >= 1", name="band_seq_positive"),
    )

    band_id: Mapped[UUIDPk]
    criterion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rubric_criteria.criterion_id", ondelete="RESTRICT"),
        nullable=False,
    )
    band_name: Mapped[str] = mapped_column(String(40), nullable=False)
    score_scale: Mapped[str] = mapped_column(String(16), nullable=False)
    min_score: Mapped[Decimal | None] = mapped_column(Numeric(7, 2), nullable=True)
    max_score: Mapped[Decimal | None] = mapped_column(Numeric(7, 2), nullable=True)
    descriptor: Mapped[str] = mapped_column(Text, nullable=False)
    sequence: Mapped[int] = mapped_column(SmallInteger, nullable=False)


class Evaluation(OptimisticConcurrencyMixin, Base):
    """Evaluator scoring sheet targeting either whole group or individual membership (M07; SCR-03)."""

    __tablename__ = "evaluations"
    __table_args__ = (
        CheckConstraint(in_list_sql("status", EVALUATION_STATUSES), name="eval_status_valid"),
        # Dual partial unique indexes handle PostgreSQL NULL semantics safely (SCR-03)
        Index(
            "uq_evaluations_group_sheet",
            "session_id",
            "evaluator_id",
            unique=True,
            postgresql_where=text("membership_id IS NULL"),
        ),
        Index(
            "uq_evaluations_member_sheet",
            "session_id",
            "evaluator_id",
            "membership_id",
            unique=True,
            postgresql_where=text("membership_id IS NOT NULL"),
        ),
        Index("ix_evaluations_evaluator_status", "evaluator_id", "status"),
        Index("ix_evaluations_session_status", "session_id", "status"),
    )

    evaluation_id: Mapped[UUIDPk]
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("evaluation_sessions.session_id", ondelete="RESTRICT"),
        nullable=False,
    )
    evaluator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    membership_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_members.membership_id", ondelete="RESTRICT"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    overall_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    signed_sheet_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stored_files.file_id", ondelete="RESTRICT"), nullable=True
    )
    created_at: Mapped[CreatedAtCol]
    submitted_at: Mapped[TimestampNullable]
    locked_at: Mapped[TimestampNullable]
    released_at: Mapped[TimestampNullable]


class EvaluationScore(Base):
    """Criterion-level mark on a single evaluator sheet (no manual total stored) (M07)."""

    __tablename__ = "evaluation_scores"
    __table_args__ = (
        UniqueConstraint("evaluation_id", "criterion_id", name="uq_eval_score_criterion"),
        CheckConstraint("obtained_marks >= 0", name="obtained_marks_nonneg"),
    )

    score_id: Mapped[UUIDPk]
    evaluation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("evaluations.evaluation_id", ondelete="RESTRICT"),
        nullable=False,
    )
    criterion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rubric_criteria.criterion_id", ondelete="RESTRICT"),
        nullable=False,
    )
    obtained_marks: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)


class SupervisorMark(OptimisticConcurrencyMixin, Base):
    """Individual supervisor score for a credit-bearing phase registration (M07)."""

    __tablename__ = "supervisor_marks"
    __table_args__ = (
        UniqueConstraint(
            "registration_id", "supervisor_assignment_id", name="uq_supervisor_mark_reg_assign"
        ),
        CheckConstraint("marks >= 0", name="sup_marks_nonneg"),
        CheckConstraint(in_list_sql("status", SUPERVISOR_MARK_STATUSES), name="sup_mark_status_valid"),
        Index("ix_supervisor_marks_phase", "scheme_phase_id"),
    )

    supervisor_mark_id: Mapped[UUIDPk]
    registration_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fyp_registrations.registration_id", ondelete="RESTRICT"),
        nullable=False,
    )
    supervisor_assignment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("supervisor_assignments.supervisor_assignment_id", ondelete="RESTRICT"),
        nullable=False,
    )
    scheme_phase_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scheme_phases.scheme_phase_id", ondelete="RESTRICT"),
        nullable=False,
    )
    progress_report_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("supervisor_progress_reports.report_id", ondelete="RESTRICT"),
        nullable=True,
    )
    marks: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    entered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    locked_at: Mapped[TimestampNullable]


class GradeAdjustment(Base):
    """Authorized discretionary penalty (e.g., Job Fair absence) or grade override (M07)."""

    __tablename__ = "grade_adjustments"
    __table_args__ = (
        CheckConstraint(in_list_sql("adjustment_type", ADJUSTMENT_TYPES), name="adj_type_valid"),
        CheckConstraint(
            "num_nonnulls(adjustment_value, override_grade) >= 1", name="adj_value_or_grade"
        ),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= approved_at", name="adj_dates_ordered"
        ),
        Index("ix_grade_adjustments_reg", "registration_id"),
    )

    adjustment_id: Mapped[UUIDPk]
    registration_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fyp_registrations.registration_id", ondelete="RESTRICT"),
        nullable=False,
    )
    adjustment_type: Mapped[str] = mapped_column(String(30), nullable=False)
    job_fair_participation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("job_fair_participations.participation_id", ondelete="RESTRICT"),
        nullable=True,
    )
    adjustment_value: Mapped[Decimal | None] = mapped_column(Numeric(7, 2), nullable=True)
    override_grade: Mapped[str | None] = mapped_column(String(10), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    approved_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    approved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    revoked_at: Mapped[TimestampNullable]


class ResultPublication(Base):
    """Versioned batch-level results closure and release revision (M07)."""

    __tablename__ = "result_publications"
    __table_args__ = (
        UniqueConstraint("batch_id", "scheme_phase_id", "revision_no", name="uq_result_pub_rev"),
        CheckConstraint("revision_no >= 1", name="pub_rev_positive"),
        CheckConstraint(in_list_sql("status", PUBLICATION_STATUSES), name="pub_status_valid"),
        Index(
            "uq_result_pub_current_released",
            "batch_id",
            "scheme_phase_id",
            unique=True,
            postgresql_where=text("status = 'released'"),
        ),
    )

    publication_id: Mapped[UUIDPk]
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("batches.batch_id", ondelete="RESTRICT"), nullable=False
    )
    scheme_phase_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scheme_phases.scheme_phase_id", ondelete="RESTRICT"),
        nullable=False,
    )
    revision_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    closed_at: Mapped[TimestampNullable]
    released_at: Mapped[TimestampNullable]
    released_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )


class StudentResult(Base):
    """Append-only derived publication snapshot with numeric(12,6) precision (M07)."""

    __tablename__ = "student_results"
    __table_args__ = (
        UniqueConstraint("publication_id", "registration_id", name="uq_student_result_pub_reg"),
        Index("ix_student_results_registration", "registration_id"),
    )

    result_id: Mapped[UUIDPk]
    publication_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("result_publications.publication_id", ondelete="RESTRICT"),
        nullable=False,
    )
    registration_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fyp_registrations.registration_id", ondelete="RESTRICT"),
        nullable=False,
    )
    evaluation_score: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    supervisor_score: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    final_score: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    letter_grade: Mapped[str | None] = mapped_column(String(10), nullable=True)
    is_pass: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    calculation_details: Mapped[dict] = mapped_column(JSONB, nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
