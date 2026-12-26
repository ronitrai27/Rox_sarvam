//! What a user can do with a job: start it, answer its question, change it, stop it, say if it was good, and note that ROX told
//! them about it.

use axum::Json;
use axum::extract::{Path, State};
use axum::http::StatusCode;
use serde::Deserialize;
use serde_json::{Value, json};
use sqlx::{Postgres, Transaction};
use uuid::Uuid;

use crate::{computer, db, error::Error, events, routes::App, tools, user::User};

const MAX_ACTIVE: i64 = 3;
const TOKENS: i32 = 150_000;
const GUEST_TOKENS: i32 = 60_000;
const ACTIVE: &str = "state IN ('queued', 'running', 'waiting')";

#[derive(Deserialize)]
pub struct Wish {
    pub id: Uuid,
    pub title: String,
    pub task: String,
    pub apps: Vec<String>,
    pub may_send: bool,
}

#[derive(Deserialize)]
pub struct Answer {
    call: String,
    yes: bool,
}

#[derive(Deserialize)]
pub struct Change {
    text: String,
}

#[derive(Deserialize)]
pub struct Opinion {
    liked: Option<bool>,
}

pub async fn start(State(app): State<App>, user: User, Json(wish): Json<Wish>) -> Result<StatusCode, Error> {
    let mut tx = open(&app, &user).await?;
    create(&mut tx, &wish).await?;
    tx.commit().await?;
    tracing::info!(user = %user.id, job = %wish.id, "job started");
    Ok(StatusCode::ACCEPTED)
}

pub async fn create(tx: &mut Transaction<'_, Postgres>, wish: &Wish) -> Result<(), Error> {
    let (title, task) = (wish.title.trim(), wish.task.trim());
    if title.is_empty() || task.is_empty() || title.len() > 300 || task.len() > 8000 {
        return Err(Error::BadWish("a job needs a short title and a task"));
    }
    if wish.apps.is_empty() || !wish.apps.iter().all(|name| tools::is_app(name)) {
        return Err(Error::BadWish("a job needs at least one app ROX knows"));
    }

    let active: i64 = sqlx::query_scalar(&format!("SELECT count(*) FROM jobs WHERE id <> $1 AND {ACTIVE}"))
        .bind(wish.id)
        .fetch_one(&mut **tx)
        .await?;
    if active >= MAX_ACTIVE {
        return Err(Error::Refused("three jobs are already running"));
    }
    let guest: bool = sqlx::query_scalar("SELECT email IS NULL FROM users").fetch_one(&mut **tx).await?;
    let limit = if guest { GUEST_TOKENS } else { TOKENS };
    let new = sqlx::query(
        "INSERT INTO jobs (id, title, task, apps, may_send, token_limit) VALUES ($1, $2, $3, $4, $5, $6) ON CONFLICT DO NOTHING",
    )
    .bind(wish.id)
    .bind(title)
    .bind(task)
    .bind(&wish.apps)
    .bind(wish.may_send)
    .bind(limit)
    .execute(&mut **tx)
    .await?;
    if new.rows_affected() == 1 {
        let data = json!({ "title": title, "task": task, "apps": wish.apps, "token_limit": limit });
        events::add(tx, wish.id, "queued", "queued", data).await?;
        order(tx, wish.id, "start").await?;
    }
    Ok(())
}

pub async fn answer(State(app): State<App>, user: User, Path(job): Path<Uuid>, Json(answer): Json<Answer>) -> Result<StatusCode, Error> {
    let mut tx = open(&app, &user).await?;
    if !decide(&mut tx, job, &answer.call, answer.yes, "").await? {
        return Err(Error::Refused("this question is no longer open"));
    }
    tx.commit().await?;
    Ok(StatusCode::NO_CONTENT)
}

pub async fn change(State(app): State<App>, user: User, Path(job): Path<Uuid>, Json(change): Json<Change>) -> Result<StatusCode, Error> {
    let text = change.text.trim();
    if text.is_empty() || text.len() > 4000 {
        return Err(Error::BadWish("say what to change"));
    }
    let mut tx = open(&app, &user).await?;
    still_active(&mut tx, job).await?;
    let asking: Vec<String> = sqlx::query_scalar("SELECT call FROM tool_calls WHERE job_id = $1 AND state = 'asking'")
        .bind(job)
        .fetch_all(&mut *tx)
        .await?;
    for call in &asking {
        decide(&mut tx, job, call, false, text).await?;
    }
    if asking.is_empty() {
        events::add(&mut tx, job, &format!("changed:{}", Uuid::new_v4()), "changed", json!({ "text": text })).await?;
    }
    tx.commit().await?;
    Ok(StatusCode::NO_CONTENT)
}

