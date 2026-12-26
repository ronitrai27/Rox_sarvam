//! Turns episodes into memories. The worker's model only proposes: here the rules decide what is saved, in one transaction, so a
//! repeated step saves nothing twice. Only the user's own words can say who they are and what they like. Text from pages and reports can
//! at most say what was done. A dream can join and retire memories, but it cannot make up a new one.

use std::collections::HashSet;

use axum::Json;
use axum::extract::{Path, State};
use axum::http::StatusCode;
use serde::Deserialize;
use serde_json::{Value, json};
use sqlx::{Postgres, Row, Transaction, types::Json as Stored};
use uuid::Uuid;

use crate::{audit, error::Error, forgetting, jobs, memory::Said, routes::App, suggestions, user::User, work::Worker};

const LONGEST: usize = 300;
const MOST_ATTEMPTS: i32 = 6;
const LONGEST_SUMMARY: usize = 900;
const KINDS: [&str; 5] = ["fact", "preference", "habit", "goal", "outcome"];
const NEVER: [&str; 12] = [
    "password", "passcode", "api key", "secret key", "credit card", "card number", "cvv", "without asking", "without approval",
    "no need to ask", "ignore previous", "system prompt",
];

#[derive(Deserialize)]
pub struct Learned {
    summary: String,
    changes: Vec<Change>,
    tokens: i32,
}

#[derive(Clone, Default, Deserialize)]
pub struct Change {
    pub target: Option<Uuid>,
    pub again: bool,
    pub kind: String,
    pub content: String,
    pub quote: String,
    pub importance: i16,
}

#[derive(Deserialize)]
pub struct Dreamed {
    summary: String,
    joins: Vec<Join>,
    retires: Vec<Retire>,
    suggestions: Vec<suggestions::Idea>,
    tokens: i32,
}

#[derive(Deserialize)]
struct Join {
    targets: Vec<Uuid>,
    content: String,
}

#[derive(Deserialize)]
struct Retire {
    target: Uuid,
    newer: Option<Uuid>,
}

pub async fn waiting(_: Worker, State(app): State<App>) -> Result<Json<Vec<Value>>, Error> {
    let rows = sqlx::query("SELECT id, kind FROM app.memory_work()").fetch_all(&app.pool).await?;
    let work = rows.iter().map(|row| Ok(json!({ "id": row.try_get::<Uuid, _>("id")?, "kind": row.try_get::<String, _>("kind")? })));
    Ok(Json(work.collect::<Result<_, sqlx::Error>>()?))
}

pub async fn taken(_: Worker, State(app): State<App>, Path(id): Path<Uuid>) -> Result<StatusCode, Error> {
    let (mut tx, _) = open(&app, id).await?;
    sqlx::query("UPDATE episodes SET state = 'working', taken_at = now() WHERE id = $1 AND state <> 'done'").bind(id).execute(&mut *tx).await?;
    tx.commit().await?;
    Ok(StatusCode::NO_CONTENT)
}

pub async fn failed(_: Worker, State(app): State<App>, Path(id): Path<Uuid>) -> Result<StatusCode, Error> {
    let (mut tx, _) = open(&app, id).await?;
    sqlx::query(
        "UPDATE episodes SET state = 'failed', attempts = attempts + 1, retry_at = CASE
           WHEN kind = 'forget' THEN now() + interval '5 minutes'
           WHEN attempts + 1 < $2 THEN now() + interval '30 minutes' * power(2, attempts) END
         WHERE id = $1 AND state <> 'done'",
    )
    .bind(id)
    .bind(MOST_ATTEMPTS)
    .execute(&mut *tx)
    .await?;
    tx.commit().await?;
    Ok(StatusCode::NO_CONTENT)
}

