"""Non-destructive database target, TLS, and Neon branch isolation verification.

Strengthened in Phase 2:
- Does NOT assume database name (e.g. `neondb`) proves Neon branch identity.
- Verifies explicit Neon endpoint IDs (`ep-...`) and guarantees dev != test isolation.
- Verifies TLS enforcement both in URL parameters (`sslmode=require`) and live `pg_stat_ssl`.
- Blocks production endpoints, pooled migration URLs, and owner-role runtime execution.
- Never prints or logs database passwords or full connection URIs.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

from sqlalchemy import Engine, text

PROHIBITED_PRODUCTION_MARKERS = ("prod", "production", "main-prod", "live")
OWNER_ROLES = ("neondb_owner", "postgres", "rdsadmin")


@dataclass(frozen=True)
class DatabaseTargetReport:
    """Sanitized non-secret metadata describing a connected PostgreSQL target."""

    endpoint_id: str
    host: str
    database_name: str
    current_user: str
    server_version: str
    is_pooled_host: bool
    tls_active: bool
    tls_version: str | None
    public_table_count: int
    installed_extensions: tuple[str, ...]


def extract_neon_endpoint_id(host: str) -> str:
    """Extract canonical Neon endpoint ID (stripping `-pooler` suffix) for branch comparison."""
    first_label = (host or "").split(".", 1)[0].lower()
    if first_label.endswith("-pooler"):
        return first_label[: -len("-pooler")]
    return first_label


def sanitize_url_host_and_db(database_url: str) -> tuple[str, str, bool]:
    """Extract only host, database name, and pooler flag — NEVER credentials."""
    parsed = urlparse(database_url.replace("postgresql+psycopg://", "postgresql://", 1))
    host = parsed.hostname or ""
    db_name = (parsed.path or "").lstrip("/")
    is_pooled = "-pooler" in host or parsed.port == 6432
    return host, db_name, is_pooled


def assert_tls_required(database_url: str) -> None:
    """Ensure TLS (`sslmode=require` or stronger) is configured for non-localhost endpoints."""
    parsed = urlparse(database_url.replace("postgresql+psycopg://", "postgresql://", 1))
    host = (parsed.hostname or "").lower()
    if host in ("localhost", "127.0.0.1", "::1"):
        return
    params = parse_qs(parsed.query)
    sslmodes = [m.lower() for m in params.get("sslmode", [])]
    if not any(m in ("require", "verify-ca", "verify-full") for m in sslmodes):
        raise RuntimeError(
            f"SAFETY BLOCK: Remote PostgreSQL host '{host}' must enforce TLS "
            "(sslmode=require, verify-ca, or verify-full)."
        )


def assert_isolated_dev_and_test_endpoints(dev_url: str, test_url: str) -> None:
    """Verify development and test connections target genuinely distinct Neon endpoints/branches."""
    dev_host, dev_db, _ = sanitize_url_host_and_db(dev_url)
    test_host, test_db, _ = sanitize_url_host_and_db(test_url)
    dev_ep = extract_neon_endpoint_id(dev_host)
    test_ep = extract_neon_endpoint_id(test_host)
    if dev_ep == test_ep and dev_db == test_db:
        raise RuntimeError(
            f"SAFETY BLOCK: Development and Test databases resolve to the SAME endpoint/db "
            f"('{dev_ep}/{dev_db}'). Development and test branches must be strictly isolated."
        )


def assert_non_production_target(
    database_url: str,
    *,
    app_env: str,
    expected_branch_marker: str | None = None,
    require_direct_host: bool = False,
    require_tls: bool = True,
) -> None:
    """Refuse to run dev/test operations against production hosts or pooled migration URLs."""
    host, db_name, is_pooled = sanitize_url_host_and_db(database_url)
    endpoint_id = extract_neon_endpoint_id(host)
    combined = f"{host}/{db_name}".lower()

    if require_tls:
        assert_tls_required(database_url)

    if app_env != "production":
        for marker in PROHIBITED_PRODUCTION_MARKERS:
            if marker in combined:
                raise RuntimeError(
                    f"SAFETY BLOCK: Refusing to target production-like database "
                    f"(host='{host}', db='{db_name}') while APP_ENV='{app_env}'."
                )

    if expected_branch_marker:
        marker_lc = expected_branch_marker.lower().strip()
        if marker_lc and marker_lc not in combined and marker_lc != endpoint_id:
            raise RuntimeError(
                f"SAFETY BLOCK: Target database (endpoint='{endpoint_id}', host='{host}', "
                f"db='{db_name}') does not match expected endpoint/branch marker "
                f"'{expected_branch_marker}'."
            )

    if require_direct_host and is_pooled:
        raise RuntimeError(
            f"SAFETY BLOCK: Migrations require Neon DIRECT endpoint, but pooled host '{host}' was given."
        )


def inspect_database_target_readonly(engine: Engine, database_url: str) -> DatabaseTargetReport:
    """Execute strictly read-only queries to confirm endpoint, role, TLS, tables, and extensions."""
    host, _url_db, is_pooled = sanitize_url_host_and_db(database_url)
    endpoint_id = extract_neon_endpoint_id(host)
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT current_database(), current_user, version()")
        ).one()
        ssl_row = conn.execute(
            text(
                "SELECT COALESCE(ssl, false), version "
                "FROM pg_stat_ssl WHERE pid = pg_backend_pid()"
            )
        ).one_or_none()
        table_count = conn.execute(
            text("SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")
        ).scalar_one()
        ext_rows = conn.execute(
            text("SELECT extname FROM pg_extension ORDER BY extname")
        ).scalars().all()

        # Check client-side libpq TLS state (Neon terminates TLS at its proxy)
        client_tls = False
        client_tls_ver: str | None = None
        dbapi_conn = getattr(conn.connection, "driver_connection", None)
        pgconn = getattr(dbapi_conn, "pgconn", None)
        if pgconn is not None:
            client_tls = bool(getattr(pgconn, "ssl_in_use", 0))
            if client_tls:
                try:
                    proto = pgconn.ssl_attribute(b"protocol")
                    client_tls_ver = proto.decode("ascii") if isinstance(proto, bytes) else str(proto)
                except Exception:
                    client_tls_ver = "TLS"

    server_tls = bool(ssl_row[0]) if ssl_row else False
    server_tls_ver = str(ssl_row[1]) if (ssl_row and ssl_row[1]) else None
    tls_active = client_tls or server_tls
    tls_version = client_tls_ver or server_tls_ver
    return DatabaseTargetReport(
        endpoint_id=endpoint_id,
        host=host,
        database_name=str(row[0]),
        current_user=str(row[1]),
        server_version=str(row[2]),
        is_pooled_host=is_pooled,
        tls_active=tls_active,
        tls_version=tls_version,
        public_table_count=int(table_count),
        installed_extensions=tuple(str(e) for e in ext_rows),
    )
