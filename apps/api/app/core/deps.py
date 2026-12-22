"""Reusable FastAPI dependencies: DB sessions, authenticated actor, default-deny RBAC, ABAC."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass

from fastapi import Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.middleware import ACCESS_COOKIE_NAME
from app.core.rbac import ROLE_COORDINATOR, ROLE_HOD_COMMITTEE
from app.core.security import decode_access_token
from app.db.models.m01_identity import (
    AuthSession,
    FacultyProfile,
    IndustryRepresentative,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)
from app.db.models.m02_academic import Student
from app.db.models.m03_groups import GroupMember, SupervisorAssignment


@dataclass(frozen=True)
class AuthenticatedActor:
    """Server-verified identity, active roles, permissions, and linked academic/industry IDs."""

    user_id: uuid.UUID
    session_id: uuid.UUID
    full_name: str
    email: str
    account_status: str
    roles: frozenset[str]
    permissions: frozenset[str]
    student_id: uuid.UUID | None
    faculty_id: uuid.UUID | None
    representative_ids: tuple[uuid.UUID, ...]
    organization_ids: tuple[uuid.UUID, ...]

    def has_role(self, role_code: str) -> bool:
        return role_code in self.roles

    def has_any_role(self, *role_codes: str) -> bool:
        return any(r in self.roles for r in role_codes)

    def has_permission(self, permission_code: str) -> bool:
        return permission_code in self.permissions


def ensure_session_factory(app) -> object:
    """Lazily initialize NullPool AsyncEngine/session_factory for serverless runtimes (e.g. Vercel)."""
    if not hasattr(app.state, "session_factory") or app.state.session_factory is None:
        from app.db.engine import create_runtime_async_engine, create_session_factory

        cfg = getattr(app.state, "settings", None) or get_settings()
        engine = create_runtime_async_engine(cfg)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
    return app.state.session_factory


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield transactional AsyncSession from app.state.session_factory."""
    factory = ensure_session_factory(request.app)
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def get_current_actor(
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedActor:
    """Validate HttpOnly cookie (or Bearer token for OpenAPI tests), active user, session, and RBAC."""
    token = request.cookies.get(ACCESS_COOKIE_NAME)
    if not token:
        auth_hdr = request.headers.get("authorization", "")
        if auth_hdr.lower().startswith("bearer "):
            token = auth_hdr[7:].strip()
    if not token:
        raise AppError(
            "Authentication required.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="unauthenticated",
        )

    try:
        claims = decode_access_token(token, settings)
        user_id = uuid.UUID(claims.sub)
        session_id = uuid.UUID(claims.sid)
    except Exception as exc:
        raise AppError(
            "Invalid or expired authentication token.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_token",
        ) from exc

    # Verify active user record & active non-revoked session in PostgreSQL
    user = await db.get(User, user_id)
    if user is None or user.account_status != "active":
        raise AppError(
            "Account is inactive or suspended.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="inactive_account",
        )

    sess = await db.get(AuthSession, session_id)
    if sess is None or sess.user_id != user_id or sess.revoked_at is not None:
        raise AppError(
            "Session has been revoked. Please sign in again.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="session_revoked",
        )

    # Load live active roles & atomic permissions from DB (so revocations take effect immediately)
    role_rows = (
        await db.execute(
            select(Role.role_id, Role.role_code)
            .join(UserRole, UserRole.role_id == Role.role_id)
            .where(UserRole.user_id == user_id, UserRole.revoked_at.is_(None))
        )
    ).all()
    role_ids = [r[0] for r in role_rows]
    role_codes = frozenset(r[1] for r in role_rows)

    perms: set[str] = set()
    if role_ids:
        perm_rows = (
            await db.execute(
                select(Permission.permission_code)
                .join(RolePermission, RolePermission.permission_id == Permission.permission_id)
                .where(RolePermission.role_id.in_(role_ids))
            )
        ).scalars().all()
        perms.update(perm_rows)

    student_id = (
        await db.execute(select(Student.student_id).where(Student.user_id == user_id))
    ).scalar_one_or_none()
    faculty_id = (
        await db.execute(select(FacultyProfile.faculty_id).where(FacultyProfile.user_id == user_id))
    ).scalar_one_or_none()
    rep_rows = (
        await db.execute(
            select(IndustryRepresentative.representative_id, IndustryRepresentative.organization_id).where(
                IndustryRepresentative.user_id == user_id,
                IndustryRepresentative.status == "active",
            )
        )
    ).all()

    return AuthenticatedActor(
        user_id=user.user_id,
        session_id=session_id,
        full_name=user.full_name,
        email=user.email,
        account_status=user.account_status,
        roles=role_codes,
        permissions=frozenset(perms),
        student_id=student_id,
        faculty_id=faculty_id,
        representative_ids=tuple(r[0] for r in rep_rows),
        organization_ids=tuple(r[1] for r in rep_rows),
    )


def require_permission(permission_code: str) -> Callable[..., AuthenticatedActor]:
    """Default-deny RBAC dependency enforcing an atomic permission code."""

    async def _dependency(
        actor: AuthenticatedActor = Depends(get_current_actor),
    ) -> AuthenticatedActor:
        if not actor.has_permission(permission_code):
            raise AppError(
                "You do not have permission to perform this action.",
                status_code=status.HTTP_403_FORBIDDEN,
                code="forbidden",
            )
        return actor

    return _dependency


async def assert_group_access(
    db: AsyncSession,
    actor: AuthenticatedActor,
    group_id: uuid.UUID,
    *,
    allow_evaluators: bool = True,
) -> None:
    """ABAC resource-level check ensuring caller is authorized to access a specific FYP group."""
    if actor.has_any_role(ROLE_COORDINATOR, ROLE_HOD_COMMITTEE):
        return

    # Student: must hold membership in this group
    if actor.student_id is not None:
        m = (
            await db.execute(
                select(GroupMember.membership_id).where(
                    GroupMember.group_id == group_id,
                    GroupMember.student_id == actor.student_id,
                    GroupMember.status.in_(("invited", "pending", "approved")),
                )
            )
        ).scalar_one_or_none()
        if m is not None:
            return

    # Supervisor: must have assignment to this group
    if actor.faculty_id is not None:
        sa_row = (
            await db.execute(
                select(SupervisorAssignment.supervisor_assignment_id).where(
                    SupervisorAssignment.group_id == group_id,
                    SupervisorAssignment.faculty_id == actor.faculty_id,
                    SupervisorAssignment.status.in_(("proposed", "active")),
                )
            )
        ).scalar_one_or_none()
        if sa_row is not None:
            return

    # Evaluator: assigned panel on any milestone of this group
    if allow_evaluators:
        from app.db.models.m05_milestones import (
            GroupMilestone,
            GroupPanelAssignment,
            PanelMember,
        )

        pm = (
            await db.execute(
                select(PanelMember.panel_member_id)
                .join(GroupPanelAssignment, GroupPanelAssignment.panel_id == PanelMember.panel_id)
                .join(
                    GroupMilestone,
                    GroupMilestone.group_milestone_id == GroupPanelAssignment.group_milestone_id,
                )
                .where(
                    GroupMilestone.group_id == group_id,
                    PanelMember.user_id == actor.user_id,
                    PanelMember.left_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if pm is not None:
            return

    raise AppError(
        "You are not authorized to access this FYP group.",
        status_code=status.HTTP_403_FORBIDDEN,
        code="group_access_denied",
    )
