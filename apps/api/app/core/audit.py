"""Append-only audit logging service with automatic secret/PII redaction."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.m10_feedback_audit import AuditLog

REDACTED_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "new_password",
        "current_password",
        "token",
        "refresh_token",
        "access_token",
        "cookie",
        "authorization",
        "api_key",
        "secret",
        "mfa_secret",
        "mfa_secret_enc",
        "private_key",
    }
)


def sanitize_audit_payload(payload: Any) -> Any:
    """Recursively scrub sensitive fields before persisting to append-only audit_logs."""
    if payload is None:
        return None
    if isinstance(payload, dict):
        cleaned: dict[str, Any] = {}
        for k, v in payload.items():
            kl = str(k).lower()
            if kl in REDACTED_KEYS or any(rk in kl for rk in ("password", "secret", "token", "api_key")):
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = sanitize_audit_payload(v)
        return cleaned
    if isinstance(payload, list):
        return [sanitize_audit_payload(item) for item in payload]
    if isinstance(payload, uuid.UUID):
        return str(payload)
    return payload


async def record_audit(
    session: AsyncSession,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    entity_type: str,
    entity_key: str | uuid.UUID,
    old_value: dict[str, Any] | None = None,
    new_value: dict[str, Any] | None = None,
    reason: str | None = None,
    correlation_id: uuid.UUID | None = None,
) -> AuditLog:
    """Insert an append-only audit event inside the caller's active DB transaction."""
    entry = AuditLog(
        actor_id=actor_id,
        action=action[:100],
        entity_type=entity_type[:80],
        entity_key=str(entity_key),
        old_value=sanitize_audit_payload(old_value),
        new_value=sanitize_audit_payload(new_value),
        reason=reason,
        correlation_id=correlation_id,
    )
    session.add(entry)
    await session.flush()
    return entry
