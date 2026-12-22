"""Domain M01 — Identity & Authorization (8 ERD V4 entities + 4 physical auth tables)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.common import (
    ACCOUNT_STATUSES,
    AUTH_LOGIN_OUTCOMES,
    AUTH_TOKEN_PURPOSES,
    EMPLOYMENT_TYPES,
    ORG_STATUSES,
    REP_STATUSES,
    CreatedAtCol,
    OptimisticConcurrencyMixin,
    TimestampNullable,
    UUIDPk,
    in_list_sql,
)


class User(OptimisticConcurrencyMixin, Base):
    """Central identity record (M01)."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(in_list_sql("account_status", ACCOUNT_STATUSES), name="account_status_valid"),
        Index("uq_users_email_ci", text("lower(btrim(email))"), unique=True),
    )

    user_id: Mapped[UUIDPk]
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    mobile: Mapped[str | None] = mapped_column(String(30), nullable=True)
    account_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending_verification"
    )
    email_verified_at: Mapped[TimestampNullable]
    created_at: Mapped[CreatedAtCol]


class Role(Base):
    """Stable application role definitions (M01)."""

    __tablename__ = "roles"
    __table_args__ = (Index("uq_roles_role_code_ci", text("lower(btrim(role_code))"), unique=True),)

    role_id: Mapped[UUIDPk]
    role_code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    role_name: Mapped[str] = mapped_column(String(100), nullable=False)


class Permission(Base):
    """Named atomic application permissions (M01)."""

    __tablename__ = "permissions"
    __table_args__ = (
        Index("uq_permissions_code_ci", text("lower(btrim(permission_code))"), unique=True),
    )

    permission_id: Mapped[UUIDPk]
    permission_code: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class UserRole(Base):
    """Multi-role assignment with provenance and revocation (M01)."""

    __tablename__ = "user_roles"
    __table_args__ = (
        CheckConstraint("revoked_at IS NULL OR revoked_at >= granted_at", name="revoked_after_grant"),
        Index(
            "uq_user_roles_active",
            "user_id",
            "role_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index("ix_user_roles_user_id", "user_id"),
        Index("ix_user_roles_role_id", "role_id"),
    )

    user_role_id: Mapped[UUIDPk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("roles.role_id", ondelete="RESTRICT"), nullable=False
    )
    granted_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    revoked_at: Mapped[TimestampNullable]


class RolePermission(Base):
    """Many-to-many role-to-permission mapping (M01)."""

    __tablename__ = "role_permissions"
    __table_args__ = (UniqueConstraint("role_id", "permission_id", name="uq_role_permissions_pair"),)

    role_permission_id: Mapped[UUIDPk]
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("roles.role_id", ondelete="RESTRICT"), nullable=False
    )
    permission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("permissions.permission_id", ondelete="RESTRICT"),
        nullable=False,
    )


class FacultyProfile(Base):
    """Verified DMS faculty eligibility and employment classification (M01)."""

    __tablename__ = "faculty_profiles"
    __table_args__ = (
        CheckConstraint(in_list_sql("employment_type", EMPLOYMENT_TYPES), name="employment_type_valid"),
        Index("ix_faculty_profiles_active_dept", "department", "is_active"),
    )

    faculty_id: Mapped[UUIDPk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    department: Mapped[str] = mapped_column(String(120), nullable=False)
    employment_type: Mapped[str] = mapped_column(String(30), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    verified_at: Mapped[TimestampNullable]


class IndustryOrganization(Base):
    """Industry organization identity, separate from individual representatives (M01)."""

    __tablename__ = "industry_organizations"
    __table_args__ = (
        CheckConstraint(in_list_sql("status", ORG_STATUSES), name="org_status_valid"),
        Index("ix_industry_organizations_name", "company_name"),
    )

    organization_id: Mapped[UUIDPk]
    company_name: Mapped[str] = mapped_column(String(200), nullable=False)
    sector: Mapped[str | None] = mapped_column(String(100), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")


class IndustryRepresentative(Base):
    """Verified industry representative membership in an organization (M01)."""

    __tablename__ = "industry_representatives"
    __table_args__ = (
        UniqueConstraint("user_id", "organization_id", name="uq_industry_rep_user_org"),
        CheckConstraint(in_list_sql("status", REP_STATUSES), name="rep_status_valid"),
        Index("ix_industry_reps_org_id", "organization_id"),
    )

    representative_id: Mapped[UUIDPk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("industry_organizations.organization_id", ondelete="RESTRICT"),
        nullable=False,
    )
    designation: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="invited")
    verified_at: Mapped[TimestampNullable]


# =============================================================================
# Authorized Physical Authentication Tables (SCR-01)
# =============================================================================


class AuthCredential(Base):
    """Physical credential store (Argon2id hashes, lockout counters, optional MFA) (SCR-01)."""

    __tablename__ = "auth_credentials"
    __table_args__ = (
        CheckConstraint("hash_algorithm = 'argon2id'", name="hash_algorithm_argon2id"),
        CheckConstraint("failed_attempts >= 0", name="failed_attempts_nonneg"),
    )

    credential_id: Mapped[UUIDPk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    hash_algorithm: Mapped[str] = mapped_column(String(24), nullable=False, default="argon2id")
    password_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    mfa_secret_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    failed_attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    locked_until: Mapped[TimestampNullable]
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class AuthSession(Base):
    """Rotating refresh-token session families with reuse detection (SCR-01)."""

    __tablename__ = "auth_sessions"
    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="session_expiry_ordered"),
        Index("ix_auth_sessions_user_active", "user_id", "revoked_at"),
        Index("ix_auth_sessions_family_id", "family_id"),
    )

    session_id: Mapped[UUIDPk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    refresh_token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    parent_session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("auth_sessions.session_id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_at: Mapped[CreatedAtCol]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_used_at: Mapped[TimestampNullable]
    revoked_at: Mapped[TimestampNullable]
    revoke_reason: Mapped[str | None] = mapped_column(String(80), nullable=True)
    ip_prefix: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)


class AuthVerificationToken(Base):
    """Single-use hashed tokens for email verification, password reset, and invitations (SCR-01)."""

    __tablename__ = "auth_verification_tokens"
    __table_args__ = (
        CheckConstraint(in_list_sql("token_purpose", AUTH_TOKEN_PURPOSES), name="token_purpose_valid"),
        CheckConstraint("expires_at > created_at", name="token_expiry_ordered"),
        Index("ix_auth_verif_tokens_user_purpose", "user_id", "token_purpose"),
    )

    token_id: Mapped[UUIDPk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    token_purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[TimestampNullable]
    created_at: Mapped[CreatedAtCol]


class AuthLoginEvent(Base):
    """Authentication attempt telemetry for brute-force throttling and security audit (SCR-01)."""

    __tablename__ = "auth_login_events"
    __table_args__ = (
        CheckConstraint(in_list_sql("outcome", AUTH_LOGIN_OUTCOMES), name="login_outcome_valid"),
        Index("ix_auth_login_events_email_time", "email_normalized", "created_at"),
        Index("ix_auth_login_events_ip_time", "ip_prefix", "created_at"),
    )

    event_id: Mapped[UUIDPk]
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True
    )
    email_normalized: Mapped[str] = mapped_column(String(255), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    ip_prefix: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[CreatedAtCol]
