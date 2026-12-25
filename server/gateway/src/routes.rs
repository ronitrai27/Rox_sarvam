//! The endpoints. To add one: write a handler that asks for a `User`, then add it to `router`.

use std::sync::Arc;

use axum::extract::State;
use axum::http::{HeaderValue, Method, header::{AUTHORIZATION, CONTENT_TYPE}};
use axum::routing::{get, post};
use axum::{Json, Router};
use serde::Serialize;
use sqlx::PgPool;
use tower_http::cors::CorsLayer;
use uuid::Uuid;

use crate::{calls, composio::Composio, connections, db, error::Error, token::TokenChecker, user::User};

#[derive(Clone)]
pub struct App {
    pub tokens: Arc<TokenChecker>,
    pub web_url: String,
    pub voice_url: String,
    pub composio: Arc<Composio>,
    pub pool: PgPool,
}

pub fn router(app: App, web_origin: HeaderValue) -> Router {
    let cors = CorsLayer::new()
        .allow_origin(web_origin)
        .allow_methods([Method::GET, Method::POST, Method::DELETE])
        .allow_headers([AUTHORIZATION, CONTENT_TYPE]);

    Router::new()
        .route("/health", get(|| async { "ok" }))
        .route("/v1/me", get(me))
        .route("/v1/calls", post(calls::start))
        .route("/v1/connections", get(connections::list))
        .route("/v1/connections/{app}", post(connections::connect).delete(connections::disconnect))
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
