"""Durable PostgreSQL job queue (zero-cost demo compatible: SKIP LOCKED, leases, retries, DLQ)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.m10_feedback_audit import BackgroundJob


async def enqueue_background_job(
    db: AsyncSession,
    *,
    job_type: str,
    payload: dict[str, Any],
    idempotency_key: str,
    max_attempts: int = 5,
) -> BackgroundJob:
    """Idempotently enqueue a durable job in PostgreSQL `background_jobs`."""
    existing = (
        await db.execute(
            select(BackgroundJob).where(BackgroundJob.idempotency_key == idempotency_key)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    job = BackgroundJob(
        job_type=job_type,
        payload_json=payload,
        idempotency_key=idempotency_key,
        status="queued",
        attempt_count=0,
        max_attempts=max_attempts,
        next_run_at=datetime.now(UTC),
    )
    db.add(job)
    await db.flush()
    return job


async def reap_expired_leases(db: AsyncSession) -> int:
    """Recover crashed worker jobs whose leases have expired."""
    res = await db.execute(
        text(
            "UPDATE background_jobs "
            "SET status = CASE WHEN attempt_count >= max_attempts THEN 'dead_letter' ELSE 'retry_scheduled' END, "
            "    locked_by = NULL, lease_expires_at = NULL, "
            "    next_run_at = now() + interval '15 seconds', "
            "    last_error_code = 'lease_expired', "
            "    error_summary = 'Worker lease expired before completion; recovered for retry.' "
            "WHERE status = 'running' AND lease_expires_at < now()"
        )
    )
    return int(res.rowcount or 0)


async def claim_next_jobs(
    db: AsyncSession,
    *,
    worker_id: str,
    batch_size: int = 5,
    lease_minutes: int = 5,
) -> list[BackgroundJob]:
    """Atomically claim claimable jobs via SELECT ... FOR UPDATE SKIP LOCKED."""
    now = datetime.now(UTC)
    stmt = (
        select(BackgroundJob)
        .where(
            BackgroundJob.status.in_(("queued", "retry_scheduled")),
            BackgroundJob.next_run_at <= now,
        )
        .order_by(BackgroundJob.next_run_at, BackgroundJob.created_at)
        .with_for_update(skip_locked=True)
        .limit(batch_size)
    )
    jobs = list((await db.execute(stmt)).scalars().all())
    for job in jobs:
        job.status = "running"
        job.locked_by = worker_id
        job.started_at = now
        job.lease_expires_at = now + timedelta(minutes=lease_minutes)
        job.attempt_count += 1
    await db.flush()
    return jobs


async def mark_job_completed(db: AsyncSession, job: BackgroundJob) -> None:
    job.status = "completed"
    job.completed_at = datetime.now(UTC)
    job.locked_by = None
    job.lease_expires_at = None
    job.last_error_code = None
    job.error_summary = None
    await db.flush()


async def mark_job_failed(
    db: AsyncSession,
    job: BackgroundJob,
    *,
    error_code: str,
    error_summary: str,
) -> None:
    now = datetime.now(UTC)
    job.locked_by = None
    job.lease_expires_at = None
    job.last_error_code = error_code[:60]
    job.error_summary = error_summary[:500]
    if job.attempt_count >= job.max_attempts:
        job.status = "dead_letter"
    else:
        backoff_sec = min(300, 10 * (2 ** (job.attempt_count - 1)))
        job.status = "retry_scheduled"
        job.next_run_at = now + timedelta(seconds=backoff_sec)
    await db.flush()


async def get_job_status_summary(db: AsyncSession) -> dict[str, int]:
    rows = (
        await db.execute(
            text("SELECT status, count(*) FROM background_jobs GROUP BY status")
        )
    ).all()
    return {str(r[0]): int(r[1]) for r in rows}


def make_worker_id(prefix: str = "cli") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"
