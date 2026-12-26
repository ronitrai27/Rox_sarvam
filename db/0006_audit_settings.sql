-- The audit log and the settings. What happens inside a job is already in events; audit keeps the rest: sign-ins, calls, connections, settings, exports. Both can only be added to.

CREATE TABLE audit (
  id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id uuid NOT NULL DEFAULT app.current_user_id() REFERENCES users (id) ON DELETE CASCADE,
  kind    text NOT NULL CHECK (kind IN ('signed_in', 'call_started', 'connecting', 'disconnected', 'settings_saved', 'exported')),
  data    jsonb NOT NULL DEFAULT '{}',
  at      timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX ON audit (user_id, at DESC);
CREATE INDEX ON events (user_id, at DESC);

CREATE TABLE settings (
  user_id uuid PRIMARY KEY DEFAULT app.current_user_id() REFERENCES users (id),
  persona text NOT NULL DEFAULT '',
  skills  jsonb NOT NULL DEFAULT '[]'
);

SELECT app.protect('audit'), app.protect('settings');
GRANT SELECT, INSERT ON audit TO app_user;
GRANT SELECT, INSERT, UPDATE ON settings TO app_user;

CREATE VIEW audit_log WITH (security_invoker = true) AS
SELECT
  'e' || e.id AS id,
  e.at,
  CASE WHEN e.kind IN ('queued', 'answered', 'changed', 'stopped', 'rated') THEN 'You' ELSE 'ROX' END AS who,
  CASE
    WHEN e.kind IN ('thought', 'plan') THEN 'Thinking'
    WHEN e.kind IN ('tool_started', 'tool_done') THEN 'Tool'
    WHEN e.kind IN ('asking', 'answered') THEN 'Approval'
    WHEN e.kind IN ('tool_failed', 'retrying', 'failed') THEN 'Problem'
    WHEN e.kind = 'checked' THEN 'Check'
    ELSE 'Task'
  END AS action,
  CASE e.kind
    WHEN 'queued' THEN 'Gave ROX a task'
    WHEN 'started' THEN 'Started the task'
    WHEN 'plan' THEN 'Made a plan'
    WHEN 'thought' THEN 'Thought'
    WHEN 'tool_started' THEN e.data->>'doing'
    WHEN 'tool_done' THEN 'Finished: ' || coalesce(s.data->>'doing', e.data->>'tool')
    WHEN 'tool_failed' THEN 'Failed: ' || coalesce(s.data->>'doing', e.data->>'tool')
    WHEN 'asking' THEN 'Asked for a yes: ' || (e.data->>'doing')
    WHEN 'answered' THEN CASE WHEN (e.data->>'yes')::boolean THEN 'Said yes' WHEN e.data->>'change' <> '' THEN 'Asked for a change' ELSE 'Said no' END
    WHEN 'changed' THEN 'Changed the task'
    WHEN 'checked' THEN CASE WHEN (e.data->>'good')::boolean THEN 'Checked the answer' ELSE 'Checked, looking again' END
    WHEN 'retrying' THEN 'Trying a step again'
    WHEN 'done' THEN 'Finished the task'
    WHEN 'failed' THEN 'The task failed'
    WHEN 'stopped' THEN 'Stopped the task'
    WHEN 'told' THEN 'Told you the news'
    WHEN 'rated' THEN 'Rated the result'
    ELSE e.kind
  END AS what,
  j.title AS task,
  coalesce(e.data->>'app', s.data->>'app') AS app,
  e.data
FROM events e
JOIN jobs j ON j.id = e.job_id
LEFT JOIN events s ON e.kind IN ('tool_done', 'tool_failed') AND s.job_id = e.job_id AND s.key = 'tool_started:' || (e.data->>'call')
WHERE e.kind <> 'thinking'
UNION ALL
SELECT
  'a' || a.id,
  a.at,
  'You',
  CASE a.kind
    WHEN 'signed_in' THEN 'Sign in'
    WHEN 'call_started' THEN 'Call'
    WHEN 'settings_saved' THEN 'Settings'
    WHEN 'exported' THEN 'Export'
    ELSE 'Connection'
  END,
  CASE a.kind
    WHEN 'signed_in' THEN 'Signed in'
    WHEN 'call_started' THEN 'Started a call'
    WHEN 'connecting' THEN 'Opened the login page of an app'
    WHEN 'disconnected' THEN 'Disconnected an app'
    WHEN 'settings_saved' THEN 'Saved the settings'
    ELSE 'Exported the audit log'
  END,
  NULL,
  a.data->>'app',
  a.data
FROM audit a;
GRANT SELECT ON audit_log TO app_user;

CREATE FUNCTION auth.note_sign_in() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
  person uuid := (SELECT "appUserId" FROM auth."user" WHERE id = NEW."userId");
BEGIN
  PERFORM set_config('app.user_id', person::text, true);
  INSERT INTO public.audit (user_id, kind, data) VALUES (person, 'signed_in', jsonb_build_object('browser', NEW."userAgent"));
  RETURN NULL;
END $$;
REVOKE EXECUTE ON FUNCTION auth.note_sign_in() FROM PUBLIC;
CREATE TRIGGER note_sign_in AFTER INSERT ON auth."session" FOR EACH ROW EXECUTE FUNCTION auth.note_sign_in();

-- As in 0002, and it carries over the audit lines of the account whose empty user row goes away.
CREATE OR REPLACE FUNCTION auth.keep_guest_work(guest_id uuid, account_id uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
  guest   auth."user";
  account auth."user";
  lines   public.audit[];
BEGIN
  SELECT * INTO guest FROM auth."user" WHERE id = guest_id AND "isAnonymous" FOR UPDATE;
  SELECT * INTO account FROM auth."user" WHERE id = account_id AND "isAnonymous" IS NOT TRUE FOR UPDATE;
  IF guest.id IS NULL OR account.id IS NULL THEN
    RETURN;
  END IF;

  UPDATE auth."user" SET "appUserId" = guest."appUserId" WHERE id = account.id;

  PERFORM set_config('app.user_id', account."appUserId"::text, true);
  lines := ARRAY(SELECT a FROM public.audit a WHERE a.user_id = account."appUserId");
  DELETE FROM public.users WHERE id = account."appUserId";

  PERFORM set_config('app.user_id', guest."appUserId"::text, true);
  UPDATE public.users SET name = account."name", email = account."email" WHERE id = guest."appUserId";
  INSERT INTO public.audit (user_id, kind, data, at)
  SELECT guest."appUserId", line.kind, line.data, line.at FROM unnest(lines) AS line;
EXCEPTION WHEN foreign_key_violation THEN
  RAISE NOTICE 'the account already has work of its own, so it keeps that';
END $$;
