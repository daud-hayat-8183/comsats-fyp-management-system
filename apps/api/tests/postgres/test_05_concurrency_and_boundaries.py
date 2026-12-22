"""Live PostgreSQL concurrency, race-condition, SKIP LOCKED job queue, and boundary tests."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_concurrent_group_member_join_respects_cap_4(async_direct_engine: AsyncEngine) -> None:
    """CONC-01: Group with 3 active members receiving 3 parallel joins admits exactly 1 (total 4)."""
    now = datetime.now(UTC)
    coord_id = uuid.uuid4()
    policy_id = uuid.uuid4()
    scheme_id = uuid.uuid4()
    batch_id = uuid.uuid4()
    group_id = uuid.uuid4()
    student_ids = [uuid.uuid4() for _ in range(6)]

    # Setup committed synthetic fixture (cleaned up in finally)
    async with async_direct_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO users (user_id, full_name, email, account_status, created_at) "
                "VALUES (:id, 'Conc Coord', :em, 'active', :now)"
            ),
            {"id": coord_id, "em": f"conc-{coord_id.hex[:8]}@comsats.test", "now": now},
        )
        await conn.execute(
            text(
                "INSERT INTO academic_policies ("
                "policy_id, version, turnitin_limit_pct, min_group_size, max_group_size, "
                "supervisor_capacity, scope_max_attempts, resubmission_days, meeting_logs_min, "
                "fyp1_expected_pct, fyp1_recommended_iterations, job_fair_expected_pct, "
                "job_fair_penalty_cap_pct, status"
                ") VALUES (:pid, :ver, 17, 2, 4, 4, 2, 10, 2, 45, 2, 80, 35, 'draft')"
            ),
            {"pid": policy_id, "ver": f"cp-{policy_id.hex[:8]}"},
        )
        await conn.execute(
            text(
                "INSERT INTO grading_schemes (scheme_id, scheme_name, version, status) "
                "VALUES (:sid, 'Conc Scheme', :ver, 'draft')"
            ),
            {"sid": scheme_id, "ver": f"cs-{scheme_id.hex[:8]}"},
        )
        await conn.execute(
            text(
                "INSERT INTO batches (batch_id, batch_code, batch_name, scheme_id, policy_id, start_date, status) "
                "VALUES (:bid, :bc, 'Conc Batch', :sid, :pid, '2026-09-01', 'active')"
            ),
            {"bid": batch_id, "bc": f"CB-{batch_id.hex[:6]}", "sid": scheme_id, "pid": policy_id},
        )
        await conn.execute(
            text(
                "INSERT INTO fyp_groups (group_id, batch_id, group_code, group_title, status, created_at) "
                "VALUES (:gid, :bid, :gc, 'Conc Group', 'draft', :now)"
            ),
            {"gid": group_id, "bid": batch_id, "gc": f"CG-{group_id.hex[:6]}", "now": now},
        )
        for i, sid in enumerate(student_ids):
            uid = uuid.uuid4()
            await conn.execute(
                text(
                    "INSERT INTO users (user_id, full_name, email, account_status, created_at) "
                    "VALUES (:id, :n, :em, 'active', :now)"
                ),
                {"id": uid, "n": f"Conc Stu {i}", "em": f"cs{i}-{uid.hex[:8]}@comsats.test", "now": now},
            )
            await conn.execute(
                text(
                    "INSERT INTO students (student_id, user_id, registration_no, batch_id, status) "
                    "VALUES (:sid, :uid, :reg, :bid, 'active')"
                ),
                {"sid": sid, "uid": uid, "reg": f"CS-{sid.hex[:8]}", "bid": batch_id},
            )
        for sid in student_ids[:3]:
            await conn.execute(
                text(
                    "INSERT INTO group_members (membership_id, group_id, student_id, status, invited_at, joined_at) "
                    "VALUES (:mid, :gid, :sid, 'approved', :now, :now)"
                ),
                {"mid": uuid.uuid4(), "gid": group_id, "sid": sid, "now": now},
            )

    async def try_join(sid: uuid.UUID) -> bool:
        try:
            async with async_direct_engine.begin() as conn:
                await conn.execute(
                    text(
                        "INSERT INTO group_members (membership_id, group_id, student_id, status, invited_at, joined_at) "
                        "VALUES (:mid, :gid, :sid, 'approved', :now, :now)"
                    ),
                    {"mid": uuid.uuid4(), "gid": group_id, "sid": sid, "now": now},
                )
            return True
        except (DBAPIError, IntegrityError):
            return False

    try:
        outcomes = await asyncio.gather(*(try_join(sid) for sid in student_ids[3:]))
        assert sum(1 for ok in outcomes if ok) == 1
        assert sum(1 for ok in outcomes if not ok) == 2
    finally:
        # Clean synthetic rows in reverse FK order
        async with async_direct_engine.begin() as conn:
            await conn.execute(text("DELETE FROM group_members WHERE group_id = :gid"), {"gid": group_id})
            await conn.execute(text("DELETE FROM fyp_groups WHERE group_id = :gid"), {"gid": group_id})
            await conn.execute(text("DELETE FROM students WHERE batch_id = :bid"), {"bid": batch_id})
            await conn.execute(text("DELETE FROM batches WHERE batch_id = :bid"), {"bid": batch_id})
            await conn.execute(text("DELETE FROM grading_schemes WHERE scheme_id = :sid"), {"sid": scheme_id})
            await conn.execute(text("DELETE FROM academic_policies WHERE policy_id = :pid"), {"pid": policy_id})


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_background_jobs_skip_locked_prevents_double_claim(
    async_direct_engine: AsyncEngine,
) -> None:
    """DB-10: Two concurrent workers claiming from background_jobs get disjoint jobs via SKIP LOCKED."""
    now = datetime.now(UTC)
    job_ids = [uuid.uuid4(), uuid.uuid4()]
    async with async_direct_engine.begin() as conn:
        for i, jid in enumerate(job_ids):
            await conn.execute(
                text(
                    "INSERT INTO background_jobs "
                    "(job_id, job_type, payload_json, idempotency_key, status, attempt_count, max_attempts, next_run_at, created_at) "
                    "VALUES (:id, 'malware_scan', '{}'::jsonb, :key, 'queued', 0, 5, :now, :now)"
                ),
                {"id": jid, "key": f"skip-lock-{i}-{jid.hex[:8]}", "now": now - timedelta(seconds=5)},
            )

    async def claim_one(worker_name: str) -> uuid.UUID | None:
        async with async_direct_engine.begin() as conn:
            row = await conn.execute(
                text(
                    "SELECT job_id FROM background_jobs "
                    "WHERE job_id = ANY(:ids) AND status = 'queued' AND next_run_at <= now() "
                    "ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1"
                ),
                {"ids": job_ids},
            )
            claimed = row.scalar_one_or_none()
            if claimed:
                await conn.execute(
                    text(
                        "UPDATE background_jobs SET status = 'running', locked_by = :w, "
                        "lease_expires_at = now() + interval '5 minutes', attempt_count = attempt_count + 1 "
                        "WHERE job_id = :id"
                    ),
                    {"w": worker_name, "id": claimed},
                )
            return claimed

    try:
        c1, c2 = await asyncio.gather(claim_one("worker-a"), claim_one("worker-b"))
        assert c1 is not None and c2 is not None
        assert c1 != c2
        assert {c1, c2} == set(job_ids)
    finally:
        async with async_direct_engine.begin() as conn:
            await conn.execute(text("DELETE FROM background_jobs WHERE job_id = ANY(:ids)"), {"ids": job_ids})


@pytest.mark.postgres
def test_optimistic_row_version_bump_and_feedback_hold_gate(
    db_conn, seed_synthetic_cohort
) -> None:
    """DB-09 & Boundary #12: row_version bumps monotonically; stage_feedback cannot release on hold."""
    now = datetime.now(UTC)
    gid = uuid.uuid4()
    db_conn.execute(
        text(
            "INSERT INTO fyp_groups (group_id, batch_id, group_code, group_title, status, created_at) "
            "VALUES (:gid, :bid, :code, 'Versioned Group', 'draft', :now)"
        ),
        {"gid": gid, "bid": seed_synthetic_cohort["batch_id"], "code": f"RV-{gid.hex[:6]}", "now": now},
    )
    v1 = db_conn.execute(
        text("SELECT row_version FROM fyp_groups WHERE group_id = :gid"), {"gid": gid}
    ).scalar_one()
    assert v1 == 1

    db_conn.execute(
        text("UPDATE fyp_groups SET group_title = 'Updated Title' WHERE group_id = :gid AND row_version = 1"),
        {"gid": gid},
    )
    v2 = db_conn.execute(
        text("SELECT row_version FROM fyp_groups WHERE group_id = :gid"), {"gid": gid}
    ).scalar_one()
    assert v2 == 2

    # Stale update using old row_version=1 updates 0 rows (optimistic concurrency conflict)
    stale = db_conn.execute(
        text("UPDATE fyp_groups SET group_title = 'Stale Write' WHERE group_id = :gid AND row_version = 1"),
        {"gid": gid},
    )
    assert stale.rowcount == 0

    # Boundary #12: stage_feedback with hold=TRUE cannot set released_at
    bm_id, gm_id, tpl_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    db_conn.execute(
        text(
            "INSERT INTO batch_milestones (batch_milestone_id, batch_id, term_id, milestone_type_id, title, due_at, late_policy, created_by) "
            "VALUES (:bm, :bid, :tid, :mt, 'FB Stage', :due, 'allow_tagged', :coord)"
        ),
        {
            "bm": bm_id,
            "bid": seed_synthetic_cohort["batch_id"],
            "tid": seed_synthetic_cohort["term_id"],
            "mt": seed_synthetic_cohort["milestone_type_id"],
            "due": now + timedelta(days=7),
            "coord": seed_synthetic_cohort["coord_id"],
        },
    )
    db_conn.execute(
        text(
            "INSERT INTO group_milestones (group_milestone_id, group_id, batch_milestone_id, status) "
            "VALUES (:gm, :gid, :bm, 'evaluated')"
        ),
        {"gm": gm_id, "gid": gid, "bm": bm_id},
    )
    db_conn.execute(
        text(
            "INSERT INTO feedback_templates (template_id, template_name, template_kind, version, status) "
            "VALUES (:tid, 'Group Doc', 'feedback_doc', :ver, 'active')"
        ),
        {"tid": tpl_id, "ver": f"v-{tpl_id.hex[:6]}"},
    )
    sp = db_conn.begin_nested()
    with pytest.raises(IntegrityError):
        db_conn.execute(
            text(
                "INSERT INTO stage_feedback "
                "(feedback_id, group_milestone_id, template_id, version_no, generated_by, status, hold, "
                "generated_at, approved_by, approved_at, released_at) "
                "VALUES (:id, :gm, :tpl, 1, :coord, 'released', TRUE, :now, :coord, :now, :now)"
            ),
            {"id": uuid.uuid4(), "gm": gm_id, "tpl": tpl_id, "coord": seed_synthetic_cohort["coord_id"], "now": now},
        )
    sp.rollback()
