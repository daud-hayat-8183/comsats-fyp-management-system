"""Offline unit tests verifying 100% ERD V4 parity, Psycopg 3 settings, and safety guards."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

import app.db.models  # noqa: F401
from app.core.config import Settings
from app.db.base import Base
from app.db.safety import assert_non_production_target, sanitize_url_host_and_db

REPO_ROOT = Path(__file__).resolve().parents[4]
API_ROOT = Path(__file__).resolve().parents[2]
DBML_PATH = REPO_ROOT / "docs" / "erd" / "COMSATS_FYP_ERD_V4.dbml"

AUTHORIZED_EXTRA_TABLES = {
    "auth_credentials",
    "auth_sessions",
    "auth_verification_tokens",
    "auth_login_events",
    "background_jobs",
}


@pytest.mark.unit
def test_erd_v4_100_percent_logical_table_and_column_parity() -> None:
    """Every single one of the 99 ERD V4 entities and 777 attributes must exist in Base.metadata."""
    dbml = DBML_PATH.read_text(encoding="utf-8")
    dbml_tables: dict[str, set[str]] = {}
    for tname, body in re.findall(r"Table\s+(\w+)\s*\{(.*?)\n\}", dbml, re.S):
        cols = set()
        for line in body.splitlines():
            s = line.strip()
            if not s or s.startswith(("indexes", "Note:", "(", "}")):
                continue
            m = re.match(r"^(\w+)\s+([\w\(\),]+)", s)
            if m:
                cols.add(m.group(1))
        dbml_tables[tname] = cols

    assert len(dbml_tables) == 99
    assert sum(len(c) for c in dbml_tables.values()) == 777

    sa_tables = {t.name: set(t.columns.keys()) for t in Base.metadata.sorted_tables}
    assert len(sa_tables) == 104
    assert set(dbml_tables) - set(sa_tables) == set()
    assert set(sa_tables) - set(dbml_tables) == AUTHORIZED_EXTRA_TABLES

    for tname, expected_cols in dbml_tables.items():
        missing = expected_cols - sa_tables[tname]
        assert not missing, f"Table {tname} missing ERD V4 columns: {missing}"


@pytest.mark.unit
def test_scopes_and_document_submissions_unique_constraints_present() -> None:
    """Verify SCR-02 (scopes.group_id UQ) and document_submissions.checklist_id UQ."""
    scopes_tbl = Base.metadata.tables["scopes"]
    scopes_uqs = {tuple(c.name for c in uc.columns) for uc in scopes_tbl.constraints if hasattr(uc, "columns")}
    assert ("group_id",) in scopes_uqs

    subs_tbl = Base.metadata.tables["document_submissions"]
    assert subs_tbl.c.checklist_id.unique is True


@pytest.mark.unit
def test_evaluations_dual_partial_unique_indexes_present() -> None:
    """Verify SCR-03 dual partial unique indexes on evaluations."""
    eval_tbl = Base.metadata.tables["evaluations"]
    idx_names = {idx.name for idx in eval_tbl.indexes}
    assert "uq_evaluations_group_sheet" in idx_names
    assert "uq_evaluations_member_sheet" in idx_names


@pytest.mark.unit
def test_config_rejects_prohibited_db_drivers() -> None:
    """SQLite, asyncpg, and MongoDB URLs must be rejected by Settings."""
    with pytest.raises(ValueError, match="Psycopg 3"):
        Settings(database_pooled_url="sqlite:///./test.db")
    with pytest.raises(ValueError, match="asyncpg"):
        Settings(database_pooled_url="postgresql+asyncpg://u:p@host/db")
    with pytest.raises(ValueError, match="Psycopg 3"):
        Settings(database_direct_url="mongodb://host/db")


@pytest.mark.unit
def test_safety_guard_blocks_production_and_pooled_migrations() -> None:
    """Safety module must block production targets, missing TLS, and pooled migration endpoints."""
    with pytest.raises(RuntimeError, match="enforce TLS"):
        assert_non_production_target(
            "postgresql+psycopg://u:p@ep-dev-123.us-east-2.aws.neon.tech/comsats_fyp_dev",
            app_env="development",
            expected_branch_marker="dev",
            require_direct_host=True,
        )

    with pytest.raises(RuntimeError, match="SAFETY BLOCK"):
        assert_non_production_target(
            "postgresql+psycopg://u:p@ep-comsats-prod.us-east-2.aws.neon.tech/comsats_fyp_prod?sslmode=require",
            app_env="development",
            expected_branch_marker="dev",
            require_direct_host=True,
        )

    with pytest.raises(RuntimeError, match="DIRECT endpoint"):
        assert_non_production_target(
            "postgresql+psycopg://u:p@ep-dev-123-pooler.us-east-2.aws.neon.tech/comsats_fyp_dev?sslmode=require",
            app_env="development",
            expected_branch_marker="dev",
            require_direct_host=True,
        )

    host, db_name, is_pooled = sanitize_url_host_and_db(
        "postgresql+psycopg://secret_user:secret_pass@ep-dev-123.aws.neon.tech/comsats_fyp_dev"
    )
    assert host == "ep-dev-123.aws.neon.tech"
    assert db_name == "comsats_fyp_dev"
    assert is_pooled is False


@pytest.mark.unit
def test_alembic_offline_upgrade_and_downgrade_sql_clean() -> None:
    """Offline Alembic SQL compilation must succeed end-to-end in both directions."""
    up = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=str(API_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "CREATE EXTENSION IF NOT EXISTS vector" in up.stdout
    assert "CREATE EXTENSION IF NOT EXISTS btree_gist" in up.stdout
    assert "EXCLUDE USING gist" in up.stdout
    assert "USING hnsw" in up.stdout
    assert "trg_audit_logs_append_only" in up.stdout
    assert "trg_student_results_append_only" in up.stdout

    down = subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade", "head:base", "--sql"],
        cwd=str(API_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "DROP TABLE IF EXISTS users" in down.stdout
    assert "DROP EXTENSION IF EXISTS vector" in down.stdout
