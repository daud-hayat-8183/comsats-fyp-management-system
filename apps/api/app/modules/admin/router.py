"""Admin, RBAC, User Invitations, Audit Logs, Background Jobs & Bulk CSV Import endpoints."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import String, cast, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.config import Settings, get_settings
from app.core.deps import AuthenticatedActor, get_current_actor, get_db, require_permission
from app.core.errors import AppError
from app.core.rbac import (
    ROLE_COORDINATOR,
    ROLE_FACULTY_EVALUATOR,
    ROLE_HOD_COMMITTEE,
    ROLE_INDUSTRY_EVALUATOR,
    ROLE_INDUSTRY_PARTNER,
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
    ROLE_TECH_ADMIN,
)
from app.core.security import generate_opaque_token, hash_password, normalize_email, sha256_hex
from app.db.models.m01_identity import (
    AuthCredential,
    AuthSession,
    AuthVerificationToken,
    FacultyProfile,
    Role,
    User,
    UserRole,
)
from app.db.models.m02_academic import Batch, Student
from app.db.models.m03_groups import FypGroup, GroupMember
from app.db.models.m10_feedback_audit import AuditLog, BackgroundJob
from app.modules.auth.schemas import EmailAddress
from app.workers.queue import get_job_status_summary
from app.workers.runner import process_one_batch

router = APIRouter(prefix="/admin", tags=["Administration & Governance"])

ACADEMIC_ROLES = frozenset(
    {
        ROLE_STUDENT,
        ROLE_SUPERVISOR,
        ROLE_FACULTY_EVALUATOR,
        ROLE_INDUSTRY_PARTNER,
        ROLE_INDUSTRY_EVALUATOR,
        ROLE_COORDINATOR,
        ROLE_HOD_COMMITTEE,
    }
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class InviteUserRequest(StrictModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailAddress
    mobile: str | None = Field(default=None, max_length=30)
    role_code: str = Field(min_length=2, max_length=40)
    department: str | None = Field(default=None, max_length=120)
    employment_type: str | None = Field(default=None, max_length=30)
    registration_no: str | None = Field(default=None, max_length=40)
    batch_id: uuid.UUID | None = None


class GrantRoleRequest(StrictModel):
    role_code: str = Field(min_length=2, max_length=40)
    reason: str = Field(min_length=3, max_length=500)


class AccountStatusRequest(StrictModel):
    account_status: str = Field(pattern="^(active|suspended|deactivated)$")
    reason: str = Field(min_length=3, max_length=500)


class BulkImportCsvRequest(StrictModel):
    batch_id: uuid.UUID
    csv_content: str = Field(min_length=5, max_length=500_000)
    commit: bool = False


@router.get("/users")
async def list_users(
    search: str | None = None,
    role_code: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: AuthenticatedActor = Depends(require_permission("users:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    stmt = (
        select(User, Student.registration_no, Student.student_id)
        .outerjoin(Student, Student.user_id == User.user_id)
        .order_by(User.created_at.desc())
    )
    if search and search.strip():
        q = search.strip()
        pat = f"%{q}%"
        stmt = stmt.where(
            or_(
                User.full_name.ilike(pat),
                User.email.ilike(pat),
                User.mobile.ilike(pat),
                Student.registration_no.ilike(pat),
                cast(User.user_id, String).ilike(f"{q}%"),
                cast(Student.student_id, String).ilike(f"{q}%"),
            )
        )
    if role_code:
        stmt = (
            stmt.join(UserRole, UserRole.user_id == User.user_id)
            .join(Role, Role.role_id == UserRole.role_id)
            .where(Role.role_code == role_code, UserRole.revoked_at.is_(None))
        )
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await db.execute(stmt.limit(limit).offset(offset))).all()

    user_ids = [u.user_id for u, _reg_no, _stu_id in rows]
    roles_by_uid: dict[uuid.UUID, list[str]] = {uid: [] for uid in user_ids}
    if user_ids:
        role_rows = (
            await db.execute(
                select(UserRole.user_id, Role.role_code)
                .join(Role, Role.role_id == UserRole.role_id)
                .where(UserRole.user_id.in_(user_ids), UserRole.revoked_at.is_(None))
            )
        ).all()
        for uid, rcode in role_rows:
            roles_by_uid.setdefault(uid, []).append(rcode)

    items = [
        {
            "user_id": str(u.user_id),
            "student_id": str(student_id) if student_id else None,
            "registration_no": registration_no,
            "full_name": u.full_name,
            "email": u.email,
            "mobile": u.mobile,
            "account_status": u.account_status,
            "roles": sorted(roles_by_uid.get(u.user_id, [])),
            "created_at": u.created_at.isoformat(),
        }
        for u, registration_no, student_id in rows
    ]
    return {"total": total, "items": items}


@router.post("/users/invite", status_code=status.HTTP_201_CREATED)
async def invite_user(
    payload: InviteUserRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Authorized invitation onboarding (separates Tech Admin from Academic Coordinator roles)."""
    is_coord = actor.has_permission("users:academic_manage")
    is_tech = actor.has_permission("users:tech_manage")
    if not (is_coord or is_tech):
        raise AppError("Forbidden.", status_code=403, code="forbidden")

    # Technical Admin CANNOT grant academic coordinator, evaluator, HoD, or supervisor roles
    if not is_coord and payload.role_code in ACADEMIC_ROLES:
        raise AppError(
            "Technical Administrators cannot assign academic roles. Requires FYP Coordinator.",
            status_code=403,
            code="role_boundary_violation",
        )
    if payload.role_code == ROLE_TECH_ADMIN and not is_tech:
        raise AppError(
            "Only a Technical Administrator may invite another Technical Administrator.",
            status_code=403,
            code="role_boundary_violation",
        )

    role = (
        await db.execute(select(Role).where(Role.role_code == payload.role_code))
    ).scalar_one_or_none()
    if role is None:
        raise AppError(f"Unknown role_code '{payload.role_code}'.", status_code=400, code="invalid_role")

    email_norm = normalize_email(str(payload.email))
    now = datetime.now(UTC)
    user = User(
        full_name=payload.full_name.strip(),
        email=email_norm,
        mobile=payload.mobile.strip() if payload.mobile else None,
        account_status="pending_verification",
    )
    db.add(user)
    await db.flush()

    db.add(
        UserRole(
            user_id=user.user_id,
            role_id=role.role_id,
            granted_by=actor.user_id,
            granted_at=now,
        )
    )
    if payload.role_code in (ROLE_SUPERVISOR, ROLE_FACULTY_EVALUATOR) and payload.department:
        db.add(
            FacultyProfile(
                user_id=user.user_id,
                department=payload.department.strip(),
                employment_type=payload.employment_type or "full_time",
                is_active=True,
                verified_by=actor.user_id if is_coord else None,
                verified_at=now if is_coord else None,
            )
        )
    if payload.role_code == ROLE_STUDENT and payload.registration_no and payload.batch_id:
        db.add(
            Student(
                user_id=user.user_id,
                registration_no=payload.registration_no.strip(),
                batch_id=payload.batch_id,
                status="active",
            )
        )

    raw_token = generate_opaque_token(32)
    purpose = "industry_invite" if "industry" in payload.role_code else "staff_invite"
    db.add(
        AuthVerificationToken(
            user_id=user.user_id,
            token_purpose=purpose,
            token_hash=sha256_hex(raw_token),
            expires_at=now + timedelta(hours=24),
        )
    )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="admin.user_invited",
        entity_type="users",
        entity_key=str(user.user_id),
        new_value={"email": email_norm, "role_code": payload.role_code},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    # Return raw invite token ONLY once to the inviting coordinator/admin for sandbox/demo onboarding
    return {
        "user_id": str(user.user_id),
        "email": user.email,
        "role_code": payload.role_code,
        "account_status": user.account_status,
        "invite_token_one_time": raw_token,
    }


