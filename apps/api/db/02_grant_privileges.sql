-- =============================================================================
-- COMSATS University Islamabad — FYP Management System
-- Step 4B: Explicit Least-Privilege GRANT & REVOKE Matrix
-- =============================================================================
-- Run as `fyp_migrator` (table owner) AFTER Alembic migrations complete.
-- Also mirrored idempotently inside Alembic revision `0013_role_privileges_and_hardening`.
-- =============================================================================

-- 1. Zero implicit PUBLIC privileges
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;
REVOKE ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- 2. Reset fyp_app and fyp_readonly cleanly before granting exact least privilege
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM fyp_app;
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM fyp_app;
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM fyp_readonly;
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM fyp_readonly;

-- 3. Schema access (USAGE only; NEVER CREATE)
GRANT USAGE ON SCHEMA public TO fyp_app;
GRANT USAGE ON SCHEMA public TO fyp_readonly;

-- 4. Operational tables: fyp_app gets SELECT, INSERT, UPDATE (NO TRUNCATE, NO DDL, NO DELETE by default)
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO fyp_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO fyp_app;

-- 5. Narrowly scoped DELETE for draft/transient operational tables ONLY
--    (Preserves academic history everywhere else; draft cleanup / session hygiene only)
GRANT DELETE ON TABLE
    auth_verification_tokens,
    role_permissions,
    policy_prerequisites,
    project_idea_deliverables,
    project_idea_skills,
    scope_objectives,
    rubric_performance_bands,
    rubric_criteria,
    evaluation_scores
TO fyp_app;
-- Note: evaluation_scores DELETE is still guarded by trigger `trg_eval_scores_validate`
-- which blocks DELETE whenever parent evaluations.status = 'locked'.

-- 6. Strict Append-Only Protection: REVOKE UPDATE & DELETE on audit_logs & student_results
--    (Defense-in-depth alongside BEFORE UPDATE OR DELETE PostgreSQL triggers)
REVOKE UPDATE, DELETE, TRUNCATE ON TABLE audit_logs FROM fyp_app;
REVOKE UPDATE, DELETE, TRUNCATE ON TABLE student_results FROM fyp_app;
REVOKE UPDATE, DELETE, TRUNCATE ON TABLE alembic_version FROM fyp_app;
GRANT SELECT, INSERT ON TABLE audit_logs TO fyp_app;
GRANT SELECT, INSERT ON TABLE student_results TO fyp_app;
GRANT SELECT ON TABLE alembic_version TO fyp_app;

-- 7. Immutable version tables: REVOKE DELETE (history preserved)
REVOKE DELETE, TRUNCATE ON TABLE
    submission_versions,
    scope_versions,
    proposal_versions,
    email_delivery_logs,
    feedback_recipients,
    academic_result_uploads,
    stage_decisions,
    milestone_overrides,
    result_publications,
    auth_login_events
FROM fyp_app;

-- 8. Read-only reporting & backup verification role
GRANT SELECT ON ALL TABLES IN SCHEMA public TO fyp_readonly;
REVOKE SELECT ON TABLE auth_credentials, auth_sessions, auth_verification_tokens FROM fyp_readonly;

-- 9. Default privileges for future tables created by fyp_migrator
ALTER DEFAULT PRIVILEGES FOR ROLE fyp_migrator IN SCHEMA public
    REVOKE ALL ON TABLES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE fyp_migrator IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE ON TABLES TO fyp_app;
ALTER DEFAULT PRIVILEGES FOR ROLE fyp_migrator IN SCHEMA public
    GRANT SELECT ON TABLES TO fyp_readonly;
