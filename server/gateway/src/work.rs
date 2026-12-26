//! What the workers use: fetch orders, read a job, write down a step, run a tool. Only someone with the worker key gets in.

use std::time::Duration;

use axum::Json;
use axum::extract::{FromRequestParts, Path, State};
use axum::http::{StatusCode, request::Parts};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sqlx::Row;
use uuid::Uuid;

use crate::{computer, error::Error, events, jobs, memory, news::wait_for, routes::App, settings, tools, user::User};

const WAIT_FOR_ORDERS: Duration = Duration::from_secs(5);
pub const MAX_THOUGHTS: i64 = 24;

pub struct Worker;

impl FromRequestParts<App> for Worker {
    type Rejection = Error;

    async fn from_request_parts(parts: &mut Parts, app: &App) -> Result<Self, Error> {
        if app.is_worker(&parts.headers) { Ok(Worker) } else { Err(Error::Unauthorized) }
    }
}

#[derive(Serialize)]
pub struct Order {
    id: i64,
    job: Uuid,
    kind: String,
}

#[derive(Deserialize)]
pub struct Step {
    key: String,
    kind: String,
    data: Value,
}

pub async fn orders(_: Worker, State(app): State<App>) -> Result<Json<Vec<Order>>, Error> {
    app.news.worker_was_here();
    let mut news = app.news.subscribe();
    let mut found = waiting(&app).await?;
    if found.is_empty() {
        wait_for("orders", &mut news, WAIT_FOR_ORDERS).await;
        found = waiting(&app).await?;
    }
    app.news.worker_was_here();
    Ok(Json(found))
}

pub async fn order_sent(_: Worker, State(app): State<App>, Path(id): Path<i64>) -> Result<StatusCode, Error> {
    sqlx::query("SELECT app.order_sent($1)").bind(id).execute(&app.pool).await?;
    Ok(StatusCode::NO_CONTENT)
}

pub async fn read(_: Worker, State(app): State<App>, Path(job): Path<Uuid>) -> Result<Json<Value>, Error> {
    let user = owner(&app, job).await?;
    let mut tx = jobs::open(&app, &user).await?;
    jobs::still_active(&mut tx, job).await?;
    let task: String = sqlx::query_scalar("SELECT task FROM jobs WHERE id = $1").bind(job).fetch_one(&mut *tx).await?;
    let changes: Vec<Value> = sqlx::query_scalar(
        "SELECT jsonb_build_object('id', id::text, 'text', data->>'text') FROM events WHERE job_id = $1 AND kind = 'changed' ORDER BY id",
    )
    .bind(job)
    .fetch_all(&mut *tx)
    .await?;
    let tools = tools::offered(&mut tx, job).await?;
    let rules = settings::find(&mut tx).await?.rules();
    let known = memory::about(&mut tx, Some(&task)).await?;
    Ok(Json(json!({ "task": task, "changes": changes, "tools": tools, "rules": rules, "memory": known })))
}

pub async fn step(_: Worker, State(app): State<App>, Path(job): Path<Uuid>, Json(step): Json<Step>) -> Result<StatusCode, Error> {
    let user = owner(&app, job).await?;
    let mut tx = jobs::open(&app, &user).await?;
    jobs::still_active(&mut tx, job).await?;

    match step.kind.as_str() {
        "started" | "plan" | "retrying" | "thought" | "checked" | "compacted" | "failed" => {}
        "thinking" => inside_the_budget(&mut tx, job).await?,
        "done" => no_unread_change(&mut tx, job).await?,
        _ => return Err(Error::BadWish("unknown kind of step")),
    }
    if events::add(&mut tx, job, &step.key, &step.kind, step.data.clone()).await? {
        let tokens = |name: &str| step.data[name].as_i64().unwrap_or(0).max(0) as i32;
        let state = match step.kind.as_str() {
            "started" => Some("running"),
            "done" => Some("done"),
            "failed" => Some("failed"),
            _ => None,
        };
        sqlx::query("UPDATE jobs SET state = coalesce($2, state), tokens = tokens + $3 WHERE id = $1")
            .bind(job)
            .bind(state)
            .bind(if ["thought", "compacted"].contains(&step.kind.as_str()) { tokens("tokens_in") + tokens("tokens_out") } else { 0 })
            .execute(&mut *tx)
            .await?;
        if state == Some("done") || state == Some("failed") {
            memory::add_job(&mut tx, job).await?;
        }
    }
    tx.commit().await?;
    if step.kind == "done" || step.kind == "failed" {
        computer::close(&app, user.id, job);
    }
    Ok(StatusCode::NO_CONTENT)
}

pub async fn tool(_: Worker, State(app): State<App>, Path(job): Path<Uuid>, Json(call): Json<tools::Call>) -> Result<Json<tools::Outcome>, Error> {
    let user = owner(&app, job).await?;
    let running = tokio::spawn(tools::run(app, user, job, call));
    running.await.map_err(|_| Error::StillRunning)?.map(Json)
}

async fn waiting(app: &App) -> Result<Vec<Order>, sqlx::Error> {
    let rows = sqlx::query("SELECT id, job_id, kind FROM app.waiting_orders()").fetch_all(&app.pool).await?;
    rows.iter().map(|row| Ok(Order { id: row.try_get("id")?, job: row.try_get("job_id")?, kind: row.try_get("kind")? })).collect()
}

pub async fn owner(app: &App, job: Uuid) -> Result<User, Error> {
    let id: Option<Uuid> = sqlx::query_scalar("SELECT app.owner_of($1)").bind(job).fetch_one(&app.pool).await?;
    Ok(User { id: id.ok_or(Error::JobOver)?, guest: false })
}

async fn inside_the_budget(tx: &mut sqlx::Transaction<'_, sqlx::Postgres>, job: Uuid) -> Result<(), Error> {
    let row = sqlx::query(
        "SELECT tokens, token_limit, (SELECT count(*) FROM events WHERE job_id = $1 AND kind = 'thought') AS thoughts FROM jobs WHERE id = $1",
    )
    .bind(job)
    .fetch_one(&mut **tx)
    .await?;
    let (used, limit): (i32, i32) = (row.try_get("tokens")?, row.try_get("token_limit")?);
    if used >= limit {
        return Err(Error::OverBudget(format!("This job used its whole budget: {used} of {limit} tokens.")));
    }
    if row.try_get::<i64, _>("thoughts")? >= MAX_THOUGHTS {
        return Err(Error::OverBudget(format!("This job needed more than {MAX_THOUGHTS} rounds, which is the limit.")));
    }
    Ok(())
}

async fn no_unread_change(tx: &mut sqlx::Transaction<'_, sqlx::Postgres>, job: Uuid) -> Result<(), Error> {
    let unread: bool = sqlx::query_scalar(
        "SELECT coalesce(max(id) FILTER (WHERE kind = 'changed') > max(id) FILTER (WHERE kind = 'thinking'), false) FROM events WHERE job_id = $1",
    )
    .bind(job)
    .fetch_one(&mut **tx)
    .await?;
    if unread { Err(Error::Refused("the user changed the task")) } else { Ok(()) }
}
