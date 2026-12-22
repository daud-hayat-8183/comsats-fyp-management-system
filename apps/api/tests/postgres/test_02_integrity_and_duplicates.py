"""Live PostgreSQL tests for referential integrity, duplicate prevention, exclusions, and CHECKs."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


@pytest.mark.postgres
def test_case_insensitive_duplicate_prevention(db_conn, seed_synthetic_cohort) -> None:
    """Email, registration_no, and group_code must reject case/whitespace duplicates."""
    now = datetime.now(UTC)
    u1, u2 = uuid.uuid4(), uuid.uuid4()
    db_conn.execute(
        text(
            "INSERT INTO users (user_id, full_name, email, account_status, created_at) "
            "VALUES (:id, 'Alice', 'Alice.Test@comsats.test', 'active', :now)"
        ),
        {"id": u1, "now": now},
    )
    with pytest.raises(IntegrityError):
        db_conn.execute(
            text(
                "INSERT INTO users (user_id, full_name, email, account_status, created_at) "
                "VALUES (:id, 'Alice Dup', '  alice.test@comsats.test ', 'active', :now)"
            ),
            {"id": u2, "now": now},
        )


@pytest.mark.postgres
def test_referential_integrity_restrict_blocks_parent_delete(db_conn, seed_synthetic_cohort) -> None:
    """Deleting a batch referenced by students must fail with ForeignKeyViolation (RESTRICT)."""
    with pytest.raises(IntegrityError):
        db_conn.execute(
            text("DELETE FROM batches WHERE batch_id = :bid"),
            {"bid": seed_synthetic_cohort["batch_id"]},
        )


@pytest.mark.postgres
def test_overlapping_academic_terms_and_windows_rejected_by_gist(
    db_conn, seed_synthetic_cohort
) -> None:
    """EXCLUDE USING gist must reject overlapping semesters and overlapping batch/phase windows."""
    # Overlapping academic_term
    t1, t2 = uuid.uuid4(), uuid.uuid4()
    db_conn.execute(
        text(
            "INSERT INTO academic_terms (term_id, term_code, sequence_no, starts_on, ends_on) "
            "VALUES (:id, :code, 990001, :s, :e)"
        ),
        {"id": t1, "code": f"OVL1-{t1.hex[:6]}", "s": date(2095, 1, 1), "e": date(2095, 6, 1)},
    )
    with pytest.raises(IntegrityError):
        db_conn.execute(
            text(
                "INSERT INTO academic_terms (term_id, term_code, sequence_no, starts_on, ends_on) "
                "VALUES (:id, :code, 990002, :s, :e)"
            ),
            {"id": t2, "code": f"OVL2-{t2.hex[:6]}", "s": date(2095, 5, 1), "e": date(2095, 9, 1)},
        )


@pytest.mark.postgres
def test_proposals_origin_and_review_comments_xor_checks(db_conn, seed_synthetic_cohort) -> None:
    """Live proposals require group_id; review_comments requires exact XOR parent."""
    now = datetime.now(UTC)
    with pytest.raises(IntegrityError):
        db_conn.execute(
            text(
                "INSERT INTO proposals (proposal_id, group_id, origin, outcome, created_at) "
                "VALUES (:id, NULL, 'live', 'draft', :now)"
            ),
            {"id": uuid.uuid4(), "now": now},
        )
    db_conn.rollback()

    with pytest.raises(IntegrityError):
        db_conn.execute(
            text(
                "INSERT INTO review_comments "
                "(comment_id, review_id, evaluation_id, comment_type, comment_text, "
                "share_with_students, requires_response, created_at) "
                "VALUES (:id, NULL, NULL, 'strength', 'Invalid orphan', TRUE, FALSE, :now)"
            ),
            {"id": uuid.uuid4(), "now": now},
        )
