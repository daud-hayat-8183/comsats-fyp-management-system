"""Wave 12: Apply explicit least-privilege GRANT/REVOKE matrix for fyp_app and fyp_readonly.

Rollback safety: Safe to reverse without data loss (revokes runtime grants; tables and data remain intact).

Revision ID: 0013
Revises: 0012
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0013"
down_revision: str | Sequence[str] | None = '0012'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DO $$\nBEGIN\n    REVOKE CREATE ON SCHEMA public FROM PUBLIC;\n\n    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fyp_app') THEN\n        REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM fyp_app;\n        REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM fyp_app;\n        REVOKE CREATE ON SCHEMA public FROM fyp_app;\n        GRANT USAGE ON SCHEMA public TO fyp_app;\n        GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO fyp_app;\n        GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO fyp_app;\n\n        GRANT DELETE ON TABLE\n            auth_verification_tokens,\n            role_permissions,\n            policy_prerequisites,\n            project_idea_deliverables,\n            project_idea_skills,\n            scope_objectives,\n            rubric_performance_bands,\n            rubric_criteria,\n            evaluation_scores\n        TO fyp_app;\n\n        REVOKE UPDATE, DELETE, TRUNCATE ON TABLE audit_logs FROM fyp_app;\n        REVOKE UPDATE, DELETE, TRUNCATE ON TABLE student_results FROM fyp_app;\n        REVOKE UPDATE, DELETE, TRUNCATE ON TABLE alembic_version FROM fyp_app;\n        GRANT SELECT, INSERT ON TABLE audit_logs TO fyp_app;\n        GRANT SELECT, INSERT ON TABLE student_results TO fyp_app;\n        GRANT SELECT ON TABLE alembic_version TO fyp_app;\n\n        REVOKE DELETE, TRUNCATE ON TABLE\n            submission_versions,\n            scope_versions,\n            proposal_versions,\n            email_delivery_logs,\n            feedback_recipients,\n            academic_result_uploads,\n            stage_decisions,\n            milestone_overrides,\n            result_publications,\n            auth_login_events\n        FROM fyp_app;\n    END IF;\n\n    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fyp_readonly') THEN\n        REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM fyp_readonly;\n        REVOKE CREATE ON SCHEMA public FROM fyp_readonly;\n        GRANT USAGE ON SCHEMA public TO fyp_readonly;\n        GRANT SELECT ON ALL TABLES IN SCHEMA public TO fyp_readonly;\n        REVOKE SELECT ON TABLE\n            auth_credentials,\n            auth_sessions,\n            auth_verification_tokens\n        FROM fyp_readonly;\n    END IF;\nEND\n$$;")


def downgrade() -> None:
    op.execute("DO $$\nBEGIN\n    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fyp_app') THEN\n        REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM fyp_app;\n    END IF;\n    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fyp_readonly') THEN\n        REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM fyp_readonly;\n    END IF;\nEND\n$$;")
