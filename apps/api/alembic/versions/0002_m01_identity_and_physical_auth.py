"""Wave 1: M01 Identity & RBAC (8 ERD V4 tables) + Physical Auth tables (4 SCR-01 tables).

Rollback safety: DESTRUCTIVE DATA LOSS if reversed after user accounts or credentials exist.

Revision ID: 0002
Revises: 0001
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE TABLE users (\n\tuser_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tfull_name VARCHAR(150) NOT NULL, \n\temail VARCHAR(255) NOT NULL, \n\tmobile VARCHAR(30), \n\taccount_status VARCHAR(24) NOT NULL, \n\temail_verified_at TIMESTAMP WITH TIME ZONE, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\trow_version INTEGER DEFAULT 1 NOT NULL, \n\tCONSTRAINT pk_users PRIMARY KEY (user_id), \n\tCONSTRAINT ck_users_account_status_valid CHECK (account_status IN ('pending_verification', 'active', 'suspended', 'deactivated')), \n\tCONSTRAINT uq_users_email UNIQUE (email)\n);")
    op.execute('CREATE UNIQUE INDEX uq_users_email_ci ON users (lower(btrim(email)));')
    op.execute('CREATE TABLE roles (\n\trole_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\trole_code VARCHAR(40) NOT NULL, \n\trole_name VARCHAR(100) NOT NULL, \n\tCONSTRAINT pk_roles PRIMARY KEY (role_id), \n\tCONSTRAINT uq_roles_role_code UNIQUE (role_code)\n);')
    op.execute('CREATE UNIQUE INDEX uq_roles_role_code_ci ON roles (lower(btrim(role_code)));')
    op.execute('CREATE TABLE permissions (\n\tpermission_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tpermission_code VARCHAR(80) NOT NULL, \n\tdescription TEXT NOT NULL, \n\tCONSTRAINT pk_permissions PRIMARY KEY (permission_id), \n\tCONSTRAINT uq_permissions_permission_code UNIQUE (permission_code)\n);')
    op.execute('CREATE UNIQUE INDEX uq_permissions_code_ci ON permissions (lower(btrim(permission_code)));')
    op.execute('CREATE TABLE user_roles (\n\tuser_role_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tuser_id UUID NOT NULL, \n\trole_id UUID NOT NULL, \n\tgranted_by UUID, \n\tgranted_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\trevoked_at TIMESTAMP WITH TIME ZONE, \n\tCONSTRAINT pk_user_roles PRIMARY KEY (user_role_id), \n\tCONSTRAINT ck_user_roles_revoked_after_grant CHECK (revoked_at IS NULL OR revoked_at >= granted_at), \n\tCONSTRAINT fk_user_roles_user_id_users FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_user_roles_role_id_roles FOREIGN KEY(role_id) REFERENCES roles (role_id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_user_roles_granted_by_users FOREIGN KEY(granted_by) REFERENCES users (user_id) ON DELETE RESTRICT\n);')
    op.execute('CREATE INDEX ix_user_roles_role_id ON user_roles (role_id);')
    op.execute('CREATE INDEX ix_user_roles_user_id ON user_roles (user_id);')
    op.execute('CREATE UNIQUE INDEX uq_user_roles_active ON user_roles (user_id, role_id) WHERE revoked_at IS NULL;')
    op.execute('CREATE TABLE role_permissions (\n\trole_permission_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\trole_id UUID NOT NULL, \n\tpermission_id UUID NOT NULL, \n\tCONSTRAINT pk_role_permissions PRIMARY KEY (role_permission_id), \n\tCONSTRAINT uq_role_permissions_pair UNIQUE (role_id, permission_id), \n\tCONSTRAINT fk_role_permissions_role_id_roles FOREIGN KEY(role_id) REFERENCES roles (role_id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_role_permissions_permission_id_permissions FOREIGN KEY(permission_id) REFERENCES permissions (permission_id) ON DELETE RESTRICT\n);')
    op.execute("CREATE TABLE faculty_profiles (\n\tfaculty_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tuser_id UUID NOT NULL, \n\tdepartment VARCHAR(120) NOT NULL, \n\temployment_type VARCHAR(30) NOT NULL, \n\tis_active BOOLEAN NOT NULL, \n\tverified_by UUID, \n\tverified_at TIMESTAMP WITH TIME ZONE, \n\tCONSTRAINT pk_faculty_profiles PRIMARY KEY (faculty_id), \n\tCONSTRAINT ck_faculty_profiles_employment_type_valid CHECK (employment_type IN ('full_time', 'visiting', 'adjunct', 'external')), \n\tCONSTRAINT uq_faculty_profiles_user_id UNIQUE (user_id), \n\tCONSTRAINT fk_faculty_profiles_user_id_users FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_faculty_profiles_verified_by_users FOREIGN KEY(verified_by) REFERENCES users (user_id) ON DELETE RESTRICT\n);")
    op.execute('CREATE INDEX ix_faculty_profiles_active_dept ON faculty_profiles (department, is_active);')
    op.execute("CREATE TABLE industry_organizations (\n\torganization_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tcompany_name VARCHAR(200) NOT NULL, \n\tsector VARCHAR(100), \n\tcontact_email VARCHAR(255), \n\tstatus VARCHAR(24) NOT NULL, \n\tCONSTRAINT pk_industry_organizations PRIMARY KEY (organization_id), \n\tCONSTRAINT ck_industry_organizations_org_status_valid CHECK (status IN ('pending', 'active', 'suspended', 'inactive'))\n);")
    op.execute('CREATE INDEX ix_industry_organizations_name ON industry_organizations (company_name);')
    op.execute("CREATE TABLE industry_representatives (\n\trepresentative_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tuser_id UUID NOT NULL, \n\torganization_id UUID NOT NULL, \n\tdesignation VARCHAR(100), \n\tstatus VARCHAR(24) NOT NULL, \n\tverified_at TIMESTAMP WITH TIME ZONE, \n\tCONSTRAINT pk_industry_representatives PRIMARY KEY (representative_id), \n\tCONSTRAINT uq_industry_rep_user_org UNIQUE (user_id, organization_id), \n\tCONSTRAINT ck_industry_representatives_rep_status_valid CHECK (status IN ('invited', 'pending_verification', 'active', 'revoked')), \n\tCONSTRAINT fk_industry_representatives_user_id_users FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_industry_representatives_organization_id_industry_or_8f8b FOREIGN KEY(organization_id) REFERENCES industry_organizations (organization_id) ON DELETE RESTRICT\n);")
    op.execute('CREATE INDEX ix_industry_reps_org_id ON industry_representatives (organization_id);')
    op.execute("CREATE TABLE auth_credentials (\n\tcredential_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tuser_id UUID NOT NULL, \n\tpassword_hash TEXT NOT NULL, \n\thash_algorithm VARCHAR(24) NOT NULL, \n\tpassword_changed_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tmfa_secret_enc TEXT, \n\tmfa_enabled BOOLEAN NOT NULL, \n\tfailed_attempts SMALLINT NOT NULL, \n\tlocked_until TIMESTAMP WITH TIME ZONE, \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tCONSTRAINT pk_auth_credentials PRIMARY KEY (credential_id), \n\tCONSTRAINT ck_auth_credentials_hash_algorithm_argon2id CHECK (hash_algorithm = 'argon2id'), \n\tCONSTRAINT ck_auth_credentials_failed_attempts_nonneg CHECK (failed_attempts >= 0), \n\tCONSTRAINT uq_auth_credentials_user_id UNIQUE (user_id), \n\tCONSTRAINT fk_auth_credentials_user_id_users FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE RESTRICT\n);")
    op.execute('CREATE TABLE auth_sessions (\n\tsession_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tuser_id UUID NOT NULL, \n\tfamily_id UUID NOT NULL, \n\trefresh_token_hash VARCHAR(64) NOT NULL, \n\tparent_session_id UUID, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\texpires_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tlast_used_at TIMESTAMP WITH TIME ZONE, \n\trevoked_at TIMESTAMP WITH TIME ZONE, \n\trevoke_reason VARCHAR(80), \n\tip_prefix VARCHAR(64), \n\tuser_agent_hash VARCHAR(64), \n\tCONSTRAINT pk_auth_sessions PRIMARY KEY (session_id), \n\tCONSTRAINT ck_auth_sessions_session_expiry_ordered CHECK (expires_at > created_at), \n\tCONSTRAINT fk_auth_sessions_user_id_users FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE RESTRICT, \n\tCONSTRAINT uq_auth_sessions_refresh_token_hash UNIQUE (refresh_token_hash), \n\tCONSTRAINT fk_auth_sessions_parent_session_id_auth_sessions FOREIGN KEY(parent_session_id) REFERENCES auth_sessions (session_id) ON DELETE RESTRICT\n);')
    op.execute('CREATE INDEX ix_auth_sessions_family_id ON auth_sessions (family_id);')
    op.execute('CREATE INDEX ix_auth_sessions_user_active ON auth_sessions (user_id, revoked_at);')
    op.execute("CREATE TABLE auth_verification_tokens (\n\ttoken_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tuser_id UUID NOT NULL, \n\ttoken_purpose VARCHAR(32) NOT NULL, \n\ttoken_hash VARCHAR(64) NOT NULL, \n\texpires_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tconsumed_at TIMESTAMP WITH TIME ZONE, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tCONSTRAINT pk_auth_verification_tokens PRIMARY KEY (token_id), \n\tCONSTRAINT ck_auth_verification_tokens_token_purpose_valid CHECK (token_purpose IN ('email_verification', 'password_reset', 'industry_invite', 'staff_invite')), \n\tCONSTRAINT ck_auth_verification_tokens_token_expiry_ordered CHECK (expires_at > created_at), \n\tCONSTRAINT fk_auth_verification_tokens_user_id_users FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE RESTRICT, \n\tCONSTRAINT uq_auth_verification_tokens_token_hash UNIQUE (token_hash)\n);")
    op.execute('CREATE INDEX ix_auth_verif_tokens_user_purpose ON auth_verification_tokens (user_id, token_purpose);')
    op.execute("CREATE TABLE auth_login_events (\n\tevent_id UUID DEFAULT gen_random_uuid() NOT NULL, \n\tuser_id UUID, \n\temail_normalized VARCHAR(255) NOT NULL, \n\toutcome VARCHAR(32) NOT NULL, \n\tip_prefix VARCHAR(64), \n\tuser_agent_hash VARCHAR(64), \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tCONSTRAINT pk_auth_login_events PRIMARY KEY (event_id), \n\tCONSTRAINT ck_auth_login_events_login_outcome_valid CHECK (outcome IN ('success', 'invalid_credentials', 'locked', 'inactive_account', 'mfa_failed')), \n\tCONSTRAINT fk_auth_login_events_user_id_users FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE RESTRICT\n);")
    op.execute('CREATE INDEX ix_auth_login_events_ip_time ON auth_login_events (ip_prefix, created_at);')
    op.execute('CREATE INDEX ix_auth_login_events_email_time ON auth_login_events (email_normalized, created_at);')
    op.execute('CREATE TRIGGER trg_users_bump_version BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION fn_bump_row_version_and_updated_at();')


def downgrade() -> None:
    op.execute('DROP TRIGGER IF EXISTS trg_users_bump_version ON users;')
    op.execute('DROP TABLE IF EXISTS auth_login_events;')
    op.execute('DROP TABLE IF EXISTS auth_verification_tokens;')
    op.execute('DROP TABLE IF EXISTS auth_sessions;')
    op.execute('DROP TABLE IF EXISTS auth_credentials;')
    op.execute('DROP TABLE IF EXISTS industry_representatives;')
    op.execute('DROP TABLE IF EXISTS industry_organizations;')
    op.execute('DROP TABLE IF EXISTS faculty_profiles;')
    op.execute('DROP TABLE IF EXISTS role_permissions;')
    op.execute('DROP TABLE IF EXISTS user_roles;')
    op.execute('DROP TABLE IF EXISTS permissions;')
    op.execute('DROP TABLE IF EXISTS roles;')
    op.execute('DROP TABLE IF EXISTS users;')
