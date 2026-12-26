//! What ROX knows about a user: the page shows it and can delete it, and the voice and the workers get the part they need as one text.
//! Nothing is written here while someone waits. A call or a finished task becomes an episode, and `learning` does the rest.

use axum::Json;
use axum::extract::State;
use axum::http::StatusCode;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sqlx::{Postgres, Row, Transaction, types::Json as Stored};
use uuid::Uuid;

use crate::{error::Error, forgetting, jobs, routes::App, user::User, work::Worker};

const LONGEST_TALK: usize = 40_000;
const FOR_A_CALL: i64 = 30;
const FOR_A_JOB: i64 = 12;
const TITLES: [(&str, &str); 5] = [
    ("fact", "About them"),
    ("preference", "How they like things"),
    ("habit", "What they often do"),
    ("goal", "What they want, or are putting off"),
    ("outcome", "What was done before"),
];

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Said {
    pub who: String,
    pub text: String,
}

#[derive(Deserialize)]
pub struct Talk {
    key: String,
    began: f64,
    said: Vec<Said>,
}

#[derive(Deserialize)]
pub struct Question {
    episodes: Vec<Uuid>,
}

pub async fn show(State(app): State<App>, user: User) -> Result<Json<Value>, Error> {
    let mut tx = jobs::open(&app, &user).await?;
    let cleaning = forgetting::is_open(&mut tx).await?;
    let known: Value = sqlx::query_scalar(
        "SELECT jsonb_build_object(
           'memories', (SELECT coalesce(jsonb_agg(jsonb_build_object('id', id, 'kind', kind, 'content', content, 'said_by', said_by, 'times', times,
              'quote', coalesce((SELECT quote FROM evidence WHERE memory_id = memories.id AND NOT $1 ORDER BY at DESC LIMIT 1), ''),
              'at', round(extract(epoch FROM updated_at) * 1000)) ORDER BY importance DESC, updated_at DESC), '[]')
              FROM memories WHERE state = 'active'),
           'episodes', (SELECT coalesce(jsonb_agg(line), '[]') FROM (SELECT jsonb_build_object('id', id, 'kind', kind, 'title', title,
              'summary', summary, 'at', round(extract(epoch FROM at) * 1000)) AS line
              FROM episodes WHERE state = 'done' AND summary <> '' AND NOT $1 ORDER BY at DESC LIMIT 8) AS newest),
           'busy', $1 OR EXISTS (SELECT 1 FROM episodes WHERE state = 'working' OR (state = 'waiting' AND at > now() - interval '10 minutes')),
           'cleaning', $1,
           'later', (SELECT count(*) FROM episodes WHERE kind IN ('call', 'job') AND state = 'waiting' AND at <= now() - interval '10 minutes'),
           'missed', (SELECT count(*) FROM episodes WHERE kind IN ('call', 'job') AND state = 'failed'))",
    )
    .bind(cleaning)
    .fetch_one(&mut *tx)
    .await?;
    Ok(Json(known))
}

pub async fn dream(State(app): State<App>, user: User) -> Result<StatusCode, Error> {
    let mut tx = jobs::open(&app, &user).await?;
    let added = sqlx::query(
        "INSERT INTO episodes (kind, key) SELECT 'dream', 'asked:' || gen_random_uuid()
         WHERE NOT EXISTS (SELECT 1 FROM episodes WHERE state = 'working' OR (kind = 'dream' AND state = 'waiting')) AND EXISTS (
           SELECT 1 FROM episodes WHERE kind IN ('call', 'job') AND state = 'done' AND at > coalesce(
             (SELECT max(at) FROM episodes WHERE kind = 'dream' AND state <> 'failed'), '-infinity'))",
    )
    .execute(&mut *tx)
    .await?;
    if added.rows_affected() == 0 {
        return Err(Error::Refused("there is nothing new to dream about"));
    }
    tx.commit().await?;
    Ok(StatusCode::ACCEPTED)
}

pub async fn retry(State(app): State<App>, user: User) -> Result<StatusCode, Error> {
    let mut tx = jobs::open(&app, &user).await?;
    sqlx::query("UPDATE episodes SET state = 'waiting', attempts = 0, retry_at = NULL, at = now() WHERE state = 'failed'").execute(&mut *tx).await?;
    tx.commit().await?;
    Ok(StatusCode::ACCEPTED)
}

pub async fn keep(_: Worker, State(app): State<App>, user: User, Json(talk): Json<Talk>) -> Result<(StatusCode, Json<Value>), Error> {
    let known = ["user", "rox"];
    let letters: usize = talk.said.iter().map(|part| part.text.len()).sum();
    if talk.said.is_empty() || letters > LONGEST_TALK || !talk.said.iter().all(|part| known.contains(&part.who.as_str())) {
        return Err(Error::BadWish("a talk needs what the user and ROX said, in parts that are not too long"));
    }
    let mut tx = jobs::open(&app, &user).await?;
    let (id, new) = add(&mut tx, "call", &format!("call:{}", talk.key), "Call", &talk.said, talk.began).await?;
    tx.commit().await?;
    let (status, state) = if new { (StatusCode::ACCEPTED, "accepted") } else { (StatusCode::OK, "duplicate") };
    Ok((status, Json(json!({ "state": state, "id": id }))))
}