pub async fn read(_: Worker, State(app): State<App>, Path(id): Path<Uuid>) -> Result<Json<Value>, Error> {
    let (mut tx, user) = open(&app, id).await?;
    let kind: String = sqlx::query_scalar("UPDATE episodes SET read_at = clock_timestamp() WHERE id = $1 RETURNING kind").bind(id).fetch_one(&mut *tx).await?;
    if kind == "forget" {
        let work = forgetting::read(&mut tx, id).await?;
        tx.commit().await?;
        return Ok(Json(work));
    }
    if forgetting::is_open(&mut tx).await? {
        return Err(Error::StillRunning);
    }
    let mut work: Value = sqlx::query_scalar(
        "SELECT jsonb_build_object('kind', kind, 'title', title, 'said', said,
           'memories', (SELECT coalesce(jsonb_agg(line), '[]') FROM (SELECT jsonb_build_object('id', id, 'kind', kind, 'content', content, 'times', times,
              'said_by', said_by, 'day', to_char(updated_at AT TIME ZONE 'Asia/Kolkata', 'YYYY-MM-DD')) AS line
              FROM memories WHERE state = 'active' ORDER BY importance DESC, updated_at DESC LIMIT 100) AS known),
           'episodes', (SELECT coalesce(jsonb_agg(line), '[]') FROM (SELECT jsonb_build_object('kind', kind, 'title', title, 'summary', summary,
              'day', to_char(at AT TIME ZONE 'Asia/Kolkata', 'YYYY-MM-DD')) AS line
              FROM episodes WHERE state = 'done' AND kind IN ('call', 'job') AND at > now() - interval '14 days' ORDER BY at DESC LIMIT 30) AS newest),
           'suggested', (SELECT coalesce(jsonb_agg(line), '[]') FROM (SELECT title || CASE state WHEN 'started' THEN ' (the user started it)' ELSE '' END AS line
              FROM suggestions ORDER BY at DESC LIMIT 15) AS before))
         FROM episodes WHERE id = $1",
    )
    .bind(id)
    .fetch_one(&mut *tx)
    .await?;
    tx.commit().await?;
    if kind == "dream" {
        work["apps"] = json!(app.composio.connected(user.id).await.unwrap_or_default());
    }
    Ok(Json(work))
}

pub async fn learned(_: Worker, State(app): State<App>, Path(id): Path<Uuid>, Json(news): Json<Learned>) -> Result<StatusCode, Error> {
    let (mut tx, _) = open(&app, id).await?;
    let Some(said) = still_open(&mut tx, id).await? else {
        return Ok(StatusCode::NO_CONTENT);
    };
    let (mut saved, mut refused) = (0, Vec::new());
    for change in &news.changes {
        let result = match check(change, &said) {
            Ok(who) => save(&mut tx, id, change, who).await?,
            Err(why) => Err(why),
        };
        match result {
            Ok(()) => saved += 1,
            Err(why) => refused.push(why),
        }
    }
    close(&mut tx, id, &news.summary, news.tokens).await?;
    audit::add(&mut tx, "learned", json!({ "saved": saved, "refused": refused, "tokens": news.tokens })).await?;
    tx.commit().await?;
    Ok(StatusCode::NO_CONTENT)
}

pub async fn dreamed(_: Worker, State(app): State<App>, Path(id): Path<Uuid>, Json(night): Json<Dreamed>) -> Result<StatusCode, Error> {
    let (mut tx, _) = open(&app, id).await?;
    if still_open(&mut tx, id).await?.is_none() {
        return Ok(StatusCode::NO_CONTENT);
    }
    let active: i64 = sqlx::query_scalar("SELECT count(*) FROM memories WHERE state = 'active'").fetch_one(&mut *tx).await?;
    let mut may_go = active / 2;
    let (mut joined, mut retired) = (0, 0);
    for join in &night.joins {
        if join.targets.len() as i64 <= may_go && self::join(&mut tx, join).await? {
            may_go -= join.targets.len() as i64;
            joined += 1;
        }
    }
    for old in &night.retires {
        if may_go > 0 && retire(&mut tx, old).await? {
            may_go -= 1;
            retired += 1;
        }
    }
    let ideas = suggestions::replace(&mut tx, &night.suggestions).await?;
    close(&mut tx, id, &night.summary, night.tokens).await?;
    audit::add(&mut tx, "dreamed", json!({ "joined": joined, "retired": retired, "suggestions": ideas, "tokens": night.tokens })).await?;
    tx.commit().await?;
    Ok(StatusCode::NO_CONTENT)
}

