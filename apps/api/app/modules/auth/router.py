"""Complete Phase 4 authentication router: Argon2id, HttpOnly cookies, rotating refresh, MFA."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.config import Settings, get_settings
from app.core.deps import AuthenticatedActor, get_current_actor, get_db
from app.core.errors import AppError
from app.core.middleware import ACCESS_COOKIE_NAME, CSRF_COOKIE_NAME, REFRESH_COOKIE_NAME
from app.core.rate_limit import client_ip_from_request, rate_limiter
from app.core.security import (
    anonymize_ip_prefix,
    create_access_token,
    generate_opaque_token,
    generate_totp_secret,
    hash_password,
    hash_user_agent,
    normalize_email,
    sha256_hex,
    validate_password_strength,
    verify_password,
    verify_totp_code,
)
from app.db.models.m01_identity import (
    AuthCredential,
    AuthLoginEvent,
    AuthSession,
    AuthVerificationToken,
    FacultyProfile,
    IndustryRepresentative,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)
from app.db.models.m02_academic import Student
from app.modules.auth.schemas import (
    AcceptInviteRequest,
    ActorProfileResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LoginResponse,
    MfaEnableRequest,
    ResetPasswordRequest,
    UpdateSelfProfileRequest,
    VerifyEmailRequest,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


def _set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
    csrf_token: str,
    settings: Settings,
) -> None:
    is_secure = settings.app_env not in ("development", "test")
    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=is_secure,
        samesite="lax",
        max_age=settings.auth_access_token_minutes * 60,
        path="/",
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=is_secure,
        samesite="lax",
        max_age=settings.auth_refresh_token_days * 86400,
        path="/api/v1/auth",
    )
    # CSRF cookie is intentionally readable by JS for double-submit header (`X-CSRF-Token`)
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=is_secure,
        samesite="lax",
        max_age=settings.auth_refresh_token_days * 86400,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE_NAME, path="/")
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/v1/auth")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")


async def _load_actor_profile(db: AsyncSession, user: User) -> ActorProfileResponse:
    role_rows = (
        await db.execute(
            select(Role.role_id, Role.role_code)
            .join(UserRole, UserRole.role_id == Role.role_id)
            .where(UserRole.user_id == user.user_id, UserRole.revoked_at.is_(None))
        )
    ).all()
    role_ids = [r[0] for r in role_rows]
    roles = sorted({r[1] for r in role_rows})

    perms: list[str] = []
    if role_ids:
        perms = sorted(
            set(
                (
                    await db.execute(
                        select(Permission.permission_code)
                        .join(
                            RolePermission,
                            RolePermission.permission_id == Permission.permission_id,
                        )
                        .where(RolePermission.role_id.in_(role_ids))
                    )
                )
                .scalars()
                .all()
            )
        )
    student_id = (
        await db.execute(select(Student.student_id).where(Student.user_id == user.user_id))
    ).scalar_one_or_none()
    faculty_id = (
        await db.execute(
            select(FacultyProfile.faculty_id).where(FacultyProfile.user_id == user.user_id)
        )
    ).scalar_one_or_none()
    rep_rows = (
        await db.execute(
            select(
                IndustryRepresentative.representative_id,
                IndustryRepresentative.organization_id,
            ).where(
                IndustryRepresentative.user_id == user.user_id,
                IndustryRepresentative.status == "active",
            )
        )
    ).all()
    cred = (
        await db.execute(select(AuthCredential).where(AuthCredential.user_id == user.user_id))
    ).scalar_one_or_none()

    return ActorProfileResponse(
        user_id=user.user_id,
        full_name=user.full_name,
        email=user.email,
        mobile=user.mobile,
        account_status=user.account_status,
        email_verified_at=user.email_verified_at,
        roles=roles,
        permissions=perms,
        student_id=student_id,
        faculty_id=faculty_id,
        representative_ids=[r[0] for r in rep_rows],
        organization_ids=[r[1] for r in rep_rows],
        mfa_enabled=bool(cred.mfa_enabled) if cred else False,
    )


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LoginResponse:
    """Authenticate user with Argon2id, lockout throttling, optional TOTP MFA, and HttpOnly cookies."""
    ip = client_ip_from_request(request)
    ip_prefix = anonymize_ip_prefix(ip)
    ua_hash = hash_user_agent(request.headers.get("user-agent"))
    email_norm = normalize_email(str(payload.email))
    rate_limiter.check(f"login:ip:{ip}", limit=25, window_seconds=300)
    rate_limiter.check(f"login:email:{email_norm}", limit=10, window_seconds=300)

    user = (
        await db.execute(select(User).where(User.email.ilike(email_norm)))
    ).scalar_one_or_none()
    now = datetime.now(UTC)

    if user is None:
        db.add(
            AuthLoginEvent(
                user_id=None,
                email_normalized=email_norm,
                outcome="invalid_credentials",
                ip_prefix=ip_prefix,
                user_agent_hash=ua_hash,
            )
        )
        await db.commit()
        raise AppError(
            "Invalid email or password.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_credentials",
        )

    cred = (
        await db.execute(select(AuthCredential).where(AuthCredential.user_id == user.user_id))
    ).scalar_one_or_none()

    if user.account_status != "active":
        db.add(
            AuthLoginEvent(
                user_id=user.user_id,
                email_normalized=email_norm,
                outcome="inactive_account",
                ip_prefix=ip_prefix,
                user_agent_hash=ua_hash,
            )
        )
        await db.commit()
        raise AppError(
            "Account is inactive, pending verification, or suspended.",
            status_code=status.HTTP_403_FORBIDDEN,
            code="inactive_account",
        )

    if cred is None:
        raise AppError(
            "Password authentication is not initialized for this account.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_credentials",
        )

    if cred.locked_until is not None and cred.locked_until > now:
        db.add(
            AuthLoginEvent(
                user_id=user.user_id,
                email_normalized=email_norm,
                outcome="locked",
                ip_prefix=ip_prefix,
                user_agent_hash=ua_hash,
            )
        )
        await db.commit()
        raise AppError(
            "Account temporarily locked due to repeated failed attempts. Try again later.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            code="account_locked",
        )

    if not verify_password(cred.password_hash, payload.password):
        cred.failed_attempts += 1
        if cred.failed_attempts >= MAX_FAILED_ATTEMPTS:
            cred.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
        db.add(
            AuthLoginEvent(
                user_id=user.user_id,
                email_normalized=email_norm,
                outcome="invalid_credentials",
                ip_prefix=ip_prefix,
                user_agent_hash=ua_hash,
            )
        )
        await db.commit()
        raise AppError(
            "Invalid email or password.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_credentials",
        )

    if cred.mfa_enabled:
        if not payload.totp_code or not cred.mfa_secret_enc or not verify_totp_code(
            cred.mfa_secret_enc, payload.totp_code
        ):
            db.add(
                AuthLoginEvent(
                    user_id=user.user_id,
                    email_normalized=email_norm,
                    outcome="mfa_failed",
                    ip_prefix=ip_prefix,
                    user_agent_hash=ua_hash,
                )
            )
            await db.commit()
            raise AppError(
                "Valid 6-digit MFA verification code is required.",
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="mfa_required",
            )

    cred.failed_attempts = 0
    cred.locked_until = None

    refresh_raw = generate_opaque_token(32)
    csrf_token = generate_opaque_token(24)
    family_id = uuid.uuid4()
    sess = AuthSession(
        user_id=user.user_id,
        family_id=family_id,
        refresh_token_hash=sha256_hex(refresh_raw),
        expires_at=now + timedelta(days=settings.auth_refresh_token_days),
        last_used_at=now,
        ip_prefix=ip_prefix,
        user_agent_hash=ua_hash,
    )
    db.add(sess)
    await db.flush()

    profile = await _load_actor_profile(db, user)
    access_jwt = create_access_token(
        user_id=str(user.user_id),
        session_id=str(sess.session_id),
        roles=profile.roles,
        settings=settings,
    )
    db.add(
        AuthLoginEvent(
            user_id=user.user_id,
            email_normalized=email_norm,
            outcome="success",
            ip_prefix=ip_prefix,
            user_agent_hash=ua_hash,
        )
    )
    await record_audit(
        db,
        actor_id=user.user_id,
        action="auth.login",
        entity_type="auth_sessions",
        entity_key=str(sess.session_id),
        new_value={"roles": profile.roles},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()

    _set_auth_cookies(
        response,
        access_token=access_jwt,
        refresh_token=refresh_raw,
        csrf_token=csrf_token,
        settings=settings,
    )
    return LoginResponse(
        user=profile,
        csrf_token=csrf_token,
        access_token_expires_in=settings.auth_access_token_minutes * 60,
    )


@router.post("/refresh", response_model=LoginResponse)
async def refresh_session(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LoginResponse:
    """Rotate opaque refresh token; replay of a revoked/rotated token revokes the entire family."""
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise AppError(
            "Refresh session missing.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="unauthenticated",
        )

    token_hash = sha256_hex(raw_refresh)
    sess = (
        await db.execute(select(AuthSession).where(AuthSession.refresh_token_hash == token_hash))
    ).scalar_one_or_none()
    now = datetime.now(UTC)

    if sess is None:
        _clear_auth_cookies(response)
        raise AppError(
            "Invalid refresh session.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_refresh_token",
        )

    # REUSE DETECTION: If this token was already rotated/revoked, revoke the entire session family!
    if sess.revoked_at is not None:
        await db.execute(
            update(AuthSession)
            .where(AuthSession.family_id == sess.family_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now, revoke_reason="refresh_token_reuse_detected")
        )
        await record_audit(
            db,
            actor_id=sess.user_id,
            action="auth.refresh_reuse_detected",
            entity_type="auth_sessions",
            entity_key=str(sess.family_id),
            reason="Replayed rotated refresh token; revoked entire session family.",
            correlation_id=getattr(request.state, "correlation_id", None),
        )
        await db.commit()
        _clear_auth_cookies(response)
        raise AppError(
            "Security alert: refresh token reuse detected. All sessions revoked; please sign in again.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="refresh_reuse_detected",
        )

    if sess.expires_at <= now:
        sess.revoked_at = now
        sess.revoke_reason = "expired"
        await db.commit()
        _clear_auth_cookies(response)
        raise AppError(
            "Session expired. Please sign in again.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="session_expired",
        )

    user = await db.get(User, sess.user_id)
    if user is None or user.account_status != "active":
        sess.revoked_at = now
        sess.revoke_reason = "inactive_account"
        await db.commit()
        _clear_auth_cookies(response)
        raise AppError(
            "Account is inactive or suspended.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="inactive_account",
        )

    # Rotate refresh token within same family
    sess.revoked_at = now
    sess.revoke_reason = "rotated"
    new_refresh = generate_opaque_token(32)
    csrf_token = generate_opaque_token(24)
    new_sess = AuthSession(
        user_id=user.user_id,
        family_id=sess.family_id,
        refresh_token_hash=sha256_hex(new_refresh),
        parent_session_id=sess.session_id,
        expires_at=now + timedelta(days=settings.auth_refresh_token_days),
        last_used_at=now,
        ip_prefix=anonymize_ip_prefix(client_ip_from_request(request)),
        user_agent_hash=hash_user_agent(request.headers.get("user-agent")),
    )
    db.add(new_sess)
    await db.flush()

    profile = await _load_actor_profile(db, user)
    access_jwt = create_access_token(
        user_id=str(user.user_id),
        session_id=str(new_sess.session_id),
        roles=profile.roles,
        settings=settings,
    )
    await db.commit()

    _set_auth_cookies(
        response,
        access_token=access_jwt,
        refresh_token=new_refresh,
        csrf_token=csrf_token,
        settings=settings,
    )
    return LoginResponse(
        user=profile,
        csrf_token=csrf_token,
        access_token_expires_in=settings.auth_access_token_minutes * 60,
    )


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    now = datetime.now(UTC)
    await db.execute(
        update(AuthSession)
        .where(AuthSession.session_id == actor.session_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now, revoke_reason="user_logout")
    )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="auth.logout",
        entity_type="auth_sessions",
        entity_key=str(actor.session_id),
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    _clear_auth_cookies(response)
    return {"status": "signed_out"}


@router.post("/logout-all")
async def logout_all_sessions(
    request: Request,
    response: Response,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    now = datetime.now(UTC)
    await db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == actor.user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now, revoke_reason="logout_all")
    )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="auth.logout_all",
        entity_type="users",
        entity_key=str(actor.user_id),
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    _clear_auth_cookies(response)
    return {"status": "all_sessions_revoked"}


@router.get("/me", response_model=ActorProfileResponse)
async def get_me(
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> ActorProfileResponse:
    user = await db.get(User, actor.user_id)
    assert user is not None
    return await _load_actor_profile(db, user)


@router.patch("/me", response_model=ActorProfileResponse)
async def update_self_profile(
    payload: UpdateSelfProfileRequest,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> ActorProfileResponse:
    user = await db.get(User, actor.user_id)
    assert user is not None
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.mobile is not None:
        user.mobile = payload.mobile.strip() or None
    await db.commit()
    await db.refresh(user)
    return await _load_actor_profile(db, user)


@router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    try:
        validate_password_strength(payload.new_password)
    except ValueError as exc:
        raise AppError(str(exc), status_code=422, code="weak_password") from exc

    cred = (
        await db.execute(select(AuthCredential).where(AuthCredential.user_id == actor.user_id))
    ).scalar_one_or_none()
    if cred is None or not verify_password(cred.password_hash, payload.current_password):
        raise AppError(
            "Current password is incorrect.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_credentials",
        )

    now = datetime.now(UTC)
    cred.password_hash = hash_password(payload.new_password)
    cred.password_changed_at = now
    # Revoke all existing sessions upon password change
    await db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == actor.user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now, revoke_reason="password_changed")
    )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="auth.password_changed",
        entity_type="users",
        entity_key=str(actor.user_id),
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    _clear_auth_cookies(response)
    return {"status": "password_changed_please_relogin"}


@router.post("/forgot-password")
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Uniform non-enumerating password recovery initiation."""
    ip = client_ip_from_request(request)
    rate_limiter.check(f"forgot:ip:{ip}", limit=10, window_seconds=600)
    email_norm = normalize_email(str(payload.email))
    user = (
        await db.execute(select(User).where(User.email.ilike(email_norm)))
    ).scalar_one_or_none()
    if user is not None and user.account_status == "active":
        raw_token = generate_opaque_token(32)
        db.add(
            AuthVerificationToken(
                user_id=user.user_id,
                token_purpose="password_reset",  # noqa: S106
                token_hash=sha256_hex(raw_token),
                expires_at=datetime.now(UTC) + timedelta(minutes=30),
            )
        )
        await record_audit(
            db,
            actor_id=user.user_id,
            action="auth.password_reset_requested",
            entity_type="users",
            entity_key=str(user.user_id),
            correlation_id=getattr(request.state, "correlation_id", None),
        )
        await db.commit()
    return {
        "status": "If an active account exists for that email, recovery instructions have been queued."
    }


