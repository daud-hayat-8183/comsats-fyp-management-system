"""PostgreSQL PL/pgSQL trigger functions and trigger DDL definitions.

Provides database-level defense-in-depth enforcement for:
- Append-only protection on audit_logs and student_results
- Optimistic concurrency row_version and updated_at maintenance
- Submitted version immutability (scope_versions, proposal_versions, submission_versions)
- Approved upload and active policy/scheme/rubric immutability
- Locked evaluation protection with audited coordinator unlock session variable
- Evaluation score bounds & rubric matching; supervisor mark bounds
- Transaction-safe group size (2-4) and DMS full-time supervisor capacity (<= 4) locks
- Cross-table same-group, same-batch, and same-student invariants
- Academic policy finalization gate on result_publications
"""

from __future__ import annotations

# =============================================================================
# Wave 0 — Core Reusable Trigger Functions
# =============================================================================

FN_BLOCK_APPEND_ONLY = """
CREATE OR REPLACE FUNCTION fn_block_append_only_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'Table %.% is append-only; % is prohibited.',
        TG_TABLE_SCHEMA, TG_TABLE_NAME, TG_OP
        USING ERRCODE = '42501';
END;
$$;
"""

FN_BUMP_ROW_VERSION = """
CREATE OR REPLACE FUNCTION fn_bump_row_version_and_updated_at()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.row_version <> OLD.row_version AND NEW.row_version <> OLD.row_version + 1 THEN
        RAISE EXCEPTION 'Invalid row_version transition on %: % -> %',
            TG_TABLE_NAME, OLD.row_version, NEW.row_version
            USING ERRCODE = '22023';
    END IF;
    NEW.row_version := OLD.row_version + 1;
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;
"""

FN_GUARD_ACTIVE_POLICY = """
CREATE OR REPLACE FUNCTION fn_guard_active_policy_immutability()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.status IN ('approved', 'active', 'superseded', 'archived') THEN
            RAISE EXCEPTION 'Cannot delete approved/active versioned record in %.', TG_TABLE_NAME
                USING ERRCODE = '42501';
        END IF;
        RETURN OLD;
    END IF;

    IF OLD.status IN ('approved', 'active', 'superseded', 'archived') THEN
        -- Allow only controlled status deprecation while keeping parameters frozen
        IF NEW.status IN ('active', 'superseded', 'archived') AND NEW.status <> OLD.status THEN
            -- Verify no non-status payload column was altered (excluding updated_at/row_version)
            IF (to_jsonb(NEW) - 'status' - 'updated_at' - 'row_version')
               IS DISTINCT FROM
               (to_jsonb(OLD) - 'status' - 'updated_at' - 'row_version') THEN
                RAISE EXCEPTION 'Cannot modify parameters of approved/active record in %; create a new version.',
                    TG_TABLE_NAME USING ERRCODE = '42501';
            END IF;
            RETURN NEW;
        END IF;
        RAISE EXCEPTION 'Cannot modify approved/active record in %; create a new version.',
            TG_TABLE_NAME USING ERRCODE = '42501';
    END IF;
    RETURN NEW;
END;
$$;
"""

# =============================================================================
# Wave 4 — Group Size, Supervisor Capacity & Same-Student Upload Triggers
# =============================================================================

FN_VALIDATE_COURSE_RESULT_UPLOAD = """
CREATE OR REPLACE FUNCTION fn_validate_course_result_upload_student()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_upload_student uuid;
BEGIN
    IF NEW.source_upload_id IS NOT NULL THEN
        SELECT student_id INTO v_upload_student
        FROM academic_result_uploads
        WHERE upload_id = NEW.source_upload_id;

        IF v_upload_student IS DISTINCT FROM NEW.student_id THEN
            RAISE EXCEPTION 'source_upload_id % does not belong to student_id %.',
                NEW.source_upload_id, NEW.student_id
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
"""

FN_GUARD_APPROVED_UPLOAD = """
CREATE OR REPLACE FUNCTION fn_guard_approved_upload_immutability()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF OLD.verification_status = 'approved' THEN
        RAISE EXCEPTION 'Approved academic_result_uploads record % is immutable.', OLD.upload_id
            USING ERRCODE = '42501';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;
"""

