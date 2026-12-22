"""Phase 7 — Proposal Semantic Similarity (pgvector 1536-dim) & Feature-Flagged Permission-Filtered RAG."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.config import Settings, get_settings
from app.core.deps import (
    AuthenticatedActor,
    get_db,
    require_permission,
)
from app.core.errors import AppError
from app.core.security import sha256_hex
from app.db.models.m01_identity import Role, UserRole
from app.db.models.m03_groups import GroupMember
from app.db.models.m04_proposals import Proposal, ProposalVersion, ScopeVersion
from app.db.models.m06_documents import StoredFile
from app.db.models.m09_similarity import (
    ProposalEmbedding,
    SimilarityCheckRun,
    SimilarityMatch,
    SimilarityOverride,
    SimilarityRule,
)
from app.db.models.m11_rag import (
    DocumentChunk,
    KnowledgeAccessRule,
    KnowledgeDocument,
    RagQueryLog,
    RagRetrievalSource,
)
from app.integrations.ai_gemini import generate_embedding, generate_grounded_rag_answer

router = APIRouter(tags=["Similarity & RAG"])


def _add_years_safe(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:
        return d.replace(month=2, day=28, year=d.year + years)


def _vector_literal(vec: object) -> str:
    if isinstance(vec, str):
        return vec
    return "[" + ",".join(f"{float(v):.8f}" for v in vec) + "]"  # type: ignore[union-attr]


def _uuid_array_literal(values: list[str]) -> str:
    return "{" + ",".join(values) + "}"


class SimilarityRuleCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(min_length=2, max_length=30)
    flag_threshold_pct: Decimal = Field(default=Decimal("75.00"), gt=0, le=100)
    reuse_lock_years: int = Field(default=3, ge=1, le=20)
    algorithm_version: str = Field(default="gemini-embedding-001-1536-l2-cosine", max_length=120)
    approve_immediately: bool = False


class FormalSimilarityRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    search_kind: str = Field(pattern="^(formal_proposal|formal_scope)$")
    proposal_version_id: uuid.UUID | None = None
    scope_version_id: uuid.UUID | None = None
    similarity_rule_id: uuid.UUID | None = None
    top_k: int = Field(default=5, ge=1, le=20)


class StudentSelfSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=3, max_length=300)
    abstract_text: str = Field(min_length=15, max_length=6000)
    top_k: int = Field(default=5, ge=1, le=10)


class SimilarityOverrideRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str = Field(pattern="^(allow_reuse|reject_reuse)$")
    reason: str = Field(min_length=5, max_length=2000)


class RagQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=3, max_length=1500)
    top_k: int = Field(default=4, ge=1, le=8)


class KnowledgeDocumentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=3, max_length=250)
    source_type: str = Field(pattern="^(handbook|rubric|template|policy|proposal_metadata)$")
    source_reference: str = Field(min_length=2, max_length=500)
    visibility: str = Field(default="role_scoped", pattern="^(restricted|role_scoped|group_scoped)$")
    file_id: uuid.UUID | None = None
    proposal_version_id: uuid.UUID | None = None
    content_text: str = Field(min_length=20, max_length=40000)
    source_location: str = Field(default="Section 1", max_length=150)
    allowed_role_codes: list[str] = Field(default_factory=list)
    allowed_group_id: uuid.UUID | None = None
    approve_immediately: bool = True


async def _get_active_similarity_rule(
    db: AsyncSession, rule_id: uuid.UUID | None
) -> SimilarityRule:
    if rule_id is not None:
        rule = await db.get(SimilarityRule, rule_id)
        if rule is None:
            raise AppError("Similarity rule not found.", status_code=404, code="rule_not_found")
        return rule
    rule = (
        await db.execute(
            select(SimilarityRule)
            .where(SimilarityRule.status == "active")
            .order_by(SimilarityRule.approved_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if rule is None:
        raise AppError(
            "No active similarity rule is configured.",
            status_code=409,
            code="missing_similarity_rule",
        )
    return rule


async def _ensure_proposal_embedding(
    db: AsyncSession, pv: ProposalVersion, settings: Settings
) -> tuple[ProposalEmbedding, str, str | None]:
    text_body = f"{pv.title}\n\n{pv.summary}"
    content_hash = sha256_hex(text_body)
    emb_res = generate_embedding(text_body, settings, allow_local_fallback=True)
    if len(emb_res.vector) != settings.embedding_dimensions:
        raise AppError("Embedding dimension validation failed.", status_code=500, code="embedding_dim_mismatch")

    existing = (
        await db.execute(
            select(ProposalEmbedding).where(
                ProposalEmbedding.proposal_version_id == pv.proposal_version_id,
                ProposalEmbedding.model_id == emb_res.model_id,
                ProposalEmbedding.model_version == emb_res.model_version,
                ProposalEmbedding.content_hash == content_hash,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing, emb_res.provider_used, emb_res.warning

    pe = ProposalEmbedding(
        proposal_version_id=pv.proposal_version_id,
        model_id=emb_res.model_id,
        model_version=emb_res.model_version,
        dimensions=emb_res.dimensions,
        content_hash=content_hash,
        embedding=emb_res.vector,
    )
    db.add(pe)
    await db.flush()
    return pe, emb_res.provider_used, emb_res.warning


# ---------------------------------------------------------------------------
# Similarity Rules & Formal Similarity Runs
# ---------------------------------------------------------------------------


@router.get("/similarity/rules")
async def list_similarity_rules(
    _actor: AuthenticatedActor = Depends(require_permission("config:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = (await db.execute(select(SimilarityRule))).scalars().all()
    return [
        {
            "similarity_rule_id": str(r.similarity_rule_id),
            "version": r.version,
            "flag_threshold_pct": float(r.flag_threshold_pct),
            "reuse_lock_years": r.reuse_lock_years,
            "algorithm_version": r.algorithm_version,
            "status": r.status,
        }
        for r in rows
    ]


@router.post("/similarity/rules", status_code=status.HTTP_201_CREATED)
async def create_similarity_rule(
    payload: SimilarityRuleCreateRequest,
    actor: AuthenticatedActor = Depends(require_permission("similarity:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rule = SimilarityRule(
        version=payload.version,
        flag_threshold_pct=payload.flag_threshold_pct,
        reuse_lock_years=payload.reuse_lock_years,
        algorithm_version=payload.algorithm_version,
        status="active" if payload.approve_immediately else "draft",
        approved_by=actor.user_id if payload.approve_immediately else None,
        approved_at=datetime.now(UTC) if payload.approve_immediately else None,
    )
    db.add(rule)
    await db.flush()
    await db.commit()
    return {"similarity_rule_id": str(rule.similarity_rule_id), "status": rule.status}


@router.get("/similarity/runs")
async def list_similarity_runs(
    actor: AuthenticatedActor = Depends(require_permission("similarity:manage")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    runs = (
        await db.execute(
            select(SimilarityCheckRun).order_by(SimilarityCheckRun.requested_at.desc()).limit(50)
        )
    ).scalars().all()
    out = []
    for run in runs:
        matches = (
            await db.execute(
                select(SimilarityMatch, ProposalVersion, Proposal)
                .join(
                    ProposalVersion,
                    ProposalVersion.proposal_version_id == SimilarityMatch.matched_proposal_version_id,
                )
                .join(Proposal, Proposal.proposal_id == ProposalVersion.proposal_id)
                .where(SimilarityMatch.run_id == run.run_id)
                .order_by(SimilarityMatch.match_rank)
            )
        ).all()
        out.append(
            {
                "run_id": str(run.run_id),
                "search_kind": run.search_kind,
                "proposal_version_id": str(run.proposal_version_id) if run.proposal_version_id else None,
                "scope_version_id": str(run.scope_version_id) if run.scope_version_id else None,
                "status": run.status,
                "requested_at": run.requested_at.isoformat(),
                "completed_at": run.completed_at.isoformat() if run.completed_at else None,
                "disclaimer": "Semantic similarity is an advisory coordinator check and is NOT an official Turnitin plagiarism report.",
                "matches": [
                    {
                        "match_id": str(m.match_id),
                        "match_rank": m.match_rank,
                        "matched_proposal_version_id": str(m.matched_proposal_version_id),
                        "matched_title": mpv.title,
                        "is_archive": mp.origin == "imported",
                        "similarity_pct": float(m.similarity_pct),
                        "flagged": m.flagged,
                        "matched_original_date": m.matched_original_date.isoformat() if m.matched_original_date else None,
                        "lock_until": m.lock_until.isoformat() if m.lock_until else None,
                    }
                    for m, mpv, mp in matches
                ],
            }
        )
    return out


@router.post("/similarity/formal-check", status_code=status.HTTP_201_CREATED)
async def run_formal_similarity_check(
    payload: FormalSimilarityRunRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("similarity:manage")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Execute formal proposal/scope pgvector similarity check (>=75% inclusive & 3-year reuse lock)."""
    rule = await _get_active_similarity_rule(db, payload.similarity_rule_id)

    exclude_proposal_id: uuid.UUID | None = None
    if payload.search_kind == "formal_proposal":
        if payload.proposal_version_id is None or payload.scope_version_id is not None:
            raise AppError("formal_proposal requires proposal_version_id only.", status_code=400, code="invalid_target")
        pv = await db.get(ProposalVersion, payload.proposal_version_id)
        if pv is None:
            raise AppError("Proposal version not found.", status_code=404, code="proposal_version_not_found")
        exclude_proposal_id = pv.proposal_id
        pe, provider_used, ai_warning = await _ensure_proposal_embedding(db, pv, settings)
        query_vec = pe.embedding
        model_id = pe.model_id
        model_version = pe.model_version
        dims = pe.dimensions
        query_text = f"{pv.title}\n\n{pv.summary}"
    else:
        if payload.scope_version_id is None or payload.proposal_version_id is not None:
            raise AppError("formal_scope requires scope_version_id only.", status_code=400, code="invalid_target")
        sv = await db.get(ScopeVersion, payload.scope_version_id)
        if sv is None:
            raise AppError("Scope version not found.", status_code=404, code="scope_version_not_found")
        query_text = f"{sv.title}\n\n{sv.problem_statement}\n\n{sv.expected_deliverables}"
        emb_res = generate_embedding(query_text, settings, allow_local_fallback=True)
        query_vec = emb_res.vector
        model_id = emb_res.model_id
        model_version = emb_res.model_version
        dims = emb_res.dimensions
        provider_used = emb_res.provider_used
        ai_warning = emb_res.warning

    run = SimilarityCheckRun(
        similarity_rule_id=rule.similarity_rule_id,
        requested_by=actor.user_id,
        proposal_version_id=payload.proposal_version_id,
        scope_version_id=payload.scope_version_id,
        search_kind=payload.search_kind,
        query_digest=sha256_hex(query_text),
        status="running",
    )
    db.add(run)
    await db.flush()

    # Query compatible embeddings ONLY (never mix models/versions/dimensions)
    vec_lit = _vector_literal(query_vec)
    exclude_clause = (
        "AND pv.proposal_id <> CAST(:exclude_pid AS uuid)"
        if exclude_proposal_id is not None
        else ""
    )
    sql_params: dict[str, object] = {
        "qvec": vec_lit,
        "model_id": model_id,
        "model_version": model_version,
        "dims": dims,
        "top_k": payload.top_k,
    }
    if exclude_proposal_id is not None:
        sql_params["exclude_pid"] = str(exclude_proposal_id)

    rows = (
        await db.execute(
            text(
                f"""
                SELECT
                    pe.proposal_version_id,
                    pv.proposal_id,
                    pv.title,
                    (p.origin = 'imported') AS is_archive,
                    p.original_proposal_date,
                    GREATEST(0.0, LEAST(100.0, (1.0 - (pe.embedding <=> CAST(:qvec AS vector))) * 100.0)) AS sim_pct
                FROM proposal_embeddings pe
                JOIN proposal_versions pv ON pv.proposal_version_id = pe.proposal_version_id
                JOIN proposals p ON p.proposal_id = pv.proposal_id
                WHERE pe.model_id = :model_id
                  AND pe.model_version = :model_version
                  AND pe.dimensions = :dims
                  {exclude_clause}
                ORDER BY pe.embedding <=> CAST(:qvec AS vector) ASC
                LIMIT :top_k
                """
            ),
            sql_params,
        )
    ).all()

    today = datetime.now(UTC).date()
    threshold = Decimal(str(rule.flag_threshold_pct))
    matches_out = []
    for rank, row in enumerate(rows, start=1):
        sim_pct = Decimal(str(round(float(row.sim_pct), 2)))
        orig_date: date | None = row.original_proposal_date
        lock_until = _add_years_safe(orig_date, rule.reuse_lock_years) if orig_date else None
        is_within_lock = (lock_until is None) or (today < lock_until)
        flagged = (sim_pct >= threshold) and is_within_lock

        sm = SimilarityMatch(
            run_id=run.run_id,
            matched_proposal_version_id=row.proposal_version_id,
            similarity_pct=sim_pct,
            match_rank=rank,
            matched_original_date=orig_date,
            flagged=flagged,
            lock_until=lock_until,
            evidence={"model_id": model_id, "model_version": model_version, "dimensions": dims},
        )
        db.add(sm)
        await db.flush()
        matches_out.append(
            {
                "match_id": str(sm.match_id),
                "match_rank": rank,
                "matched_proposal_version_id": str(row.proposal_version_id),
                "matched_title": row.title,
                "is_archive": row.is_archive,
                "similarity_pct": float(sim_pct),
                "flagged": flagged,
                "matched_original_date": orig_date.isoformat() if orig_date else None,
                "lock_until": lock_until.isoformat() if lock_until else None,
            }
        )

    run.status = "completed"
    run.completed_at = datetime.now(UTC)
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="similarity.formal_check_completed",
        entity_type="similarity_check_runs",
        entity_key=str(run.run_id),
        new_value={
            "search_kind": run.search_kind,
            "matches_count": len(matches_out),
            "flagged_count": sum(1 for m in matches_out if m["flagged"]),
            "provider_used": provider_used,
        },
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()

    return {
        "run_id": str(run.run_id),
        "status": run.status,
        "provider_used": provider_used,
        "model_id": model_id,
        "model_version": model_version,
        "dimensions": dims,
        "warning": ai_warning,
        "disclaimer": "Semantic similarity is NOT an official Turnitin plagiarism check. Human coordinator review is mandatory.",
        "threshold_pct": float(threshold),
        "reuse_lock_years": rule.reuse_lock_years,
        "matches": matches_out,
    }


