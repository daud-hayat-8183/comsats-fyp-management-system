"""Alembic migration environment for COMSATS FYP Management System.

Enforces:
- Direct Neon PostgreSQL connection via Psycopg 3 (`DATABASE_DIRECT_URL`).
- Production branch safety check (`assert_non_production_target`) before any online migration.
- Offline `--sql` generation mode requiring zero live database credentials.
"""

from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.db.base import Base
from app.db.models import *  # noqa: F401, F403 — register all 104 models on Base.metadata
from app.db.safety import assert_non_production_target

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _resolve_direct_url() -> str:
    """Resolve direct PostgreSQL migration URL from env (or placeholder in offline SQL mode)."""
    override = os.environ.get("ALEMBIC_DIRECT_URL")
    if override:
        return override
    settings = get_settings()
    return settings.get_direct_database_url()


def run_migrations_offline() -> None:
    """Emit PostgreSQL DDL SQL without connecting to a live database (`alembic upgrade head --sql`)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against PostgreSQL over Neon Direct endpoint with safety checks."""
    settings = get_settings()
    url = _resolve_direct_url()

    # Safety guard: refuse production hosts or pooled endpoints unless explicitly authorized
    assert_non_production_target(
        url,
        app_env=settings.app_env,
        expected_branch_marker=(
            settings.expected_db_branch_marker if settings.app_env != "test" else None
        ),
        require_direct_host=True,
    )

    connectable = create_engine(url, poolclass=NullPool)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
