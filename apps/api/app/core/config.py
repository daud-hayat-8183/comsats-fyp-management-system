"""Typed environment configuration using Pydantic Settings v2.

Never hardcodes real credentials or exposes secrets in repr/logs.
Strictly separates runtime pooled URLs from direct migration URLs and test DBs.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT_ENV = Path(__file__).resolve().parents[4] / ".env"


class Settings(BaseSettings):
    """Application & database configuration loaded strictly from environment."""

    model_config = SettingsConfigDict(
        env_file=(str(_REPO_ROOT_ENV), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Environment ---
    app_env: Literal["development", "test", "staging", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    expected_db_branch_marker: str = "dev"

    # --- Development / Runtime Database (Psycopg 3 + Neon PostgreSQL) ---
    database_pooled_url: SecretStr | None = Field(
        default=None,
        description="Neon pooled PostgreSQL URI using restricted non-owner fyp_app role.",
    )
    database_direct_url: SecretStr | None = Field(
        default=None,
        description="Neon direct PostgreSQL URI using fyp_migrator role for Alembic migrations.",
    )

    # --- Testing Database (Isolated PostgreSQL 16 + pgvector) ---
    test_database_url: SecretStr | None = Field(
        default=None,
        description="Isolated test PostgreSQL runtime URI (fyp_app role).",
    )
    test_database_direct_url: SecretStr | None = Field(
        default=None,
        description="Isolated test PostgreSQL direct URI (fyp_migrator role).",
    )

    # --- Database Roles & Schema ---
    db_migrator_role: str = "fyp_migrator"
    db_app_role: str = "fyp_app"
    db_readonly_role: str = "fyp_readonly"
    db_schema: str = "public"

    # --- Application Security Secrets ---
    auth_jwt_private_key: SecretStr | None = None
    auth_jwt_public_key: str | None = None
    auth_jwt_key_id: str = "dev-key-1"
    auth_cookie_secret: SecretStr | None = None
    auth_access_token_minutes: int = Field(default=15, ge=5, le=60)
    auth_refresh_token_days: int = Field(default=7, ge=1, le=30)
    cors_allowed_origins: str = "http://localhost:3000"

    # --- Gemini API & Embeddings ---
    gemini_api_key: SecretStr | None = None
    embedding_provider: Literal["mock", "gemini"] = "mock"
    embedding_model_id: str = "gemini-embedding-001"
    embedding_model_version: str = "2025-01"
    embedding_dimensions: int = Field(default=1536, ge=128, le=2000)
    feature_rag_enabled: bool = False

    # --- Future Private Object Storage (Provider-Agnostic S3) ---
    storage_provider: Literal["neon_s3", "r2", "s3", "minio"] = "neon_s3"
    storage_endpoint_url: str | None = None
    storage_bucket: str | None = None
    storage_region: str = "auto"
    storage_access_key_id: SecretStr | None = None
    storage_secret_access_key: SecretStr | None = None
    storage_presigned_ttl_seconds: int = Field(default=90, ge=30, le=300)

    # --- Malware Scanning & Zero-Cost Job Worker ---
    malware_scan_mode: Literal["clamav", "test_eicar"] = "clamav"
    clamav_host: str = "127.0.0.1"
    clamav_port: int = 3310
    worker_mode: Literal["cli", "bounded_inline", "dedicated"] = "cli"

    # --- Transactional Email ---
    email_provider: Literal["sandbox", "smtp", "resend", "ses"] = "sandbox"
    smtp_host: str = "127.0.0.1"
    smtp_port: int = 1025
    email_from_address: str = "noreply-dev@comsats-fyp.local"
    email_webhook_secret: SecretStr | None = None

    @field_validator("auth_jwt_private_key")
    @classmethod
    def _normalize_jwt_private_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        cleaned = (
            value.get_secret_value()
            .replace("\\r\\n", "\n")
            .replace("\\n", "\n")
            .replace("\r", "")
            .strip()
        )
        return SecretStr(cleaned) if cleaned else None

    @field_validator("auth_jwt_public_key")
    @classmethod
    def _normalize_jwt_public_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = (
            value.replace("\\r\\n", "\n")
            .replace("\\n", "\n")
            .replace("\r", "")
            .strip()
        )
        return cleaned or None

    @field_validator("database_pooled_url", "database_direct_url", "test_database_url", "test_database_direct_url")
    @classmethod
    def _validate_psycopg_postgresql_scheme(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        raw = value.get_secret_value().strip()
        if not raw:
            return None
        if not (raw.startswith("postgresql+psycopg://") or raw.startswith("postgresql://")):
            raise ValueError(
                "Database URL must use standard PostgreSQL with Psycopg 3 "
                "(postgresql+psycopg://...). Supabase/Firebase/SQLite/MongoDB are prohibited."
            )
        if "asyncpg" in raw:
            raise ValueError("Use Psycopg 3 (postgresql+psycopg://), not asyncpg.")
        return value

    def get_runtime_database_url(self) -> str:
        """Return runtime pooled DB URL normalized to postgresql+psycopg://."""
        secret = self.test_database_url if self.app_env == "test" else self.database_pooled_url
        if secret is None:
            raise RuntimeError("Runtime database URL is not configured in environment.")
        return self._normalize_psycopg_url(secret.get_secret_value())

    def get_direct_database_url(self) -> str:
        """Return direct migration DB URL normalized to postgresql+psycopg://."""
        secret = (
            self.test_database_direct_url if self.app_env == "test" else self.database_direct_url
        )
        if secret is None:
            raise RuntimeError("Direct migration database URL is not configured in environment.")
        return self._normalize_psycopg_url(secret.get_secret_value())

    @staticmethod
    def _normalize_psycopg_url(url: str) -> str:
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings loader."""
    return Settings()
