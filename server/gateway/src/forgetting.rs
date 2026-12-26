//! Forgetting one thing for good. The memory, its older versions and the suggestions made from it go at once. Summaries, quotes and other
//! texts are hidden until the worker has looked through them, and nothing new is learned in that time, so an old episode cannot bring it
//! back. The worker can only take words away. The voice server cleans the conversation and says when that is done. The audit log and the
//! jobs stay: they say what happened, and the agents never learn from them.

use std::collections::HashMap;
use std::time::Duration;

use axum::Json;
use axum::extract::{Path, State};
use axum::http::StatusCode;
use serde::Deserialize;
use serde_json::{Value, json};
use sqlx::{Postgres, Transaction, types::Json as Stored};
use uuid::Uuid;

use crate::{audit, error::Error, jobs, learning, memory::Said, routes::App, user::User, work::Worker};

const LONGEST_WAIT: Duration = Duration::from_secs(20);

#[derive(Deserialize)]
pub struct Cleaned {
    texts: HashMap<String, String>,
}

#[derive(Deserialize)]
pub struct Until {
    until: f64,
}

pub async fn forget(State(app): State<App>, user: User, Path(id): Path<Uuid>) -> Result<StatusCode, Error> {
    let mut tx = jobs::open(&app, &user).await?;
    let versions: Vec<Uuid> = sqlx::query_scalar(
        "WITH RECURSIVE chain AS (SELECT id FROM memories WHERE id = $1 UNION SELECT m.id FROM memories m JOIN chain ON m.replaced_by = chain.id)
         SELECT id FROM chain",
    )
    .bind(id)
    .fetch_all(&mut *tx)
    .await?;
    if versions.is_empty() {
        return Ok(StatusCode::NO_CONTENT);
    }
    sqlx::query("DELETE FROM suggestions WHERE sources && $1").bind(&versions).execute(&mut *tx).await?;
    let gone: Vec<String> = sqlx::query_scalar("DELETE FROM memories WHERE id = ANY($1) RETURNING content").bind(&versions).fetch_all(&mut *tx).await?;
    let said: Vec<Said> = gone.into_iter().map(|text| Said { who: "user".into(), text }).collect();
    sqlx::query("INSERT INTO episodes (kind, key, said, at) VALUES ('forget', $1, $2, clock_timestamp())")
        .bind(format!("forget:{id}"))
        .bind(Stored(said))
        .execute(&mut *tx)
        .await?;
    audit::add(&mut tx, "forgot", json!({})).await?;
    tx.commit().await?;
    tokio::spawn(clean_conversation(app, user.id));
    Ok(StatusCode::NO_CONTENT)
}

async fn clean_conversation(app: App, user: Uuid) {
    let wish = reqwest::Client::new().post(format!("{}/forget", app.voice_url)).timeout(LONGEST_WAIT).json(&json!({ "user_id": user }));
    if let Err(error) = wish.send().await.and_then(reqwest::Response::error_for_status) {
        tracing::warn!(%user, %error, "the conversation is cleaned when the next call starts");
    }
}

pub async fn conversation_clean(_: Worker, State(app): State<App>, user: User, Json(done): Json<Until>) -> Result<StatusCode, Error> {
    let mut tx = jobs::open(&app, &user).await?;
    sqlx::query("UPDATE episodes SET conversation_clean = true WHERE kind = 'forget' AND at <= to_timestamp($1 / 1000)").bind(done.until).execute(&mut *tx).await?;
    tx.commit().await?;
    Ok(StatusCode::NO_CONTENT)
}

pub async fn is_open(tx: &mut Transaction<'_, Postgres>) -> Result<bool, sqlx::Error> {
    sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM episodes WHERE kind = 'forget' AND state <> 'done')").fetch_one(&mut **tx).await
}

pub async fn not_yet_clean(tx: &mut Transaction<'_, Postgres>) -> Result<Option<f64>, sqlx::Error> {
    sqlx::query_scalar("SELECT ceil(extract(epoch FROM max(at)) * 1000)::float8 FROM episodes WHERE kind = 'forget' AND NOT conversation_clean").fetch_one(&mut **tx).await
}

pub async fn happened_since(tx: &mut Transaction<'_, Postgres>, episode: Uuid) -> Result<bool, sqlx::Error> {
    sqlx::query_scalar(
        "SELECT EXISTS (SELECT 1 FROM episodes f JOIN episodes e ON e.id = $1
         WHERE f.kind = 'forget' AND (f.state <> 'done' OR f.at > coalesce(e.read_at, '-infinity')))",
    )
    .bind(episode)
    .fetch_one(&mut **tx)
    .await
}

