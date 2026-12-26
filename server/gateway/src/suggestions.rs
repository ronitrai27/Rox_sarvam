//! What ROX offers to do next. A dream makes them, and one tap turns a suggestion into a job. That job may look and draft, never send.

use axum::Json;
use axum::extract::{Path, State};
use axum::http::StatusCode;
use serde::Deserialize;
use serde_json::Value;
use sqlx::{Postgres, Row, Transaction};
use uuid::Uuid;

use crate::{db, error::Error, forgetting, jobs, routes::App, tools, user::User};

const MOST: usize = 5;
const LONGEST_TITLE: usize = 60;
const LONGEST: usize = 1500;

#[derive(Deserialize)]
pub struct Idea {
    title: String,
    task: String,
    why: String,
    apps: Vec<String>,
    sources: Vec<Uuid>,
}

impl Idea {
    pub fn is_good(&self) -> bool {
        let fits = |text: &str, most| !text.trim().is_empty() && text.chars().count() <= most;
        fits(&self.title, LONGEST_TITLE) && fits(&self.task, LONGEST) && fits(&self.why, LONGEST) && !self.apps.is_empty() && self.apps.iter().all(|app| tools::is_app(app))
    }
}

pub async fn list(State(app): State<App>, user: User) -> Result<Json<Vec<Value>>, Error> {
    let mut tx = db::as_user(&app.pool, &user).await?;
    let cleaning = forgetting::is_open(&mut tx).await?;
    let open = sqlx::query_scalar(
        "SELECT jsonb_build_object('id', id, 'title', title, 'task', task, 'why', why) FROM suggestions WHERE state = 'open' AND NOT $1 ORDER BY id",
    )
    .bind(cleaning)
    .fetch_all(&mut *tx)
    .await?;
    Ok(Json(open))
}

pub async fn start(State(app): State<App>, user: User, Path(id): Path<Uuid>) -> Result<StatusCode, Error> {
    let mut tx = jobs::open(&app, &user).await?;
    if forgetting::is_open(&mut tx).await? {
        return Err(Error::JobOver);
    }
    let idea = sqlx::query("UPDATE suggestions SET state = 'started' WHERE id = $1 AND state = 'open' RETURNING title, task, apps")
        .bind(id)
        .fetch_optional(&mut *tx)
        .await?
        .ok_or(Error::JobOver)?;
    let wish = jobs::Wish { id, title: idea.try_get("title")?, task: idea.try_get("task")?, apps: idea.try_get("apps")?, may_send: false };
    jobs::create(&mut tx, &wish).await?;
    tx.commit().await?;
    Ok(StatusCode::ACCEPTED)
}

pub async fn replace(tx: &mut Transaction<'_, Postgres>, ideas: &[Idea]) -> Result<usize, sqlx::Error> {
    let good: Vec<_> = ideas.iter().filter(|idea| idea.is_good()).take(MOST).collect();
    if good.is_empty() {
        return Ok(0);
    }
    sqlx::query("UPDATE suggestions SET state = 'old' WHERE state = 'open'").execute(&mut **tx).await?;
    for idea in &good {
        sqlx::query("INSERT INTO suggestions (title, task, why, apps, sources) VALUES ($1, $2, $3, $4, $5)")
            .bind(idea.title.trim())
            .bind(idea.task.trim())
            .bind(idea.why.trim())
            .bind(&idea.apps)
            .bind(&idea.sources)
            .execute(&mut **tx)
            .await?;
    }
    Ok(good.len())
}
