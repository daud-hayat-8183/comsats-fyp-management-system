"""Additive, idempotent rich synthetic demo seeder for COMSATS FYP Management System.

Scales the base synthetic dataset (`seed_dev_data.py`, 2 groups) to a realistic
8-group cohort so every role dashboard (Coordinator, HoD, Multi-Group Supervisor,
Faculty Evaluator, Industry Partner/Evaluator, Student, Tech Admin) shows distinct,
non-empty PostgreSQL data and multi-point SVG progress charts:

- 8 synthetic FYP groups (`DEMO-FA23-01` .. `DEMO-FA23-08`):
  * 7 `active` groups + 1 `draft` group awaiting Coordinator finalization
  * `supervisor1@demo.comsats.local`: 3 active groups (3/4 DMS cap)
  * `supervisor2@demo.comsats.local`: 3 active groups (3/4 DMS cap)
  * `supervisor3@demo.comsats.local`: 1 active group  (1/4 DMS cap)
  * `student6@demo.comsats.local` remains unassigned for live group-creation demos
- Multi-month `SupervisorProgressReport` time-series (3-4 points per active group)
  so Student & Supervisor dashboard charts render real curves (zero fabricated data).
- Pending queues for Coordinator/Supervisor/Evaluator/Industry:
  * Pending student registrations, pending industry idea, pending group change request,
    flagged semantic similarity match (>=75%), scheduled Technical & Industrial sessions,
    and role-scoped unread notifications.

Safety:
- 100% synthetic `@demo.comsats.local` accounts using individual Argon2id passwords
  (NEVER shared group passwords, NEVER real student/university data).
- Guarded by `assert_non_production_target` (blocks execution against production).
- Idempotent: re-running detects `DEMO-FA23-08` and exits cleanly without duplicates.

Usage (local/staging non-production DB):
    cd apps/api
    .\\.venv\\Scripts\\python.exe -m seeds.seed_rich_demo
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.rbac import ROLE_STUDENT, ROLE_SUPERVISOR
from app.core.security import hash_password, sha256_hex
from app.db.engine import (
    create_runtime_async_engine,
    create_session_factory,
    ensure_windows_selector_event_loop,
)
from app.db.models.m01_identity import (
    AuthCredential,
    FacultyProfile,
    IndustryRepresentative,
    Role,
    User,
    UserRole,
)
from app.db.models.m02_academic import (
    AcademicPolicy,
    Batch,
    EligibilityCheck,
    FypRegistration,
    RegistrationWindow,
    Student,
)
from app.db.models.m03_groups import (
    FypGroup,
    GroupChangeRequest,
    GroupMember,
    SupervisorAssignment,
)
from app.db.models.m04_proposals import (
    ProjectIdea,
    Proposal,
    ProposalVersion,
)
from app.db.models.m05_milestones import (
    BatchMilestone,
    EvaluationSession,
    GroupMilestone,
    GroupPanelAssignment,
    Panel,
)
from app.db.models.m07_grading import Rubric
from app.db.models.m08_progress import (
    MeetingAttendee,
    SupervisorMeeting,
    SupervisorProgressReport,
)
from app.db.models.m09_similarity import (
    ProposalEmbedding,
    SimilarityCheckRun,
    SimilarityMatch,
    SimilarityRule,
)
from app.db.models.m10_feedback_audit import AuditLog, Notification
from app.db.safety import assert_non_production_target
from seeds.seed_dev_data import (
    DEMO_SYNTHETIC_PASSWORD,
    deterministic_demo_embedding,
    seed_all,
)

EXTRA_STUDENTS: list[tuple[int, str, str]] = [
    (7, "Zain Student 7 (Demo)", "+92-300-1000007"),
    (8, "Ayesha Student 8 (Demo)", "+92-300-1000008"),
    (9, "Hamza Student 9 (Demo)", "+92-300-1000009"),
    (10, "Mariam Student 10 (Demo)", "+92-300-1000010"),
    (11, "Saad Student 11 (Demo)", "+92-300-1000011"),
    (12, "Noor Student 12 (Demo)", "+92-300-1000012"),
    (13, "Danish Student 13 (Demo)", "+92-300-1000013"),
    (14, "Sana Student 14 (Demo)", "+92-300-1000014"),
    (15, "Taha Student 15 (Demo)", "+92-300-1000015"),
    (16, "Maha Student 16 (Demo)", "+92-300-1000016"),
    (17, "Hassan Student 17 (Demo)", "+92-300-1000017"),
    (18, "Amina Student 18 (Demo)", "+92-300-1000018"),
    (19, "Fahad Student 19 (Demo)", "+92-300-1000019"),
    (20, "Zoya Student 20 (Demo)", "+92-300-1000020"),
]

# Group specifications: (code, title, status, student_indices, supervisor_email_or_none, progress_series)
EXTRA_GROUPS: list[
    tuple[
        str,
        str,
        str,
        list[int],
        str | None,
        list[tuple[date, date, Decimal, int, str]],
    ]
] = [
    (
        "DEMO-FA23-03",
        "Hospital Bed Occupancy & ER Triage Forecasting",
        "active",
        [7, 8, 9],
        "supervisor1@demo.comsats.local",
        [
            (date(2026, 8, 1), date(2026, 8, 31), Decimal("14.00"), 1, "Synthetic triage dataset schema & cleaning."),
            (date(2026, 9, 1), date(2026, 9, 30), Decimal("31.00"), 1, "Baseline ARIMA & gradient-boosted wait-time model."),
            (date(2026, 10, 1), date(2026, 10, 31), Decimal("52.00"), 2, "Live capacity simulation & shift-planning UI."),
        ],
    ),
    (
        "DEMO-FA23-04",
        "Cold-Chain Logistics Telemetry & Spoilage Anomaly Detection",
        "active",
        [10, 11],
        "supervisor1@demo.comsats.local",
        [
            (date(2026, 8, 1), date(2026, 8, 31), Decimal("12.00"), 1, "Simulated IoT sensor ingestion pipeline."),
            (date(2026, 9, 1), date(2026, 9, 30), Decimal("26.00"), 1, "Isolation Forest excursion detection prototype."),
            (date(2026, 10, 1), date(2026, 10, 31), Decimal("44.00"), 2, "Route-risk dashboard and alert rules."),
        ],
    ),
    (
        "DEMO-FA23-05",
        "E-Commerce Customer Lifetime Value & Churn Prevention",
        "active",
        [12, 13, 14],
        "supervisor2@demo.comsats.local",
        [
            (date(2026, 8, 1), date(2026, 8, 31), Decimal("20.00"), 1, "RFM cohort segmentation & feature store."),
            (date(2026, 9, 1), date(2026, 9, 30), Decimal("38.00"), 2, "BG/NBD lifetime value & survival churn model."),
            (date(2026, 10, 1), date(2026, 10, 31), Decimal("57.00"), 2, "Retention campaign simulator & KPI views."),
        ],
    ),
    (
        "DEMO-FA23-06",
        "Solar Microgrid Load Balancing & Tariff Optimizer",
        "active",
        [15, 16],
        "supervisor2@demo.comsats.local",
        [
            (date(2026, 8, 1), date(2026, 8, 31), Decimal("10.00"), 0, "Historical weather & load profile ETL."),
            (date(2026, 9, 1), date(2026, 9, 30), Decimal("24.00"), 1, "Short-term PV generation forecast model."),
            (date(2026, 10, 1), date(2026, 10, 31), Decimal("39.00"), 1, "Peak-shaving battery dispatch optimizer."),
        ],
    ),
    (
        "DEMO-FA23-07",
        "Agricultural Crop Yield & Commodity Price Predictor",
        "active",
        [17, 18],
        "supervisor3@demo.comsats.local",
        [
            (date(2026, 8, 1), date(2026, 8, 31), Decimal("16.00"), 1, "District yield & rainfall data harmonization."),
            (date(2026, 9, 1), date(2026, 9, 30), Decimal("34.00"), 1, "Multi-horizon mandi price forecasting model."),
            (date(2026, 10, 1), date(2026, 10, 31), Decimal("49.00"), 2, "Farmer & buyer decision support portal."),
        ],
    ),
    (
        "DEMO-FA23-08",
        "Campus Energy Telemetry & Carbon Footprint Tracker",
        "draft",
        [19, 20],
        None,
        [],
    ),
]


async def seed_rich_demo(db: AsyncSession) -> dict[str, int | str]:
    """Run base seed_all, then idempotently expand to 8 groups & multi-point analytics."""
    await seed_all(db)

    existing_sentinel = (
        await db.execute(select(FypGroup).where(FypGroup.group_code == "DEMO-FA23-08"))
    ).scalar_one_or_none()
    if existing_sentinel is not None:
        return {"status": "already_seeded", "groups_total": 8}

    now = datetime.now(UTC)
    pw_hash = hash_password(DEMO_SYNTHETIC_PASSWORD)

    # Fetch core anchor records created by seed_dev_data.py
    coord = (
        await db.execute(select(User).where(User.email == "coordinator@demo.comsats.local"))
    ).scalar_one()
    batch = (await db.execute(select(Batch).where(Batch.batch_code == "DEMO-FA23"))).scalar_one()
    policy_demo = (
        await db.execute(select(AcademicPolicy).where(AcademicPolicy.version == "v2.1-demo-synthetic"))
    ).scalar_one()
    win_fyp1 = (
        await db.execute(
            select(RegistrationWindow).where(
                RegistrationWindow.batch_id == batch.batch_id,
                RegistrationWindow.phase == "FYP1",
            )
        )
    ).scalar_one()
    role_student = (await db.execute(select(Role).where(Role.role_code == ROLE_STUDENT))).scalar_one()
    role_supervisor = (await db.execute(select(Role).where(Role.role_code == ROLE_SUPERVISOR))).scalar_one()

    # 1. Add 3rd DMS full-time supervisor (supervisor3@demo.comsats.local)
    sup3_email = "supervisor3@demo.comsats.local"
    sup3_user = (await db.execute(select(User).where(User.email == sup3_email))).scalar_one_or_none()
    if sup3_user is None:
        sup3_user = User(
            full_name="Dr. Farah Supervisor (Demo)",
            email=sup3_email,
            mobile="+92-300-2000003",
            account_status="active",
            email_verified_at=now,
        )
        db.add(sup3_user)
        await db.flush()
        db.add(
            AuthCredential(
                user_id=sup3_user.user_id,
                password_hash=pw_hash,
                hash_algorithm="argon2id",
                password_changed_at=now,
            )
        )
        db.add(
            UserRole(
                user_id=sup3_user.user_id,
                role_id=role_supervisor.role_id,
                granted_by=coord.user_id,
                granted_at=now,
            )
        )
        sup3_profile = FacultyProfile(
            user_id=sup3_user.user_id,
            department="Department of Management Sciences (DMS)",
            employment_type="full_time",
            is_active=True,
            verified_by=coord.user_id,
            verified_at=now,
        )
        db.add(sup3_profile)
        await db.flush()

    # Map supervisor emails -> FacultyProfile
    sup_profiles: dict[str, FacultyProfile] = {}
    for email in (
        "supervisor1@demo.comsats.local",
        "supervisor2@demo.comsats.local",
        "supervisor3@demo.comsats.local",
    ):
        u = (await db.execute(select(User).where(User.email == email))).scalar_one()
        fp = (
            await db.execute(select(FacultyProfile).where(FacultyProfile.user_id == u.user_id))
        ).scalar_one()
        sup_profiles[email] = fp

    # 2. Enrich existing DEMO-FA23-01 & DEMO-FA23-02 with multi-month progress curves
    g1 = (await db.execute(select(FypGroup).where(FypGroup.group_code == "DEMO-FA23-01"))).scalar_one()
    g2 = (await db.execute(select(FypGroup).where(FypGroup.group_code == "DEMO-FA23-02"))).scalar_one()
    sa_g1 = (
        await db.execute(
            select(SupervisorAssignment).where(
                SupervisorAssignment.group_id == g1.group_id,
                SupervisorAssignment.status == "active",
            )
        )
    ).scalar_one()
    sa_g2 = (
        await db.execute(
            select(SupervisorAssignment).where(
                SupervisorAssignment.group_id == g2.group_id,
                SupervisorAssignment.status == "active",
            )
        )
    ).scalar_one()

    db.add_all([
        SupervisorProgressReport(
            group_id=g1.group_id,
            supervisor_assignment_id=sa_g1.supervisor_assignment_id,
            period_start=date(2026, 8, 1),
            period_end=date(2026, 8, 31),
            work_done="Completed POS dataset ingestion, SKU hierarchy normalization, and EDA.",
            implementation_pct=Decimal("18.00"),
            iterations_completed=1,
            next_steps="Train baseline LightGBM demand model.",
        ),
        SupervisorProgressReport(
            group_id=g1.group_id,
            supervisor_assignment_id=sa_g1.supervisor_assignment_id,
            period_start=date(2026, 9, 1),
            period_end=date(2026, 9, 30),
            work_done="Built cross-validated LightGBM + Prophet ensemble; MAPE 13.8%.",
            implementation_pct=Decimal("33.00"),
            iterations_completed=1,
            next_steps="Build manager replenishment dashboard.",
        ),
        SupervisorProgressReport(
            group_id=g1.group_id,
            supervisor_assignment_id=sa_g1.supervisor_assignment_id,
            period_start=date(2026, 11, 1),
            period_end=date(2026, 11, 30),
            work_done="Integrated SHAP explainability and promotional sensitivity simulator.",
            implementation_pct=Decimal("61.00"),
            iterations_completed=3,
            next_steps="Prepare FYP-I final report and poster.",
        ),
        SupervisorProgressReport(
            group_id=g2.group_id,
            supervisor_assignment_id=sa_g2.supervisor_assignment_id,
            period_start=date(2026, 8, 1),
            period_end=date(2026, 8, 31),
            work_done="Cleaned synthetic SME credit history and defined default target.",
            implementation_pct=Decimal("15.00"),
            iterations_completed=1,
            next_steps="Benchmark logistic regression vs XGBoost.",
        ),
        SupervisorProgressReport(
            group_id=g2.group_id,
            supervisor_assignment_id=sa_g2.supervisor_assignment_id,
            period_start=date(2026, 9, 1),
            period_end=date(2026, 9, 30),
            work_done="Trained calibrated XGBoost credit scorer (ROC-AUC 0.84).",
            implementation_pct=Decimal("28.00"),
            iterations_completed=1,
            next_steps="Add scorecard explainability and API.",
        ),
        SupervisorProgressReport(
            group_id=g2.group_id,
            supervisor_assignment_id=sa_g2.supervisor_assignment_id,
            period_start=date(2026, 10, 1),
            period_end=date(2026, 10, 31),
            work_done="Completed risk scoring API and analyst review screen.",
            implementation_pct=Decimal("42.00"),
            iterations_completed=2,
            next_steps="Technical evaluation defense prep.",
        ),
    ])

    # 3. Create synthetic students 7..20 (individual Argon2id accounts, realistic phones/reg nos)
    students_by_idx: dict[int, tuple[User, Student]] = {}
    for idx, full_name, mobile in EXTRA_STUDENTS:
        email = f"student{idx}@demo.comsats.local"
        u = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if u is None:
            u = User(
                full_name=full_name,
                email=email,
                mobile=mobile,
                account_status="active",
                email_verified_at=now,
            )
            db.add(u)
            await db.flush()
            db.add(
                AuthCredential(
                    user_id=u.user_id,
                    password_hash=pw_hash,
                    hash_algorithm="argon2id",
                    password_changed_at=now,
                )
            )
            db.add(
                UserRole(
                    user_id=u.user_id,
                    role_id=role_student.role_id,
                    granted_by=coord.user_id,
                    granted_at=now,
                )
            )
        stu = (await db.execute(select(Student).where(Student.user_id == u.user_id))).scalar_one_or_none()
        if stu is None:
            stu = Student(
                user_id=u.user_id,
                registration_no=f"DEMO-FA23-BBD-{idx:03d}",
                batch_id=batch.batch_id,
                specialization="Business Data Analytics",
                status="active",
            )
            db.add(stu)
            await db.flush()
        students_by_idx[idx] = (u, stu)

    # 4. Create Groups 3..8, memberships, supervisor assignments, registrations & progress reports
    bm_tech = (
        await db.execute(
            select(BatchMilestone).where(
                BatchMilestone.batch_id == batch.batch_id,
                BatchMilestone.title.ilike("%Technical%"),
            )
        )
    ).scalar_one()
    panel_tech = (
        await db.execute(select(Panel).where(Panel.panel_type == "technical").limit(1))
    ).scalar_one()
    panel_ind = (
        await db.execute(select(Panel).where(Panel.panel_type == "industrial").limit(1))
    ).scalar_one()
    rubric_tech = (
        await db.execute(
            select(Rubric).where(Rubric.rubric_name == "Official FYP-I Technical Evaluation Rubric")
        )
    ).scalar_one()
    rubric_ind = (
        await db.execute(
            select(Rubric).where(Rubric.rubric_name == "Official FYP-II Industry Expert Evaluation Rubric")
        )
    ).scalar_one()
    sim_rule = (await db.execute(select(SimilarityRule).limit(1))).scalar_one()
    pv_arch2 = (
        await db.execute(
            select(ProposalVersion).where(ProposalVersion.title.ilike("%Churn%")).limit(1)
        )
    ).scalar_one_or_none()

    created_groups: dict[str, FypGroup] = {}
    for code, title, target_status, member_indices, sup_email, prog_series in EXTRA_GROUPS:
        grp = FypGroup(
            batch_id=batch.batch_id,
            group_code=code,
            group_title=title,
            status="draft",
        )
        db.add(grp)
        await db.flush()

        member_rows: list[GroupMember] = []
        for s_idx in member_indices:
            _u, stu = students_by_idx[s_idx]
            gm_row = GroupMember(
                group_id=grp.group_id,
                student_id=stu.student_id,
                status="approved",
                invited_at=now - timedelta(days=60),
                joined_at=now - timedelta(days=59),
                approved_by=coord.user_id,
            )
            db.add(gm_row)
            member_rows.append(gm_row)
        await db.flush()

        if target_status == "active":
            grp.status = "active"
            grp.finalized_at = now - timedelta(days=40)

        sa_row: SupervisorAssignment | None = None
        if sup_email is not None:
            sa_row = SupervisorAssignment(
                group_id=grp.group_id,
                faculty_id=sup_profiles[sup_email].faculty_id,
                assignment_role="primary",
                status="active",
                assigned_by=coord.user_id,
                assigned_at=now - timedelta(days=55),
            )
            db.add(sa_row)
            await db.flush()

            # Multi-month progress series + one verified supervision meeting
            for p_start, p_end, pct, iters, notes in prog_series:
                db.add(
                    SupervisorProgressReport(
                        group_id=grp.group_id,
                        supervisor_assignment_id=sa_row.supervisor_assignment_id,
                        period_start=p_start,
                        period_end=p_end,
                        work_done=notes,
                        implementation_pct=pct,
                        iterations_completed=iters,
                        next_steps="Continue scheduled FYP-I milestone deliverables.",
                    )
                )
            mtg = SupervisorMeeting(
                group_id=grp.group_id,
                supervisor_assignment_id=sa_row.supervisor_assignment_id,
                scheduled_at=now - timedelta(days=7),
                held_at=now - timedelta(days=7),
                status="held",
                discussion_notes=f"Reviewed iteration progress and upcoming milestone readiness for {code}.",
                verified_at=now - timedelta(days=6),
            )
            db.add(mtg)
            await db.flush()
            for mr in member_rows:
                db.add(
                    MeetingAttendee(
                        meeting_id=mtg.meeting_id,
                        membership_id=mr.membership_id,
                        attendance_status="present",
                        acknowledged_at=now - timedelta(days=6),
                    )
                )

        # Registrations (approved for active groups, pending 'submitted' for draft DEMO-FA23-08!)
        reg_status = "approved" if target_status == "active" else "submitted"
        for s_idx in member_indices:
            _u, stu = students_by_idx[s_idx]
            reg = FypRegistration(
                student_id=stu.student_id,
                window_id=win_fyp1.window_id,
                phase="FYP1",
                group_id=grp.group_id,
                attempt_no=1,
                status=reg_status,
                comsis_confirmed_at=(now - timedelta(days=20)) if reg_status == "approved" else None,
                submitted_at=now - timedelta(days=22 if reg_status == "approved" else 2),
                decided_by=coord.user_id if reg_status == "approved" else None,
                decided_at=(now - timedelta(days=19)) if reg_status == "approved" else None,
            )
            db.add(reg)
            await db.flush()
            db.add(
                EligibilityCheck(
                    registration_id=reg.registration_id,
                    policy_id=policy_demo.policy_id,
                    earned_credits=Decimal("93.00"),
                    required_credits=Decimal("90.00"),
                    failed_or_missing=[],
                    result_evidence={"synthetic_rich_seed": True},
                    status="eligible",
                    calculated_at=now - timedelta(days=2),
                    reviewed_by=coord.user_id if reg_status == "approved" else None,
                    reviewed_at=(now - timedelta(days=19)) if reg_status == "approved" else None,
                )
            )

        # Schedule Technical evaluation sessions for active groups 3..5 & Industrial preview for group 6
        if code in ("DEMO-FA23-03", "DEMO-FA23-04", "DEMO-FA23-05", "DEMO-FA23-06"):
            gm_ms = GroupMilestone(
                group_id=grp.group_id,
                batch_milestone_id=bm_tech.batch_milestone_id,
                status="in_progress",
            )
            db.add(gm_ms)
            await db.flush()
            use_ind = code == "DEMO-FA23-06"
            gpa = GroupPanelAssignment(
                group_milestone_id=gm_ms.group_milestone_id,
                panel_id=panel_ind.panel_id if use_ind else panel_tech.panel_id,
                assigned_by=coord.user_id,
            )
            db.add(gpa)
            await db.flush()
            db.add(
                EvaluationSession(
                    group_milestone_id=gm_ms.group_milestone_id,
                    panel_assignment_id=gpa.panel_assignment_id,
                    rubric_id=rubric_ind.rubric_id if use_ind else rubric_tech.rubric_id,
                    attempt_no=1,
                    scheduled_at=now + timedelta(days=4 + int(code[-1])),
                    room="DMS-Seminar-1" if use_ind else "DMS-Lab-2",
                    status="scheduled",
                )
            )

        created_groups[code] = grp

    # 5. Live proposals + flagged similarity match (>=75%) for Coordinator review queue
    g3 = created_groups["DEMO-FA23-03"]
    g5 = created_groups["DEMO-FA23-05"]
    u7, _ = students_by_idx[7]
    u12, _ = students_by_idx[12]

    p3 = Proposal(
        group_id=g3.group_id,
        origin="live",
        original_proposal_date=date(2026, 9, 25),
        outcome="accepted",
    )
    p5 = Proposal(
        group_id=g5.group_id,
        origin="live",
        original_proposal_date=date(2026, 10, 2),
        outcome="submitted",
    )
    db.add_all([p3, p5])
    await db.flush()

    pv3 = ProposalVersion(
        proposal_id=p3.proposal_id,
        version_no=1,
        title=g3.group_title,
        summary="Emergency department wait-time and inpatient bed occupancy forecasting using synthetic hospital records.",
        created_by=u7.user_id,
        submitted_at=now - timedelta(days=15),
    )
    pv5 = ProposalVersion(
        proposal_id=p5.proposal_id,
        version_no=1,
        title=g5.group_title,
        summary="Customer churn prediction and lifetime value analytics using survival analysis and cohort retention.",
        created_by=u12.user_id,
        submitted_at=now - timedelta(days=5),
    )
    db.add_all([pv3, pv5])
    await db.flush()

    for pv in (pv3, pv5):
        txt = f"{pv.title} {pv.summary}"
        db.add(
            ProposalEmbedding(
                proposal_version_id=pv.proposal_version_id,
                model_id="gemini-embedding-001",
                model_version="2025-01",
                dimensions=1536,
                content_hash=sha256_hex(txt),
                embedding=deterministic_demo_embedding(txt),
            )
        )

    if pv_arch2 is not None:
        sim_run_g5 = SimilarityCheckRun(
            similarity_rule_id=sim_rule.similarity_rule_id,
            requested_by=coord.user_id,
            proposal_version_id=pv5.proposal_version_id,
            search_kind="formal_proposal",
            query_digest=sha256_hex(pv5.title),
            status="completed",
            completed_at=now - timedelta(days=4),
        )
        db.add(sim_run_g5)
        await db.flush()
        db.add(
            SimilarityMatch(
                run_id=sim_run_g5.run_id,
                matched_proposal_version_id=pv_arch2.proposal_version_id,
                similarity_pct=Decimal("79.40"),
                match_rank=1,
                matched_original_date=date(2021, 10, 10),
                flagged=True,
                lock_until=date(2024, 10, 10),
                evidence={"method": "synthetic_rich_seed", "note": "Above 75% threshold; 3-year lock expired"},
            )
        )

    # 6. Pending Industry Project Idea & Pending Group Change Request for Coordinator queue
    ind1_user = (
        await db.execute(select(User).where(User.email == "industry1@demo.comsats.local"))
    ).scalar_one()
    ind1_rep = (
        await db.execute(
            select(IndustryRepresentative).where(IndustryRepresentative.user_id == ind1_user.user_id)
        )
    ).scalar_one()
    db.add(
        ProjectIdea(
            submitted_by=ind1_user.user_id,
            representative_id=ind1_rep.representative_id,
            title="Automated Storefront Shrinkage & POS Exception Analytics",
            problem_statement="Detect high-risk POS return/void anomalies across regional branches using supervised tabular models.",
            difficulty_level="intermediate",
            data_available="Synthetic 12-month branch POS exception logs",
            duration="2 Semesters",
            status="submitted",
        )
    )
    db.add(
        GroupChangeRequest(
            group_id=g3.group_id,
            requested_by=u7.user_id,
            request_type="title_change",
            proposed_change={"new_title": "Hospital ER Triage & Inpatient Capacity Decision Support System"},
            reason="Refine title to reflect inpatient capacity optimization scope added in iteration 2.",
            status="submitted",
            submitted_at=now - timedelta(days=1),
        )
    )

    # 7. Role-distinct unread notifications so every demo persona sees live inbox context
    sup1_user = (
        await db.execute(select(User).where(User.email == "supervisor1@demo.comsats.local"))
    ).scalar_one()
    eval1_user = (
        await db.execute(select(User).where(User.email == "evaluator1@demo.comsats.local"))
    ).scalar_one()
    ind_eval_user = (
        await db.execute(select(User).where(User.email == "industry.eval@demo.comsats.local"))
    ).scalar_one()

    db.add_all([
        Notification(
            recipient_id=coord.user_id,
            group_id=created_groups["DEMO-FA23-08"].group_id,
            notification_type="group_pending_finalization",
            message="Draft group DEMO-FA23-08 (2 members) and 2 FYP-I registrations are awaiting coordinator review.",
            status="unread",
        ),
        Notification(
            recipient_id=coord.user_id,
            group_id=g5.group_id,
            notification_type="similarity_flagged",
            message="DEMO-FA23-05 proposal flagged at 79.40% semantic similarity (coordinator review required).",
            status="unread",
        ),
        Notification(
            recipient_id=sup1_user.user_id,
            group_id=g3.group_id,
            notification_type="change_request_submitted",
            message="DEMO-FA23-03 submitted a title change request awaiting supervisor endorsement.",
            status="unread",
        ),
        Notification(
            recipient_id=eval1_user.user_id,
            group_id=g3.group_id,
            notification_type="evaluation_assigned",
            message="You have 4 upcoming Technical Evaluation sessions assigned on Panel A.",
            status="unread",
        ),
        Notification(
            recipient_id=ind_eval_user.user_id,
            group_id=created_groups["DEMO-FA23-06"].group_id,
            notification_type="evaluation_assigned",
            message="DEMO-FA23-06 is scheduled for Industrial Panel review in DMS-Seminar-1.",
            status="unread",
        ),
        Notification(
            recipient_id=ind1_user.user_id,
            notification_type="idea_submitted",
            message="Your new industry project idea is queued for FYP Coordinator review.",
            status="unread",
        ),
    ])

    db.add(
        AuditLog(
            actor_id=coord.user_id,
            action="seed.rich_demo_expanded",
            entity_type="batches",
            entity_key=str(batch.batch_id),
            new_value={"groups_total": 8, "extra_students": len(EXTRA_STUDENTS), "synthetic": True},
            reason="Idempotent multi-group synthetic demo expansion",
        )
    )
    await db.commit()
    return {
        "status": "seeded",
        "groups_total": 8,
        "extra_students": len(EXTRA_STUDENTS),
        "supervisor1_groups": 3,
        "supervisor2_groups": 3,
        "supervisor3_groups": 1,
        "draft_groups": 1,
    }


async def _main() -> None:
    ensure_windows_selector_event_loop()
    settings = get_settings()
    assert_non_production_target(
        settings.get_runtime_database_url(),
        app_env=settings.app_env,
        expected_branch_marker=settings.expected_db_branch_marker,
    )
    engine = create_runtime_async_engine(settings)
    factory = create_session_factory(engine)
    try:
        async with factory() as db:
            summary = await seed_rich_demo(db)
            print("RICH DEMO SEED COMPLETE:", summary)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    import sys

    if sys.platform == "win32":
        asyncio.run(_main(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(_main())