FN_VALIDATE_GROUP_MEMBER_CAP = """
CREATE OR REPLACE FUNCTION fn_validate_group_member_cap()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_max_size smallint;
    v_active_count integer;
BEGIN
    IF NEW.status = 'approved' AND NEW.left_at IS NULL THEN
        -- Acquire row-level lock on parent group to serialize concurrent joins
        PERFORM 1 FROM fyp_groups WHERE group_id = NEW.group_id FOR UPDATE;

        SELECT ap.max_group_size INTO v_max_size
        FROM fyp_groups g
        JOIN batches b ON b.batch_id = g.batch_id
        JOIN academic_policies ap ON ap.policy_id = b.policy_id
        WHERE g.group_id = NEW.group_id;

        SELECT count(*) INTO v_active_count
        FROM group_members
        WHERE group_id = NEW.group_id
          AND status = 'approved'
          AND left_at IS NULL
          AND membership_id <> NEW.membership_id;

        IF v_active_count + 1 > v_max_size THEN
            RAISE EXCEPTION 'Group % exceeds policy max_group_size (%).', NEW.group_id, v_max_size
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
"""

FN_VALIDATE_GROUP_FINALIZATION = """
CREATE OR REPLACE FUNCTION fn_validate_group_finalization_size()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_min_size smallint;
    v_max_size smallint;
    v_active_count integer;
BEGIN
    IF (NEW.status IN ('finalized', 'active') OR NEW.finalized_at IS NOT NULL)
       AND (OLD.status NOT IN ('finalized', 'active') AND OLD.finalized_at IS NULL) THEN
        SELECT ap.min_group_size, ap.max_group_size
        INTO v_min_size, v_max_size
        FROM batches b
        JOIN academic_policies ap ON ap.policy_id = b.policy_id
        WHERE b.batch_id = NEW.batch_id;

        SELECT count(*) INTO v_active_count
        FROM group_members
        WHERE group_id = NEW.group_id
          AND status = 'approved'
          AND left_at IS NULL;

        IF v_active_count < v_min_size OR v_active_count > v_max_size THEN
            RAISE EXCEPTION 'Group % cannot finalize with % active members (policy requires %..%).',
                NEW.group_id, v_active_count, v_min_size, v_max_size
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
"""

FN_VALIDATE_SUPERVISOR_CAPACITY = """
CREATE OR REPLACE FUNCTION fn_validate_supervisor_capacity()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_faculty record;
    v_capacity smallint;
    v_active_groups integer;
BEGIN
    IF NEW.status = 'active' AND NEW.ended_at IS NULL THEN
        -- Lock faculty_profiles row to serialize concurrent assignments
        SELECT is_active, employment_type, verified_at
        INTO v_faculty
        FROM faculty_profiles
        WHERE faculty_id = NEW.faculty_id
        FOR UPDATE;

        IF NOT FOUND OR v_faculty.is_active IS NOT TRUE
           OR v_faculty.employment_type <> 'full_time'
           OR v_faculty.verified_at IS NULL THEN
            RAISE EXCEPTION 'Supervisor faculty_id % must be active, verified, full-time DMS faculty.',
                NEW.faculty_id USING ERRCODE = '23514';
        END IF;

        SELECT ap.supervisor_capacity INTO v_capacity
        FROM fyp_groups g
        JOIN batches b ON b.batch_id = g.batch_id
        JOIN academic_policies ap ON ap.policy_id = b.policy_id
        WHERE g.group_id = NEW.group_id;

        SELECT count(DISTINCT group_id) INTO v_active_groups
        FROM supervisor_assignments
        WHERE faculty_id = NEW.faculty_id
          AND status = 'active'
          AND ended_at IS NULL
          AND assignment_role = 'primary'
          AND supervisor_assignment_id <> NEW.supervisor_assignment_id;

        IF NEW.assignment_role = 'primary' AND v_active_groups + 1 > v_capacity THEN
            RAISE EXCEPTION 'Faculty % exceeds policy supervisor_capacity (%).',
                NEW.faculty_id, v_capacity USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
"""

# =============================================================================
# Wave 5 & 6 — Same-Batch, Same-Group & Version Immutability Triggers
# =============================================================================

