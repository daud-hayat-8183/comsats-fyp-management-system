"""Live PostgreSQL tests for scopes, submissions, evaluations, policy gates, and pgvector."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError


@pytest.mark.postgres
def test_scope_cardinality_and_submitted_immutability(db_conn, seed_synthetic_cohort) -> None:
    """SCR-02: scopes UQ(group_id); submitted scope_versions immutable."""
    now = datetime.now(UTC)
    gid = uuid.uuid4()
    db_conn.execute(
        text(
            "INSERT INTO fyp_groups (group_id, batch_id, group_code, group_title, status, created_at) "
            "VALUES (:gid, :bid, :code, 'Scope Test', 'draft', :now)"
        ),
        {"gid": gid, "bid": seed_synthetic_cohort["batch_id"], "code": f"SC-{gid.hex[:6]}", "now": now},
    )

    sid = uuid.uuid4()
    db_conn.execute(
        text("INSERT INTO scopes (scope_id, group_id, created_at) VALUES (:sid, :gid, :now)"),
        {"sid": sid, "gid": gid, "now": now},
    )
    sp = db_conn.begin_nested()
    with pytest.raises(IntegrityError):
        db_conn.execute(
            text("INSERT INTO scopes (scope_id, group_id, created_at) VALUES (:sid, :gid, :now)"),
            {"sid": uuid.uuid4(), "gid": gid, "now": now},
        )
    sp.rollback()

    sv_id = uuid.uuid4()
    db_conn.execute(
        text(
            "INSERT INTO scope_versions "
            "(scope_version_id, scope_id, version_no, title, problem_statement, data_description, "
            "methods, expected_deliverables, created_by, submitted_at, created_at) "
            "VALUES (:sv, :sid, 1, 'Title', 'Prob', 'Data', 'Methods', 'Deliv', :u, :now, :now)"
        ),
        {"sv": sv_id, "sid": sid, "u": seed_synthetic_cohort["student_user_ids"][0], "now": now},
    )
    sp = db_conn.begin_nested()
    with pytest.raises(DBAPIError, match="immutable"):
        db_conn.execute(
            text("UPDATE scope_versions SET title = 'Tampered' WHERE scope_version_id = :sv"),
            {"sv": sv_id},
        )
    sp.rollback()


@pytest.mark.postgres
def test_evaluation_dual_partial_unique_score_bounds_and_lock_guard(
    db_conn, seed_synthetic_cohort
) -> None:
    """SCR-03 & Boundary #9: dual partial UQ, score <= max, wrong rubric blocked, locked edit blocked."""
    now = datetime.now(UTC)
    gid = uuid.uuid4()
    bm_id, gm_id = uuid.uuid4(), uuid.uuid4()
    rubric_id, crit_id, other_rubric_id, other_crit_id = (
        uuid.uuid4(),
        uuid.uuid4(),
        uuid.uuid4(),
        uuid.uuid4(),
    )
    sess_id = uuid.uuid4()

    db_conn.execute(
        text(
            "INSERT INTO fyp_groups (group_id, batch_id, group_code, group_title, status, created_at) "
            "VALUES (:gid, :bid, :code, 'Eval Group', 'draft', :now)"
        ),
        {"gid": gid, "bid": seed_synthetic_cohort["batch_id"], "code": f"EV-{gid.hex[:6]}", "now": now},
    )
    db_conn.execute(
        text(
            "INSERT INTO batch_milestones (batch_milestone_id, batch_id, term_id, milestone_type_id, title, due_at, late_policy, created_by) "
            "VALUES (:bm, :bid, :tid, :mt, 'Tech Eval', :due, 'block', :coord)"
        ),
        {
            "bm": bm_id,
            "bid": seed_synthetic_cohort["batch_id"],
            "tid": seed_synthetic_cohort["term_id"],
            "mt": seed_synthetic_cohort["milestone_type_id"],
            "due": now + timedelta(days=14),
            "coord": seed_synthetic_cohort["coord_id"],
        },
    )
    db_conn.execute(
        text(
            "INSERT INTO group_milestones (group_milestone_id, group_id, batch_milestone_id, status) "
            "VALUES (:gm, :gid, :bm, 'pending')"
        ),
        {"gm": gm_id, "gid": gid, "bm": bm_id},
    )

    for rid, rname in [(rubric_id, "Tech Rubric"), (other_rubric_id, "Other Rubric")]:
        db_conn.execute(
            text(
                "INSERT INTO rubrics (rubric_id, milestone_type_id, rubric_name, version, is_credit_bearing, status) "
                "VALUES (:rid, :mt, :name, 'v1', FALSE, 'active')"
            ),
            {"rid": rid, "mt": seed_synthetic_cohort["milestone_type_id"], "name": rname},
        )
    db_conn.execute(
        text(
            "INSERT INTO rubric_criteria (criterion_id, rubric_id, criterion_name, description, max_marks, sequence) "
            "VALUES (:cid, :rid, 'Tech Selection', 'Desc', 5.00, 1)"
        ),
        {"cid": crit_id, "rid": rubric_id},
    )
    db_conn.execute(
        text(
            "INSERT INTO rubric_criteria (criterion_id, rubric_id, criterion_name, description, max_marks, sequence) "
            "VALUES (:cid, :rid, 'Foreign Crit', 'Desc', 5.00, 1)"
        ),
        {"cid": other_crit_id, "rid": other_rubric_id},
    )
    db_conn.execute(
        text(
            "INSERT INTO evaluation_sessions (session_id, group_milestone_id, rubric_id, attempt_no, status) "
            "VALUES (:sid, :gm, :rid, 1, 'in_progress')"
        ),
        {"sid": sess_id, "gm": gm_id, "rid": rubric_id},
    )

    # First group-level evaluation succeeds; duplicate group-level evaluation (NULL membership_id) fails
    ev1 = uuid.uuid4()
    db_conn.execute(
        text(
            "INSERT INTO evaluations (evaluation_id, session_id, evaluator_id, membership_id, status, created_at) "
            "VALUES (:eid, :sid, :ev, NULL, 'draft', :now)"
        ),
        {"eid": ev1, "sid": sess_id, "ev": seed_synthetic_cohort["eval_user_id"], "now": now},
    )
    sp = db_conn.begin_nested()
    with pytest.raises(IntegrityError):
        db_conn.execute(
            text(
                "INSERT INTO evaluations (evaluation_id, session_id, evaluator_id, membership_id, status, created_at) "
                "VALUES (:eid, :sid, :ev, NULL, 'draft', :now)"
            ),
            {"eid": uuid.uuid4(), "sid": sess_id, "ev": seed_synthetic_cohort["eval_user_id"], "now": now},
        )
    sp.rollback()

    # Score above criterion max (5.01 > 5.00) rejected
    sp = db_conn.begin_nested()
    with pytest.raises(DBAPIError, match="out of rubric bounds"):
        db_conn.execute(
            text(
                "INSERT INTO evaluation_scores (score_id, evaluation_id, criterion_id, obtained_marks) "
                "VALUES (:id, :eid, :cid, 5.01)"
            ),
            {"id": uuid.uuid4(), "eid": ev1, "cid": crit_id},
        )
    sp.rollback()

    # Wrong rubric criterion rejected
    sp = db_conn.begin_nested()
    with pytest.raises(DBAPIError, match="belongs to rubric"):
        db_conn.execute(
            text(
                "INSERT INTO evaluation_scores (score_id, evaluation_id, criterion_id, obtained_marks) "
                "VALUES (:id, :eid, :cid, 4.00)"
            ),
            {"id": uuid.uuid4(), "eid": ev1, "cid": other_crit_id},
        )
    sp.rollback()

    # Valid score succeeds, then lock evaluation -> edits blocked without audited unlock session var
    sc_id = uuid.uuid4()
    db_conn.execute(
        text(
            "INSERT INTO evaluation_scores (score_id, evaluation_id, criterion_id, obtained_marks) "
            "VALUES (:id, :eid, :cid, 4.50)"
        ),
        {"id": sc_id, "eid": ev1, "cid": crit_id},
    )
    db_conn.execute(
        text("UPDATE evaluations SET status = 'locked', locked_at = :now WHERE evaluation_id = :eid"),
        {"now": now, "eid": ev1},
    )

    sp = db_conn.begin_nested()
    with pytest.raises(DBAPIError, match="locked"):
        db_conn.execute(
            text("UPDATE evaluation_scores SET obtained_marks = 5.00 WHERE score_id = :id"),
            {"id": sc_id},
        )
    sp.rollback()

    # Audited unlock succeeds only with session-local app.unlock_audit_id
    db_conn.execute(text("SELECT set_config('app.unlock_audit_id', :aid, true)"), {"aid": str(uuid.uuid4())})
    db_conn.execute(
        text("UPDATE evaluations SET status = 'submitted' WHERE evaluation_id = :eid"),
        {"eid": ev1},
    )


