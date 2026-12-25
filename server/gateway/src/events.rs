//! The events table: every step of every job, only ever added to. The page and the voice server read it live over SSE.

use std::convert::Infallible;
use std::time::{Duration, Instant};

use axum::extract::{Query, State};
use axum::response::IntoResponse;
use axum::response::sse::{Event, KeepAlive, Sse};
use serde::Deserialize;
use serde_json::{Value, json};
use sqlx::{Postgres, Row, Transaction};
use tokio::sync::mpsc::{Sender, channel};
use tokio_stream::wrappers::ReceiverStream;
use uuid::Uuid;

use crate::{db, error::Error, news::wait_for, routes::App, user::User};

const PAGE: usize = 500;
const LOOK_AGAIN: Duration = Duration::from_secs(4);
const RECONNECT_AFTER: Duration = Duration::from_secs(9 * 60);

#[derive(Deserialize)]
pub struct Place {
    #[serde(default)]
    after: i64,
}

pub async fn one_at_a_time(tx: &mut Transaction<'_, Postgres>, user: Uuid) -> Result<(), sqlx::Error> {
    sqlx::query("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))").bind(user.to_string()).execute(&mut **tx).await?;
    Ok(())
}

pub async fn add(tx: &mut Transaction<'_, Postgres>, job: Uuid, key: &str, kind: &str, data: Value) -> Result<bool, sqlx::Error> {
    let added = sqlx::query("INSERT INTO events (job_id, key, kind, data) VALUES ($1, $2, $3, $4) ON CONFLICT DO NOTHING")
        .bind(job)
        .bind(key)
        .bind(kind)
        .bind(data)
        .execute(&mut **tx)
        .await?;
    Ok(added.rows_affected() == 1)
}

pub async fn stream(State(app): State<App>, user: User, Query(place): Query<Place>) -> impl IntoResponse {
    let (sender, receiver) = channel(64);
    tokio::spawn(async move {
        if let Err(error) = follow(app, user, place.after, sender).await {
            tracing::error!(%error, "a live stream stopped");
        }
    });
    Sse::new(ReceiverStream::new(receiver)).keep_alive(KeepAlive::default())
}

async fn follow(app: App, user: User, mut after: i64, page: Sender<Result<Event, Infallible>>) -> Result<(), Error> {
    let began = Instant::now();
    let name = user.id.to_string();
    let mut news = app.news.subscribe();
    let (mut awake, mut ready) = (None, false);

    while !page.is_closed() && began.elapsed() < RECONNECT_AFTER {
        let now_awake = app.news.worker_awake();
        if awake != Some(now_awake) {
            awake = Some(now_awake);
            tell(&page, "worker", json!({ "awake": now_awake })).await;
        }
        let new = since(&app, &user, after).await?;
        let more = new.len() == PAGE;
        for (id, event) in new {
            after = id;
            tell(&page, "step", event).await;
        }
        if more {
            continue;
        }
        if !ready {
            ready = true;
            tell(&page, "ready", json!({})).await;
        }
        wait_for(&name, &mut news, LOOK_AGAIN).await;
    }
    Ok(())
}

async fn tell(page: &Sender<Result<Event, Infallible>>, name: &str, data: Value) {
    let _ = page.send(Ok(Event::default().event(name).data(data.to_string()))).await;
}

async fn since(app: &App, user: &User, after: i64) -> Result<Vec<(i64, Value)>, sqlx::Error> {
    let mut tx = db::as_user(&app.pool, user).await?;
    let rows = sqlx::query(
        "SELECT id, jsonb_build_object('id', id, 'job', job_id, 'kind', kind, 'data', data, 'at', round(extract(epoch FROM at) * 1000)) AS event
         FROM events WHERE id > $1 AND job_id IN (SELECT id FROM jobs ORDER BY created_at DESC LIMIT 20)
         ORDER BY id LIMIT $2",
    )
    .bind(after)
    .bind(PAGE as i64)
    .fetch_all(&mut *tx)
    .await?;
    rows.iter().map(|row| Ok((row.try_get("id")?, row.try_get("event")?))).collect()
}