FN_VALIDATE_GROUP_MILESTONE_BATCH = """
CREATE OR REPLACE FUNCTION fn_validate_group_milestone_batch()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_group_batch uuid;
    v_bm_batch uuid;
BEGIN
    SELECT batch_id INTO v_group_batch FROM fyp_groups WHERE group_id = NEW.group_id;
    SELECT batch_id INTO v_bm_batch FROM batch_milestones WHERE batch_milestone_id = NEW.batch_milestone_id;
    IF v_group_batch IS DISTINCT FROM v_bm_batch THEN
        RAISE EXCEPTION 'group_milestones batch mismatch: group batch % <> milestone batch %.',
            v_group_batch, v_bm_batch USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

FN_VALIDATE_CHECKLIST_BATCH_MILESTONE = """
CREATE OR REPLACE FUNCTION fn_validate_checklist_batch_milestone()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_gm_bm uuid;
    v_req_bm uuid;
BEGIN
    SELECT batch_milestone_id INTO v_gm_bm FROM group_milestones WHERE group_milestone_id = NEW.group_milestone_id;
    SELECT batch_milestone_id INTO v_req_bm FROM document_requirements WHERE document_requirement_id = NEW.document_requirement_id;
    IF v_gm_bm IS DISTINCT FROM v_req_bm THEN
        RAISE EXCEPTION 'Checklist document_requirement batch_milestone % <> group_milestone batch_milestone %.',
            v_req_bm, v_gm_bm USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

FN_GUARD_SUBMISSION_VERSION_IMMUTABILITY = """
CREATE OR REPLACE FUNCTION fn_guard_submission_version_immutability()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'submission_versions rows cannot be deleted (academic history preserved).'
            USING ERRCODE = '42501';
    END IF;
    IF NEW.submission_id IS DISTINCT FROM OLD.submission_id
       OR NEW.file_id IS DISTINCT FROM OLD.file_id
       OR NEW.version_no IS DISTINCT FROM OLD.version_no
       OR NEW.submitted_by IS DISTINCT FROM OLD.submitted_by
       OR NEW.submitted_at IS DISTINCT FROM OLD.submitted_at
       OR NEW.effective_due_at IS DISTINCT FROM OLD.effective_due_at
       OR NEW.is_late IS DISTINCT FROM OLD.is_late THEN
        RAISE EXCEPTION 'Immutable fields of submission_versions % cannot be modified.',
            OLD.submission_version_id USING ERRCODE = '42501';
    END IF;
    RETURN NEW;
END;
$$;
"""

FN_GUARD_SUBMITTED_CONTENT_IMMUTABILITY = """
CREATE OR REPLACE FUNCTION fn_guard_submitted_content_immutability()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.submitted_at IS NOT NULL THEN
            RAISE EXCEPTION 'Submitted % record cannot be deleted.', TG_TABLE_NAME
                USING ERRCODE = '42501';
        END IF;
        RETURN OLD;
    END IF;
    IF OLD.submitted_at IS NOT NULL THEN
        RAISE EXCEPTION 'Submitted % record is immutable; create a new version.', TG_TABLE_NAME
            USING ERRCODE = '42501';
    END IF;
    RETURN NEW;
END;
$$;
"""

FN_VALIDATE_SCOPE_DECLARATION_GROUP = """
CREATE OR REPLACE FUNCTION fn_validate_scope_declaration_group()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_scope_group uuid;
    v_member_group uuid;
BEGIN
    SELECT s.group_id INTO v_scope_group
    FROM scope_versions sv JOIN scopes s ON s.scope_id = sv.scope_id
    WHERE sv.scope_version_id = NEW.scope_version_id;

    SELECT group_id INTO v_member_group
    FROM group_members WHERE membership_id = NEW.membership_id;

    IF v_scope_group IS DISTINCT FROM v_member_group THEN
        RAISE EXCEPTION 'scope_declarations membership group % <> scope group %.',
            v_member_group, v_scope_group USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

FN_VALIDATE_SUPERVISOR_CONSENT_GROUP = """
CREATE OR REPLACE FUNCTION fn_validate_supervisor_consent_group()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_scope_group uuid;
    v_assign_group uuid;
