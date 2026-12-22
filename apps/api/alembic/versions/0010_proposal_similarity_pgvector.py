"""Wave 9: M09 Proposal similarity rules, 1536-dim pgvector HNSW embeddings, runs, matches & overrides (5 tables).

Rollback safety: DESTRUCTIVE DATA LOSS if reversed after similarity runs, embeddings, or coordinator overrides exist.

Revision ID: 0010
Revises: 0009
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = '0009'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE TABLE similarity_rules (\n\tsimilarity_rule_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tversion VARCHAR(30) NOT NULL, \n\tflag_threshold_pct NUMERIC(5, 2) NOT NULL, \n\treuse_lock_years SMALLINT NOT NULL, \n\talgorithm_version VARCHAR(120) NOT NULL, \n\tapproved_by UUID, \n\tapproved_at TIMESTAMP WITH TIME ZONE, \n\tstatus VARCHAR(24) NOT NULL, \n\tCONSTRAINT pk_similarity_rules PRIMARY KEY (similarity_rule_id), \n\tCONSTRAINT ck_similarity_rules_sim_threshold_bounds CHECK (flag_threshold_pct > 0 AND flag_threshold_pct <= 100), \n\tCONSTRAINT ck_similarity_rules_reuse_lock_positive CHECK (reuse_lock_years >= 1), \n\tCONSTRAINT ck_similarity_rules_sim_rule_status_valid CHECK (status IN ('draft', 'approved', 'active', 'superseded', 'archived')), \n\tCONSTRAINT uq_similarity_rules_version UNIQUE (version), \n\tCONSTRAINT fk_similarity_rules_approved_by_users FOREIGN KEY(approved_by) REFERENCES users (user_id) ON DELETE RESTRICT\n);")
    op.execute('CREATE UNIQUE INDEX uq_similarity_rules_version_ci ON similarity_rules (lower(btrim(version)));')
    op.execute('CREATE TABLE proposal_embeddings (\n\tembedding_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tproposal_version_id UUID NOT NULL, \n\tmodel_id VARCHAR(120) NOT NULL, \n\tmodel_version VARCHAR(80) NOT NULL, \n\tdimensions INTEGER NOT NULL, \n\tcontent_hash CHAR(64) NOT NULL, \n\tembedding VECTOR NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tCONSTRAINT pk_proposal_embeddings PRIMARY KEY (embedding_id), \n\tCONSTRAINT uq_proposal_embeddings_ver_model UNIQUE (proposal_version_id, model_id, model_version, content_hash), \n\tCONSTRAINT ck_proposal_embeddings_embedding_dims_positive CHECK (dimensions > 0), \n\tCONSTRAINT ck_proposal_embeddings_content_hash_hex_len CHECK (char_length(content_hash) = 64), \n\tCONSTRAINT ck_proposal_embeddings_embedding_dims_match_vector CHECK (vector_dims(embedding) = dimensions), \n\tCONSTRAINT fk_proposal_embeddings_proposal_version_id_proposal_versions FOREIGN KEY(proposal_version_id) REFERENCES proposal_versions (proposal_version_id) ON DELETE RESTRICT\n);')
    op.execute('CREATE INDEX ix_proposal_embeddings_hnsw_1536 ON proposal_embeddings USING hnsw ((embedding::vector(1536)) vector_cosine_ops) WHERE dimensions = 1536;')
    op.execute('CREATE INDEX ix_proposal_embeddings_model ON proposal_embeddings (model_id, model_version, dimensions);')
    op.execute("CREATE TABLE similarity_check_runs (\n\trun_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tsimilarity_rule_id UUID NOT NULL, \n\trequested_by UUID NOT NULL, \n\tproposal_version_id UUID, \n\tscope_version_id UUID, \n\tsearch_kind VARCHAR(24) NOT NULL, \n\tquery_digest CHAR(64) NOT NULL, \n\tstatus VARCHAR(24) NOT NULL, \n\trequested_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tcompleted_at TIMESTAMP WITH TIME ZONE, \n\tCONSTRAINT pk_similarity_check_runs PRIMARY KEY (run_id), \n\tCONSTRAINT ck_similarity_check_runs_search_kind_valid CHECK (search_kind IN ('formal_proposal', 'formal_scope', 'self_service')), \n\tCONSTRAINT ck_similarity_check_runs_sim_run_status_valid CHECK (status IN ('queued', 'running', 'completed', 'retry_scheduled', 'failed', 'dead_letter')), \n\tCONSTRAINT ck_similarity_check_runs_query_digest_hex_len CHECK (char_length(query_digest) = 64), \n\tCONSTRAINT ck_similarity_check_runs_sim_run_target_matches_kind CHECK ((search_kind = 'formal_proposal' AND proposal_version_id IS NOT NULL AND scope_version_id IS NULL) OR (search_kind = 'formal_scope' AND scope_version_id IS NOT NULL AND proposal_version_id IS NULL) OR (search_kind = 'self_service' AND proposal_version_id IS NULL AND scope_version_id IS NULL)), \n\tCONSTRAINT fk_similarity_check_runs_similarity_rule_id_similarity_rules FOREIGN KEY(similarity_rule_id) REFERENCES similarity_rules (similarity_rule_id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_similarity_check_runs_requested_by_users FOREIGN KEY(requested_by) REFERENCES users (user_id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_similarity_check_runs_proposal_version_id_proposal_versions FOREIGN KEY(proposal_version_id) REFERENCES proposal_versions (proposal_version_id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_similarity_check_runs_scope_version_id_scope_versions FOREIGN KEY(scope_version_id) REFERENCES scope_versions (scope_version_id) ON DELETE RESTRICT\n);")
    op.execute('CREATE INDEX ix_similarity_runs_requester_time ON similarity_check_runs (requested_by, requested_at);')
    op.execute('CREATE TABLE similarity_matches (\n\tmatch_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\trun_id UUID NOT NULL, \n\tmatched_proposal_version_id UUID NOT NULL, \n\tsimilarity_pct NUMERIC(5, 2) NOT NULL, \n\tmatch_rank INTEGER NOT NULL, \n\tmatched_original_date DATE, \n\tflagged BOOLEAN NOT NULL, \n\tlock_until DATE, \n\tevidence JSONB, \n\tCONSTRAINT pk_similarity_matches PRIMARY KEY (match_id), \n\tCONSTRAINT uq_sim_match_target UNIQUE (run_id, matched_proposal_version_id), \n\tCONSTRAINT uq_sim_match_rank UNIQUE (run_id, match_rank), \n\tCONSTRAINT ck_similarity_matches_sim_match_pct_bounds CHECK (similarity_pct >= 0 AND similarity_pct <= 100), \n\tCONSTRAINT ck_similarity_matches_sim_match_rank_positive CHECK (match_rank >= 1), \n\tCONSTRAINT fk_similarity_matches_run_id_similarity_check_runs FOREIGN KEY(run_id) REFERENCES similarity_check_runs (run_id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_similarity_matches_matched_proposal_version_id_propo_24dd FOREIGN KEY(matched_proposal_version_id) REFERENCES proposal_versions (proposal_version_id) ON DELETE RESTRICT\n);')
    op.execute("CREATE TABLE similarity_overrides (\n\toverride_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tmatch_id UUID NOT NULL, \n\tapproved_by UUID NOT NULL, \n\treason TEXT NOT NULL, \n\tdecision VARCHAR(24) NOT NULL, \n\tapproved_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\trevoked_at TIMESTAMP WITH TIME ZONE, \n\tCONSTRAINT pk_similarity_overrides PRIMARY KEY (override_id), \n\tCONSTRAINT ck_similarity_overrides_sim_override_valid CHECK (decision IN ('allow_reuse', 'reject_reuse')), \n\tCONSTRAINT ck_similarity_overrides_sim_override_dates_ordered CHECK (revoked_at IS NULL OR revoked_at >= approved_at), \n\tCONSTRAINT fk_similarity_overrides_match_id_similarity_matches FOREIGN KEY(match_id) REFERENCES similarity_matches (match_id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_similarity_overrides_approved_by_users FOREIGN KEY(approved_by) REFERENCES users (user_id) ON DELETE RESTRICT\n);")
    op.execute('CREATE UNIQUE INDEX uq_similarity_override_active ON similarity_overrides (match_id) WHERE revoked_at IS NULL;')
    op.execute('CREATE TRIGGER trg_similarity_rules_immutable BEFORE UPDATE OR DELETE ON similarity_rules FOR EACH ROW EXECUTE FUNCTION fn_guard_active_policy_immutability();')


def downgrade() -> None:
    op.execute('DROP TRIGGER IF EXISTS trg_similarity_rules_immutable ON similarity_rules;')
    op.execute('DROP TABLE IF EXISTS similarity_overrides;')
    op.execute('DROP TABLE IF EXISTS similarity_matches;')
    op.execute('DROP TABLE IF EXISTS similarity_check_runs;')
    op.execute('DROP TABLE IF EXISTS proposal_embeddings;')
    op.execute('DROP TABLE IF EXISTS similarity_rules;')