@router.post("/users/{user_id}/roles")
async def grant_role_to_user(
    user_id: uuid.UUID,
    payload: GrantRoleRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> dict:
    is_coord = actor.has_permission("users:academic_manage")
    is_tech = actor.has_permission("users:tech_manage")
    if not (is_coord or is_tech):
        raise AppError("Forbidden.", status_code=403, code="forbidden")
    if not is_coord and payload.role_code in ACADEMIC_ROLES:
        raise AppError(
            "Technical Admin cannot grant academic or grading roles.",
            status_code=403,
            code="role_boundary_violation",
        )
    if payload.role_code == ROLE_TECH_ADMIN and not is_tech:
        raise AppError("Only Technical Admin may grant technical_admin.", status_code=403, code="forbidden")

    role = (
        await db.execute(select(Role).where(Role.role_code == payload.role_code))
    ).scalar_one_or_none()
    if role is None:
        raise AppError("Unknown role.", status_code=400, code="invalid_role")

    db.add(
        UserRole(
            user_id=user_id,
            role_id=role.role_id,
            granted_by=actor.user_id,
            granted_at=datetime.now(UTC),
        )
    )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="rbac.role_granted",
        entity_type="user_roles",
        entity_key=f"{user_id}:{payload.role_code}",
        new_value={"user_id": str(user_id), "role_code": payload.role_code},
        reason=payload.reason,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"status": "granted", "user_id": str(user_id), "role_code": payload.role_code}