pub async fn look_again(tx: &mut Transaction<'_, Postgres>, began: f64) -> Result<(), sqlx::Error> {
    sqlx::query("UPDATE episodes SET state = 'waiting', read_at = NULL WHERE kind = 'forget' AND said <> '[]' AND at > to_timestamp($1 / 1000)")
        .bind(began)
        .execute(&mut **tx)
        .await?;
    Ok(())
}

pub async fn read(tx: &mut Transaction<'_, Postgres>, id: Uuid) -> Result<Value, sqlx::Error> {
    let forgotten: Stored<Vec<Said>> = sqlx::query_scalar("SELECT said FROM episodes WHERE id = $1").bind(id).fetch_one(&mut **tx).await?;
    let forgotten: Vec<String> = forgotten.0.into_iter().map(|part| part.text).collect();
    Ok(json!({ "kind": "forget", "forgotten": forgotten, "texts": texts(tx).await? }))
}

async fn texts(tx: &mut Transaction<'_, Postgres>) -> Result<HashMap<String, String>, sqlx::Error> {
    let found: Vec<(String, String)> = sqlx::query_as(
        "SELECT 'summary:' || id, summary FROM episodes WHERE kind <> 'forget' AND summary <> ''
         UNION ALL SELECT 'title:' || id, title FROM episodes WHERE kind = 'job' AND title <> ''
         UNION ALL SELECT 'said:' || id || ':' || (place - 1), part->>'text' FROM episodes, jsonb_array_elements(said) WITH ORDINALITY AS parts (part, place)
           WHERE kind <> 'forget' AND part->>'text' <> ''
         UNION ALL SELECT 'memory:' || id, content FROM memories
         UNION ALL SELECT 'quote:' || memory_id || ':' || episode_id, quote FROM evidence WHERE quote <> ''
         UNION ALL SELECT 'suggestion:' || id, concat_ws(' ', title || '.', task, why) FROM suggestions",
    )
    .fetch_all(&mut **tx)
    .await?;
    Ok(found.into_iter().collect())
}

pub async fn cleaned(_: Worker, State(app): State<App>, Path(id): Path<Uuid>, Json(news): Json<Cleaned>) -> Result<StatusCode, Error> {
    let (mut tx, _) = learning::open(&app, id).await?;
    let fresh: Option<bool> = sqlx::query_scalar("SELECT read_at IS NOT NULL FROM episodes WHERE id = $1 AND kind = 'forget' AND state <> 'done'").bind(id).fetch_optional(&mut *tx).await?;
    match fresh {
        None => return Ok(StatusCode::NO_CONTENT),
        Some(false) => return Err(Error::StillRunning),
        Some(true) => {}
    }
    let before = texts(&mut tx).await?;
    for (key, text) in &news.texts {
        let Some(old) = before.get(key) else { continue };
        if !only_takes_away(old, text) {
            return Err(Error::BadWish("a clean-up can only take words away"));
        }
        write(&mut tx, key, text).await?;
    }
    sqlx::query("UPDATE episodes SET state = 'done' WHERE id = $1").bind(id).execute(&mut *tx).await?;
    tx.commit().await?;
    Ok(StatusCode::NO_CONTENT)
}

async fn write(tx: &mut Transaction<'_, Postgres>, key: &str, text: &str) -> Result<(), sqlx::Error> {
    let mut parts = key.split(':');
    let (what, id, more) = (parts.next().unwrap_or_default(), parts.next().unwrap_or_default(), parts.next().unwrap_or_default());
    let change = match what {
        "summary" => "UPDATE episodes SET summary = $2 WHERE id = $1::uuid AND $3 = ''",
        "title" => "UPDATE episodes SET title = $2 WHERE id = $1::uuid AND $3 = ''",
        "said" => "UPDATE episodes SET said = jsonb_set(said, ARRAY[$3, 'text'], to_jsonb($2::text)) WHERE id = $1::uuid",
        "memory" => "DELETE FROM memories WHERE id = $1::uuid AND $2 IS NOT NULL AND $3 = ''",
        "quote" => "UPDATE evidence SET quote = $2 WHERE memory_id = $1::uuid AND episode_id = $3::uuid",
        _ => "DELETE FROM suggestions WHERE id = $1::uuid AND $2 IS NOT NULL AND $3 = ''",
    };
    sqlx::query(change).bind(id).bind(text).bind(more).execute(&mut **tx).await?;
    Ok(())
}

pub fn only_takes_away(old: &str, new: &str) -> bool {
    let mut rest = old.chars();
    new.chars().all(|letter| rest.any(|other| other == letter))
}