BEGIN
    SELECT s.group_id INTO v_scope_group
    FROM scope_versions sv JOIN scopes s ON s.scope_id = sv.scope_id
    WHERE sv.scope_version_id = NEW.scope_version_id;

    SELECT group_id INTO v_assign_group
    FROM supervisor_assignments WHERE supervisor_assignment_id = NEW.supervisor_assignment_id;

    IF v_scope_group IS DISTINCT FROM v_assign_group THEN
        RAISE EXCEPTION 'supervisor_consents assignment group % <> scope group %.',
            v_assign_group, v_scope_group USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

# =============================================================================
# Wave 7 — Evaluation Lock Protection, Score Bounds & Frozen Session Docs
# =============================================================================

FN_GUARD_LOCKED_EVALUATION = """
CREATE OR REPLACE FUNCTION fn_guard_locked_evaluation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_unlock_audit text;
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.status = 'locked' THEN
            RAISE EXCEPTION 'Locked evaluation % cannot be deleted.', OLD.evaluation_id
                USING ERRCODE = '42501';
        END IF;
        RETURN OLD;
    END IF;

    IF OLD.status = 'locked' THEN
        v_unlock_audit := current_setting('app.unlock_audit_id', true);
        IF NEW.status <> 'locked' AND v_unlock_audit IS NOT NULL AND length(trim(v_unlock_audit)) > 0 THEN
            RETURN NEW;
        END IF;
        -- Permit setting released_at on a locked evaluation without changing marks/comments
        IF NEW.status = 'locked'
           AND (to_jsonb(NEW) - 'released_at' - 'updated_at' - 'row_version')
               IS NOT DISTINCT FROM
               (to_jsonb(OLD) - 'released_at' - 'updated_at' - 'row_version') THEN
            RETURN NEW;
        END IF;
        RAISE EXCEPTION 'Evaluation % is locked; coordinator audited unlock required.',
            OLD.evaluation_id USING ERRCODE = '42501';
    END IF;
    RETURN NEW;
END;
$$;
"""

FN_VALIDATE_EVALUATION_SCORE = """
CREATE OR REPLACE FUNCTION fn_validate_evaluation_score()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_eval_status varchar(24);
    v_session_rubric uuid;
    v_crit_rubric uuid;
    v_crit_max numeric(7,2);
    v_eval_id uuid;
BEGIN
    v_eval_id := COALESCE(NEW.evaluation_id, OLD.evaluation_id);

    SELECT e.status, es.rubric_id
    INTO v_eval_status, v_session_rubric
    FROM evaluations e
    JOIN evaluation_sessions es ON es.session_id = e.session_id
    WHERE e.evaluation_id = v_eval_id;

    IF v_eval_status = 'locked' THEN
        RAISE EXCEPTION 'Cannot modify evaluation_scores for locked evaluation %.', v_eval_id
            USING ERRCODE = '42501';
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;

    SELECT rubric_id, max_marks
    INTO v_crit_rubric, v_crit_max
    FROM rubric_criteria
    WHERE criterion_id = NEW.criterion_id;

    IF v_crit_rubric IS DISTINCT FROM v_session_rubric THEN
        RAISE EXCEPTION 'Criterion % belongs to rubric %, expected session rubric %.',
            NEW.criterion_id, v_crit_rubric, v_session_rubric USING ERRCODE = '23514';
    END IF;

    IF NEW.obtained_marks < 0 OR NEW.obtained_marks > v_crit_max THEN
        RAISE EXCEPTION 'obtained_marks (%) out of rubric bounds [0, %] for criterion %.',
            NEW.obtained_marks, v_crit_max, NEW.criterion_id USING ERRCODE = '23514';
    END IF;

    RETURN NEW;
END;
$$;
"""

