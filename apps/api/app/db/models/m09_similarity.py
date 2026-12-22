"""Domain M09 — Proposal Similarity (5 ERD V4 entities + pgvector 1536-dim HNSW index)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CHAR,
    Boolean,
    CheckConstraint,
    Date,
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
    JOB_STATUSES,
    POLICY_STATUSES,
    SIMILARITY_OVERRIDE_DECISIONS,
    SIMILARITY_SEARCH_KINDS,
    CreatedAtCol,
    TimestampNullable,
    UUIDPk,
    in_list_sql,
)


class SimilarityRule(Base):
    """Immutable versioned similarity threshold (75%) and 3-year reuse lock policy (M09)."""

    __tablename__ = "similarity_rules"
    __table_args__ = (
        CheckConstraint(
            "flag_threshold_pct > 0 AND flag_threshold_pct <= 100", name="sim_threshold_bounds"
        ),
        CheckConstraint("reuse_lock_years >= 1", name="reuse_lock_positive"),
        CheckConstraint(in_list_sql("status", POLICY_STATUSES), name="sim_rule_status_valid"),
        Index("uq_similarity_rules_version_ci", text("lower(btrim(version))"), unique=True),
    )

    similarity_rule_id: Mapped[UUIDPk]
    version: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    flag_threshold_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    reuse_lock_years: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    algorithm_version: Mapped[str] = mapped_column(String(120), nullable=False)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    approved_at: Mapped[TimestampNullable]
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")


class ProposalEmbedding(Base):
    """Versioned L2-normalized vector embeddings of proposal text (M09; SCR-11)."""

    __tablename__ = "proposal_embeddings"
    __table_args__ = (
        UniqueConstraint(
            "proposal_version_id",
            "model_id",
            "model_version",
            "content_hash",
            name="uq_proposal_embeddings_ver_model",
        ),
        CheckConstraint("dimensions > 0", name="embedding_dims_positive"),
        CheckConstraint("char_length(content_hash) = 64", name="content_hash_hex_len"),
        CheckConstraint("vector_dims(embedding) = dimensions", name="embedding_dims_match_vector"),
        Index("ix_proposal_embeddings_model", "model_id", "model_version", "dimensions"),
        # Partial expression HNSW index for provisional 1536-dim gemini-embedding-001 (SCR-11)
        Index(
            "ix_proposal_embeddings_hnsw_1536",
            text("(embedding::vector(1536)) vector_cosine_ops"),
            postgresql_using="hnsw",
            postgresql_where=text("dimensions = 1536"),
        ),
    )

    embedding_id: Mapped[UUIDPk]
    proposal_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("proposal_versions.proposal_version_id", ondelete="RESTRICT"),
        nullable=False,
    )
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(), nullable=False)
    created_at: Mapped[CreatedAtCol]


class SimilarityCheckRun(Base):
    """Auditable formal proposal/scope similarity check or student self-service search (M09)."""

    __tablename__ = "similarity_check_runs"
    __table_args__ = (
        CheckConstraint(
            in_list_sql("search_kind", SIMILARITY_SEARCH_KINDS), name="search_kind_valid"
        ),
        CheckConstraint(in_list_sql("status", JOB_STATUSES), name="sim_run_status_valid"),
        CheckConstraint("char_length(query_digest) = 64", name="query_digest_hex_len"),
        # Formal runs require exact XOR target; self-service runs have both targets NULL
        CheckConstraint(
            "(search_kind = 'formal_proposal' AND proposal_version_id IS NOT NULL AND scope_version_id IS NULL) OR "
            "(search_kind = 'formal_scope' AND scope_version_id IS NOT NULL AND proposal_version_id IS NULL) OR "
            "(search_kind = 'self_service' AND proposal_version_id IS NULL AND scope_version_id IS NULL)",
            name="sim_run_target_matches_kind",
        ),
        Index("ix_similarity_runs_requester_time", "requested_by", "requested_at"),
    )

    run_id: Mapped[UUIDPk]
    similarity_rule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("similarity_rules.similarity_rule_id", ondelete="RESTRICT"),
        nullable=False,
    )
    requested_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    proposal_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("proposal_versions.proposal_version_id", ondelete="RESTRICT"),
        nullable=True,
    )
    scope_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scope_versions.scope_version_id", ondelete="RESTRICT"),
        nullable=True,
    )
    search_kind: Mapped[str] = mapped_column(String(24), nullable=False)
    query_digest: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[TimestampNullable]


class SimilarityMatch(Base):
    """Ranked similarity match with score, original proposal date, and 3-year lock date (M09)."""

    __tablename__ = "similarity_matches"
    __table_args__ = (
        UniqueConstraint("run_id", "matched_proposal_version_id", name="uq_sim_match_target"),
        UniqueConstraint("run_id", "match_rank", name="uq_sim_match_rank"),
        CheckConstraint(
            "similarity_pct >= 0 AND similarity_pct <= 100", name="sim_match_pct_bounds"
        ),
        CheckConstraint("match_rank >= 1", name="sim_match_rank_positive"),
    )

    match_id: Mapped[UUIDPk]
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("similarity_check_runs.run_id", ondelete="RESTRICT"),
        nullable=False,
    )
    matched_proposal_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("proposal_versions.proposal_version_id", ondelete="RESTRICT"),
        nullable=False,
    )
    similarity_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    match_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    matched_original_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    flagged: Mapped[bool] = mapped_column(Boolean, nullable=False)
    lock_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    evidence: Mapped[dict | None] = mapped_column(JSONB, nullable=True)


class SimilarityOverride(Base):
    """Coordinator reuse override for a formal similarity match with mandatory reason (M09)."""

    __tablename__ = "similarity_overrides"
    __table_args__ = (
        CheckConstraint(
            in_list_sql("decision", SIMILARITY_OVERRIDE_DECISIONS), name="sim_override_valid"
        ),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= approved_at", name="sim_override_dates_ordered"
        ),
        Index(
            "uq_similarity_override_active",
            "match_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    override_id: Mapped[UUIDPk]
    match_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("similarity_matches.match_id", ondelete="RESTRICT"),
        nullable=False,
    )
    approved_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    approved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    revoked_at: Mapped[TimestampNullable]
