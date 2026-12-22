"""Live PostgreSQL tests for Alembic upgrade/rollback, metadata parity, and DB role hardening."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import DBAPIError, ProgrammingError
from sqlalchemy.pool import NullPool

from alembic import command
from app.core.config import get_settings
from app.db.base import Base


@pytest.mark.postgres
def test_alembic_upgrade_downgrade_reupgrade_and_zero_table_drift(
    migrated_direct_engine: Engine, alembic_config
) -> None:
    """Verify reversible downgrade of Wave 12+11 and full table parity with SQLAlchemy metadata."""
    # Verify reversible downgrade of role-grants (0013) and optional RAG (0012), then re-upgrade
    command.downgrade(alembic_config, "0011")
    with migrated_direct_engine.connect() as conn:
        tables = set(
            conn.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
                )
            ).scalars()
        )
        assert "knowledge_documents" not in tables
        assert "audit_logs" in tables

    command.upgrade(alembic_config, "head")
    with migrated_direct_engine.connect() as conn:
        tables = set(
            conn.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
                )
            ).scalars()
        )
        expected = set(Base.metadata.tables.keys())
        assert expected.issubset(tables)

        ctx = MigrationContext.configure(conn)
        diffs = compare_metadata(ctx, Base.metadata)
        # No missing/extra tables or columns
        table_or_col_diffs = [
            d for d in diffs if isinstance(d, tuple) and d[0] in ("add_table", "remove_table", "add_column", "remove_column")
        ]
        assert table_or_col_diffs == []


@pytest.mark.postgres
def test_audit_logs_append_only_trigger_blocks_update_and_delete(db_conn) -> None:
    """Even table owner cannot UPDATE or DELETE audit_logs due to trigger defense-in-depth."""
    aid = uuid.uuid4()
    db_conn.execute(
        text(
            "INSERT INTO audit_logs (audit_id, action, entity_type, entity_key, created_at) "
            "VALUES (:id, 'test.event', 'users', 'synthetic-1', :now)"
        ),
        {"id": aid, "now": datetime.now(UTC)},
    )

    with pytest.raises(DBAPIError, match="append-only"):
        db_conn.execute(
            text("UPDATE audit_logs SET action = 'tampered' WHERE audit_id = :id"),
            {"id": aid},
        )
    db_conn.rollback()

    aid2 = uuid.uuid4()
    db_conn.execute(
        text(
            "INSERT INTO audit_logs (audit_id, action, entity_type, entity_key, created_at) "
            "VALUES (:id, 'test.event2', 'users', 'synthetic-2', :now)"
        ),
        {"id": aid2, "now": datetime.now(UTC)},
    )
    with pytest.raises(DBAPIError, match="append-only"):
        db_conn.execute(text("DELETE FROM audit_logs WHERE audit_id = :id"), {"id": aid2})


@pytest.mark.postgres
def test_runtime_role_cannot_run_ddl_or_mutate_audit_logs(migrated_direct_engine: Engine) -> None:
    """When TEST_DATABASE_URL uses fyp_app, verify DDL and audit mutations are denied by role."""
    runtime_url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not runtime_url:
        sec = get_settings().test_database_url
        runtime_url = sec.get_secret_value().strip() if sec else ""
    if not runtime_url:
        pytest.skip("TEST_DATABASE_URL (fyp_app role) not set in environment.")
    if runtime_url.startswith("postgresql://"):
        runtime_url = "postgresql+psycopg://" + runtime_url[len("postgresql://") :]

    app_engine = create_engine(
        runtime_url,
        poolclass=NullPool,
        connect_args={"prepare_threshold": None},
    )
    try:
        with app_engine.connect() as conn:
            current_role = conn.execute(text("SELECT current_user")).scalar_one()
            assert current_role not in ("neondb_owner", "postgres")

            with pytest.raises(ProgrammingError):
                conn.execute(text("CREATE TABLE forbidden_ddl_test (id int)"))
            conn.rollback()

            with pytest.raises(ProgrammingError):
                conn.execute(text("TRUNCATE TABLE audit_logs"))
            conn.rollback()
    finally:
        app_engine.dispose()
