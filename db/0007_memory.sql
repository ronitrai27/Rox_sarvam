-- The memory. An episode is something ROX learns from: a part of a call, a finished task, or a night of dreaming. The worker turns it into memories and suggestions.

CREATE TABLE episodes (
  id       uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id  uuid NOT NULL DEFAULT app.current_user_id() REFERENCES users (id),
  kind     text NOT NULL CHECK (kind IN ('call', 'job', 'dream')),
  key      text NOT NULL,
  title    text NOT NULL DEFAULT '',
  said     jsonb NOT NULL DEFAULT '[]',
  summary  text NOT NULL DEFAULT '',
  state    text NOT NULL DEFAULT 'waiting' CHECK (state IN ('waiting', 'working', 'done', 'failed')),
  tokens   integer NOT NULL DEFAULT 0,
  at       timestamptz NOT NULL DEFAULT now(),
  taken_at timestamptz,
  UNIQUE (user_id, key)
);
CREATE INDEX ON episodes (user_id, at DESC);
CREATE INDEX ON episodes (at) WHERE state IN ('waiting', 'working');

CREATE TABLE memories (
  id          uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id     uuid NOT NULL DEFAULT app.current_user_id() REFERENCES users (id),
  kind        text NOT NULL CHECK (kind IN ('fact', 'preference', 'habit', 'goal', 'outcome')),
  content     text NOT NULL,
  quote       text NOT NULL DEFAULT '',
  said_by     text NOT NULL CHECK (said_by IN ('user', 'rox', 'result')),
  importance  smallint NOT NULL CHECK (importance BETWEEN 1 AND 5),
  times       integer NOT NULL DEFAULT 1,
  episode_id  uuid REFERENCES episodes (id) ON DELETE SET NULL,
  state       text NOT NULL DEFAULT 'active' CHECK (state IN ('active', 'replaced', 'retired')),
  replaced_by uuid REFERENCES memories (id) ON DELETE SET NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX ON memories (user_id, lower(content)) WHERE state = 'active';
CREATE INDEX ON memories (replaced_by);
CREATE INDEX ON memories (episode_id);

CREATE TABLE suggestions (
  id      uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id uuid NOT NULL DEFAULT app.current_user_id() REFERENCES users (id),
  title   text NOT NULL,
  task    text NOT NULL,
  why     text NOT NULL,
  apps    text[] NOT NULL,
  state   text NOT NULL DEFAULT 'open' CHECK (state IN ('open', 'started', 'old')),
  at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON suggestions (user_id, at DESC);

SELECT app.protect('episodes'), app.protect('memories'), app.protect('suggestions');
GRANT SELECT, INSERT, UPDATE, DELETE ON episodes, memories TO app_user;
GRANT SELECT, INSERT, UPDATE ON suggestions TO app_user;

-- Plans the dreams of last midnight in India for everyone who has done something new, then gives the ids of all waiting work. A worker that slept at midnight catches up.
CREATE FUNCTION app.memory_work() RETURNS TABLE (id uuid, kind text)
LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = ''
AS $$
  INSERT INTO public.episodes (user_id, kind, key)
  SELECT DISTINCT e.user_id, 'dream', 'night:' || (now() AT TIME ZONE 'Asia/Kolkata')::date
  FROM public.episodes e
  WHERE e.kind <> 'dream' AND e.state = 'done'
    AND e.at < date_trunc('day', now(), 'Asia/Kolkata')
    AND e.at > coalesce((SELECT max(d.at) FROM public.episodes d WHERE d.user_id = e.user_id AND d.kind = 'dream' AND d.state <> 'failed'), '-infinity')
  ON CONFLICT DO NOTHING;
  SELECT e.id, e.kind FROM public.episodes e
  WHERE e.state = 'waiting' OR (e.state = 'working' AND e.taken_at < now() - interval '1 hour')
  ORDER BY e.at LIMIT 20
$$;

CREATE FUNCTION app.episode_owner(episode uuid) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
AS $$ SELECT user_id FROM public.episodes WHERE id = episode $$;

REVOKE EXECUTE ON FUNCTION app.memory_work(), app.episode_owner(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.memory_work(), app.episode_owner(uuid) TO app_user;

ALTER TABLE audit DROP CONSTRAINT audit_kind_check;
ALTER TABLE audit ADD CONSTRAINT audit_kind_check CHECK (kind IN
  ('signed_in', 'call_started', 'connecting', 'disconnected', 'settings_saved', 'exported', 'learned', 'dreamed', 'forgot'));

CREATE OR REPLACE VIEW audit_log WITH (security_invoker = true) AS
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
    WHEN e.kind = 'compacted' THEN 'Memory'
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
    WHEN 'compacted' THEN 'Shortened its notes to save tokens'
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
  CASE WHEN a.kind IN ('learned', 'dreamed') THEN 'ROX' ELSE 'You' END,
  CASE a.kind
    WHEN 'signed_in' THEN 'Sign in'
    WHEN 'call_started' THEN 'Call'
    WHEN 'settings_saved' THEN 'Settings'
    WHEN 'exported' THEN 'Export'
    WHEN 'learned' THEN 'Memory'
    WHEN 'dreamed' THEN 'Memory'
    WHEN 'forgot' THEN 'Memory'
    ELSE 'Connection'
  END,
  CASE a.kind
    WHEN 'signed_in' THEN 'Signed in'
    WHEN 'call_started' THEN 'Started a call'
    WHEN 'connecting' THEN 'Opened the login page of an app'
    WHEN 'disconnected' THEN 'Disconnected an app'
    WHEN 'settings_saved' THEN 'Saved the settings'
    WHEN 'learned' THEN 'Updated its memory'
    WHEN 'dreamed' THEN 'Dreamed: tidied its memory and made suggestions'
    WHEN 'forgot' THEN 'Made ROX forget something'
    ELSE 'Exported the audit log'
  END,
  NULL,
  a.data->>'app',
  a.data
FROM audit a;