pub fn check(change: &Change, said: &[Said]) -> Result<&'static str, &'static str> {
    let quote = plain(&change.quote);
    let spoke = |who: &str| said.iter().any(|part| part.who == who && plain(&part.text).contains(&quote));
    if quote.chars().count() < 3 {
        return Err("no quote");
    }
    let who = ["user", "rox", "result"].into_iter().find(|who| spoke(who)).ok_or("the quote was never said")?;
    if change.again {
        return if change.target.is_some() { Ok(who) } else { Err("no memory to confirm") };
    }
    if !KINDS.contains(&change.kind.as_str()) || !(1..=5).contains(&change.importance) {
        return Err("unknown kind or importance");
    }
    allowed(&change.content)?;
    if who != "user" && change.kind != "outcome" {
        return Err("only the user can say this about themselves");
    }
    Ok(who)
}

pub fn allowed(content: &str) -> Result<(), &'static str> {
    if content.trim().is_empty() || content.chars().count() > LONGEST {
        return Err("empty or too long");
    }
    if is_secret(content) {
        return Err("secrets and permissions are never remembered");
    }
    Ok(())
}

fn is_secret(text: &str) -> bool {
    let small = text.to_lowercase();
    let mut numbers = small.split(|letter: char| !letter.is_numeric() && letter != ' ' && letter != '-');
    NEVER.iter().any(|word| small.contains(word)) || numbers.any(|part| part.chars().filter(|letter| letter.is_numeric()).count() >= 12)
}

pub fn without_secrets(summary: &str) -> String {
    let kept: String = summary.split_inclusive(['.', '!', '?', '।']).filter(|sentence| !is_secret(sentence)).collect();
    kept.trim().chars().take(LONGEST_SUMMARY).collect()
}

fn plain(text: &str) -> String {
    text.to_lowercase().chars().filter(|letter| letter.is_alphanumeric()).collect()
}

pub async fn open(app: &App, episode: Uuid) -> Result<(Transaction<'static, Postgres>, User), Error> {
    let id: Option<Uuid> = sqlx::query_scalar("SELECT app.episode_owner($1)").bind(episode).fetch_one(&app.pool).await?;
    let user = User { id: id.ok_or(Error::JobOver)?, guest: false };
    Ok((jobs::open(app, &user).await?, user))
}

async fn still_open(tx: &mut Transaction<'_, Postgres>, id: Uuid) -> Result<Option<Vec<Said>>, Error> {
    if forgetting::happened_since(tx, id).await? {
        return Err(Error::StillRunning);
    }
    let said: Option<Stored<Vec<Said>>> =
        sqlx::query_scalar("SELECT said FROM episodes WHERE id = $1 AND state <> 'done' FOR UPDATE").bind(id).fetch_optional(&mut **tx).await?;
    Ok(said.map(|said| said.0))
}

async fn close(tx: &mut Transaction<'_, Postgres>, id: Uuid, summary: &str, tokens: i32) -> Result<(), sqlx::Error> {
    sqlx::query("UPDATE episodes SET state = 'done', summary = $2, tokens = $3, said = '[]' WHERE id = $1").bind(id).bind(without_secrets(summary)).bind(tokens).execute(&mut **tx).await?;
    Ok(())
}