FN_VALIDATE_SESSION_DOCUMENT_GROUP = """
CREATE OR REPLACE FUNCTION fn_validate_session_document_group()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_session_group uuid;
    v_doc_group uuid;
BEGIN
    SELECT gm.group_id INTO v_session_group
    FROM evaluation_sessions es
    JOIN group_milestones gm ON gm.group_milestone_id = es.group_milestone_id
    WHERE es.session_id = NEW.session_id;

    SELECT gm.group_id INTO v_doc_group
    FROM submission_versions sv
    JOIN document_submissions ds ON ds.submission_id = sv.submission_id
    JOIN group_document_checklist gdc ON gdc.checklist_id = ds.checklist_id
    JOIN group_milestones gm ON gm.group_milestone_id = gdc.group_milestone_id
    WHERE sv.submission_version_id = NEW.submission_version_id;

    IF v_session_group IS DISTINCT FROM v_doc_group THEN
        RAISE EXCEPTION 'evaluation_session_documents group mismatch: doc group % <> session group %.',
            v_doc_group, v_session_group USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""

# =============================================================================
# Wave 8 — Supervisor Mark Bounds & Result Publication Policy Gate
# =============================================================================

FN_VALIDATE_SUPERVISOR_MARK = """
CREATE OR REPLACE FUNCTION fn_validate_supervisor_mark()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_raw_max numeric(7,2);
    v_reg_group uuid;
    v_assign_group uuid;
BEGIN
    SELECT supervisor_raw_max INTO v_raw_max
    FROM scheme_phases WHERE scheme_phase_id = NEW.scheme_phase_id;

    IF NEW.marks < 0 OR NEW.marks > v_raw_max THEN
        RAISE EXCEPTION 'Supervisor marks (%) exceed scheme_phase supervisor_raw_max (%).',
            NEW.marks, v_raw_max USING ERRCODE = '23514';
    END IF;

    SELECT group_id INTO v_reg_group
    FROM fyp_registrations WHERE registration_id = NEW.registration_id;
    SELECT group_id INTO v_assign_group
    FROM supervisor_assignments WHERE supervisor_assignment_id = NEW.supervisor_assignment_id;

    IF v_reg_group IS NOT NULL AND v_reg_group IS DISTINCT FROM v_assign_group THEN
        RAISE EXCEPTION 'Supervisor assignment group % <> registration group %.',
            v_assign_group, v_reg_group USING ERRCODE = '23514';
    END IF;

    RETURN NEW;
END;
$$;
"""

FN_VALIDATE_RESULT_PUBLICATION_GATE = """
CREATE OR REPLACE FUNCTION fn_validate_result_publication_gate()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_null_max_count integer;
    v_weight_sum numeric(8,2);
    v_grade_band_count integer;
    v_batch_scheme uuid;
    v_phase_scheme uuid;
BEGIN
    SELECT scheme_id INTO v_batch_scheme FROM batches WHERE batch_id = NEW.batch_id;
    SELECT scheme_id INTO v_phase_scheme FROM scheme_phases WHERE scheme_phase_id = NEW.scheme_phase_id;

    IF v_batch_scheme IS DISTINCT FROM v_phase_scheme THEN
        RAISE EXCEPTION 'result_publications scheme_phase % does not belong to batch scheme %.',
            NEW.scheme_phase_id, v_batch_scheme USING ERRCODE = '23514';
    END IF;

    IF NEW.status = 'released' THEN
        SELECT count(*) INTO v_null_max_count
        FROM scheme_components
        WHERE scheme_phase_id = NEW.scheme_phase_id AND raw_max IS NULL;

        IF v_null_max_count > 0 THEN
            RAISE EXCEPTION 'Cannot release results: % scheme_components have unconfirmed NULL raw_max.',
                v_null_max_count USING ERRCODE = '23514';
        END IF;

        SELECT COALESCE(sum(weight_pct), 0) INTO v_weight_sum
        FROM scheme_components
        WHERE scheme_phase_id = NEW.scheme_phase_id;

        IF v_weight_sum <> 100.00 THEN
            RAISE EXCEPTION 'Cannot release results: scheme_components weight_pct sum is % (must equal 100.00).',
                v_weight_sum USING ERRCODE = '23514';
        END IF;

        SELECT count(*) INTO v_grade_band_count
        FROM grade_bands
        WHERE scheme_phase_id = NEW.scheme_phase_id;

        IF v_grade_band_count = 0 THEN
            RAISE EXCEPTION 'Cannot release results: no official grade_bands configured for scheme_phase %.',
                NEW.scheme_phase_id USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
"""
