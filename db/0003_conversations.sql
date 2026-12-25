-- What ROX remembers of each user's calls. LangGraph's own checkpoint tables, plus user_id so nobody can read someone else's.

CREATE TABLE checkpoints (
  thread_id            text NOT NULL,
  checkpoint_ns        text NOT NULL DEFAULT '',
  checkpoint_id        text NOT NULL,
  parent_checkpoint_id text,
  type                 text,
  checkpoint           jsonb NOT NULL,
  metadata             jsonb NOT NULL DEFAULT '{}',
  user_id              uuid NOT NULL DEFAULT app.current_user_id() REFERENCES users (id),
  PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);

CREATE TABLE checkpoint_blobs (
  thread_id     text NOT NULL,
  checkpoint_ns text NOT NULL DEFAULT '',
  channel       text NOT NULL,
  version       text NOT NULL,
  type          text NOT NULL,
  blob          bytea,
  user_id       uuid NOT NULL DEFAULT app.current_user_id() REFERENCES users (id),
  PRIMARY KEY (thread_id, checkpoint_ns, channel, version)
);

CREATE TABLE checkpoint_writes (
  thread_id     text NOT NULL,
  checkpoint_ns text NOT NULL DEFAULT '',
  checkpoint_id text NOT NULL,
  task_id       text NOT NULL,
  idx           integer NOT NULL,
  channel       text NOT NULL,
  type          text,
  blob          bytea NOT NULL,
  task_path     text NOT NULL DEFAULT '',
  user_id       uuid NOT NULL DEFAULT app.current_user_id() REFERENCES users (id),
  PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
);

CREATE INDEX ON checkpoints (user_id);
CREATE INDEX ON checkpoint_blobs (user_id);
CREATE INDEX ON checkpoint_writes (user_id);

SELECT app.protect('checkpoints'), app.protect('checkpoint_blobs'), app.protect('checkpoint_writes');
GRANT SELECT, INSERT, UPDATE, DELETE ON checkpoints, checkpoint_blobs, checkpoint_writes TO app_user;
