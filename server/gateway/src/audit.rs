//! The audit log: everything the user and ROX did, newest first, in pages or as one CSV file. Lines are only ever added.

use axum::Json;
use axum::extract::{Query, State};
use axum::http::header::CONTENT_TYPE;
use axum::response::IntoResponse;
use serde::Deserialize;
use serde_json::{Value, json};
use sqlx::{Postgres, Row, Transaction};

use crate::{db, error::Error, routes::App, user::User};

const PAGE: i64 = 50;
const COLUMNS: &str = "Time (UTC),Who,Action,What,Task,App,Details";
const MATCHES: &str = "($1 = '' OR who = $1) AND ($2 = '' OR action = $2) AND ($3 = '' OR app = $3)
    AND ($4 = '' OR position(lower($4) IN lower(concat_ws(' ', what, task, app, data::text))) > 0)";

#[derive(Deserialize)]
#[serde(default)]
#[derive(Default)]
pub struct Filter {
    who: String,
    action: String,
    app: String,
    search: String,
    before: String,
}

pub async fn note(app: &App, user: &User, kind: &str, data: Value) -> Result<(), sqlx::Error> {
    let mut tx = db::as_user(&app.pool, user).await?;
    add(&mut tx, kind, data).await?;
    tx.commit().await
}

pub async fn add(tx: &mut Transaction<'_, Postgres>, kind: &str, data: Value) -> Result<(), sqlx::Error> {
    sqlx::query("INSERT INTO audit (kind, data) VALUES ($1, $2)").bind(kind).bind(data).execute(&mut **tx).await?;
    Ok(())
}

pub async fn list(State(app): State<App>, user: User, Query(filter): Query<Filter>) -> Result<Json<Value>, Error> {
    let mut tx = db::as_user(&app.pool, &user).await?;
    let mut lines: Vec<Value> = sqlx::query_scalar(&format!(
        "SELECT jsonb_build_object('id', id, 'at', round(extract(epoch FROM at) * 1000), 'who', who, 'action', action,
            'what', what, 'task', task, 'app', app, 'data', data)
         FROM audit_log WHERE {MATCHES} AND ($5 = '' OR (at, id) < (SELECT at, id FROM audit_log WHERE id = $5))
         ORDER BY at DESC, id DESC LIMIT $6"
    ))
    .bind(&filter.who)
    .bind(&filter.action)
    .bind(&filter.app)
    .bind(filter.search.trim())
    .bind(&filter.before)
    .bind(PAGE + 1)
    .fetch_all(&mut *tx)
    .await?;
    let more = lines.len() as i64 > PAGE;
    lines.truncate(PAGE as usize);
    Ok(Json(json!({ "lines": lines, "more": more })))
}

pub async fn export(State(app): State<App>, user: User, Query(filter): Query<Filter>) -> Result<impl IntoResponse, Error> {
    let mut tx = db::as_user(&app.pool, &user).await?;
    let rows = sqlx::query(&format!(
        "SELECT to_char(at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS') AS time, who, action, what, coalesce(task, '') AS task,
            coalesce(app, '') AS app, data::text AS details
         FROM audit_log WHERE {MATCHES} ORDER BY at DESC, id DESC"
    ))
    .bind(&filter.who)
    .bind(&filter.action)
    .bind(&filter.app)
    .bind(filter.search.trim())
    .fetch_all(&mut *tx)
    .await?;

    let mut file = format!("\u{feff}{COLUMNS}\r\n");
    for row in &rows {
        let cells = (0..row.len()).map(|place| row.try_get::<String, _>(place).map(|text| cell(&text))).collect::<Result<Vec<_>, _>>()?;
        file.push_str(&cells.join(","));
        file.push_str("\r\n");
    }
    add(&mut tx, "exported", json!({ "lines": rows.len() })).await?;
    tx.commit().await?;
    Ok(([(CONTENT_TYPE, "text/csv; charset=utf-8")], file))
}

pub fn cell(text: &str) -> String {
    let guard = if text.starts_with(['=', '+', '-', '@', '\t', '\r']) { "'" } else { "" };
    format!("\"{guard}{}\"", text.replace('"', "\"\""))
}