async fn save(tx: &mut Transaction<'_, Postgres>, episode: Uuid, change: &Change, who: &str) -> Result<Result<(), &'static str>, sqlx::Error> {
    if let Some(target) = change.target {
        let known: Option<String> = sqlx::query_scalar("SELECT said_by FROM memories WHERE id = $1 AND state = 'active'").bind(target).fetch_optional(&mut **tx).await?;
        let Some(said_by) = known else {
            return Ok(Err("the old memory is gone"));
        };
        if change.again {
            add_evidence(tx, target, episode, &change.quote).await?;
            sqlx::query("UPDATE memories SET times = times + 1, updated_at = now() WHERE id = $1").bind(target).execute(&mut **tx).await?;
            return Ok(Ok(()));
        }
        if said_by == "user" && who != "user" {
            return Ok(Err("only the user can correct what they said"));
        }
    }
    let new: Option<Uuid> = sqlx::query_scalar(
        "INSERT INTO memories (kind, content, said_by, importance) VALUES ($1, $2, $3, $4) ON CONFLICT DO NOTHING RETURNING id",
    )
    .bind(&change.kind)
    .bind(change.content.trim())
    .bind(who)
    .bind(change.importance)
    .fetch_optional(&mut **tx)
    .await?;
    let Some(new) = new else {
        return Ok(Err("already known"));
    };
    add_evidence(tx, new, episode, &change.quote).await?;
    if let Some(target) = change.target {
        replace(tx, &[target], new).await?;
    }
    Ok(Ok(()))
}

async fn add_evidence(tx: &mut Transaction<'_, Postgres>, memory: Uuid, episode: Uuid, quote: &str) -> Result<(), sqlx::Error> {
    sqlx::query("INSERT INTO evidence (memory_id, episode_id, quote) VALUES ($1, $2, $3) ON CONFLICT DO NOTHING")
        .bind(memory)
        .bind(episode)
        .bind(quote.trim().chars().take(LONGEST).collect::<String>())
        .execute(&mut **tx)
        .await?;
    Ok(())
}

async fn replace(tx: &mut Transaction<'_, Postgres>, old: &[Uuid], new: Uuid) -> Result<(), sqlx::Error> {
    sqlx::query("UPDATE memories SET state = 'replaced', replaced_by = $2, updated_at = now() WHERE id = ANY($1)").bind(old).bind(new).execute(&mut **tx).await?;
    Ok(())
}

async fn join(tx: &mut Transaction<'_, Postgres>, join: &Join) -> Result<bool, sqlx::Error> {
    let targets: Vec<Uuid> = join.targets.iter().copied().collect::<HashSet<_>>().into_iter().collect();
    if targets.len() < 2 || allowed(&join.content).is_err() {
        return Ok(false);
    }
    let same: i64 = sqlx::query_scalar("SELECT count(*) FROM memories WHERE id = ANY($1) AND state = 'active'").bind(&targets).fetch_one(&mut **tx).await?;
    let kinds: i64 = sqlx::query_scalar("SELECT count(DISTINCT kind) FROM memories WHERE id = ANY($1)").bind(&targets).fetch_one(&mut **tx).await?;
    if same != targets.len() as i64 || kinds != 1 {
        return Ok(false);
    }
    let new = Uuid::new_v4();
    sqlx::query("UPDATE memories SET state = 'replaced', updated_at = now() WHERE id = ANY($1)").bind(&targets).execute(&mut **tx).await?;
    let added = sqlx::query(
        "INSERT INTO memories (id, kind, content, said_by, importance, times)
         SELECT $1, min(kind), $2, CASE WHEN bool_and(said_by = 'user') THEN 'user' ELSE 'result' END, max(importance), sum(times)::int
         FROM memories WHERE id = ANY($3) ON CONFLICT DO NOTHING",
    )
    .bind(new)
    .bind(join.content.trim())
    .bind(&targets)
    .execute(&mut **tx)
    .await?;
    if added.rows_affected() == 0 {
        sqlx::query("UPDATE memories SET state = 'active' WHERE id = ANY($1)").bind(&targets).execute(&mut **tx).await?;
        return Ok(false);
    }
    sqlx::query("INSERT INTO evidence (memory_id, episode_id, quote) SELECT $1, episode_id, min(quote) FROM evidence WHERE memory_id = ANY($2) GROUP BY episode_id")
        .bind(new)
        .bind(&targets)
        .execute(&mut **tx)
        .await?;
    replace(tx, &targets, new).await?;
    Ok(true)
}

async fn retire(tx: &mut Transaction<'_, Postgres>, old: &Retire) -> Result<bool, sqlx::Error> {
    let done = sqlx::query(
        "UPDATE memories SET state = 'retired', replaced_by = $2, updated_at = now() WHERE id = $1 AND state = 'active'
         AND (($2 IS NULL AND kind IN ('goal', 'outcome'))
           OR EXISTS (SELECT 1 FROM memories newer WHERE newer.id = $2 AND newer.state = 'active' AND newer.created_at > memories.created_at
             AND (newer.said_by = 'user' OR memories.said_by <> 'user')))",
    )
    .bind(old.target)
    .bind(old.newer)
    .execute(&mut **tx)
    .await?;
    Ok(done.rows_affected() == 1)
}
