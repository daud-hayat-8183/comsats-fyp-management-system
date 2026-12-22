"""Transactional email provider abstraction with honest sandbox outbox mode."""

from __future__ import annotations

import smtplib
import uuid
from dataclasses import dataclass
from email.message import EmailMessage

from app.core.config import Settings


@dataclass(frozen=True)
class EmailDispatchResult:
    delivery_status: str  # 'sent' | 'queued' | 'failed'
    provider_message_id: str | None
    error_summary: str | None = None


def send_email_message(
    *,
    to_addresses: list[str],
    cc_addresses: list[str],
    subject: str,
    body: str,
    settings: Settings,
    attachment_name: str | None = None,
    attachment_bytes: bytes | None = None,
) -> EmailDispatchResult:
    """Dispatch email via configured SMTP or record honest outbox-queued status in sandbox mode."""
    if settings.email_provider == "sandbox":
        # Honest outbox behavior: do NOT pretend external mail was delivered when SMTP is unconfigured
        return EmailDispatchResult(
            delivery_status="queued",
            provider_message_id=f"sandbox-outbox-{uuid.uuid4().hex[:12]}",
            error_summary="External SMTP provider not configured; retained honestly in email outbox.",
        )

    if settings.email_provider == "smtp":
        try:
            msg = EmailMessage()
            msg["From"] = settings.email_from_address
            msg["To"] = ", ".join(to_addresses)
            if cc_addresses:
                msg["Cc"] = ", ".join(cc_addresses)
            msg["Subject"] = subject
            msg.set_content(body)
            if attachment_name and attachment_bytes:
                msg.add_attachment(
                    attachment_bytes,
                    maintype="application",
                    subtype="octet-stream",
                    filename=attachment_name,
                )
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
                smtp.send_message(msg)
            return EmailDispatchResult(
                delivery_status="sent",
                provider_message_id=f"smtp-{uuid.uuid4().hex[:16]}",
            )
        except Exception as exc:
            return EmailDispatchResult(
                delivery_status="failed",
                provider_message_id=None,
                error_summary=f"SMTP delivery failed: {type(exc).__name__}",
            )

    return EmailDispatchResult(
        delivery_status="queued",
        provider_message_id=None,
        error_summary=f"Email provider '{settings.email_provider}' credentials not configured.",
    )