pub async fn recall(_: Worker, State(app): State<App>, user: User, Json(question): Json<Question>) -> Result<Json<Value>, Error> {
    let mut tx = jobs::open(&app, &user).await?;
    let mut text = about(&mut tx, None).await?;
    if !forgetting::is_open(&mut tx).await? {
        let past: Vec<String> = sqlx::query_scalar(
            "SELECT to_char(at AT TIME ZONE 'Asia/Kolkata', 'YYYY-MM-DD HH24:MI') || ', ' || CASE kind WHEN 'job' THEN 'report of the task ' || title || ', not the user''s words' ELSE 'call' END || ': ' || summary
             FROM episodes WHERE state = 'done' AND kind IN ('call', 'job') AND summary <> '' ORDER BY at DESC LIMIT 5",
        )
        .fetch_all(&mut *tx)
        .await?;
        if !past.is_empty() {
            text.push_str(&format!("\nWhat happened last, newest first:\n- {}", past.join("\n- ")));
        }
    }
    let learned: Vec<Uuid> = sqlx::query_scalar("SELECT id FROM episodes WHERE id = ANY($1) AND state = 'done'").bind(&question.episodes).fetch_all(&mut *tx).await?;
    let forgotten = forgetting::not_yet_clean(&mut tx).await?;
    Ok(Json(json!({ "text": text.trim(), "learned": learned, "forgotten_at": forgotten })))
}

pub async fn about(tx: &mut Transaction<'_, Postgres>, task: Option<&str>) -> Result<String, sqlx::Error> {
    let rows = sqlx::query(
        "WITH q AS (SELECT replace(plainto_tsquery('english', coalesce($1, ''))::text, '&', '|')::tsquery AS words)
         SELECT kind, content FROM (
           SELECT kind, content, importance, updated_at, to_tsvector('english', content) @@ words AS fits FROM memories, q WHERE state = 'active'
         ) AS known
         WHERE $1 IS NULL OR fits OR (importance >= 4 AND kind IN ('fact', 'preference'))
         ORDER BY fits::int + importance * 0.2 + 0.3 * exp(-extract(epoch FROM now() - updated_at)::float8 / 2592000) DESC LIMIT $2",
    )
    .bind(task)
    .bind(if task.is_some() { FOR_A_JOB } else { FOR_A_CALL })
    .fetch_all(&mut **tx)
    .await?;
    let known = rows.iter().map(|row| Ok((row.try_get("kind")?, row.try_get("content")?))).collect::<Result<Vec<(String, String)>, sqlx::Error>>()?;
    Ok(as_text(&known))
}

pub fn as_text(known: &[(String, String)]) -> String {
    let mut parts = Vec::new();
    for (kind, title) in TITLES {
        let lines: Vec<_> = known.iter().filter(|(of, _)| of == kind).map(|(_, content)| format!("- {content}")).collect();
        if !lines.is_empty() {
            parts.push(format!("{title}:\n{}", lines.join("\n")));
        }
    }
    parts.join("\n")
}

pub async fn add_job(tx: &mut Transaction<'_, Postgres>, job: Uuid) -> Result<(), sqlx::Error> {
    let row = sqlx::query("SELECT title, extract(epoch FROM created_at)::float8 * 1000 AS began FROM jobs WHERE id = $1").bind(job).fetch_one(&mut **tx).await?;
    let (title, began): (String, f64) = (row.try_get("title")?, row.try_get("began")?);
    let lines = sqlx::query(
        "SELECT CASE WHEN e.kind IN ('done', 'failed') THEN 'result' WHEN e.kind = 'queued' THEN 'rox' ELSE 'user' END AS who, CASE e.kind
             WHEN 'queued' THEN 'Task: ' || (e.data->>'task')
             WHEN 'changed' THEN 'Change: ' || (e.data->>'text')
             WHEN 'answered' THEN CASE WHEN (e.data->>'yes')::boolean THEN 'Said yes to: ' ELSE 'Said no to: ' END
               || coalesce(asked.data->>'doing', 'a step') || CASE WHEN e.data->>'change' <> '' THEN '. Wants instead: ' || (e.data->>'change') ELSE '' END
             WHEN 'done' THEN 'Report: ' || left(e.data->>'result', 4000)
             ELSE 'Failed: ' || left(e.data->>'error', 1000) END AS text
         FROM events e LEFT JOIN events asked ON asked.job_id = e.job_id AND asked.kind = 'asking' AND asked.data->>'call' = e.data->>'call'
         WHERE e.job_id = $1 AND e.kind IN ('queued', 'changed', 'answered', 'done', 'failed') ORDER BY e.id",
    )
    .bind(job)
    .fetch_all(&mut **tx)
    .await?;
    let said = lines
        .iter()
        .map(|line| Ok(Said { who: line.try_get("who")?, text: line.try_get("text")? }))
        .collect::<Result<Vec<_>, sqlx::Error>>()?;
    add(tx, "job", &format!("job:{job}"), &title, &said, began).await?;
    Ok(())
}

async fn add(tx: &mut Transaction<'_, Postgres>, kind: &str, key: &str, title: &str, said: &[Said], began: f64) -> Result<(Uuid, bool), sqlx::Error> {
    let new: Option<Uuid> = sqlx::query_scalar(
        "INSERT INTO episodes (kind, key, title, said, began) VALUES ($1, $2, $3, $4, to_timestamp($5 / 1000)) ON CONFLICT DO NOTHING RETURNING id",
    )
    .bind(kind)
    .bind(key)
    .bind(title)
    .bind(Stored(said))
    .bind(began)
    .fetch_optional(&mut **tx)
    .await?;
    if let Some(id) = new {
        forgetting::look_again(tx, began).await?;
        return Ok((id, true));
    }
    let id = sqlx::query_scalar("SELECT id FROM episodes WHERE key = $1").bind(key).fetch_one(&mut **tx).await?;
    Ok((id, false))
}