@router.post("/reset-password")
async def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    try:
        validate_password_strength(payload.new_password)
    except ValueError as exc:
        raise AppError(str(exc), status_code=422, code="weak_password") from exc

    now = datetime.now(UTC)
    tok = (
        await db.execute(
            select(AuthVerificationToken).where(
                AuthVerificationToken.token_hash == sha256_hex(payload.token),
                AuthVerificationToken.token_purpose == "password_reset",  # noqa: S105
            )
        )
    ).scalar_one_or_none()
    if tok is None or tok.consumed_at is not None or tok.expires_at <= now:
        raise AppError("Invalid or expired reset token.", status_code=400, code="invalid_token")

    cred = (
        await db.execute(select(AuthCredential).where(AuthCredential.user_id == tok.user_id))
    ).scalar_one_or_none()
    if cred is None:
        db.add(
            AuthCredential(
                user_id=tok.user_id,
                password_hash=hash_password(payload.new_password),
                hash_algorithm="argon2id",
                password_changed_at=now,
            )
        )
    else:
        cred.password_hash = hash_password(payload.new_password)
        cred.password_changed_at = now
        cred.failed_attempts = 0
        cred.locked_until = None

    tok.consumed_at = now
    await db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == tok.user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now, revoke_reason="password_reset")
    )
    await record_audit(
        db,
        actor_id=tok.user_id,
        action="auth.password_reset_completed",
        entity_type="users",
        entity_key=str(tok.user_id),
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"status": "password_reset_complete"}


