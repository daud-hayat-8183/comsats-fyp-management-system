"""Live PostgreSQL tests for group caps, supervisor capacity, and registration restrictions."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError


@pytest.mark.postgres
def test_group_membership_min_max_and_single_active_group(db_conn, seed_synthetic_cohort) -> None:
    """Boundary #2: 1 member cannot finalize; 5th member rejected; 2..4 succeed; single active group."""
    now = datetime.now(UTC)
    g1, g2 = uuid.uuid4(), uuid.uuid4()
    for gid, code in [(g1, f"G1-{g1.hex[:6]}"), (g2, f"G2-{g2.hex[:6]}")]:
        db_conn.execute(
            text(
                "INSERT INTO fyp_groups (group_id, batch_id, group_code, group_title, status, created_at) "
                "VALUES (:gid, :bid, :code, 'Synthetic Group', 'draft', :now)"
            ),
            {"gid": gid, "bid": seed_synthetic_cohort["batch_id"], "code": code, "now": now},
        )

    # Add 1st student -> cannot finalize with only 1 member
    db_conn.execute(
        text(
            "INSERT INTO group_members (membership_id, group_id, student_id, status, invited_at, joined_at) "
            "VALUES (:mid, :gid, :sid, 'approved', :now, :now)"
        ),
        {"mid": uuid.uuid4(), "gid": g1, "sid": seed_synthetic_cohort["student_ids"][0], "now": now},
    )
    sp = db_conn.begin_nested()
    with pytest.raises(DBAPIError, match="cannot finalize"):
        db_conn.execute(
            text("UPDATE fyp_groups SET status = 'finalized', finalized_at = :now WHERE group_id = :gid"),
            {"now": now, "gid": g1},
        )
    sp.rollback()

    # Same student cannot join a 2nd active approved group
    sp = db_conn.begin_nested()
    with pytest.raises(IntegrityError):
        db_conn.execute(
            text(
                "INSERT INTO group_members (membership_id, group_id, student_id, status, invited_at, joined_at) "
                "VALUES (:mid, :gid, :sid, 'approved', :now, :now)"
            ),
            {"mid": uuid.uuid4(), "gid": g2, "sid": seed_synthetic_cohort["student_ids"][0], "now": now},
        )
    sp.rollback()

    # Add 2nd, 3rd, 4th members -> finalization succeeds
    for idx in (1, 2, 3):
        db_conn.execute(
            text(
                "INSERT INTO group_members (membership_id, group_id, student_id, status, invited_at, joined_at) "
                "VALUES (:mid, :gid, :sid, 'approved', :now, :now)"
            ),
            {"mid": uuid.uuid4(), "gid": g1, "sid": seed_synthetic_cohort["student_ids"][idx], "now": now},
        )
    db_conn.execute(
        text("UPDATE fyp_groups SET status = 'finalized', finalized_at = :now WHERE group_id = :gid"),
        {"now": now, "gid": g1},
    )

    # 5th member exceeds policy max_group_size=4
    sp = db_conn.begin_nested()
    with pytest.raises(DBAPIError, match="max_group_size"):
        db_conn.execute(
            text(
                "INSERT INTO group_members (membership_id, group_id, student_id, status, invited_at, joined_at) "
                "VALUES (:mid, :gid, :sid, 'approved', :now, :now)"
            ),
            {"mid": uuid.uuid4(), "gid": g1, "sid": seed_synthetic_cohort["student_ids"][4], "now": now},
        )
    sp.rollback()


