-- ROX's own computers: one for each job that needs one, gone when the job ends. The key moves it, the look password only shows it.

CREATE TABLE computers (
  job_id  uuid PRIMARY KEY REFERENCES jobs (id) ON DELETE CASCADE,
  user_id uuid NOT NULL DEFAULT app.current_user_id() REFERENCES users (id),
  sandbox text NOT NULL,
  key     text NOT NULL,
  look    text NOT NULL
);
CREATE INDEX ON computers (user_id);
SELECT app.protect('computers');
GRANT SELECT, INSERT, DELETE ON computers TO app_user;
