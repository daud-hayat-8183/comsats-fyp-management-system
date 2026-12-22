"""Local CLI worker & bounded demonstration-compatible job drainer.

Usage:
    python -m app.workers.runner --once          # Drain one bounded batch and exit
    python -m app.workers.runner --poll-sec 3    # Continuous local worker loop
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.config import Settings, get_settings
from app.core.security import sha256_hex
from app.db.engine import (
    create_runtime_async_engine,
    create_session_factory,
    ensure_windows_selector_event_loop,
)
from app.db.models.m04_proposals import ProposalVersion
from app.db.models.m06_documents import StoredFile
from app.db.models.m09_similarity import ProposalEmbedding
from app.db.models.m10_feedback_audit import BackgroundJob, EmailDeliveryLog, FeedbackRecipient
from app.integrations.ai_gemini import generate_embedding
from app.integrations.email_provider import send_email_message
from app.integrations.malware import scan_bytes_for_malware
from app.integrations.storage import get_storage_provider
from app.workers.queue import (
    claim_next_jobs,
    make_worker_id,
    mark_job_completed,
    mark_job_failed,
    reap_expired_leases,
)

logger = logging.getLogger(__name__)


async def _handle_malware_scan(db: AsyncSession, job: BackgroundJob, settings: Settings) -> None:
    file_id = uuid.UUID(str(job.payload_json["file_id"]))
    sf = await db.get(StoredFile, file_id)
    if sf is None:
        raise ValueError(f"StoredFile {file_id} not found.")
    if sf.scan_status == "clean":
        return

    storage = get_storage_provider(settings)
    source_key = sf.quarantine_key or sf.storage_key
    data = storage.get_bytes(source_key)
    result = scan_bytes_for_malware(data, settings)
    now = datetime.now(UTC)

    sf.scanner_engine = result.engine
    sf.scanned_at = now
    if result.status == "clean":
        clean_key = sf.storage_key
        if sf.quarantine_key and sf.quarantine_key != clean_key:
            storage.promote_from_quarantine(sf.quarantine_key, clean_key)
            sf.quarantine_key = None
        sf.scan_status = "clean"
        sf.quarantine_reason = None
    elif result.status == "infected":
        sf.scan_status = "infected"
        sf.quarantine_reason = result.detail or "Malware detected"
    else:
        # Scanner unavailable: keep strictly quarantined, mark scan_failed, retry via job backoff
        sf.scan_status = "scan_failed"
        sf.quarantine_reason = result.detail or "Scanner unavailable"
        await record_audit(
            db,
            actor_id=None,
            action="file.scan_failed",
            entity_type="stored_files",
            entity_key=str(sf.file_id),
            new_value={"scan_status": "scan_failed", "engine": result.engine},
            reason=sf.quarantine_reason,
        )
        raise RuntimeError(sf.quarantine_reason)

    await record_audit(
        db,
        actor_id=None,
        action=f"file.scan_{sf.scan_status}",
        entity_type="stored_files",
        entity_key=str(sf.file_id),
        new_value={"scan_status": sf.scan_status, "engine": result.engine},
        reason=sf.quarantine_reason,
    )


async def _handle_proposal_embedding(db: AsyncSession, job: BackgroundJob, settings: Settings) -> None:
    pv_id = uuid.UUID(str(job.payload_json["proposal_version_id"]))
    pv = await db.get(ProposalVersion, pv_id)
    if pv is None:
        raise ValueError(f"ProposalVersion {pv_id} not found.")

    text_body = f"{pv.title}\n\n{pv.summary}"
    content_hash = sha256_hex(text_body)
    emb_res = generate_embedding(text_body, settings, allow_local_fallback=True)

    existing = (
        await db.execute(
            select(ProposalEmbedding).where(
                ProposalEmbedding.proposal_version_id == pv_id,
                ProposalEmbedding.model_id == emb_res.model_id,
                ProposalEmbedding.model_version == emb_res.model_version,
                ProposalEmbedding.content_hash == content_hash,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        db.add(
            ProposalEmbedding(
                proposal_version_id=pv_id,
                model_id=emb_res.model_id,
                model_version=emb_res.model_version,
                dimensions=emb_res.dimensions,
                content_hash=content_hash,
                embedding=emb_res.vector,
            )
        )
        await db.flush()


async def _handle_email_dispatch(db: AsyncSession, job: BackgroundJob, settings: Settings) -> None:
    delivery_id = uuid.UUID(str(job.payload_json["delivery_id"]))
    log = await db.get(EmailDeliveryLog, delivery_id)
    if log is None:
        raise ValueError(f"EmailDeliveryLog {delivery_id} not found.")

    recips = (
        await db.execute(
            select(FeedbackRecipient).where(FeedbackRecipient.delivery_id == delivery_id)
        )
    ).scalars().all()
    to_list = [r.email_snapshot for r in recips if r.recipient_kind == "to"]
    cc_list = [r.email_snapshot for r in recips if r.recipient_kind == "cc"]

    res = send_email_message(
        to_addresses=to_list,
        cc_addresses=cc_list,
        subject=log.subject,
        body=log.body,
        settings=settings,
    )
    log.delivery_status = res.delivery_status
    log.provider_message_id = res.provider_message_id
    log.error_summary = res.error_summary
    if res.delivery_status == "sent":
        log.sent_at = datetime.now(UTC)
    for r in recips:
        r.delivery_status = res.delivery_status
    await db.flush()
    if res.delivery_status == "failed":
        raise RuntimeError(res.error_summary or "Email dispatch failed")


async def process_one_batch(
    db: AsyncSession,
    settings: Settings,
    *,
    worker_id: str | None = None,
    batch_size: int = 5,
) -> dict[str, int]:
    """Drain one bounded batch of durable jobs safely (callable from CLI or bounded demo route)."""
    wid = worker_id or make_worker_id("drain")
    reaped = await reap_expired_leases(db)
    jobs = await claim_next_jobs(db, worker_id=wid, batch_size=batch_size)
    await db.commit()

    completed = 0
    failed = 0
    for job in jobs:
        try:
            if job.job_type == "malware_scan":
                await _handle_malware_scan(db, job, settings)
            elif job.job_type == "proposal_embedding":
                await _handle_proposal_embedding(db, job, settings)
            elif job.job_type == "email_dispatch":
                await _handle_email_dispatch(db, job, settings)
            else:
                raise ValueError(f"Unsupported job_type '{job.job_type}'")
            await mark_job_completed(db, job)
            await db.commit()
            completed += 1
        except Exception as exc:
            await db.rollback()
            # Re-fetch job cleanly in fresh transaction to record failure & retry backoff
            fresh = await db.get(BackgroundJob, job.job_id)
            if fresh is not None:
                await mark_job_failed(
                    db,
                    fresh,
                    error_code=type(exc).__name__,
                    error_summary=str(exc)[:400],
                )
                await db.commit()
            failed += 1

    return {"reaped_leases": reaped, "claimed": len(jobs), "completed": completed, "failed": failed}


async def _run_cli(once: bool, poll_sec: float, batch_size: int) -> None:
    ensure_windows_selector_event_loop()
    settings = get_settings()
    engine = create_runtime_async_engine(settings)
    factory = create_session_factory(engine)
    wid = make_worker_id("cli")
    try:
        while True:
            async with factory() as db:
                stats = await process_one_batch(db, settings, worker_id=wid, batch_size=batch_size)
            if once:
                print("WORKER BATCH COMPLETE:", stats)
                break
            await asyncio.sleep(poll_sec)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="COMSATS FYP PostgreSQL Durable Job Worker")
    parser.add_argument("--once", action="store_true", help="Drain one batch and exit")
    parser.add_argument("--poll-sec", type=float, default=5.0, help="Polling interval seconds")
    parser.add_argument("--batch-size", type=int, default=5, help="Max jobs claimed per cycle")
    args = parser.parse_args()
    import sys

    if sys.platform == "win32":
        asyncio.run(_run_cli(args.once, args.poll_sec, args.batch_size), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(_run_cli(args.once, args.poll_sec, args.batch_size))


if __name__ == "__main__":
    main()
