-- Who uses ROX, and the rule every later table follows: a user can only see their own rows.

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_user') THEN
    CREATE ROLE app_user NOLOGIN;
  END IF;
END $$;

CREATE SCHEMA app;
GRANT USAGE ON SCHEMA app, public TO app_user;

CREATE FUNCTION app.current_user_id() RETURNS uuid
LANGUAGE sql STABLE
AS $$ SELECT nullif(current_setting('app.user_id', true), '')::uuid $$;

CREATE FUNCTION app.protect(tbl regclass, owner_column name DEFAULT 'user_id') RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', tbl);
  EXECUTE format('ALTER TABLE %s FORCE ROW LEVEL SECURITY', tbl);
  EXECUTE format(
    'CREATE POLICY only_mine ON %s USING (%I = (SELECT app.current_user_id())) '
    'WITH CHECK (%I = (SELECT app.current_user_id()))', tbl, owner_column, owner_column);
END $$;
REVOKE EXECUTE ON FUNCTION app.protect(regclass, name) FROM PUBLIC;

CREATE TABLE users (
  id         uuid PRIMARY KEY DEFAULT uuidv7(),
  name       text NOT NULL,
  email      text,
  created_at timestamptz NOT NULL DEFAULT now()
);

SELECT app.protect('users', 'id');
GRANT SELECT ON users TO app_user;