pub async fn stop(State(app): State<App>, user: User, Path(job): Path<Uuid>) -> Result<StatusCode, Error> {
    let mut tx = open(&app, &user).await?;
    still_active(&mut tx, job).await?;
    sqlx::query("UPDATE jobs SET state = 'stopped' WHERE id = $1").bind(job).execute(&mut *tx).await?;
    sqlx::query("UPDATE tool_calls SET state = 'refused' WHERE job_id = $1 AND state IN ('asking', 'approved')")
        .bind(job)
        .execute(&mut *tx)
        .await?;
    events::add(&mut tx, job, "stopped", "stopped", json!({})).await?;
    order(&mut tx, job, "stop").await?;
    tx.commit().await?;
    computer::close(&app, user.id, job);
    Ok(StatusCode::NO_CONTENT)
}

pub async fn rate(State(app): State<App>, user: User, Path(job): Path<Uuid>, Json(opinion): Json<Opinion>) -> Result<StatusCode, Error> {
    let mut tx = open(&app, &user).await?;
    let known = sqlx::query("UPDATE jobs SET liked = $2 WHERE id = $1").bind(job).bind(opinion.liked).execute(&mut *tx).await?;
    if known.rows_affected() == 0 {
        return Err(Error::JobOver);
    }
    events::add(&mut tx, job, &format!("rated:{}", Uuid::new_v4()), "rated", json!({ "liked": opinion.liked })).await?;
    tx.commit().await?;
    Ok(StatusCode::NO_CONTENT)
}

pub async fn told(State(app): State<App>, user: User, Path(job): Path<Uuid>, Json(news): Json<Value>) -> Result<StatusCode, Error> {
    let mut tx = open(&app, &user).await?;
    if db::owns(&mut tx, job).await? {
        let about = news["about"].as_str().unwrap_or_default();
        events::add(&mut tx, job, &format!("told:{about}"), "told", json!({ "about": about })).await?;
        tx.commit().await?;
    }
    Ok(StatusCode::NO_CONTENT)
}

pub async fn open(app: &App, user: &User) -> Result<Transaction<'static, Postgres>, sqlx::Error> {
    let mut tx = db::as_user(&app.pool, user).await?;
    events::one_at_a_time(&mut tx, user.id).await?;
    Ok(tx)
}

pub async fn still_active(tx: &mut Transaction<'_, Postgres>, job: Uuid) -> Result<(), Error> {
    let active: Option<bool> = sqlx::query_scalar(&format!("SELECT {ACTIVE} FROM jobs WHERE id = $1"))
        .bind(job)
        .fetch_optional(&mut **tx)
        .await?;
    if active == Some(true) { Ok(()) } else { Err(Error::JobOver) }
}

async fn decide(tx: &mut Transaction<'_, Postgres>, job: Uuid, call: &str, yes: bool, wish: &str) -> Result<bool, sqlx::Error> {
    let state = if yes { "approved" } else { "refused" };
    let open = sqlx::query("UPDATE tool_calls SET state = $3, result = $4 WHERE job_id = $1 AND call = $2 AND state = 'asking'")
        .bind(job)
        .bind(call)
        .bind(state)
        .bind(wish)
        .execute(&mut **tx)
        .await?;
    if open.rows_affected() == 0 {
        return Ok(false);
    }
    sqlx::query(
        "UPDATE jobs SET state = 'running' WHERE id = $1 AND state = 'waiting'
         AND NOT EXISTS (SELECT 1 FROM tool_calls WHERE job_id = $1 AND state = 'asking')",
    )
    .bind(job)
    .execute(&mut **tx)
    .await?;
    events::add(tx, job, &format!("answered:{call}"), "answered", json!({ "call": call, "yes": yes, "change": wish })).await?;
    order(tx, job, "answered").await?;
    Ok(true)
}

async fn order(tx: &mut Transaction<'_, Postgres>, job: Uuid, kind: &str) -> Result<(), sqlx::Error> {
    sqlx::query("INSERT INTO orders (job_id, kind) VALUES ($1, $2)").bind(job).bind(kind).execute(&mut **tx).await?;
    Ok(())
}
