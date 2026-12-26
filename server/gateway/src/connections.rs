//! The user's connected apps: list them, connect one, disconnect one.

use axum::Json;
use axum::extract::{Path, State};
use axum::http::StatusCode;
use serde::Serialize;
use serde_json::json;

use crate::{audit, error::Error, routes::App, user::User};

const APPS: [&str; 7] = ["gmail", "googlecalendar", "googletasks", "notion", "slack", "calendly", "linear"];
const GMAIL_SCOPES: &str = "https://mail.google.com/,https://www.googleapis.com/auth/userinfo.email";

#[derive(Serialize)]
pub struct LoginPage {
    url: String,
}

pub async fn list(State(app): State<App>, user: User) -> Result<Json<Vec<String>>, Error> {
    Ok(Json(app.composio.connected(user.id).await.map_err(Error::AppsDown)?))
}

pub async fn connect(State(app): State<App>, user: User, Path(name): Path<String>) -> Result<Json<LoginPage>, Error> {
    let name = known(&name)?;
    let scopes = (name == "gmail").then_some(GMAIL_SCOPES);
    let come_back_to = format!("{}/home?connected={name}", app.web_url);
    let url = app.composio.login_page(user.id, name, scopes, &come_back_to).await.map_err(Error::AppsDown)?;
    audit::note(&app, &user, "connecting", json!({ "app": name })).await?;
    tracing::info!(user = %user.id, app = name, "connecting");
    Ok(Json(LoginPage { url }))
}

pub async fn disconnect(State(app): State<App>, user: User, Path(name): Path<String>) -> Result<StatusCode, Error> {
    let name = known(&name)?;
    app.composio.disconnect(user.id, name).await.map_err(Error::AppsDown)?;
    audit::note(&app, &user, "disconnected", json!({ "app": name })).await?;
    tracing::info!(user = %user.id, app = name, "disconnected");
    Ok(StatusCode::NO_CONTENT)
}

fn known(name: &str) -> Result<&'static str, Error> {
    APPS.into_iter().find(|app| *app == name).ok_or(Error::UnknownApp)
}
