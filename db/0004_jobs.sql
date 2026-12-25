-- The background jobs: what was asked, every step that happened, every tool call, and the orders waiting for a worker.

CREATE TABLE jobs (
  id          uuid PRIMARY KEY DEFAULT uuidv7(),
  user_id     uuid NOT NULL DEFAULT app.current_user_id() REFERENCES users (id),
  title       text NOT NULL,
  task        text NOT NULL,
  apps        text[] NOT NULL,
  may_send    boolean NOT NULL,
  state       text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued', 'running', 'waiting', 'done', 'failed', 'stopped')),
  tokens      integer NOT NULL DEFAULT 0,
  token_limit integer NOT NULL,
  liked       boolean,
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON jobs (user_id, created_at DESC);

CREATE TABLE events (
  id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  job_id  uuid NOT NULL REFERENCES jobs (id) ON DELETE CASCADE,
  user_id uuid NOT NULL DEFAULT app.current_user_id() REFERENCES users (id),
  key     text NOT NULL,
  kind    text NOT NULL,
  data    jsonb NOT NULL DEFAULT '{}',
  at      timestamptz NOT NULL DEFAULT clock_timestamp(),
  UNIQUE (job_id, key)
);
CREATE INDEX ON events (user_id, id);

CREATE TABLE tool_calls (
  job_id  uuid NOT NULL REFERENCES jobs (id) ON DELETE CASCADE,
  call    text NOT NULL,
  user_id uuid NOT NULL DEFAULT app.current_user_id() REFERENCES users (id),
  tool    text NOT NULL,
  args    jsonb NOT NULL,
  state   text NOT NULL CHECK (state IN ('asking', 'approved', 'running', 'done', 'failed', 'refused', 'unknown')),
  result  text NOT NULL DEFAULT '',
  PRIMARY KEY (job_id, call)
);
CREATE INDEX ON tool_calls (user_id);

CREATE TABLE orders (
  id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  job_id  uuid NOT NULL REFERENCES jobs (id) ON DELETE CASCADE,
  user_id uuid NOT NULL DEFAULT app.current_user_id() REFERENCES users (id),
  kind    text NOT NULL CHECK (kind IN ('start', 'answered', 'stop')),
  sent    boolean NOT NULL DEFAULT false
);
CREATE INDEX ON orders (id) WHERE NOT sent;
CREATE INDEX ON orders (user_id);

SELECT app.protect('jobs'), app.protect('events'), app.protect('tool_calls'), app.protect('orders');
GRANT SELECT, INSERT, UPDATE ON jobs, tool_calls, orders TO app_user;
GRANT SELECT, INSERT ON events TO app_user;

-- The worker serves every user, so these three look past the "only mine" rule. They give away ids, never content.
CREATE FUNCTION app.waiting_orders() RETURNS TABLE (id bigint, job_id uuid, kind text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
AS $$ SELECT id, job_id, kind FROM public.orders WHERE NOT sent ORDER BY id LIMIT 50 $$;

CREATE FUNCTION app.order_sent(order_id bigint) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = ''
AS $$ UPDATE public.orders SET sent = true WHERE id = order_id $$;

CREATE FUNCTION app.owner_of(job uuid) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
AS $$ SELECT user_id FROM public.jobs WHERE id = job $$;

REVOKE EXECUTE ON FUNCTION app.waiting_orders(), app.order_sent(bigint), app.owner_of(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.waiting_orders(), app.order_sent(bigint), app.owner_of(uuid) TO app_user;

-- Tells the gateway at once: a new event for this user, or a new order for the worker.
CREATE FUNCTION app.tell_gateway() RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  PERFORM pg_notify('rox', CASE TG_TABLE_NAME WHEN 'orders' THEN 'orders' ELSE NEW.user_id::text END);
  RETURN NULL;
END $$;
REVOKE EXECUTE ON FUNCTION app.tell_gateway() FROM PUBLIC;
CREATE TRIGGER tell_gateway AFTER INSERT ON events FOR EACH ROW EXECUTE FUNCTION app.tell_gateway();
CREATE TRIGGER tell_gateway AFTER INSERT ON orders FOR EACH ROW EXECUTE FUNCTION app.tell_gateway();
