"""Non-destructive CLI verifier confirming Neon endpoint isolation, TLS, and roles.

Usage:
    python scripts/verify_db_branch.py --mode direct
    python scripts/verify_db_branch.py --mode runtime
    python scripts/verify_db_branch.py --mode test-direct
    python scripts/verify_db_branch.py --mode test-runtime
    python scripts/verify_db_branch.py --mode all
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.db.safety import (
    OWNER_ROLES,
    assert_isolated_dev_and_test_endpoints,
    assert_non_production_target,
    inspect_database_target_readonly,
)


def _check_one(label: str, url: str, *, app_env: str, is_direct: bool, marker: str | None) -> int:
    assert_non_production_target(
        url,
        app_env=app_env,
        expected_branch_marker=marker,
        require_direct_host=is_direct,
        require_tls=True,
    )
    connect_args = {} if is_direct else {"prepare_threshold": None}
    engine = create_engine(url, poolclass=NullPool, connect_args=connect_args)
    try:
        report = inspect_database_target_readonly(engine, url)
    finally:
        engine.dispose()

    print(f"=== VERIFICATION: {label} ===")
    print(f"  Endpoint ID   : {report.endpoint_id}")
    print(f"  Host          : {report.host}")
    print(f"  Database      : {report.database_name}")
    print(f"  Current Role  : {report.current_user}")
    print(f"  Pooled Host   : {report.is_pooled_host}")
    print(f"  TLS Active    : {report.tls_active} ({report.tls_version or 'n/a'})")
    print(f"  Public Tables : {report.public_table_count}")
    print(f"  Extensions    : {', '.join(report.installed_extensions)}")

    if not report.tls_active and report.host not in ("localhost", "127.0.0.1"):
        print("  ERROR: TLS is NOT active on remote connection!", file=sys.stderr)
        return 3
    if not is_direct and report.current_user in OWNER_ROLES:
        print(
            f"  ERROR: Runtime connection MUST NOT use owner role '{report.current_user}'!",
            file=sys.stderr,
        )
        return 2
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Non-destructive PostgreSQL branch verifier.")
    parser.add_argument(
        "--mode",
        choices=["direct", "runtime", "test-direct", "test-runtime", "all"],
        default="direct",
    )
    args = parser.parse_args()
    settings = get_settings()

    if args.mode in ("direct", "all"):
        rc = _check_one(
            "DEV DIRECT (migrations)",
            settings.get_direct_database_url(),
            app_env=settings.app_env,
            is_direct=True,
            marker=settings.expected_db_branch_marker,
        )
        if rc != 0:
            return rc

    if args.mode in ("runtime", "all"):
        rc = _check_one(
            "DEV RUNTIME (pooled fyp_app)",
            settings.get_runtime_database_url(),
            app_env=settings.app_env,
            is_direct=False,
            marker=settings.expected_db_branch_marker,
        )
        if rc != 0:
            return rc

    if args.mode in ("test-direct", "all") and settings.test_database_direct_url:
        test_direct = settings._normalize_psycopg_url(
            settings.test_database_direct_url.get_secret_value()
        )
        if settings.database_direct_url:
            assert_isolated_dev_and_test_endpoints(
                settings._normalize_psycopg_url(settings.database_direct_url.get_secret_value()),
                test_direct,
            )
        rc = _check_one(
            "TEST DIRECT (migrations)",
            test_direct,
            app_env="test",
            is_direct=True,
            marker=None,
        )
        if rc != 0:
            return rc

    if args.mode in ("test-runtime", "all") and settings.test_database_url:
        test_rt = settings._normalize_psycopg_url(settings.test_database_url.get_secret_value())
        rc = _check_one(
            "TEST RUNTIME (pooled fyp_app)",
            test_rt,
            app_env="test",
            is_direct=False,
            marker=None,
        )
        if rc != 0:
            return rc

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
