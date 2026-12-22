"""Domain M11 — Optional Feature-Flagged RAG Extension (6 ERD V4 entities)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CHAR,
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
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.common import (
    JOB_STATUSES,
    KNOWLEDGE_SOURCE_TYPES,
    KNOWLEDGE_VISIBILITIES,
    CreatedAtCol,
    TimestampNullable,
    UUIDPk,
    in_list_sql,
)


class KnowledgeDocument(Base):
    """Coordinator-approved RAG knowledge source strictly separate from student search (M11)."""

    __tablename__ = "knowledge_documents"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(file_id, proposal_version_id) = 1", name="knowledge_source_xor"
        ),
        CheckConstraint(
            in_list_sql("source_type", KNOWLEDGE_SOURCE_TYPES), name="knowledge_source_type_valid"
        ),
        CheckConstraint(
            in_list_sql("visibility", KNOWLEDGE_VISIBILITIES), name="knowledge_visibility_valid"
        ),
        CheckConstraint(
            "revoked_at IS NULL OR approved_at IS NULL OR revoked_at >= approved_at",
            name="knowledge_revoked_ordered",
        ),
        Index("ix_knowledge_documents_active", "visibility", "approved_at", "revoked_at"),
    )

    knowledge_document_id: Mapped[UUIDPk]
    file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stored_files.file_id", ondelete="RESTRICT"), nullable=True
    )
    proposal_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("proposal_versions.proposal_version_id", ondelete="RESTRICT"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source_reference: Mapped[str] = mapped_column(Text, nullable=False)
    visibility: Mapped[str] = mapped_column(String(24), nullable=False, default="restricted")
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    approved_at: Mapped[TimestampNullable]
    revoked_at: Mapped[TimestampNullable]


class KnowledgeAccessRule(Base):
    """Explicit default-deny role/group ACL rules checked in SQL prior to RAG retrieval (M11)."""

    __tablename__ = "knowledge_access_rules"
    __table_args__ = (
        CheckConstraint("num_nonnulls(role_id, group_id) >= 1", name="acl_requires_scope"),
        CheckConstraint("revoked_at IS NULL OR revoked_at >= granted_at", name="acl_dates_ordered"),
        Index("ix_knowledge_acl_doc_active", "knowledge_document_id", "revoked_at"),
        Index("ix_knowledge_acl_role_group", "role_id", "group_id"),
    )

    access_rule_id: Mapped[UUIDPk]
    knowledge_document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("knowledge_documents.knowledge_document_id", ondelete="RESTRICT"),
        nullable=False,
    )
    role_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("roles.role_id", ondelete="RESTRICT"), nullable=True
    )
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fyp_groups.group_id", ondelete="RESTRICT"), nullable=True
    )
    granted_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    revoked_at: Mapped[TimestampNullable]


class DocumentChunk(Base):
    """Indexed text slices with citation location and 1536-dim pgvector HNSW index (M11; SCR-11)."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint(
            "knowledge_document_id",
            "chunk_no",
            "model_id",
            "model_version",
            name="uq_document_chunks_ver_model",
        ),
        CheckConstraint("chunk_no >= 1", name="chunk_no_positive"),
        CheckConstraint("dimensions > 0", name="chunk_dims_positive"),
        CheckConstraint("char_length(content_hash) = 64", name="chunk_hash_hex_len"),
        CheckConstraint("vector_dims(embedding) = dimensions", name="chunk_dims_match_vector"),
        Index("ix_document_chunks_model", "model_id", "model_version", "dimensions"),
        Index(
            "ix_document_chunks_hnsw_1536",
            text("(embedding::vector(1536)) vector_cosine_ops"),
            postgresql_using="hnsw",
            postgresql_where=text("dimensions = 1536"),
        ),
    )

    chunk_id: Mapped[UUIDPk]
    knowledge_document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("knowledge_documents.knowledge_document_id", ondelete="RESTRICT"),
        nullable=False,
    )
    chunk_no: Mapped[int] = mapped_column(Integer, nullable=False)
    source_location: Mapped[str] = mapped_column(String(150), nullable=False)
    content_text: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(), nullable=False)
    created_at: Mapped[CreatedAtCol]


class DocumentProcessingJob(Base):
    """Durable async document/embedding processing with leases & retry backoff (M11; SCR-07)."""

    __tablename__ = "document_processing_jobs"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(knowledge_document_id, proposal_version_id) = 1",
            name="proc_job_target_xor",
        ),
        CheckConstraint(in_list_sql("status", JOB_STATUSES), name="proc_job_status_valid"),
        CheckConstraint(
            "attempt_count >= 0 AND max_attempts >= 1", name="proc_job_attempts_valid"
        ),
        Index(
            "ix_doc_proc_jobs_claimable",
            "next_run_at",
            postgresql_where=text("status IN ('queued', 'retry_scheduled')"),
        ),
        Index(
            "ix_doc_proc_jobs_running_lease",
            "lease_expires_at",
            postgresql_where=text("status = 'running'"),
        ),
    )

    job_id: Mapped[UUIDPk]
    knowledge_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("knowledge_documents.knowledge_document_id", ondelete="RESTRICT"),
        nullable=True,
    )
    proposal_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("proposal_versions.proposal_version_id", ondelete="RESTRICT"),
        nullable=True,
    )
    job_type: Mapped[str] = mapped_column(String(30), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[CreatedAtCol]
    completed_at: Mapped[TimestampNullable]
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Physical lease & retry tracking columns for zero-cost PostgreSQL worker (SCR-07)
    locked_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    lease_expires_at: Mapped[TimestampNullable]
    next_run_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    max_attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=5)
    last_error_code: Mapped[str | None] = mapped_column(String(60), nullable=True)


class RagQueryLog(Base):
    """Minimal RAG retrieval request metadata (digest only; no raw sensitive prompts) (M11)."""

    __tablename__ = "rag_query_logs"
    __table_args__ = (
        CheckConstraint(in_list_sql("status", JOB_STATUSES), name="rag_query_status_valid"),
        CheckConstraint("char_length(query_digest) = 64", name="rag_query_digest_hex_len"),
        Index("ix_rag_query_logs_actor_time", "requested_by", "requested_at"),
    )

    query_id: Mapped[UUIDPk]
    requested_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    query_digest: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[TimestampNullable]


class RagRetrievalSource(Base):
    """Provenance of ACL-authorized chunks cited in a RAG query response (M11)."""

    __tablename__ = "rag_retrieval_sources"
    __table_args__ = (
        UniqueConstraint("query_id", "chunk_id", name="uq_rag_retrieval_chunk"),
        UniqueConstraint("query_id", "rank", name="uq_rag_retrieval_rank"),
        CheckConstraint("rank >= 1", name="rag_rank_positive"),
    )

    retrieval_id: Mapped[UUIDPk]
    query_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rag_query_logs.query_id", ondelete="RESTRICT"),
        nullable=False,
    )
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_chunks.chunk_id", ondelete="RESTRICT"),
        nullable=False,
    )
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    relevance_score: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
