"""Strict Pydantic v2 schemas for authentication, recovery, invites, and MFA (extra='forbid')."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

EmailAddress = Annotated[
    str,
    Field(
        min_length=5,
        max_length=255,
        pattern=r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$",
    ),
]


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginRequest(StrictSchema):
    email: EmailAddress
    password: str = Field(min_length=1, max_length=256)
    totp_code: str | None = Field(default=None, min_length=6, max_length=6)


class ChangePasswordRequest(StrictSchema):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


class ForgotPasswordRequest(StrictSchema):
    email: EmailAddress


class ResetPasswordRequest(StrictSchema):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


class VerifyEmailRequest(StrictSchema):
    token: str = Field(min_length=16, max_length=256)


class AcceptInviteRequest(StrictSchema):
    token: str = Field(min_length=16, max_length=256)
    full_name: str = Field(min_length=2, max_length=150)
    mobile: str | None = Field(default=None, max_length=30)
    password: str = Field(min_length=12, max_length=256)


class UpdateSelfProfileRequest(StrictSchema):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    mobile: str | None = Field(default=None, max_length=30)


class MfaEnableRequest(StrictSchema):
    totp_code: str = Field(min_length=6, max_length=6)


class ActorProfileResponse(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: str
    mobile: str | None
    account_status: str
    email_verified_at: datetime | None
    roles: list[str]
    permissions: list[str]
    student_id: uuid.UUID | None
    faculty_id: uuid.UUID | None
    representative_ids: list[uuid.UUID]
    organization_ids: list[uuid.UUID]
    mfa_enabled: bool


class LoginResponse(BaseModel):
    user: ActorProfileResponse
    csrf_token: str
    access_token_expires_in: int
