"""Wave 13: Add rooms_and_gates, student_self_registrations, student credit hours, notification links, and 70% similarity rule.

Rollback safety: Safe to reverse before student self-registrations or room entries are relied upon.

Revision ID: 0014
Revises: 0013
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Student completed credit hours column (for Student Management & 19-credit eligibility)
    op.execute(
        "ALTER TABLE students ADD COLUMN IF NOT EXISTS completed_credit_hours NUMERIC(5, 2);"
    )
    op.execute(
        "UPDATE students SET completed_credit_hours = 96.00 WHERE completed_credit_hours IS NULL;"
    )

    # 2. Student self-registration intake records (separates ineligible attempts from enrolled students)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS student_self_registrations (
            intake_id UUID DEFAULT gen_random_uuid() NOT NULL,
            full_name VARCHAR(150) NOT NULL,
            email VARCHAR(254) NOT NULL,
            registration_no VARCHAR(40) NOT NULL,
            completed_credit_hours NUMERIC(5, 2) NOT NULL,
            batch_id UUID NOT NULL,
            invited_by_supervisor_id UUID,
            is_eligible BOOLEAN NOT NULL,
            status VARCHAR(32) NOT NULL,
            setup_token_hash CHAR(64),
            token_expires_at TIMESTAMP WITH TIME ZONE,
            user_id UUID,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            completed_at TIMESTAMP WITH TIME ZONE,
            CONSTRAINT pk_student_self_registrations PRIMARY KEY (intake_id),
            CONSTRAINT ck_self_reg_credits_nonneg CHECK (completed_credit_hours >= 0),
            CONSTRAINT ck_self_reg_status_valid CHECK (status IN ('ineligible', 'eligible_pending_password', 'completed')),
            CONSTRAINT fk_self_reg_batch FOREIGN KEY (batch_id) REFERENCES batches (batch_id) ON DELETE RESTRICT,
            CONSTRAINT fk_self_reg_sup FOREIGN KEY (invited_by_supervisor_id) REFERENCES users (user_id) ON DELETE RESTRICT,
            CONSTRAINT fk_self_reg_user FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE RESTRICT
        );
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_student_self_reg_status ON student_self_registrations (status, created_at DESC);"
    )

    # 3. Coordinator-managed Room List and Gate Management directory
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS rooms_and_gates (
            room_id UUID DEFAULT gen_random_uuid() NOT NULL,
            room_code VARCHAR(60) NOT NULL,
            room_name VARCHAR(150) NOT NULL,
            building_location VARCHAR(150) NOT NULL,
            gate_info VARCHAR(150) NOT NULL,
            availability_status VARCHAR(24) DEFAULT 'available' NOT NULL,
            assigned_notes TEXT,
            created_by UUID,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            row_version INTEGER DEFAULT 1 NOT NULL,
            CONSTRAINT pk_rooms_and_gates PRIMARY KEY (room_id),
            CONSTRAINT uq_rooms_and_gates_code UNIQUE (room_code),
            CONSTRAINT ck_rooms_and_gates_avail CHECK (availability_status IN ('available', 'occupied', 'maintenance')),
            CONSTRAINT fk_rooms_and_gates_creator FOREIGN KEY (created_by) REFERENCES users (user_id) ON DELETE RESTRICT
        );
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_rooms_and_gates_code_ci ON rooms_and_gates (lower(btrim(room_code)));"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_rooms_and_gates_bump_version ON rooms_and_gates;"
    )
    op.execute(
        "CREATE TRIGGER trg_rooms_and_gates_bump_version BEFORE UPDATE ON rooms_and_gates FOR EACH ROW EXECUTE FUNCTION fn_bump_row_version_and_updated_at();"
    )

    # 4. Notification module key & deep-link action URL for Notification Center & Sidebar Counters
    op.execute("ALTER TABLE notifications ADD COLUMN IF NOT EXISTS module_key VARCHAR(40);")
    op.execute("ALTER TABLE notifications ADD COLUMN IF NOT EXISTS action_url VARCHAR(250);")

    # 5. Seed initial COMSATS rooms & gates if empty
    op.execute(
        """
        INSERT INTO rooms_and_gates (room_code, room_name, building_location, gate_info, availability_status, assigned_notes)
        VALUES
            ('DMS-Lab-1', 'Business Analytics Lab 1', 'DMS Academic Block, 1st Floor', 'Gate 2 (Academic Entry)', 'available', 'Scope & Proposal Defense Sessions'),
            ('DMS-Lab-2', 'Business Analytics Lab 2', 'DMS Academic Block, 1st Floor', 'Gate 2 (Academic Entry)', 'occupied', 'Panel A — Technical Evaluation'),
            ('DMS-Seminar-1', 'DMS Seminar Hall 1', 'DMS Academic Block, 2nd Floor', 'Gate 1 (Main Visitor & Industry Gate)', 'occupied', 'Panel B — Industrial Experts'),
            ('A-204', 'Presentation Room A-204', 'Faculty Block A, 2nd Floor', 'Gate 2 (Academic Entry)', 'available', 'Mid-Term & Poster Evaluations'),
            ('B-108', 'Conference Room B-108', 'Faculty Block B, 1st Floor', 'Gate 3 (East Wing Entry)', 'available', 'Final FYP Defense & Committee Review')
        ON CONFLICT (room_code) DO NOTHING;
        """
    )

    # 6. Ensure configurable 70% default similarity rule is active per updated Section 7.2
    op.execute(
        """
        UPDATE similarity_rules SET status = 'superseded' WHERE status = 'active' AND version <> 'v2.0-70pct-policy';
        INSERT INTO similarity_rules (version, flag_threshold_pct, reuse_lock_years, algorithm_version, status, approved_at)
        VALUES ('v2.0-70pct-policy', 70.00, 3, 'hybrid-cosine-ngram-v2', 'active', now())
        ON CONFLICT (version) DO NOTHING;
        """
    )

    # 7. Least-privilege runtime role grants for new tables & Coordinator rubric/scheme/room CRUD
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fyp_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE rooms_and_gates TO fyp_app;
                GRANT SELECT, INSERT, UPDATE ON TABLE student_self_registrations TO fyp_app;
                GRANT DELETE ON TABLE rubrics, scheme_components, scheme_phases, grade_bands TO fyp_app;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fyp_readonly') THEN
                GRANT SELECT ON TABLE rooms_and_gates, student_self_registrations TO fyp_readonly;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_rooms_and_gates_bump_version ON rooms_and_gates;")
    op.execute("DROP TABLE IF EXISTS rooms_and_gates;")
    op.execute("DROP TABLE IF EXISTS student_self_registrations;")
    op.execute("ALTER TABLE notifications DROP COLUMN IF EXISTS action_url;")
    op.execute("ALTER TABLE notifications DROP COLUMN IF EXISTS module_key;")
    op.execute("ALTER TABLE students DROP COLUMN IF EXISTS completed_credit_hours;")
