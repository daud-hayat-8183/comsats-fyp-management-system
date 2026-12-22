"""Wave 2: stored_files (M06/SCR-06), append-only audit_logs (M10), and background_jobs (SCR-07).

Rollback safety: DESTRUCTIVE DATA LOSS if reversed after files or audit records exist; audit history cannot be recovered.

Revision ID: 0003
Revises: 0002
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE TABLE stored_files (\n\tfile_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tstorage_key TEXT NOT NULL, \n\toriginal_name VARCHAR(255) NOT NULL, \n\tmedia_type VARCHAR(120) NOT NULL, \n\tsize_bytes BIGINT NOT NULL, \n\tsha256 CHAR(64) NOT NULL, \n\tuploaded_by UUID NOT NULL, \n\tscan_status VARCHAR(24) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tstorage_provider VARCHAR(30) NOT NULL, \n\tstorage_bucket VARCHAR(120) NOT NULL, \n\tquarantine_key TEXT, \n\tscanner_engine VARCHAR(60), \n\tscanned_at TIMESTAMP WITH TIME ZONE, \n\tquarantine_reason TEXT, \n\tCONSTRAINT pk_stored_files PRIMARY KEY (file_id), \n\tCONSTRAINT ck_stored_files_file_size_positive CHECK (size_bytes > 0), \n\tCONSTRAINT ck_stored_files_scan_status_valid CHECK (scan_status IN ('pending', 'clean', 'infected', 'scan_failed')), \n\tCONSTRAINT ck_stored_files_storage_provider_valid CHECK (storage_provider IN ('neon_s3', 'r2', 's3', 'minio')), \n\tCONSTRAINT ck_stored_files_sha256_hex_length CHECK (char_length(sha256) = 64), \n\tCONSTRAINT uq_stored_files_storage_key UNIQUE (storage_key), \n\tCONSTRAINT fk_stored_files_uploaded_by_users FOREIGN KEY(uploaded_by) REFERENCES users (user_id) ON DELETE RESTRICT\n);")
    op.execute('CREATE INDEX ix_stored_files_uploaded_by ON stored_files (uploaded_by);')
    op.execute('CREATE INDEX ix_stored_files_scan_status ON stored_files (scan_status);')
    op.execute('CREATE TABLE audit_logs (\n\taudit_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tactor_id UUID, \n\taction VARCHAR(100) NOT NULL, \n\tentity_type VARCHAR(80) NOT NULL, \n\tentity_key TEXT NOT NULL, \n\told_value JSONB, \n\tnew_value JSONB, \n\treason TEXT, \n\tcorrelation_id UUID, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tCONSTRAINT pk_audit_logs PRIMARY KEY (audit_id), \n\tCONSTRAINT fk_audit_logs_actor_id_users FOREIGN KEY(actor_id) REFERENCES users (user_id) ON DELETE RESTRICT\n);')
    op.execute('CREATE INDEX ix_audit_logs_correlation ON audit_logs (correlation_id);')
    op.execute('CREATE INDEX ix_audit_logs_actor_time ON audit_logs (actor_id, created_at);')
    op.execute('CREATE INDEX ix_audit_logs_entity_time ON audit_logs (entity_type, entity_key, created_at);')
    op.execute("CREATE TABLE background_jobs (\n\tjob_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tjob_type VARCHAR(40) NOT NULL, \n\tpayload_json JSONB NOT NULL, \n\tidempotency_key VARCHAR(180) NOT NULL, \n\tstatus VARCHAR(24) NOT NULL, \n\tattempt_count SMALLINT NOT NULL, \n\tmax_attempts SMALLINT NOT NULL, \n\tlocked_by VARCHAR(120), \n\tlease_expires_at TIMESTAMP WITH TIME ZONE, \n\tnext_run_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tstarted_at TIMESTAMP WITH TIME ZONE, \n\tcompleted_at TIMESTAMP WITH TIME ZONE, \n\tlast_error_code VARCHAR(60), \n\terror_summary TEXT, \n\tCONSTRAINT pk_background_jobs PRIMARY KEY (job_id), \n\tCONSTRAINT ck_background_jobs_bg_job_status_valid CHECK (status IN ('queued', 'running', 'completed', 'retry_scheduled', 'failed', 'dead_letter')), \n\tCONSTRAINT ck_background_jobs_bg_job_attempts_valid CHECK (attempt_count >= 0 AND max_attempts >= 1), \n\tCONSTRAINT uq_background_jobs_idempotency_key UNIQUE (idempotency_key)\n);")
    op.execute("CREATE INDEX ix_background_jobs_claimable ON background_jobs (next_run_at) WHERE status IN ('queued', 'retry_scheduled');")
    op.execute("CREATE INDEX ix_background_jobs_running_lease ON background_jobs (lease_expires_at) WHERE status = 'running';")
    op.execute('CREATE TRIGGER trg_audit_logs_append_only BEFORE UPDATE OR DELETE ON audit_logs FOR EACH ROW EXECUTE FUNCTION fn_block_append_only_mutation();')


def downgrade() -> None:
    op.execute('DROP TRIGGER IF EXISTS trg_audit_logs_append_only ON audit_logs;')
    op.execute('DROP TABLE IF EXISTS background_jobs;')
    op.execute('DROP TABLE IF EXISTS audit_logs;')
    op.execute('DROP TABLE IF EXISTS stored_files;')