@router.post("/verify-email")
async def verify_email(
    payload: VerifyEmailRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    now = datetime.now(UTC)
    tok = (
        await db.execute(
            select(AuthVerificationToken).where(
                AuthVerificationToken.token_hash == sha256_hex(payload.token),
                AuthVerificationToken.token_purpose == "email_verification",  # noqa: S105
            )
        )
    ).scalar_one_or_none()
    if tok is None or tok.consumed_at is not None or tok.expires_at <= now:
        raise AppError("Invalid or expired verification token.", status_code=400, code="invalid_token")

    user = await db.get(User, tok.user_id)
    assert user is not None
    user.email_verified_at = now
    if user.account_status == "pending_verification":
        user.account_status = "active"
    tok.consumed_at = now
    await db.commit()
    return {"status": "email_verified"}


@router.post("/accept-invite")
async def accept_invite(
    payload: AcceptInviteRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Activate an admin/coordinator-invited account (prevents public privileged self-registration)."""
    try:
        validate_password_strength(payload.password)
    except ValueError as exc:
        raise AppError(str(exc), status_code=422, code="weak_password") from exc

    now = datetime.now(UTC)
    tok = (
        await db.execute(
            select(AuthVerificationToken).where(
                AuthVerificationToken.token_hash == sha256_hex(payload.token),
                AuthVerificationToken.token_purpose.in_(("industry_invite", "staff_invite")),
            )
        )
    ).scalar_one_or_none()
    if tok is None or tok.consumed_at is not None or tok.expires_at <= now:
        raise AppError("Invalid or expired invitation token.", status_code=400, code="invalid_token")

    user = await db.get(User, tok.user_id)
    assert user is not None
    user.full_name = payload.full_name.strip()
    if payload.mobile:
        user.mobile = payload.mobile.strip()
    user.email_verified_at = now
    user.account_status = "active"

    cred = (
        await db.execute(select(AuthCredential).where(AuthCredential.user_id == user.user_id))
    ).scalar_one_or_none()
    if cred is None:
        db.add(
            AuthCredential(
                user_id=user.user_id,
                password_hash=hash_password(payload.password),
                hash_algorithm="argon2id",
                password_changed_at=now,
            )
        )
    else:
        cred.password_hash = hash_password(payload.password)
        cred.password_changed_at = now

    tok.consumed_at = now
    await record_audit(
        db,
        actor_id=user.user_id,
        action="auth.invite_accepted",
        entity_type="users",
        entity_key=str(user.user_id),
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"status": "account_activated"}


@router.post("/mfa/setup")
async def setup_mfa(
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Generate a TOTP secret for optional privileged-role MFA (not enabled until verified)."""
    cred = (
        await db.execute(select(AuthCredential).where(AuthCredential.user_id == actor.user_id))
    ).scalar_one_or_none()
    if cred is None:
        raise AppError("Credentials not initialized.", status_code=400, code="mfa_unavailable")
    secret = generate_totp_secret()
    cred.mfa_secret_enc = secret
    cred.mfa_enabled = False
    await db.commit()
    otpauth_uri = (
        f"otpauth://totp/COMSATS-FYP:{actor.email}?secret={secret}&issuer=COMSATS-FYP"
    )
    return {"secret": secret, "otpauth_uri": otpauth_uri}


@router.post("/mfa/enable")
async def enable_mfa(
    payload: MfaEnableRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    cred = (
        await db.execute(select(AuthCredential).where(AuthCredential.user_id == actor.user_id))
    ).scalar_one_or_none()
    if cred is None or not cred.mfa_secret_enc:
        raise AppError("Run /auth/mfa/setup first.", status_code=400, code="mfa_not_setup")
    if not verify_totp_code(cred.mfa_secret_enc, payload.totp_code):
        raise AppError("Invalid TOTP verification code.", status_code=400, code="invalid_totp")
    cred.mfa_enabled = True
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="auth.mfa_enabled",
        entity_type="users",
        entity_key=str(actor.user_id),
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"status": "mfa_enabled"}
