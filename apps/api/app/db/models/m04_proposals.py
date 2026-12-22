"""Domain M04 — Project Ideas, Scope & Proposals (12 ERD V4 entities)."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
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
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.common import (
    DIFFICULTY_LEVELS,
    IDEA_REVIEW_DECISIONS,
    IDEA_STATUSES,
    PROPOSAL_ORIGINS,
    PROPOSAL_OUTCOMES,
    RESOURCE_VISIBILITIES,
    CreatedAtCol,
    OptimisticConcurrencyMixin,
    TimestampNullable,
    UUIDPk,
    in_list_sql,
)


class ProjectIdea(OptimisticConcurrencyMixin, Base):
    """Multi-role project idea submissions (industry, faculty, student, individual) (M04)."""

    __tablename__ = "project_ideas"
    __table_args__ = (
        CheckConstraint(in_list_sql("difficulty_level", DIFFICULTY_LEVELS), name="idea_diff_valid"),
        CheckConstraint(in_list_sql("status", IDEA_STATUSES), name="idea_status_valid"),
        Index("ix_project_ideas_status_cutoff", "status", "submission_cutoff"),
        Index("ix_project_ideas_representative", "representative_id"),
    )

    idea_id: Mapped[UUIDPk]
    submitted_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    representative_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("industry_representatives.representative_id", ondelete="RESTRICT"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    problem_statement: Mapped[str] = mapped_column(Text, nullable=False)
    difficulty_level: Mapped[str] = mapped_column(String(24), nullable=False)
    data_available: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration: Mapped[str | None] = mapped_column(String(100), nullable=True)
    confidentiality_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    submission_cutoff: Mapped[TimestampNullable]
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    created_at: Mapped[CreatedAtCol]


class IdeaReview(Base):
    """Coordinator idea review history including decisions and reasons (M04)."""

    __tablename__ = "idea_reviews"
    __table_args__ = (
        CheckConstraint(in_list_sql("decision", IDEA_REVIEW_DECISIONS), name="idea_review_valid"),
        Index("ix_idea_reviews_idea_time", "idea_id", "reviewed_at"),
    )

    idea_review_id: Mapped[UUIDPk]
    idea_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_ideas.idea_id", ondelete="RESTRICT"), nullable=False
    )
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ProjectIdeaDeliverable(Base):
    """Ordered expected artifacts for a suggested idea (M04)."""

    __tablename__ = "project_idea_deliverables"
    __table_args__ = (
        UniqueConstraint("idea_id", "sequence", name="uq_idea_deliverables_seq"),
        CheckConstraint("sequence >= 1", name="deliverable_seq_positive"),
    )

    deliverable_id: Mapped[UUIDPk]
    idea_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_ideas.idea_id", ondelete="RESTRICT"), nullable=False
    )
    deliverable_description: Mapped[str] = mapped_column(Text, nullable=False)
    sequence: Mapped[int] = mapped_column(SmallInteger, nullable=False)


class ProjectIdeaSkill(Base):
    """Normalized prerequisite skill tags used for student idea filtering (M04)."""

    __tablename__ = "project_idea_skills"
    __table_args__ = (
        UniqueConstraint("idea_id", "skill_name", name="uq_idea_skills_name"),
        Index(
            "uq_project_idea_skills_ci",
            "idea_id",
            text("lower(btrim(skill_name))"),
            unique=True,
        ),
    )

    skill_id: Mapped[UUIDPk]
    idea_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_ideas.idea_id", ondelete="RESTRICT"), nullable=False
    )
    skill_name: Mapped[str] = mapped_column(String(120), nullable=False)


class ProjectIdeaResource(Base):
    """References or coordinator-approved private data resources for an idea (M04)."""

    __tablename__ = "project_idea_resources"
    __table_args__ = (
        CheckConstraint(in_list_sql("visibility", RESOURCE_VISIBILITIES), name="resource_vis_valid"),
        CheckConstraint(
            "num_nonnulls(resource_url, file_id) >= 1", name="resource_url_or_file_required"
        ),
        Index("ix_project_idea_resources_idea", "idea_id"),
    )

    resource_id: Mapped[UUIDPk]
    idea_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_ideas.idea_id", ondelete="RESTRICT"), nullable=False
    )
    resource_name: Mapped[str] = mapped_column(String(200), nullable=False)
    resource_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stored_files.file_id", ondelete="RESTRICT"), nullable=True
    )
    resource_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    visibility: Mapped[str] = mapped_column(
        String(24), nullable=False, default="private_coordinator"
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )


class IdeaAllocation(Base):
    """Historical exclusive claim of a project idea by an FYP group (M04)."""

    __tablename__ = "idea_allocations"
    __table_args__ = (
        CheckConstraint(
            "released_at IS NULL OR released_at >= allocated_at", name="alloc_dates_ordered"
        ),
        Index(
            "uq_idea_alloc_active_idea",
            "idea_id",
            unique=True,
            postgresql_where=text("released_at IS NULL"),
        ),
        Index(
            "uq_idea_alloc_active_group",
            "group_id",
            unique=True,
            postgresql_where=text("released_at IS NULL"),
        ),
    )

    allocation_id: Mapped[UUIDPk]
    idea_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_ideas.idea_id", ondelete="RESTRICT"), nullable=False
    )
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fyp_groups.group_id", ondelete="RESTRICT"), nullable=False
    )
    allocated_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    allocated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    released_at: Mapped[TimestampNullable]


class Proposal(Base):
    """Unified canonical live and archived proposal identity (M04)."""

    __tablename__ = "proposals"
    __table_args__ = (
        CheckConstraint(in_list_sql("origin", PROPOSAL_ORIGINS), name="proposal_origin_valid"),
        CheckConstraint(in_list_sql("outcome", PROPOSAL_OUTCOMES), name="proposal_outcome_valid"),
        # Live proposals require a group; imported historical archive records require source_reference
        CheckConstraint(
            "(origin = 'live' AND group_id IS NOT NULL) OR "
            "(origin = 'imported' AND source_reference IS NOT NULL)",
            name="proposal_origin_requirements",
        ),
        Index(
            "uq_proposals_active_accepted",
            "group_id",
            unique=True,
            postgresql_where=text(
                "group_id IS NOT NULL AND outcome = 'accepted' AND archived_at IS NULL"
            ),
        ),
        Index("ix_proposals_group_id", "group_id"),
        Index("ix_proposals_origin_date", "origin", "original_proposal_date"),
    )

    proposal_id: Mapped[UUIDPk]
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fyp_groups.group_id", ondelete="RESTRICT"), nullable=True
    )
    idea_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_ideas.idea_id", ondelete="RESTRICT"), nullable=True
    )
    origin: Mapped[str] = mapped_column(String(24), nullable=False, default="live")
    historical_batch: Mapped[str | None] = mapped_column(String(100), nullable=True)
    original_proposal_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    archived_at: Mapped[TimestampNullable]
    created_at: Mapped[CreatedAtCol]


class ProposalVersion(Base):
    """Immutable submitted proposal version used for similarity checks and defenses (M04)."""

    __tablename__ = "proposal_versions"
    __table_args__ = (
        UniqueConstraint("proposal_id", "version_no", name="uq_proposal_versions_no"),
        CheckConstraint("version_no >= 1", name="proposal_version_positive"),
        Index("ix_proposal_versions_title", "title"),
    )

    proposal_version_id: Mapped[UUIDPk]
    proposal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("proposals.proposal_id", ondelete="RESTRICT"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    scope_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scope_versions.scope_version_id", ondelete="RESTRICT"),
        nullable=True,
    )
    submission_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("submission_versions.submission_version_id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    submitted_at: Mapped[TimestampNullable]
    created_at: Mapped[CreatedAtCol]


class Scope(Base):
    """Logical scope identity owned 1:0..1 by an FYP group (M04; SCR-02 UQ fix)."""

    __tablename__ = "scopes"
    __table_args__ = (UniqueConstraint("group_id", name="uq_scopes_group_id"),)

    scope_id: Mapped[UUIDPk]
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fyp_groups.group_id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[CreatedAtCol]


class ScopeVersion(Base):
    """Structured ~500-word scope versions (Scope Presentation Form Section B) (M04)."""

    __tablename__ = "scope_versions"
    __table_args__ = (
        UniqueConstraint("scope_id", "version_no", name="uq_scope_versions_no"),
        CheckConstraint("version_no >= 1", name="scope_version_positive"),
    )

    scope_version_id: Mapped[UUIDPk]
    scope_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("scopes.scope_id", ondelete="RESTRICT"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    problem_statement: Mapped[str] = mapped_column(Text, nullable=False)
    data_description: Mapped[str] = mapped_column(Text, nullable=False)
    methods: Mapped[str] = mapped_column(Text, nullable=False)
    expected_deliverables: Mapped[str] = mapped_column(Text, nullable=False)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("industry_organizations.organization_id", ondelete="RESTRICT"),
        nullable=True,
    )
    submission_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("submission_versions.submission_version_id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    submitted_at: Mapped[TimestampNullable]
    created_at: Mapped[CreatedAtCol]


class ScopeObjective(Base):
    """Ordered structured objectives (2-4 at submission) for a scope version (M04)."""

    __tablename__ = "scope_objectives"
    __table_args__ = (
        UniqueConstraint("scope_version_id", "sequence", name="uq_scope_objectives_seq"),
        CheckConstraint("sequence >= 1", name="objective_seq_positive"),
    )

    objective_id: Mapped[UUIDPk]
    scope_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scope_versions.scope_version_id", ondelete="RESTRICT"),
        nullable=False,
    )
    objective_text: Mapped[str] = mapped_column(Text, nullable=False)
    sequence: Mapped[int] = mapped_column(SmallInteger, nullable=False)


class ScopeDeclaration(Base):
    """Individual student originality & finalization declaration (Scope Form Section D) (M04)."""

    __tablename__ = "scope_declarations"
    __table_args__ = (
        UniqueConstraint("scope_version_id", "membership_id", name="uq_scope_declarations_member"),
    )

    declaration_id: Mapped[UUIDPk]
    scope_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scope_versions.scope_version_id", ondelete="RESTRICT"),
        nullable=False,
    )
    membership_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_members.membership_id", ondelete="RESTRICT"),
        nullable=False,
    )
    declared_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    evidence_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stored_files.file_id", ondelete="RESTRICT"), nullable=True
    )
