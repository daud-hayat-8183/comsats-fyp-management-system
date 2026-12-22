"""Shared pytest fixtures for offline unit tests and live PostgreSQL integration tests.

Strict rules:
- NEVER substitutes SQLite for PostgreSQL integration testing.
- NEVER runs against production Neon branches (enforced via assert_non_production_target).
- Uses 100% synthetic test fixtures.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from alembic import command
from app.core.config import get_settings
from app.db.engine import ensure_windows_selector_event_loop
from app.db.safety import assert_non_production_target

ensure_windows_selector_event_loop()

API_ROOT = Path(__file__).resolve().parents[1]


def _get_test_direct_url() -> str | None:
    url = os.environ.get("TEST_DATABASE_DIRECT_URL", "").strip()
    if not url:
        sec = get_settings().test_database_direct_url
        url = sec.get_secret_value().strip() if sec else ""
    if not url:
        return None
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    assert_non_production_target(
        url, app_env="test", expected_branch_marker=None, require_direct_host=True
    )
    return url


def _get_test_runtime_url() -> str | None:
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        sec = get_settings().test_database_url
        url = sec.get_secret_value().strip() if sec else ""
    if not url:
        return None
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    assert_non_production_target(
        url, app_env="test", expected_branch_marker=None, require_direct_host=False
    )
    return url


@pytest.fixture(scope="session")
def test_direct_url() -> str:
    url = _get_test_direct_url()
    if not url:
        pytest.skip(
            "TEST_DATABASE_DIRECT_URL is not configured. Populate a dedicated Neon test branch "
            "or local PostgreSQL 16 + pgvector instance to execute live PostgreSQL tests."
        )
    return url


@pytest.fixture(scope="session")
def alembic_config(test_direct_url: str) -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", test_direct_url)
    return cfg


@pytest.fixture(scope="session")
def migrated_direct_engine(test_direct_url: str, alembic_config: Config) -> Iterator[Engine]:
    """Upgrade test PostgreSQL DB to head via Alembic Direct URL once per test session."""
    os.environ["ALEMBIC_DIRECT_URL"] = test_direct_url
    command.upgrade(alembic_config, "head")
    engine = create_engine(test_direct_url, poolclass=NullPool)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def async_direct_engine(test_direct_url: str, migrated_direct_engine: Engine) -> Iterator[AsyncEngine]:
    ensure_windows_selector_event_loop()
    engine = create_async_engine(
        test_direct_url,
        poolclass=NullPool,
        connect_args={"prepare_threshold": None},
    )
    yield engine


@pytest.fixture()
def db_conn(migrated_direct_engine: Engine):
    """Per-test transactional PostgreSQL connection rolled back after each test."""
    with migrated_direct_engine.connect() as conn:
        trans = conn.begin()
        try:
            yield conn
        finally:
            trans.rollback()


@pytest.fixture()
def seed_synthetic_cohort(db_conn):
    """Insert minimal synthetic cohort, policy, scheme, users, students, and DMS faculty."""
    now = datetime.now(UTC)
    ids = {
        "coord_id": uuid.uuid4(),
        "faculty_user_id": uuid.uuid4(),
        "faculty_id": uuid.uuid4(),
        "eval_user_id": uuid.uuid4(),
        "policy_id": uuid.uuid4(),
        "scheme_id": uuid.uuid4(),
        "scheme_phase_id": uuid.uuid4(),
        "batch_id": uuid.uuid4(),
        "term_id": uuid.uuid4(),
        "milestone_type_id": uuid.uuid4(),
        "student_user_ids": [uuid.uuid4() for _ in range(5)],
        "student_ids": [uuid.uuid4() for _ in range(5)],
    }

    # Coordinator, supervisor, evaluator users
    for uid, name, email in [
        (ids["coord_id"], "Synthetic Coordinator", f"coord-{ids['coord_id'].hex[:8]}@comsats.test"),
        (ids["faculty_user_id"], "Synthetic Supervisor", f"sup-{ids['faculty_user_id'].hex[:8]}@comsats.test"),
        (ids["eval_user_id"], "Synthetic Evaluator", f"eval-{ids['eval_user_id'].hex[:8]}@comsats.test"),
    ]:
        db_conn.execute(
            text(
                "INSERT INTO users (user_id, full_name, email, account_status, created_at) "
                "VALUES (:id, :name, :email, 'active', :now)"
            ),
            {"id": uid, "name": name, "email": email, "now": now},
        )

    db_conn.execute(
        text(
            "INSERT INTO faculty_profiles "
            "(faculty_id, user_id, department, employment_type, is_active, verified_by, verified_at) "
            "VALUES (:fid, :uid, 'DMS', 'full_time', TRUE, :coord, :now)"
        ),
        {
            "fid": ids["faculty_id"],
            "uid": ids["faculty_user_id"],
            "coord": ids["coord_id"],
            "now": now,
        },
    )

    db_conn.execute(
        text(
            "INSERT INTO academic_policies ("
            "policy_id, version, min_earned_credits, turnitin_limit_pct, scope_word_limit, "
            "min_group_size, max_group_size, supervisor_capacity, scope_max_attempts, "
            "resubmission_days, meeting_logs_min, fyp1_expected_pct, fyp1_recommended_iterations, "
            "job_fair_expected_pct, job_fair_penalty_cap_pct, status, approved_by, approved_at"
            ") VALUES ("
            ":pid, :ver, NULL, 17.00, 500, 2, 4, 4, 2, 10, 2, 45.00, 2, 80.00, 35.00, 'active', :coord, :now)"
        ),
        {"pid": ids["policy_id"], "ver": f"v-{ids['policy_id'].hex[:8]}", "coord": ids["coord_id"], "now": now},
    )

    db_conn.execute(
        text(
            "INSERT INTO grading_schemes (scheme_id, scheme_name, version, status, approved_by, approved_at) "
            "VALUES (:sid, 'Synthetic Scheme', :ver, 'active', :coord, :now)"
        ),
        {"sid": ids["scheme_id"], "ver": f"sch-{ids['scheme_id'].hex[:8]}", "coord": ids["coord_id"], "now": now},
    )

    db_conn.execute(
        text(
            "INSERT INTO scheme_phases (scheme_phase_id, scheme_id, phase, evaluation_share_pct, supervisor_share_pct, supervisor_raw_max) "
            "VALUES (:spid, :sid, 'FYP1', 60.00, 40.00, 40.00)"
        ),
        {"spid": ids["scheme_phase_id"], "sid": ids["scheme_id"]},
    )

    db_conn.execute(
        text(
            "INSERT INTO milestone_definitions (milestone_type_id, milestone_code, phase, title, is_evaluation, default_week) "
            "VALUES (:mtid, :code, 'FYP1', 'Technical Evaluation', TRUE, 11)"
        ),
        {"mtid": ids["milestone_type_id"], "code": f"TECH_{ids['milestone_type_id'].hex[:8]}"},
    )

    db_conn.execute(
        text(
            "INSERT INTO batches (batch_id, batch_code, batch_name, scheme_id, policy_id, start_date, status) "
            "VALUES (:bid, :code, 'Synthetic Fall 23', :sid, :pid, :sd, 'active')"
        ),
        {
            "bid": ids["batch_id"],
            "code": f"FA23-{ids['batch_id'].hex[:6]}",
            "sid": ids["scheme_id"],
            "pid": ids["policy_id"],
            "sd": date(2026, 9, 1),
        },
    )

    seq_base = int(ids["term_id"].hex[:6], 16) % 100000 + 100
    year_base = 2040 + (seq_base % 50)
    db_conn.execute(
        text(
            "INSERT INTO academic_terms (term_id, term_code, sequence_no, starts_on, ends_on) "
            "VALUES (:tid, :code, :seq, :s, :e)"
        ),
        {
            "tid": ids["term_id"],
            "code": f"T-{ids['term_id'].hex[:8]}",
            "seq": seq_base,
            "s": date(year_base, 1, 1),
            "e": date(year_base, 5, 31),
        },
    )

    for idx, (uid, sid) in enumerate(
        zip(ids["student_user_ids"], ids["student_ids"], strict=True), start=1
    ):
        db_conn.execute(
            text(
                "INSERT INTO users (user_id, full_name, email, account_status, created_at) "
                "VALUES (:id, :name, :email, 'active', :now)"
            ),
            {"id": uid, "name": f"Synthetic Student {idx}", "email": f"stu{idx}-{uid.hex[:8]}@comsats.test", "now": now},
        )
        db_conn.execute(
            text(
                "INSERT INTO students (student_id, user_id, registration_no, batch_id, status) "
                "VALUES (:sid, :uid, :reg, :bid, 'active')"
            ),
            {
                "sid": sid,
                "uid": uid,
                "reg": f"FA23-BBD-{sid.hex[:6]}",
                "bid": ids["batch_id"],
            },
        )

    return ids


def create_async_session_maker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
