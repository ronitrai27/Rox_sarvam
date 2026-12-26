//! The endpoints. To add one: write a handler that asks for a `User`, then add it to `router`.

use std::collections::HashSet;
use std::sync::{Arc, Mutex};

use axum::extract::State;
use axum::http::{HeaderMap, HeaderValue, Method, header::{AUTHORIZATION, CONTENT_TYPE}};
use axum::routing::{delete, get, post};
use axum::{Json, Router};
use serde::Serialize;
use sqlx::PgPool;
use subtle::ConstantTimeEq;
use tower_http::cors::CorsLayer;
use uuid::Uuid;

use crate::{audit, calls, composio::Composio, computer, connections, db, error::Error, events, forgetting, jobs, learning, memory, news::News, sandbox::Sandboxes, settings, suggestions, token::TokenChecker, user::User, web::Web, work};

#[derive(Clone)]
pub struct App {
    pub tokens: Arc<TokenChecker>,
    pub web_url: String,
    pub voice_url: String,
    pub composio: Arc<Composio>,
    pub web: Arc<Web>,
    pub sandboxes: Arc<Sandboxes>,
    pub pool: PgPool,
    pub news: Arc<News>,
    pub worker_key: String,
    pub running: Arc<Mutex<HashSet<(Uuid, String)>>>,
}

impl App {
    pub fn is_worker(&self, headers: &HeaderMap) -> bool {
        headers.get("x-worker-key").is_some_and(|key| key.as_bytes().ct_eq(self.worker_key.as_bytes()).into())
    }
}

pub fn router(app: App, web_origin: HeaderValue) -> Router {
    let cors = CorsLayer::new()
        .allow_origin(web_origin)
        .allow_methods([Method::GET, Method::POST, Method::PUT, Method::DELETE])
        .allow_headers([AUTHORIZATION, CONTENT_TYPE]);

    Router::new()
        .route("/health", get(|| async { "ok" }))
        .route("/v1/me", get(me))
        .route("/v1/audit", get(audit::list))
        .route("/v1/audit.csv", get(audit::export))
        .route("/v1/settings", get(settings::read).put(settings::save))
        .route("/v1/memory", get(memory::show))
        .route("/v1/memory/{id}", delete(forgetting::forget))
        .route("/v1/memory/retry", post(memory::retry))
        .route("/v1/dreams", post(memory::dream))
        .route("/v1/suggestions", get(suggestions::list))
        .route("/v1/suggestions/{id}/start", post(suggestions::start))
        .route("/v1/calls", post(calls::start))
        .route("/v1/connections", get(connections::list))
        .route("/v1/connections/{app}", post(connections::connect).delete(connections::disconnect))
        .route("/v1/events", get(events::stream))
        .route("/v1/jobs", post(jobs::start))
        .route("/v1/jobs/{job}/answers", post(jobs::answer))
        .route("/v1/jobs/{job}/changes", post(jobs::change))
        .route("/v1/jobs/{job}/stop", post(jobs::stop))
        .route("/v1/jobs/{job}/rating", post(jobs::rate))
        .route("/v1/jobs/{job}/told", post(jobs::told))
        .route("/v1/jobs/{job}/computer", get(computer::view))
        .route("/internal/talks", post(memory::keep))
        .route("/internal/recall", post(memory::recall))
        .route("/internal/episodes", get(learning::waiting))
        .route("/internal/episodes/{id}", get(learning::read))
        .route("/internal/episodes/{id}/taken", post(learning::taken))
        .route("/internal/episodes/{id}/learned", post(learning::learned))
        .route("/internal/episodes/{id}/dreamed", post(learning::dreamed))
        .route("/internal/episodes/{id}/cleaned", post(forgetting::cleaned))
        .route("/internal/forgotten", post(forgetting::conversation_clean))
        .route("/internal/episodes/{id}/failed", post(learning::failed))
        .route("/internal/orders", get(work::orders))
        .route("/internal/orders/{id}/sent", post(work::order_sent))
        .route("/internal/jobs/{job}", get(work::read))
        .route("/internal/jobs/{job}/steps", post(work::step))
        .route("/internal/jobs/{job}/tools", post(work::tool))
        .route("/internal/jobs/{job}/picture", get(computer::picture))
        .layer(cors)
        .with_state(app)
}

#[derive(Serialize)]
struct Me {
    id: Uuid,
    name: String,
    guest: bool,
}

async fn me(State(app): State<App>, user: User) -> Result<Json<Me>, Error> {
    let mut tx = db::as_user(&app.pool, &user).await?;
    let name = sqlx::query_scalar("SELECT name FROM users").fetch_one(&mut *tx).await?;
    Ok(Json(Me { id: user.id, name, guest: user.guest }))
}
