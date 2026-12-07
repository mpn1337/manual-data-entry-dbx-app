-- SPIKE setup (issue #1). Run as the Lakebase project owner over a DIRECT (non-pooler) connection.
-- Replace <group_name> with the exact Databricks group name (case-sensitive; the group must be in the workspace).

CREATE EXTENSION IF NOT EXISTS databricks_auth;
-- UNVERIFIED: the identity-type literal for groups ('GROUP' is the likely value; check the Postgres roles docs SQL tab).
SELECT databricks_create_role('<group_name>', 'GROUP');

CREATE SCHEMA IF NOT EXISTS spike;
CREATE TABLE IF NOT EXISTS spike.probe (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    note        text,
    changed_by  text
);

CREATE OR REPLACE FUNCTION spike.set_changed_by() RETURNS trigger AS $$
BEGIN
    NEW.changed_by := coalesce(current_setting('app.user', true), current_user);
    RETURN NEW;
END $$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS probe_changed_by ON spike.probe;
CREATE TRIGGER probe_changed_by BEFORE INSERT ON spike.probe
    FOR EACH ROW EXECUTE FUNCTION spike.set_changed_by();

-- Quote the role exactly as created (it equals the group name).
GRANT USAGE ON SCHEMA spike TO "<group_name>";
GRANT SELECT, INSERT, DELETE ON spike.probe TO "<group_name>";
