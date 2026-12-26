-- Makes the memory safe to lose power, to run out of budget and to forget. An episode says how often it was tried and when to try again. Evidence links a memory to every episode it comes from. Forgetting is an episode of its own: until the worker has cleaned everything that was made from it, nothing new is learned.

ALTER TABLE episodes DROP CONSTRAINT episodes_kind_check;
ALTER TABLE episodes ADD CONSTRAINT episodes_kind_check CHECK (kind IN ('call', 'job', 'dream', 'forget'));
ALTER TABLE episodes
  ADD COLUMN began              timestamptz NOT NULL DEFAULT now(),
  ADD COLUMN read_at            timestamptz,
  ADD COLUMN attempts           integer NOT NULL DEFAULT 0,
  ADD COLUMN retry_at           timestamptz,
  ADD COLUMN conversation_clean boolean NOT NULL DEFAULT false;
UPDATE episodes SET began = at;
UPDATE episodes SET retry_at = now() WHERE state = 'failed';

CREATE TABLE evidence (
  memory_id  uuid NOT NULL REFERENCES memories (id) ON DELETE CASCADE,
  episode_id uuid NOT NULL REFERENCES episodes (id) ON DELETE CASCADE,
  user_id    uuid NOT NULL DEFAULT app.current_user_id() REFERENCES users (id),
  quote      text NOT NULL,
  at         timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (memory_id, episode_id)
);
CREATE INDEX ON evidence (episode_id);
CREATE INDEX ON evidence (user_id);
INSERT INTO evidence (memory_id, episode_id, user_id, quote, at)
SELECT id, episode_id, user_id, quote, created_at FROM memories WHERE episode_id IS NOT NULL AND quote <> '';
SELECT app.protect('evidence');
GRANT SELECT, INSERT, UPDATE, DELETE ON evidence TO app_user;
ALTER TABLE memories DROP COLUMN episode_id, DROP COLUMN quote;

ALTER TABLE suggestions ADD COLUMN sources uuid[] NOT NULL DEFAULT '{}';
GRANT DELETE ON suggestions TO app_user;

-- Plans the dreams, erases the words of a finished clean-up as soon as nothing older can arrive any more, and gives out the work. A user gets at most 40 calls and tasks learned a day: the rest stays waiting and is learned later.
CREATE OR REPLACE FUNCTION app.memory_work() RETURNS TABLE (id uuid, kind text)
LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = ''
AS $$
  INSERT INTO public.episodes (user_id, kind, key)
  SELECT DISTINCT e.user_id, 'dream', 'night:' || (now() AT TIME ZONE 'Asia/Kolkata')::date
  FROM public.episodes e
  WHERE e.kind IN ('call', 'job') AND e.state = 'done'
    AND e.at < date_trunc('day', now(), 'Asia/Kolkata')
    AND e.at > coalesce((SELECT max(d.at) FROM public.episodes d WHERE d.user_id = e.user_id AND d.kind = 'dream' AND d.state <> 'failed'), '-infinity')
  ON CONFLICT DO NOTHING;

  UPDATE public.episodes f SET said = '[]'
  WHERE f.kind = 'forget' AND f.state = 'done' AND f.conversation_clean AND f.said <> '[]'
    AND NOT EXISTS (SELECT 1 FROM public.jobs j WHERE j.user_id = f.user_id AND j.state IN ('queued', 'running', 'waiting') AND j.created_at < f.at);

  WITH used AS (
    SELECT e.user_id, count(*) AS learned FROM public.episodes e
    WHERE e.kind IN ('call', 'job') AND e.taken_at > now() - interval '1 day' GROUP BY e.user_id
  ), ready AS (
    SELECT e.id, e.kind, e.at, e.user_id, row_number() OVER (PARTITION BY e.user_id, e.kind IN ('call', 'job') ORDER BY e.at) AS place
    FROM public.episodes e
    WHERE (e.state = 'waiting' OR (e.state = 'working' AND e.taken_at < now() - interval '1 hour') OR (e.state = 'failed' AND e.retry_at < now()))
      AND (e.kind = 'forget' OR NOT EXISTS (
        SELECT 1 FROM public.episodes f WHERE f.user_id = e.user_id AND f.kind = 'forget' AND f.state <> 'done'))
  )
  SELECT r.id, r.kind FROM ready r LEFT JOIN used u ON u.user_id = r.user_id
  WHERE r.kind NOT IN ('call', 'job') OR r.place + coalesce(u.learned, 0) <= 40
  ORDER BY (r.kind = 'forget') DESC, r.at LIMIT 20
$$;
