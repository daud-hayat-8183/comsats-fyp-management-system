"""Cryptographic security primitives: Argon2id, Ed25519 JWT, refresh tokens, CSRF, and TOTP MFA."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import Settings

# OWASP-compliant Argon2id parameters
_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,  # 64 MiB
    parallelism=1,
    hash_len=32,
    salt_len=16,
)

MIN_PASSWORD_LENGTH = 12


def validate_password_strength(password: str) -> None:
    """Enforce baseline password strength without exposing password in errors."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")
    has_upper = any(c.isupper() for c in password)
    has_lower = any(c.islower() for c in password)
    has_digit = any(c.isdigit() for c in password)
    if not (has_upper and has_lower and has_digit):
        raise ValueError("Password must include uppercase, lowercase, and numeric characters.")


def hash_password(password: str) -> str:
    """Hash password with Argon2id."""
    return _HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Constant-time Argon2id verification."""
    try:
        return _HASHER.verify(password_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def needs_rehash(password_hash: str) -> bool:
    """Check whether stored Argon2id hash parameters should be upgraded."""
    return _HASHER.check_needs_rehash(password_hash)


def generate_opaque_token(nbytes: int = 32) -> str:
    """Generate cryptographically random URL-safe token (256-bit default)."""
    return secrets.token_urlsafe(nbytes)


def sha256_hex(value: str) -> str:
    """Return 64-char hex SHA-256 digest (used for refresh/verification tokens & digests)."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def normalize_email(email: str) -> str:
    """Canonical lowercase trimmed email."""
    return email.strip().lower()


def hash_user_agent(user_agent: str | None) -> str | None:
    if not user_agent:
        return None
    return sha256_hex(user_agent[:512])


def anonymize_ip_prefix(ip: str | None) -> str | None:
    """Retain coarse IP prefix for abuse throttling without storing unbounded raw tracking."""
    if not ip:
        return None
    if "." in ip:
        parts = ip.split(".")
        return ".".join(parts[:3]) + ".0/24" if len(parts) == 4 else ip[:64]
    if ":" in ip:
        parts = ip.split(":")
        return ":".join(parts[:4]) + "::/64"
    return ip[:64]


def _decode_pem(raw: str) -> bytes:
    """Accept raw PEM or escaped-newline PEM from environment variables."""
    cleaned = raw.replace("\\n", "\n").strip()
    return cleaned.encode("utf-8")


@dataclass(frozen=True)
class AccessTokenClaims:
    sub: str
    sid: str
    roles: tuple[str, ...]
    exp: int
    iat: int
    jti: str


def create_access_token(
    *,
    user_id: str,
    session_id: str,
    roles: list[str],
    settings: Settings,
) -> str:
    """Issue a short-lived signed JWT (EdDSA/Ed25519 preferred)."""
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=settings.auth_access_token_minutes)
    payload: dict[str, Any] = {
        "sub": user_id,
        "sid": session_id,
        "roles": sorted(set(roles)),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": secrets.token_hex(16),
        "iss": "comsats-fyp-api",
    }
    if settings.auth_jwt_private_key is None:
        raise RuntimeError("AUTH_JWT_PRIVATE_KEY is not configured.")
    key_bytes = _decode_pem(settings.auth_jwt_private_key.get_secret_value())
    return jwt.encode(
        payload,
        key_bytes,
        algorithm="EdDSA",
        headers={"kid": settings.auth_jwt_key_id},
    )


def decode_access_token(token: str, settings: Settings) -> AccessTokenClaims:
    """Validate signature, issuer, and expiration of an Ed25519 access JWT."""
    if settings.auth_jwt_public_key is None:
        raise RuntimeError("AUTH_JWT_PUBLIC_KEY is not configured.")
    pub_bytes = _decode_pem(settings.auth_jwt_public_key)
    data = jwt.decode(
        token,
        pub_bytes,
        algorithms=["EdDSA"],
        issuer="comsats-fyp-api",
        options={"require": ["sub", "sid", "exp", "iat", "jti"]},
    )
    return AccessTokenClaims(
        sub=str(data["sub"]),
        sid=str(data["sid"]),
        roles=tuple(str(r) for r in data.get("roles", [])),
        exp=int(data["exp"]),
        iat=int(data["iat"]),
        jti=str(data["jti"]),
    )


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


# --- RFC 6238 TOTP for optional privileged-role MFA (stdlib only) ---


def generate_totp_secret() -> str:
    """Generate a base32-encoded 160-bit TOTP secret."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _hotp(secret_b32: str, counter: int, digits: int = 6) -> str:
    padded = secret_b32 + "=" * ((8 - len(secret_b32) % 8) % 8)
    key = base64.b32decode(padded.upper(), casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**digits)
    return str(code).zfill(digits)


def verify_totp_code(secret_b32: str, code: str, *, window: int = 1, step: int = 30) -> bool:
    """Verify 6-digit TOTP code within +/- 1 time step."""
    cleaned = code.strip()
    if len(cleaned) != 6 or not cleaned.isdigit():
        return False
    counter = int(time.time() // step)
    return any(
        constant_time_equals(_hotp(secret_b32, counter + delta), cleaned)
        for delta in range(-window, window + 1)
    )