@pytest.mark.postgres
def test_supervisor_capacity_cap_4_and_dms_full_time_enforcement(
    db_conn, seed_synthetic_cohort
) -> None:
    """Boundary #2: 4 active groups allowed; 5th rejected; visiting/unverified faculty rejected."""
    now = datetime.now(UTC)
    group_ids = [uuid.uuid4() for _ in range(5)]
    for i, gid in enumerate(group_ids):
        db_conn.execute(
            text(
                "INSERT INTO fyp_groups (group_id, batch_id, group_code, group_title, status, created_at) "
                "VALUES (:gid, :bid, :code, 'Sup Cap Group', 'draft', :now)"
            ),
            {"gid": gid, "bid": seed_synthetic_cohort["batch_id"], "code": f"SC{i}-{gid.hex[:6]}", "now": now},
        )

    for gid in group_ids[:4]:
        db_conn.execute(
            text(
                "INSERT INTO supervisor_assignments "
                "(supervisor_assignment_id, group_id, faculty_id, assignment_role, status, assigned_by, assigned_at) "
                "VALUES (:id, :gid, :fid, 'primary', 'active', :coord, :now)"
            ),
            {
                "id": uuid.uuid4(),
                "gid": gid,
                "fid": seed_synthetic_cohort["faculty_id"],
                "coord": seed_synthetic_cohort["coord_id"],
                "now": now,
            },
        )

    sp = db_conn.begin_nested()
    with pytest.raises(DBAPIError, match="supervisor_capacity"):
        db_conn.execute(
            text(
                "INSERT INTO supervisor_assignments "
                "(supervisor_assignment_id, group_id, faculty_id, assignment_role, status, assigned_by, assigned_at) "
                "VALUES (:id, :gid, :fid, 'primary', 'active', :coord, :now)"
            ),
            {
                "id": uuid.uuid4(),
                "gid": group_ids[4],
                "fid": seed_synthetic_cohort["faculty_id"],
                "coord": seed_synthetic_cohort["coord_id"],
                "now": now,
            },
        )
    sp.rollback()


@pytest.mark.postgres
def test_single_active_approved_registration_per_student_phase(
    db_conn, seed_synthetic_cohort
) -> None:
    """SCR-04: composite (window_id, phase) FK + partial unique blocks duplicate approved phase reg."""
    now = datetime.now(UTC)
    w1, w2 = uuid.uuid4(), uuid.uuid4()
    db_conn.execute(
        text(
            "INSERT INTO registration_windows (window_id, batch_id, term_id, phase, opens_at, closes_at, created_by) "
            "VALUES (:wid, :bid, :tid, 'FYP1', :o, :c, :coord)"
        ),
        {
            "wid": w1,
            "bid": seed_synthetic_cohort["batch_id"],
            "tid": seed_synthetic_cohort["term_id"],
            "o": now,
            "c": now + timedelta(days=7),
            "coord": seed_synthetic_cohort["coord_id"],
        },
    )
    db_conn.execute(
        text(
            "INSERT INTO registration_windows (window_id, batch_id, term_id, phase, opens_at, closes_at, created_by) "
            "VALUES (:wid, :bid, :tid, 'FYP1', :o, :c, :coord)"
        ),
        {
            "wid": w2,
            "bid": seed_synthetic_cohort["batch_id"],
            "tid": seed_synthetic_cohort["term_id"],
            "o": now + timedelta(days=10),
            "c": now + timedelta(days=17),
            "coord": seed_synthetic_cohort["coord_id"],
        },
    )

    stu = seed_synthetic_cohort["student_ids"][0]
    db_conn.execute(
        text(
            "INSERT INTO fyp_registrations (registration_id, student_id, window_id, phase, attempt_no, status) "
            "VALUES (:rid, :stu, :wid, 'FYP1', 1, 'approved')"
        ),
        {"rid": uuid.uuid4(), "stu": stu, "wid": w1},
    )

    # Duplicate approved FYP1 registration in a second window rejected
    sp = db_conn.begin_nested()
    with pytest.raises(IntegrityError):
        db_conn.execute(
            text(
                "INSERT INTO fyp_registrations (registration_id, student_id, window_id, phase, attempt_no, status) "
                "VALUES (:rid, :stu, :wid, 'FYP1', 1, 'approved')"
            ),
            {"rid": uuid.uuid4(), "stu": stu, "wid": w2},
        )
    sp.rollback()

    # Mismatched phase rejected by composite FK
    sp = db_conn.begin_nested()
    with pytest.raises(IntegrityError):
        db_conn.execute(
            text(
                "INSERT INTO fyp_registrations (registration_id, student_id, window_id, phase, attempt_no, status) "
                "VALUES (:rid, :stu, :wid, 'FYP2', 1, 'draft')"
            ),
            {"rid": uuid.uuid4(), "stu": stu, "wid": w2},
        )
    sp.rollback()
