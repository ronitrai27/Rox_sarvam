//! ROX's own computer: every job that needs one gets its own, with a browser. It starts with the first step, and is deleted when the
//! job ends. A button that sends something is only pressed after a yes, and only if the form still holds what the user saw.

use axum::Json;
use axum::extract::{Path, State};
use axum::http::header::CONTENT_TYPE;
use axum::response::IntoResponse;
use serde_json::{Value, json};
use sqlx::Row;
use uuid::Uuid;

use crate::composio::Failure;
use crate::sandbox::{Computer, failure};
use crate::{db, error::Error, jobs, routes::App, user::User, work};

pub const APP: &str = "computer";
const GONE: &str = "The computer was switched off. Start again with computer_open";

pub async fn run(app: &App, user: &User, job: Uuid, tool: &str, args: &Value, seen: Option<Value>) -> Result<String, Failure> {
    let computer = match awake(app, user, job).await? {
        Some(computer) => computer,
        None if tool == "computer_open" => start(app, user, job).await?,
        None => return Err(failure(GONE)),
    };
    let mut wish = args.clone();
    wish["do"] = tool.trim_start_matches("computer_").into();
    if let Some(seen) = seen {
        wish["expect"] = seen;
    }
    let answer = app.sandboxes.act(&computer, &wish).await?;
    let text = answer["text"].as_str().or(answer["error"].as_str()).unwrap_or("The computer gave no answer");
    if answer["failed"] == true || answer["error"].is_string() {
        return Err(failure(text.trim_start_matches("FAILED: ")));
    }
    Ok(text.into())
}

pub async fn about_to_send(app: &App, user: &User, job: Uuid, args: &Value) -> Result<Value, Failure> {
    let computer = awake(app, user, job).await?.ok_or(failure(GONE))?;
    let answer = app.sandboxes.act(&computer, &json!({ "do": "ask", "item": args["item"] })).await?;
    match &answer["form"] {
        Value::Null => Err(failure(answer["error"].as_str().unwrap_or("This button could not be read").trim_start_matches("FAILED: "))),
        form => Ok(form.clone()),
    }
}

pub fn close(app: &App, user: Uuid, job: Uuid) {
    let app = app.clone();
    tokio::spawn(async move {
        let user = User { id: user, guest: false };
        let Ok(Some(computer)) = find(&app, &user, job).await else { return };
        match app.sandboxes.kill(&computer.sandbox).await {
            Ok(()) => drop(forget(&app, &user, job).await),
            Err(error) => tracing::error!(%error, %job, "a computer was not switched off, it will sleep"),
        }
    });
}

pub async fn view(State(app): State<App>, user: User, Path(job): Path<Uuid>) -> Result<Json<Value>, Error> {
    let computer = awake(&app, &user, job).await.ok().flatten().ok_or(Error::JobOver)?;
    Ok(Json(json!({ "url": app.sandboxes.live_view(&computer) })))
}

pub async fn picture(_: work::Worker, State(app): State<App>, Path(job): Path<Uuid>) -> Result<impl IntoResponse, Error> {
    let user = work::owner(&app, job).await?;
    let computer = find(&app, &user, job).await?.ok_or(Error::JobOver)?;
    let picture = app.sandboxes.picture(&computer).await.map_err(Error::ComputerDown)?;
    Ok(([(CONTENT_TYPE, "image/jpeg")], picture))
}

async fn awake(app: &App, user: &User, job: Uuid) -> Result<Option<Computer>, Failure> {
    let Some(computer) = find(app, user, job).await.map_err(broken)? else { return Ok(None) };
    if app.sandboxes.wake(&computer).await.map_err(|_| failure("The computer could not be reached"))? {
        return Ok(Some(computer));
    }
    forget(app, user, job).await.map_err(broken)?;
    Ok(None)
}

async fn start(app: &App, user: &User, job: Uuid) -> Result<Computer, Failure> {
    let look = Uuid::new_v4().simple().to_string()[..8].to_string();
    let computer = app.sandboxes.create(Uuid::new_v4().simple().to_string(), look).await?;
    if let Err(error) = remember(app, user, job, &computer).await {
        let _ = app.sandboxes.kill(&computer.sandbox).await;
        return Err(match error {
            Error::JobOver => failure("This job is over"),
            _ => failure("The computer could not be started"),
        });
    }
    Ok(computer)
}

async fn find(app: &App, user: &User, job: Uuid) -> Result<Option<Computer>, sqlx::Error> {
    let mut tx = db::as_user(&app.pool, user).await?;
    let row = sqlx::query("SELECT sandbox, key, look FROM computers WHERE job_id = $1").bind(job).fetch_optional(&mut *tx).await?;
    row.map(|row| Ok(Computer { sandbox: row.try_get("sandbox")?, key: row.try_get("key")?, look: row.try_get("look")? })).transpose()
}

async fn remember(app: &App, user: &User, job: Uuid, computer: &Computer) -> Result<(), Error> {
    let mut tx = jobs::open(app, user).await?;
    jobs::still_active(&mut tx, job).await?;
    sqlx::query("INSERT INTO computers (job_id, sandbox, key, look) VALUES ($1, $2, $3, $4)")
        .bind(job)
        .bind(&computer.sandbox)
        .bind(&computer.key)
        .bind(&computer.look)
        .execute(&mut *tx)
        .await?;
    Ok(tx.commit().await?)
}

async fn forget(app: &App, user: &User, job: Uuid) -> Result<(), sqlx::Error> {
    let mut tx = db::as_user(&app.pool, user).await?;
    sqlx::query("DELETE FROM computers WHERE job_id = $1").bind(job).execute(&mut *tx).await?;
    tx.commit().await
}

fn broken(error: sqlx::Error) -> Failure {
    tracing::error!(%error, "no computer");
    failure("The computer could not be reached")
}
