"""Wave 0: Enable PostgreSQL extensions (pgcrypto, vector, btree_gist) and core trigger functions.

Rollback safety: Safe to reverse on empty DB; dropping extensions in populated DB fails if dependent vector/gist objects exist.

Revision ID: 0001
Revises: None
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute('CREATE EXTENSION IF NOT EXISTS pgcrypto;')
    op.execute('CREATE EXTENSION IF NOT EXISTS vector;')
    op.execute('CREATE EXTENSION IF NOT EXISTS btree_gist;')
    op.execute("CREATE OR REPLACE FUNCTION fn_block_append_only_mutation()\nRETURNS trigger\nLANGUAGE plpgsql\nAS $$\nBEGIN\n    RAISE EXCEPTION 'Table %.% is append-only; % is prohibited.',\n        TG_TABLE_SCHEMA, TG_TABLE_NAME, TG_OP\n        USING ERRCODE = '42501';\nEND;\n$$;")
    op.execute("CREATE OR REPLACE FUNCTION fn_bump_row_version_and_updated_at()\nRETURNS trigger\nLANGUAGE plpgsql\nAS $$\nBEGIN\n    IF NEW.row_version <> OLD.row_version AND NEW.row_version <> OLD.row_version + 1 THEN\n        RAISE EXCEPTION 'Invalid row_version transition on %: % -> %',\n            TG_TABLE_NAME, OLD.row_version, NEW.row_version\n            USING ERRCODE = '22023';\n    END IF;\n    NEW.row_version := OLD.row_version + 1;\n    NEW.updated_at := now();\n    RETURN NEW;\nEND;\n$$;")
    op.execute("CREATE OR REPLACE FUNCTION fn_guard_active_policy_immutability()\nRETURNS trigger\nLANGUAGE plpgsql\nAS $$\nBEGIN\n    IF TG_OP = 'DELETE' THEN\n        IF OLD.status IN ('approved', 'active', 'superseded', 'archived') THEN\n            RAISE EXCEPTION 'Cannot delete approved/active versioned record in %.', TG_TABLE_NAME\n                USING ERRCODE = '42501';\n        END IF;\n        RETURN OLD;\n    END IF;\n\n    IF OLD.status IN ('approved', 'active', 'superseded', 'archived') THEN\n        -- Allow only controlled status deprecation while keeping parameters frozen\n        IF NEW.status IN ('active', 'superseded', 'archived') AND NEW.status <> OLD.status THEN\n            -- Verify no non-status payload column was altered (excluding updated_at/row_version)\n            IF (to_jsonb(NEW) - 'status' - 'updated_at' - 'row_version')\n               IS DISTINCT FROM\n               (to_jsonb(OLD) - 'status' - 'updated_at' - 'row_version') THEN\n                RAISE EXCEPTION 'Cannot modify parameters of approved/active record in %; create a new version.',\n                    TG_TABLE_NAME USING ERRCODE = '42501';\n            END IF;\n            RETURN NEW;\n        END IF;\n        RAISE EXCEPTION 'Cannot modify approved/active record in %; create a new version.',\n            TG_TABLE_NAME USING ERRCODE = '42501';\n    END IF;\n    RETURN NEW;\nEND;\n$$;")


def downgrade() -> None:
    op.execute('DROP FUNCTION IF EXISTS fn_guard_active_policy_immutability();')
    op.execute('DROP FUNCTION IF EXISTS fn_bump_row_version_and_updated_at();')
    op.execute('DROP FUNCTION IF EXISTS fn_block_append_only_mutation();')
    op.execute('DROP EXTENSION IF EXISTS btree_gist;')
    op.execute('DROP EXTENSION IF EXISTS vector;')
    op.execute('DROP EXTENSION IF EXISTS pgcrypto;')