@pytest.mark.postgres
def test_academic_policy_finalization_gates(db_conn, seed_synthetic_cohort) -> None:
    """Boundary #1 & DEC-03/04/06: unconfigured credits/raw_max/grade_bands block finalization."""
    now = datetime.now(UTC)
    # 1) Eligibility cannot be 'eligible' when required_credits IS NULL
    wid = uuid.uuid4()
    rid = uuid.uuid4()
    db_conn.execute(
        text(
            "INSERT INTO registration_windows (window_id, batch_id, term_id, phase, opens_at, closes_at, created_by) "
            "VALUES (:wid, :bid, :tid, 'FYP0', :o, :c, :coord)"
        ),
        {
            "wid": wid,
            "bid": seed_synthetic_cohort["batch_id"],
            "tid": seed_synthetic_cohort["term_id"],
            "o": now,
            "c": now + timedelta(days=5),
            "coord": seed_synthetic_cohort["coord_id"],
        },
    )
    db_conn.execute(
        text(
            "INSERT INTO fyp_registrations (registration_id, student_id, window_id, phase, attempt_no, status) "
            "VALUES (:rid, :stu, :wid, 'FYP0', 1, 'submitted')"
        ),
        {"rid": rid, "stu": seed_synthetic_cohort["student_ids"][0], "wid": wid},
    )
    sp = db_conn.begin_nested()
    with pytest.raises(IntegrityError):
        db_conn.execute(
            text(
                "INSERT INTO eligibility_checks "
                "(eligibility_id, registration_id, policy_id, earned_credits, required_credits, "
                "failed_or_missing, result_evidence, status, calculated_at) "
                "VALUES (:id, :rid, :pid, 90.00, NULL, '{}'::jsonb, '{}'::jsonb, 'eligible', :now)"
            ),
            {"id": uuid.uuid4(), "rid": rid, "pid": seed_synthetic_cohort["policy_id"], "now": now},
        )
    sp.rollback()

    # 2) Result publication cannot be released when raw_max is NULL or grade_bands missing
    db_conn.execute(
        text(
            "INSERT INTO scheme_components "
            "(component_id, scheme_phase_id, milestone_type_id, component_name, raw_max, weight_pct, sequence) "
            "VALUES (:cid, :spid, :mtid, 'FYP-I Report TBC', NULL, 100.00, 1)"
        ),
        {
            "cid": uuid.uuid4(),
            "spid": seed_synthetic_cohort["scheme_phase_id"],
            "mtid": seed_synthetic_cohort["milestone_type_id"],
        },
    )
    sp = db_conn.begin_nested()
    with pytest.raises(DBAPIError, match="NULL raw_max"):
        db_conn.execute(
            text(
                "INSERT INTO result_publications (publication_id, batch_id, scheme_phase_id, revision_no, status) "
                "VALUES (:id, :bid, :spid, 1, 'released')"
            ),
            {
                "id": uuid.uuid4(),
                "bid": seed_synthetic_cohort["batch_id"],
                "spid": seed_synthetic_cohort["scheme_phase_id"],
            },
        )
    sp.rollback()