@router.post("/similarity/self-search")
async def student_metadata_self_search(
    payload: StudentSelfSearchRequest,
    actor: AuthenticatedActor = Depends(require_permission("similarity:self_search")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Student metadata-only similarity search against archive (strips members, full text & own group)."""
    rule = await _get_active_similarity_rule(db, None)
    query_text = f"{payload.title}\n\n{payload.abstract_text}"
    emb_res = generate_embedding(query_text, settings, allow_local_fallback=True)
    vec_lit = _vector_literal(emb_res.vector)

    # Exclude any proposal belonging to the student's own group(s)
    own_group_ids: list[str] = []
    if actor.student_id is not None:
        gids = (
            await db.execute(
                select(GroupMember.group_id).where(GroupMember.student_id == actor.student_id)
            )
        ).scalars().all()
        own_group_ids = [str(g) for g in gids]

    run = SimilarityCheckRun(
        similarity_rule_id=rule.similarity_rule_id,
        requested_by=actor.user_id,
        search_kind="self_service",
        query_digest=sha256_hex(query_text),
        status="running",
    )
    db.add(run)
    await db.flush()

    rows = (
        await db.execute(
            text(
                """
                SELECT
                    pe.proposal_version_id,
                    pv.title,
                    (p.origin = 'imported') AS is_archive,
                    p.original_proposal_date,
                    p.group_id,
                    COALESCE(p.historical_batch, b.batch_code, 'Archived') AS batch_code,
                    GREATEST(0.0, LEAST(100.0, (1.0 - (pe.embedding <=> CAST(:qvec AS vector))) * 100.0)) AS sim_pct
                FROM proposal_embeddings pe
                JOIN proposal_versions pv ON pv.proposal_version_id = pe.proposal_version_id
                JOIN proposals p ON p.proposal_id = pv.proposal_id
                LEFT JOIN fyp_groups g ON g.group_id = p.group_id
                LEFT JOIN batches b ON b.batch_id = g.batch_id
                WHERE pe.model_id = :model_id
                  AND pe.model_version = :model_version
                  AND pe.dimensions = :dims
                  AND (p.origin = 'imported' OR p.outcome = 'accepted')
                ORDER BY pe.embedding <=> CAST(:qvec AS vector) ASC
                LIMIT :limit_fetch
                """
            ),
            {
                "qvec": vec_lit,
                "model_id": emb_res.model_id,
                "model_version": emb_res.model_version,
                "dims": emb_res.dimensions,
                "limit_fetch": payload.top_k + 10,
            },
        )
    ).all()

    today = datetime.now(UTC).date()
    threshold = Decimal(str(rule.flag_threshold_pct))
    safe_results = []
    rank = 0
    for row in rows:
        if row.group_id and str(row.group_id) in own_group_ids:
            continue
        rank += 1
        sim_pct = Decimal(str(round(float(row.sim_pct), 2)))
        orig_date: date | None = row.original_proposal_date
        lock_until = _add_years_safe(orig_date, rule.reuse_lock_years) if orig_date else None
        flagged = (sim_pct >= threshold) and ((lock_until is None) or (today < lock_until))

        db.add(
            SimilarityMatch(
                run_id=run.run_id,
                matched_proposal_version_id=row.proposal_version_id,
                similarity_pct=sim_pct,
                match_rank=rank,
                matched_original_date=orig_date,
                flagged=flagged,
                lock_until=lock_until,
            )
        )
        # Strictly metadata-only response: NO student names, NO member emails, NO full proposal body
        safe_results.append(
            {
                "match_rank": rank,
                "title": row.title,
                "batch_code": row.batch_code or "Archived",
                "original_year": orig_date.year if orig_date else None,
                "similarity_pct": float(sim_pct),
                "flagged_high_similarity": flagged,
                "reuse_locked_until": lock_until.isoformat() if lock_until else None,
            }
        )
        if rank >= payload.top_k:
            break

    run.status = "completed"
    run.completed_at = datetime.now(UTC)
    await db.commit()

    return {
        "run_id": str(run.run_id),
        "provider_used": emb_res.provider_used,
        "warning": emb_res.warning,
        "disclaimer": "Metadata-only advisory check. Does not disclose private student proposals or replace Turnitin.",
        "results": safe_results,
    }


@router.post("/similarity/matches/{match_id}/override", status_code=status.HTTP_201_CREATED)
async def override_similarity_match(
    match_id: uuid.UUID,
    payload: SimilarityOverrideRequest,
    actor: AuthenticatedActor = Depends(require_permission("similarity:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    sm = await db.get(SimilarityMatch, match_id)
    if sm is None:
        raise AppError("Similarity match not found.", status_code=404, code="match_not_found")
    ov = SimilarityOverride(
        match_id=match_id,
        approved_by=actor.user_id,
        decision=payload.decision,
        reason=payload.reason,
    )
    db.add(ov)
    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="similarity_override.recorded",
        entity_type="similarity_overrides",
        entity_key=str(ov.override_id),
        new_value={"match_id": str(match_id), "decision": payload.decision},
        reason=payload.reason,
    )
    await db.commit()
    return {"override_id": str(ov.override_id), "decision": ov.decision}


# ---------------------------------------------------------------------------
# Feature-Flagged Permission-Filtered RAG Assistant & Corpus Governance
# ---------------------------------------------------------------------------


@router.get("/rag/status")
async def rag_status(
    _actor: AuthenticatedActor = Depends(require_permission("config:read")),
    settings: Settings = Depends(get_settings),
) -> dict:
    return {
        "feature_rag_enabled": settings.feature_rag_enabled,
        "embedding_provider": settings.embedding_provider,
        "embedding_model_id": settings.embedding_model_id,
        "embedding_dimensions": settings.embedding_dimensions,
    }


@router.get("/rag/documents")
async def list_knowledge_documents(
    _actor: AuthenticatedActor = Depends(require_permission("rag:manage")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    docs = (
        await db.execute(select(KnowledgeDocument).order_by(KnowledgeDocument.title))
    ).scalars().all()
    out = []
    for d in docs:
        rules = (
            await db.execute(
                select(KnowledgeAccessRule, Role.role_code)
                .outerjoin(Role, Role.role_id == KnowledgeAccessRule.role_id)
                .where(
                    KnowledgeAccessRule.knowledge_document_id == d.knowledge_document_id,
                    KnowledgeAccessRule.revoked_at.is_(None),
                )
            )
        ).all()
        out.append(
            {
                "knowledge_document_id": str(d.knowledge_document_id),
                "title": d.title,
                "source_type": d.source_type,
                "source_reference": d.source_reference,
                "visibility": d.visibility,
                "approved": d.approved_at is not None and d.revoked_at is None,
                "acl_rules": [
                    {
                        "role_code": role_code,
                        "group_id": str(r.group_id) if r.group_id else None,
                    }
                    for r, role_code in rules
                ],
            }
        )
    return out


@router.post("/rag/documents", status_code=status.HTTP_201_CREATED)
async def ingest_knowledge_document(
    payload: KnowledgeDocumentCreateRequest,
    actor: AuthenticatedActor = Depends(require_permission("rag:manage")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Ingest approved synthetic/official document chunks with explicit default-deny ACL rules."""
    file_id = payload.file_id
    if file_id is None and payload.proposal_version_id is None:
        # Attach to a clean metadata StoredFile record representing curated synthetic/handbook text
        raw_bytes = payload.content_text.encode("utf-8")
        sf = StoredFile(
            storage_key=f"curated-knowledge/{uuid.uuid4()}.txt",
            original_name=f"{payload.source_type}_{uuid.uuid4().hex[:8]}.txt",
            media_type="text/plain",
            size_bytes=len(raw_bytes),
            sha256=sha256_hex(payload.content_text),
            uploaded_by=actor.user_id,
            scan_status="clean",
            storage_provider=settings.storage_provider,
            storage_bucket=settings.storage_bucket or "local-private-vault",
            scanner_engine="curated_text_ingestion",
            scanned_at=datetime.now(UTC),
        )
        db.add(sf)
        await db.flush()
        file_id = sf.file_id

    kd = KnowledgeDocument(
        file_id=file_id,
        proposal_version_id=payload.proposal_version_id,
        title=payload.title,
        source_type=payload.source_type,
        source_reference=payload.source_reference,
        visibility=payload.visibility,
        approved_by=actor.user_id if payload.approve_immediately else None,
        approved_at=datetime.now(UTC) if payload.approve_immediately else None,
    )
    db.add(kd)
    await db.flush()

    # Attach explicit default-deny ACL rules
    for rcode in payload.allowed_role_codes:
        role = (await db.execute(select(Role).where(Role.role_code == rcode))).scalar_one_or_none()
        if role is not None:
            db.add(
                KnowledgeAccessRule(
                    knowledge_document_id=kd.knowledge_document_id,
                    role_id=role.role_id,
                    group_id=payload.allowed_group_id,
                    granted_by=actor.user_id,
                )
            )
    if not payload.allowed_role_codes and payload.allowed_group_id is not None:
        db.add(
            KnowledgeAccessRule(
                knowledge_document_id=kd.knowledge_document_id,
                group_id=payload.allowed_group_id,
                granted_by=actor.user_id,
            )
        )

    # Chunk content safely (~900 chars per chunk with overlap)
    text_clean = payload.content_text.strip()
    chunk_size = 900
    chunks_created = 0
    for idx, start in enumerate(range(0, len(text_clean), chunk_size), start=1):
        piece = text_clean[start : start + chunk_size + 120]
        emb = generate_embedding(piece, settings, allow_local_fallback=True)
        db.add(
            DocumentChunk(
                knowledge_document_id=kd.knowledge_document_id,
                chunk_no=idx,
                source_location=f"{payload.source_location} (Part {idx})",
                content_text=piece,
                content_hash=sha256_hex(piece),
                model_id=emb.model_id,
                model_version=emb.model_version,
                dimensions=emb.dimensions,
                embedding=emb.vector,
            )
        )
        chunks_created += 1

    await db.flush()
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="rag.knowledge_document_ingested",
        entity_type="knowledge_documents",
        entity_key=str(kd.knowledge_document_id),
        new_value={"title": kd.title, "visibility": kd.visibility, "chunks": chunks_created},
    )
    await db.commit()
    return {
        "knowledge_document_id": str(kd.knowledge_document_id),
        "chunks_created": chunks_created,
    }


@router.post("/rag/query")
async def query_rag_assistant(
    payload: RagQueryRequest,
    actor: AuthenticatedActor = Depends(require_permission("rag:query")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Permission-filtered conversational RAG assistant with SQL pre-retrieval ACL enforcement."""
    if not settings.feature_rag_enabled:
        raise AppError(
            "Conversational RAG assistant is currently disabled by administrator feature flag.",
            status_code=503,
            code="rag_disabled",
        )

    emb = generate_embedding(payload.question, settings, allow_local_fallback=True)
    vec_lit = _vector_literal(emb.vector)

    # Resolve caller's live role_ids and authorized group_ids for SQL pre-retrieval ACL filter
    role_ids = [
        str(r)
        for r in (
            await db.execute(
                select(UserRole.role_id).where(
                    UserRole.user_id == actor.user_id, UserRole.revoked_at.is_(None)
                )
            )
        ).scalars().all()
    ]
    group_ids: list[str] = []
    if actor.student_id is not None:
        group_ids = [
            str(g)
            for g in (
                await db.execute(
                    select(GroupMember.group_id).where(
                        GroupMember.student_id == actor.student_id,
                        GroupMember.status == "approved",
                    )
                )
            ).scalars().all()
        ]

    qlog = RagQueryLog(
        requested_by=actor.user_id,
        query_digest=sha256_hex(payload.question),
        model_version=f"{emb.model_id}:{emb.model_version}",
        status="running",
    )
    db.add(qlog)
    await db.flush()

    # STRICT SQL PRE-RETRIEVAL ACL FILTER: unauthorized documents never enter the LLM prompt!
    rows = (
        await db.execute(
            text(
                """
                SELECT
                    dc.chunk_id,
                    dc.source_location,
                    dc.content_text,
                    kd.title,
                    kd.source_reference,
                    GREATEST(0.0, LEAST(1.0, 1.0 - (dc.embedding <=> CAST(:qvec AS vector)))) AS relevance
                FROM document_chunks dc
                JOIN knowledge_documents kd ON kd.knowledge_document_id = dc.knowledge_document_id
                WHERE kd.approved_at IS NOT NULL
                  AND kd.revoked_at IS NULL
                  AND dc.model_id = :model_id
                  AND dc.model_version = :model_version
                  AND dc.dimensions = :dims
                  AND EXISTS (
                      SELECT 1
                      FROM knowledge_access_rules kar
                      WHERE kar.knowledge_document_id = kd.knowledge_document_id
                        AND kar.revoked_at IS NULL
                        AND (
                            (kar.role_id IS NOT NULL AND kar.role_id = ANY(CAST(:role_ids AS uuid[])) AND kar.group_id IS NULL)
                            OR (kar.group_id IS NOT NULL AND kar.group_id = ANY(CAST(:group_ids AS uuid[])) AND kar.role_id IS NULL)
                            OR (kar.role_id IS NOT NULL AND kar.group_id IS NOT NULL
                                AND kar.role_id = ANY(CAST(:role_ids AS uuid[]))
                                AND kar.group_id = ANY(CAST(:group_ids AS uuid[])))
                        )
                  )
                ORDER BY dc.embedding <=> CAST(:qvec AS vector) ASC
                LIMIT :top_k
                """
            ),
            {
                "qvec": vec_lit,
                "model_id": emb.model_id,
                "model_version": emb.model_version,
                "dims": emb.dimensions,
                "role_ids": _uuid_array_literal(role_ids),
                "group_ids": _uuid_array_literal(group_ids),
                "top_k": payload.top_k,
            },
        )
    ).all()

    evidence = []
    citations = []
    for rank, row in enumerate(rows, start=1):
        rel = Decimal(str(round(float(row.relevance), 6)))
        db.add(
            RagRetrievalSource(
                query_id=qlog.query_id,
                chunk_id=row.chunk_id,
                rank=rank,
                relevance_score=rel,
            )
        )
        evidence.append(
            {
                "title": row.title,
                "location": row.source_location,
                "text": row.content_text,
            }
        )
        citations.append(
            {
                "source_index": rank,
                "chunk_id": str(row.chunk_id),
                "title": row.title,
                "source_reference": row.source_reference,
                "source_location": row.source_location,
                "relevance_score": float(rel),
            }
        )

    ans = generate_grounded_rag_answer(payload.question, evidence, settings)
    qlog.status = "completed"
    qlog.model_version = ans.model_version
    qlog.completed_at = datetime.now(UTC)
    await db.commit()

    return {
        "query_id": str(qlog.query_id),
        "answer": ans.answer,
        "model_version": ans.model_version,
        "grounded": ans.grounded,
        "warning": ans.service_warning or emb.warning,
        "citations": citations,
    }
