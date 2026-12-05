-- Identity migration for Nexa AI.
-- FUTURE_ROADMAP.md (Pillar 1) calls for these columns; the ORM models already
-- map them, but dbms/03_schema.sql predates authentication.
-- Apply after 03_schema.sql on existing databases.

BEGIN;

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS email TEXT UNIQUE,
    ADD COLUMN IF NOT EXISTS password_hash TEXT;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_users_email_valid'
    ) THEN
        ALTER TABLE users
            ADD CONSTRAINT chk_users_email_valid
            CHECK (
                email IS NULL
                OR (length(btrim(email)) >= 5 AND email LIKE '%@%')
            );
    END IF;
END
$$;

COMMENT ON COLUMN users.email IS 'Unique login email; nullable for legacy local profiles.';
COMMENT ON COLUMN users.password_hash IS 'bcrypt hash of the account password; nullable for legacy profiles.';
COMMENT ON TABLE users IS 'User profile and login credentials for the assistant.';

COMMIT;