@router.patch("/users/{user_id}/status")
async def set_user_account_status(
    user_id: uuid.UUID,
    payload: AccountStatusRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if not (actor.has_permission("users:tech_manage") or actor.has_permission("users:academic_manage")):
        raise AppError("Forbidden.", status_code=403, code="forbidden")
    user = await db.get(User, user_id)
    if user is None:
        raise AppError("User not found.", status_code=404, code="not_found")
    old_status = user.account_status
    user.account_status = payload.account_status
    now = datetime.now(UTC)
    if payload.account_status != "active":
        await db.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now, revoke_reason=f"account_{payload.account_status}")
        )
    await record_audit(
        db,
        actor_id=actor.user_id,
        action="admin.account_status_changed",
        entity_type="users",
        entity_key=str(user_id),
        old_value={"account_status": old_status},
        new_value={"account_status": payload.account_status},
        reason=payload.reason,
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {"user_id": str(user_id), "account_status": user.account_status}


@router.get("/audit-logs")
async def list_audit_logs(
    entity_type: str | None = None,
    action: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: AuthenticatedActor = Depends(require_permission("audit:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc())
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action.strip()}%"))
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await db.execute(stmt.limit(limit).offset(offset))).scalars().all()
    return {
        "total": total,
        "items": [
            {
                "audit_id": str(r.audit_id),
                "actor_id": str(r.actor_id) if r.actor_id else None,
                "action": r.action,
                "entity_type": r.entity_type,
                "entity_key": r.entity_key,
                "old_value": r.old_value,
                "new_value": r.new_value,
                "reason": r.reason,
                "correlation_id": str(r.correlation_id) if r.correlation_id else None,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.get("/jobs")
async def list_background_jobs(
    limit: int = Query(default=50, ge=1, le=200),
    actor: AuthenticatedActor = Depends(require_permission("jobs:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    summary = await get_job_status_summary(db)
    jobs = (
        await db.execute(select(BackgroundJob).order_by(BackgroundJob.created_at.desc()).limit(limit))
    ).scalars().all()
    return {
        "summary": summary,
        "items": [
            {
                "job_id": str(j.job_id),
                "job_type": j.job_type,
                "idempotency_key": j.idempotency_key,
                "status": j.status,
                "attempt_count": j.attempt_count,
                "max_attempts": j.max_attempts,
                "locked_by": j.locked_by,
                "last_error_code": j.last_error_code,
                "error_summary": j.error_summary,
                "created_at": j.created_at.isoformat(),
                "completed_at": j.completed_at.isoformat() if j.completed_at else None,
            }
            for j in jobs
        ],
    }


@router.post("/jobs/drain")
async def drain_background_jobs(
    batch_size: int = Query(default=5, ge=1, le=20),
    actor: AuthenticatedActor = Depends(require_permission("jobs:manage")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Bounded demonstration-compatible job drainer using PostgreSQL SKIP LOCKED leases."""
    stats = await process_one_batch(db, settings, batch_size=batch_size)
    return {"status": "drained", **stats}


@router.post("/imports/students-groups")
async def bulk_import_students_and_groups(
    payload: BulkImportCsvRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("imports:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """FR-A5: Preview CSV with row-level missing-contact validation, then atomic commit."""
    batch = await db.get(Batch, payload.batch_id)
    if batch is None:
        raise AppError("Batch not found.", status_code=404, code="not_found")

    reader = csv.DictReader(io.StringIO(payload.csv_content.strip()))
    required_cols = {"group_code", "group_title", "registration_no", "full_name", "email"}
    if not reader.fieldnames or not required_cols.issubset(set(reader.fieldnames)):
        raise AppError(
            f"CSV must contain headers: {', '.join(sorted(required_cols))}",
            status_code=422,
            code="invalid_csv_headers",
        )

    errors: list[dict] = []
    warnings: list[dict] = []
    rows = list(reader)
    seen_regs: set[str] = set()
    for idx, row in enumerate(rows, start=2):
        reg = (row.get("registration_no") or "").strip()
        em = (row.get("email") or "").strip().lower()
        mob = (row.get("mobile") or "").strip()
        gc = (row.get("group_code") or "").strip()
        if not reg or not gc:
            errors.append({"row": idx, "error": "Missing registration_no or group_code"})
        if reg.lower() in seen_regs:
            errors.append({"row": idx, "error": f"Duplicate registration_no '{reg}' in file"})
        seen_regs.add(reg.lower())
        if not em or "@" not in em:
            errors.append({"row": idx, "error": "Missing or invalid email"})
        if not mob:
            warnings.append({"row": idx, "warning": "Missing mobile number (flagged per FR-A3)"})

    if not payload.commit or errors:
        return {
            "mode": "preview",
            "row_count": len(rows),
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
        }

    # Atomic commit
    student_role = (
        await db.execute(select(Role).where(Role.role_code == ROLE_STUDENT))
    ).scalar_one()
    now = datetime.now(UTC)
    created_groups = 0
    created_students = 0
    groups_cache: dict[str, FypGroup] = {}

    for row in rows:
        gc = row["group_code"].strip()
        gt = (row.get("group_title") or gc).strip()
        reg = row["registration_no"].strip()
        em = normalize_email(row["email"])
        fn = row["full_name"].strip()
        mob = (row.get("mobile") or "").strip() or None

        grp = groups_cache.get(gc.lower())
        if grp is None:
            grp = (
                await db.execute(select(FypGroup).where(FypGroup.group_code.ilike(gc)))
            ).scalar_one_or_none()
            if grp is None:
                grp = FypGroup(batch_id=batch.batch_id, group_code=gc, group_title=gt, status="draft")
                db.add(grp)
                await db.flush()
                created_groups += 1
            groups_cache[gc.lower()] = grp

        user = (await db.execute(select(User).where(User.email.ilike(em)))).scalar_one_or_none()
        if user is None:
            user = User(full_name=fn, email=em, mobile=mob, account_status="pending_verification")
            db.add(user)
            await db.flush()
            db.add(
                AuthCredential(
                    user_id=user.user_id,
                    password_hash=hash_password(generate_opaque_token(16) + "Aa1!"),
                    hash_algorithm="argon2id",
                    password_changed_at=now,
                )
            )
            db.add(
                UserRole(
                    user_id=user.user_id,
                    role_id=student_role.role_id,
                    granted_by=actor.user_id,
                    granted_at=now,
                )
            )

        stu = (
            await db.execute(select(Student).where(Student.registration_no.ilike(reg)))
        ).scalar_one_or_none()
        if stu is None:
            stu = Student(user_id=user.user_id, registration_no=reg, batch_id=batch.batch_id, status="active")
            db.add(stu)
            await db.flush()
            created_students += 1

        existing_mem = (
            await db.execute(
                select(GroupMember).where(
                    GroupMember.student_id == stu.student_id,
                    GroupMember.status == "approved",
                    GroupMember.left_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if existing_mem is None:
            db.add(
                GroupMember(
                    group_id=grp.group_id,
                    student_id=stu.student_id,
                    status="approved",
                    invited_at=now,
                    joined_at=now,
                    approved_by=actor.user_id,
                )
            )

    await record_audit(
        db,
        actor_id=actor.user_id,
        action="import.students_groups_committed",
        entity_type="batches",
        entity_key=str(batch.batch_id),
        new_value={"created_groups": created_groups, "created_students": created_students, "rows": len(rows)},
        correlation_id=getattr(request.state, "correlation_id", None),
    )
    await db.commit()
    return {
        "mode": "committed",
        "created_groups": created_groups,
        "created_students": created_students,
        "warnings": warnings,
    }
