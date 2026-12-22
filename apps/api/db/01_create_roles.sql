-- =============================================================================
-- COMSATS University Islamabad — FYP Management System
-- Step 4A: Database Role Creation Template (DO NOT COMMIT REAL PASSWORDS)
-- =============================================================================
-- Execute manually on the Neon DEV or TEST branch using Neon Console / admin role.
-- NEVER execute against Neon production during development.
-- Replace placeholder passwords locally before running; NEVER store real passwords here.
-- =============================================================================

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fyp_migrator') THEN
        CREATE ROLE fyp_migrator LOGIN PASSWORD 'REPLACE_WITH_MIGRATOR_PASSWORD';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fyp_app') THEN
        CREATE ROLE fyp_app LOGIN PASSWORD 'REPLACE_WITH_APP_PASSWORD';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fyp_readonly') THEN
        CREATE ROLE fyp_readonly LOGIN PASSWORD 'REPLACE_WITH_READONLY_PASSWORD';
    END IF;
END
$$;

-- Enforce baseline role hardening (Neon-compatible; non-superuser by default)
ALTER ROLE fyp_app NOCREATEDB NOCREATEROLE NOINHERIT;
ALTER ROLE fyp_readonly NOCREATEDB NOCREATEROLE NOINHERIT;
ALTER ROLE fyp_migrator NOCREATEDB NOCREATEROLE;

-- Allow fyp_migrator to create tables/functions/triggers in schema public
GRANT USAGE, CREATE ON SCHEMA public TO fyp_migrator;

-- Restrict runtime & readonly roles strictly to USAGE on schema public (ZERO DDL)
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM fyp_app;
REVOKE CREATE ON SCHEMA public FROM fyp_readonly;
GRANT USAGE ON SCHEMA public TO fyp_app;
GRANT USAGE ON SCHEMA public TO fyp_readonly;
