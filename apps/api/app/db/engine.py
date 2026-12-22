"""Psycopg 3 + SQLAlchemy 2.0 engine factories for Neon PostgreSQL.

Key Psycopg 3 + Neon PgBouncer rules:
- Pooled runtime connections MUST disable automatic server-side prepared statements
  using `prepare_threshold=None` (NOT asyncpg's `statement_cache_size=0`) and delegate
  pooling to Neon PgBouncer via `NullPool`.
- Direct migration connections use the unpooled Neon host (`fyp_migrator` role) so
  transactional DDL and Alembic locks operate safely.
- Windows local development requires `WindowsSelectorEventLoopPolicy` for Psycopg 3 async.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from collections.abc import AsyncIterator

from pgvector.psycopg import register_vector, register_vector_async
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


def ensure_windows_selector_event_loop() -> None:
    """Configure SelectorEventLoop on Windows for Psycopg 3 async compatibility."""
    if sys.platform == "win32":
        policy = asyncio.get_event_loop_policy()
        if not isinstance(policy, asyncio.WindowsSelectorEventLoopPolicy):
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def create_runtime_async_engine(settings: Settings | None = None) -> AsyncEngine:
    """Build async SQLAlchemy engine for Neon pooled runtime (`fyp_app` role)."""
    ensure_windows_selector_event_loop()
    cfg = settings or get_settings()
    url = cfg.get_runtime_database_url()

    engine = create_async_engine(
        url,
        poolclass=NullPool,
        connect_args={
            # Mandatory for Psycopg 3 behind Neon PgBouncer transaction pooling
            "prepare_threshold": None,
        },
        echo=False,
    )

    return engine


def create_direct_sync_engine(settings: Settings | None = None) -> Engine:
    """Build direct sync SQLAlchemy engine for Alembic migrations (`fyp_migrator` role)."""
    cfg = settings or get_settings()
    url = cfg.get_direct_database_url()

    engine = create_engine(
        url,
        poolclass=NullPool,
        echo=False,
    )

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection, _connection_record) -> None:
        try:
            register_vector(dbapi_connection)
        except Exception as exc:
            logger.debug("Skipping pgvector registration before Wave 0 extension: %s", exc)

    return engine


async def register_pgvector_on_async_session(session: AsyncSession) -> None:
    """Explicit helper to register pgvector codec on an active Psycopg 3 async connection."""
    conn = await session.connection()
    raw_conn = await conn.get_raw_connection()
    driver_conn = getattr(raw_conn, "driver_connection", None)
    if driver_conn is not None:
        await register_vector_async(driver_conn)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Build AsyncSession factory with expire_on_commit=False."""
    return async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def get_db_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Dependency generator yielding a scoped AsyncSession."""
    async with session_factory() as session:
        yield session
